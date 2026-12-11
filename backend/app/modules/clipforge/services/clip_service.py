"""Clips: each picked moment of an approved source becomes a Short, made step by step (app.core.pipeline),
with the human's edits at the gates (cut + title, mix, commentary lines)."""
import json
from collections.abc import Callable
from pathlib import Path

from app.core.errors import InvalidInputError, InvalidStateError
from app.core.media import media_url
from app.core.pipeline import PipelineService, PipelineStatus, Stage
from app.core.progress import Report
from app.modules.clipforge.config import (
    ClipForgeConfig,
    Commentator,
    check_commentary_lines,
    check_min_length,
    check_short_length,
)
from app.modules.clipforge.models import Clip, ClipFrame, ClipRemoval, Source, Voices
from app.modules.clipforge.pipeline import analyze, commentary, rank, separate
from app.modules.clipforge.pipeline.cut import MIN_REMOVAL, Cut, Removal
from app.modules.clipforge.pipeline.final import FINAL
from app.modules.clipforge.pipeline.framing import Frame
from app.modules.clipforge.pipeline.source import video_file
from app.modules.clipforge.repositories import ClipRepository, SourceRepository
from app.modules.clipforge.services.clip_stages import PREVIEW, RETITLE, WIDE, ClipContext, clip_stages


