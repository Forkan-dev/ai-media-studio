"""Runs an item (a video job, a clip, ...) step by step, pausing for human approval at gated stages.

Commands only QUEUE work (fast, used by the API); the worker process runs it (app.worker), so restarting
the API never stops the work.
advance       approve the waiting stage: queue the next one (or finish)
prepare_redo  queue the current stage again (rejected result, or after a failure)
queue_action  a small change at a gate (redraw one image, re-record one line)
reopen        go back to an earlier step
run           (worker / CLI) run stages from the current one until a gate, the end, or a failure

A module subclasses it and says what its steps are (`stages`), what they get (`context`) and what
happens at the end (`on_finish`).
"""
import logging
from abc import ABC, abstractmethod
from collections.abc import Callable
from pathlib import Path

from app.core.errors import InvalidStateError, NotFoundError
from app.core.pipeline.model import PipelineMixin, PipelineStatus
from app.core.pipeline.repository import PipelineRepository
from app.core.pipeline.stage import NOTES_FILE, Stage
from app.core.progress import Report

log = logging.getLogger(__name__)
MAX_PROGRESS_LINES = 20


class PipelineService[T: PipelineMixin, Ctx](ABC):
    kind = "item"  # shown in messages: "Job 6 is running", "Clip 3 is ..."

    def __init__(self, repository: PipelineRepository[T], wake: Callable[[], None] = lambda: None):
        self._repo = repository
        self._wake = wake  # starts the worker when work is queued

    # ---------- what a module defines ----------

    @abstractmethod
    def stages(self, item: T) -> list[Stage[Ctx]]:
        """The item's steps in order."""

    @abstractmethod
    def context(self, item: T, report: Report) -> Ctx:
        """What the stages get."""

    def after_stage(self, item: T, stage: str) -> None:
        """After a stage ran (e.g. copy what it found into the item's columns)."""

    def after_action(self, item: T, action: dict) -> None:
        """After a gate action ran without error (e.g. copy a new AI title into the item's columns)."""

    def on_finish(self, item: T) -> None:
        """After the last step (e.g. delete temp files)."""

    # ---------- queries ----------

    def get(self, item_id: int) -> T:
        item = self._repo.get(item_id)
        if item is None:
            raise NotFoundError(f"No {self.kind} {item_id}")
        return item

    def check_can_approve(self, item_id: int) -> T:
        item = self.get(item_id)
        if item.status != PipelineStatus.WAITING:
            raise InvalidStateError(f"{self._name(item)} is {item.status}, not waiting for approval")
        return item

    def check_can_redo(self, item_id: int) -> T:
        item = self.get(item_id)
        if item.status not in (PipelineStatus.WAITING, PipelineStatus.FAILED):
            raise InvalidStateError(f"{self._name(item)} is {item.status}; only a waiting or failed stage can be redone")
        return item

    # ---------- worker ----------

    def recover_interrupted(self) -> list[int]:
        """Worker startup: items still 'running' were cut off (worker stopped, crash) - mark them failed so they
        can be retried; the stage reuses files it already made. One worker, so nothing else can own them."""
        stuck = self._repo.running()
        for item in stuck:
            item.error = "Interrupted: the server stopped during this step. Retry to continue."
            item.status = PipelineStatus.FAILED
            self._repo.save(item)
        return [i.id for i in stuck]

    def next_job(self) -> T | None:
        """Worker: claim the oldest queued item (None if there is nothing to do)."""
        while item := self._repo.oldest_queued():
            if self._repo.claim(item.id):
                return self.get(item.id)
        return None

    def run_now(self, item_id: int) -> T:
        """CLI: run a queued item in this process instead of the worker (if the worker has not taken it)."""
        return self.run(item_id) if self._repo.claim(item_id) else self.get(item_id)

    def run(self, item_id: int) -> T:
        """Run stages from the current one (the item is already claimed). item.auto: no pauses at gates.
        A queued action runs instead, and the item goes back to waiting at its gate."""
        item = self.get(item_id)

        def report(line: str, replace: bool = False) -> None:  # live progress for the UI
            kept = item.progress[:-1] if replace and item.progress else item.progress
            item.progress = [*kept, line][-MAX_PROGRESS_LINES:]
            self._repo.save(item)

        if item.action:
            try:
                self._stage(item, item.stage).run_action(self.context(item, report), item.action)
                self.after_action(item, item.action)
            finally:  # a failed action still returns the item to its gate; the thing keeps its old version
                item.action = None
                self._set_status(item, PipelineStatus.WAITING)
            return item

        while True:
            stage = self._stage(item, item.stage)
            item.progress = []
            self._set_status(item, PipelineStatus.RUNNING)
            log.info("%s %s: %s", self.kind, item.id, stage.name)
            try:
                flags = stage.run(self.context(item, report))
            except Exception as e:  # saved on the item, shown in the UI; the stage can be redone
                item.error = f"{type(e).__name__}: {e}"
                self._set_status(item, PipelineStatus.FAILED)
                raise
            (Path(item.folder) / NOTES_FILE).unlink(missing_ok=True)  # notes are for one run only
            self.after_stage(item, stage.name)
            item.flags = {**item.flags, stage.name: flags}  # a redo replaces this stage's flags
            if stage.gate and not item.auto:
                return self._set_status(item, PipelineStatus.WAITING)
            if not self._advance(item):
                return self._repo.save(item)

    # ---------- commands ----------

    def advance(self, item_id: int, auto: bool = False) -> T:
        """Approve the waiting stage: queue the next one (or finish if it was the last).
        auto=True: the rest runs without pausing at gates."""
        item = self.check_can_approve(item_id)
        item.auto = auto
        if not self._advance(item):
            return self._repo.save(item)
        return self._set_status(item, PipelineStatus.QUEUED)

    def queue_action(self, item_id: int, stage: str, action: dict) -> T:
        """A small change at a gate; the worker runs it, then the item waits at the same gate again."""
        item = self.check_can_approve(item_id)
        if item.stage != stage:
            raise InvalidStateError(f"{self._name(item)} is at {item.stage}, not {stage}")
        item.action = action
        item.progress = []
        return self._set_status(item, PipelineStatus.QUEUED)

    def prepare_redo(self, item_id: int, notes: str = "") -> T:
        """Queue the current stage again; its old outputs are deleted first.
        `notes`: the human's instructions for this run (for stages that use them)."""
        item = self.check_can_redo(item_id)
        folder = Path(item.folder)
        self._delete(folder, self._stage(item, item.stage).redo_clean)
        notes_file = folder / NOTES_FILE
        if notes.strip():
            notes_file.write_text(notes.strip())
        else:
            notes_file.unlink(missing_ok=True)
        item.auto = False
        return self._set_status(item, PipelineStatus.QUEUED)

    def reopen(self, item_id: int, stage: str) -> T:
        """Go back to an earlier step (also of a finished item). Everything the later steps made is deleted
        (they are made again from the changes). A gated step waits for the human (edit, redo or approve); a step
        without a gate runs again. If an earlier step's result is missing, the item goes back to that step."""
        item = self.get(item_id)
        if item.status not in (PipelineStatus.WAITING, PipelineStatus.FAILED, PipelineStatus.DONE):
            raise InvalidStateError(f"{self._name(item)} is {item.status}; wait until it finishes this step")
        stages = self.stages(item)
        names = [s.name for s in stages]
        if stage not in names:
            raise InvalidStateError(f"No step {stage}")
        target = names.index(stage)
        current = len(names) if item.status == PipelineStatus.DONE else names.index(item.stage)
        if target > current:
            raise InvalidStateError(f"The {stage} step has not been reached yet")
        folder = Path(item.folder)
        # an earlier step whose result is gone (e.g. images of a published video) must be made again first
        target = next((i for i, s in enumerate(stages[:target]) if s.outputs and not s.has_result(folder)), target)
        keep = set(stages[target].outputs)  # files the reopened step also owns stay (e.g. storyboard images)
        for later in stages[target + 1:]:
            self._delete(folder, set(later.outputs) - keep)
            item.flags.pop(later.name, None)
        item.flags = dict(item.flags)
        item.stage, item.auto, item.action, item.progress = names[target], False, None, []
        if stages[target].gate and stages[target].has_result(folder):
            return self._set_status(item, PipelineStatus.WAITING)  # its result is still there: back at its gate
        self._delete(folder, stages[target].outputs)
        return self._set_status(item, PipelineStatus.QUEUED)

    # ---------- helpers ----------

    def _name(self, item: T) -> str:
        return f"{self.kind.capitalize()} {item.id}"

    @staticmethod
    def _delete(folder: Path, patterns) -> None:
        for pattern in patterns:
            for f in folder.glob(pattern):
                f.unlink()

    def _set_status(self, item: T, status: PipelineStatus) -> T:
        item.status = status
        if status != PipelineStatus.FAILED:
            item.error = ""
        item = self._repo.save(item)
        if status == PipelineStatus.QUEUED:
            self._wake()
        return item

    def _stage(self, item: T, name: str) -> Stage[Ctx]:
        return next(s for s in self.stages(item) if s.name == name)

    def _advance(self, item: T) -> bool:
        """Move to the next stage. Returns False when there is none (the item is finished)."""
        order = [s.name for s in self.stages(item)]
        i = order.index(item.stage)
        if i + 1 < len(order):
            item.stage = order[i + 1]
            return True
        self.on_finish(item)
        item.status = PipelineStatus.DONE
        return False