class ClipService(PipelineService[Clip, ClipContext]):
    kind = "clip"

    def __init__(self, clips: ClipRepository, sources: SourceRepository, config: Callable[[], ClipForgeConfig],
                 commentator: Callable[[], Commentator], wake: Callable[[], None] = lambda: None):
        super().__init__(clips, wake)
        self._clips = clips
        self._sources = sources
        self._config = config
        self._commentator = commentator

    # ---------- the pipeline hooks ----------

    def stages(self, clip: Clip) -> list[Stage[ClipContext]]:
        return clip_stages()

    def context(self, clip: Clip, report: Report) -> ClipContext:
        return ClipContext(clip, self._source(clip), Path(clip.folder), self._config(), self._commentator, report)

    def after_stage(self, clip: Clip, stage: str) -> None:
        """The AI's cut, title and category go into the clip (the human edits them at the cut gate)."""
        if stage == "analyze" and (a := analyze.load(Path(clip.folder))):
            clip.start, clip.end, clip.title, clip.category = a.start, a.end, a.title, a.category

    def after_action(self, clip: Clip, action: dict) -> None:
        path = Path(clip.folder) / RETITLE
        if action["type"] == "retitle" and path.exists():
            result = json.loads(path.read_text())
            clip.title, clip.category = result["title"].strip(), result["category"]
            path.unlink()

    # ---------- clips ----------

    def of_source(self, source_id: int) -> list[Clip]:
        return self._clips.of_source(source_id)

    def working(self, source_id: int) -> bool:
        """A clip of the source is queued or being made."""
        return any(c.status in (PipelineStatus.QUEUED, PipelineStatus.RUNNING) for c in self.of_source(source_id))

    def create_for(self, source: Source) -> list[Clip]:
        """Source approved: a clip for each picked moment (not again for moments that already have one)."""
        have = {c.moment_id for c in self.of_source(source.id)}
        made = []
        for m in rank.load(Path(source.folder)):
            if not m.picked or m.id in have:
                continue
            clip = self._clips.save(Clip(source_id=source.id, moment_id=m.id, title=m.title, start=m.start,
                                         end=m.end, folder="", stage=clip_stages()[0].name,
                                         status=PipelineStatus.QUEUED))
            folder = Path(source.folder) / "clips" / str(clip.id)
            folder.mkdir(parents=True, exist_ok=True)
            clip.folder = str(folder)
            made.append(self._clips.save(clip))
        if made:
            self._wake()
        return made

    def view(self, clip_id: int) -> dict:
        """The clip screen: its steps' results."""
        clip = self.get(clip_id)
        folder = Path(clip.folder)
        a = analyze.load(folder)
        source = self._source(clip)
        lines = commentary.load(folder)
        try:
            source_video = media_url(video_file(Path(source.folder)))
        except FileNotFoundError:  # the video was moved or removed: the rest still works
            source_video = None
        return {
            "stages": [{"name": s.name, "gate": s.gate} for s in self.stages(clip)],
            "source": {"id": source.id, "title": source.title, "duration": source.duration},
            "what_happens": a.what_happens if a else "",
            "source_video": source_video,
            "preview": media_url(folder / PREVIEW),
            "wide": media_url(folder / WIDE),
            "audio": media_url(folder / separate.BED),
            "lines": [{**l.model_dump(), "audio": media_url(commentary.path(folder, i))} for i, l in enumerate(lines)],
            "video": media_url(folder / FINAL),
        }

    # ---------- edits at the gates ----------

    def edit_cut(self, clip_id: int, title: str | None, start: float | None, end: float | None) -> Clip:
        """Cut gate: a new title is saved; a moved start / end makes the preview again (queued)."""
        clip = self._at_gate(clip_id, "cut")
        if title is not None:
            if not title.strip():
                raise InvalidInputError("The title is empty")
            clip.title = title.strip()
        start = clip.start if start is None else round(start, 1)
        end = clip.end if end is None else round(end, 1)
        moved = (start, end) != (clip.start, clip.end)
        if moved:
            self._check_cut(clip, start, end)
            clip.start, clip.end = start, end
        clip = self._clips.save(clip)
        return self.queue_action(clip_id, "cut", {"type": "recut"}) if moved else clip

    def set_frames(self, clip_id: int, frames: list[Frame]) -> Clip:
        """Cut gate: how the clip turns vertical (replaces its frames); the preview is made again (queued)."""
        clip = self._at_gate(clip_id, "cut")
        times = [round(f.at, 2) for f in frames]
        if len(set(times)) < len(times):
            raise InvalidInputError("Two frames start at the same second")
        duration = self._source(clip).duration
        if any(t > duration for t in times):
            raise InvalidInputError(f"A frame starts after the end of the video ({duration:.0f} s)")
        self._clips.replace(ClipFrame, clip.id, [ClipFrame(**{**f.model_dump(), "at": t}, clip_id=clip.id)
                                             for f, t in zip(frames, times)])
        return self.queue_action(clip_id, "cut", {"type": "reframe"})

    def set_removals(self, clip_id: int, removals: list[Removal]) -> Clip:
        """Cut gate: the parts cut out of the middle (replaces the ones it has; [] = none); the parts around each
        are joined and the preview is made again (queued)."""
        clip = self._at_gate(clip_id, "cut")
        spans = [Removal(start=round(r.start, 2), end=round(r.end, 2)) for r in removals]
        for r in spans:
            if r.end - r.start < MIN_REMOVAL:
                raise InvalidInputError(f"A removed part is at least {MIN_REMOVAL} s")
            if not clip.start <= r.start < r.end <= clip.end:
                raise InvalidInputError("A removed part must be inside the cut")
        cut = Cut.of(clip.start, clip.end, spans)
        check_min_length(cut.length)
        self._clips.replace(ClipRemoval, clip.id, [ClipRemoval(clip_id=clip.id, start=a, end=b)
                                                   for a, b in cut.removed])
        return self.queue_action(clip_id, "cut", {"type": "trim"})

    def retitle(self, clip_id: int) -> Clip:
        """Cut gate: the AI watches the cut as it is now and writes a new title (queued)."""
        self._at_gate(clip_id, "cut")
        return self.queue_action(clip_id, "cut", {"type": "retitle"})

    def advance(self, clip_id: int, auto: bool = False) -> Clip:
        """Approve the cut gate only when the Short fits: the cut itself may run long while parts are
        removed from it, but what goes on is 3 minutes at most, however it was cut and trimmed."""
        clip = self.get(clip_id)
        if clip.stage == "cut" and clip.status == PipelineStatus.WAITING:
            removals = [Removal.model_validate(r, from_attributes=True) for r in clip.removals]
            check_short_length(Cut.of(clip.start, clip.end, removals).length)
        return super().advance(clip_id, auto)

    def set_mix(self, clip_id: int, voices: Voices, game_volume: float) -> Clip:
        """Audio gate: what happens to the voices, and the game volume; the mix is made again (queued)."""
        clip = self._at_gate(clip_id, "audio")
        clip.voices, clip.game_volume = voices, round(game_volume, 2)
        self._clips.save(clip)
        return self.queue_action(clip_id, "audio", {"type": "remix"})

    def rerecord(self, clip_id: int, line: int, text: str, emotion: str | None = None) -> Clip:
        """Commentary gate: one line again, with the same or edited words (queued)."""
        clip = self._at_gate(clip_id, "commentary")
        if not 0 <= line < len(commentary.load(Path(clip.folder))):
            raise InvalidInputError(f"No line {line}")
        action = {"type": "rerecord", "line": line, "text": text}
        if emotion is not None:
            try:
                action["emotion"] = commentary.Emotion(emotion).value
            except ValueError:
                raise InvalidInputError(f"Unknown emotion '{emotion}'")
        return self.queue_action(clip_id, "commentary", action)

    def redo(self, clip_id: int, notes: str = "", lines: int | None = None) -> Clip:
        """Commentary gate: write all the lines again, optionally with a new line count (queued)."""
        clip = self.check_can_redo(clip_id)
        if lines is not None:
            if clip.stage != "commentary":
                raise InvalidStateError("Only the commentary step has a line count")
            check_commentary_lines(lines)
            clip.commentary_lines = lines
            self._clips.save(clip)
        return self.prepare_redo(clip_id, notes)

    # ---------- helpers ----------

    def _source(self, clip: Clip) -> Source:
        source = self._sources.get(clip.source_id)
        if source is None:  # cannot happen: the foreign key deletes clips with their source
            raise InvalidStateError(f"Clip {clip.id} has no source")
        return source

    def _check_cut(self, clip: Clip, start: float, end: float) -> None:
        duration = self._source(clip).duration
        if not 0 <= start < end <= duration:
            raise InvalidInputError(f"The cut must be inside the video (0 to {duration:.0f} s)")
        removals = [Removal.model_validate(r, from_attributes=True) for r in clip.removals]
        check_min_length(Cut.of(start, end, removals).length)  # removed parts outside the new cut no longer count

    def _at_gate(self, clip_id: int, stage: str) -> Clip:
        clip = self.check_can_approve(clip_id)
        if clip.stage != stage:
            raise InvalidStateError(f"This can be changed at the {stage} step")
        return clip
