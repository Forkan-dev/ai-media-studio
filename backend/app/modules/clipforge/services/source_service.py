"""ClipForge sources: a long video made ready step by step (app.core.pipeline runs the steps), and the
human's picks at the rank gate."""
import json
import shutil
from collections.abc import Callable
from pathlib import Path

from app.core.errors import InvalidInputError, InvalidStateError, NotFoundError
from app.core.media import media_url
from app.core.pipeline import PipelineService, PipelineStatus, Stage
from app.core.progress import Report
from app.modules.clipforge.config import check_length
from app.modules.clipforge.models import Source
from app.modules.clipforge.pipeline import rank
from app.modules.clipforge.pipeline.source import video_file
from app.modules.clipforge.repositories import SourceRepository
from app.modules.clipforge.services.stages import SourceContext, source_stages


class SourceService(PipelineService[Source, SourceContext]):
    kind = "source"

    def __init__(self, sources: SourceRepository, root: Path, wake: Callable[[], None] = lambda: None,
                 on_approved: Callable[[Source], object] = lambda _: None,
                 clips_working: Callable[[int], bool] = lambda _: False):
        """`on_approved(source)`: the human approved the picks (the clips are made from them).
        `clips_working(source_id)`: a clip of the source is queued or being made."""
        super().__init__(sources, wake)
        self._sources = sources
        self._root = root  # storage/clipforge
        self._on_approved = on_approved
        self._clips_working = clips_working

    # ---------- the pipeline hooks ----------

    def stages(self, source: Source) -> list[Stage[SourceContext]]:
        return source_stages()

    def context(self, source: Source, report: Report) -> SourceContext:
        return SourceContext(source, Path(source.folder), report)

    def on_finish(self, source: Source) -> None:
        self._on_approved(source)

    def after_stage(self, source: Source, stage: str) -> None:
        """After prepare: the title, channel and length it found go into the list columns."""
        if stage == "prepare":
            info = json.loads((Path(source.folder) / "info.json").read_text())
            source.title = info["title"] or source.title
            source.channel, source.duration = info["channel"], info["duration"]

    # ---------- sources ----------

    def list_sources(self) -> list[Source]:
        return self._sources.find()

    def add(self, url: str | None = None, file: str | None = None) -> Source:
        """Queue a new source; the worker downloads and analyses it (minutes to an hour for long streams)."""
        source = self._sources.save(Source(url=url or "", file=file or "", title=Path(file).stem if file else "",
                                           folder="", stage=source_stages()[0].name, status=PipelineStatus.QUEUED))
        folder = self._root / str(source.id)
        folder.mkdir(parents=True, exist_ok=True)
        source.folder = str(folder)
        source = self._sources.save(source)
        self._wake()
        return source

    def delete(self, source_id: int) -> None:
        """The source, its clips (by the foreign key) and all their files, e.g. to add the video again fresh.
        A local video file is only linked, so the original is never touched."""
        source = self.get(source_id)
        if source.status in (PipelineStatus.QUEUED, PipelineStatus.RUNNING) or self._clips_working(source_id):
            raise InvalidStateError("It is being worked on; delete it when the current step has finished")
        folder = Path(source.folder)
        self._sources.delete(source_id)
        if folder.is_relative_to(self._root) and folder.is_dir():  # never outside storage/clipforge
            shutil.rmtree(folder)  # does not follow the link to a local video file

    def view(self, source_id: int) -> dict:
        """The rank gate: the moments best first, and the video to preview them."""
        source = self.get(source_id)
        folder = Path(source.folder)
        try:
            video = media_url(video_file(folder))
        except FileNotFoundError:
            video = None
        return {"stages": [{"name": s.name, "gate": s.gate} for s in self.stages(source)], "video": video,
                "moments": [m.model_dump() for m in rank.load(folder)]}

    def set_picks(self, source_id: int, ids: list[int]) -> None:
        """The human's choice of moments (by id) at the rank gate."""
        folder = Path(self._at_rank(source_id).folder)
        moments = rank.load(folder)
        for m in moments:
            m.picked = m.id in ids
        rank.save(folder, moments)

    def set_cut(self, source_id: int, moment_id: int, start: float, end: float) -> None:
        """The human moves a moment's start / end, anywhere in the source video (not only the AI's window)."""
        source = self._at_rank(source_id)
        if not 0 <= start < end <= source.duration:
            raise InvalidInputError(f"The cut must be inside the video (0 to {source.duration:.0f} s)")
        check_length(end - start)
        folder = Path(source.folder)
        moments = rank.load(folder)
        moment = next((m for m in moments if m.id == moment_id), None)
        if moment is None:
            raise NotFoundError(f"No moment {moment_id}")
        moment.start, moment.end = round(start, 1), round(end, 1)
        rank.save(folder, moments)

    def _at_rank(self, source_id: int) -> Source:
        source = self.check_can_approve(source_id)
        if source.stage != "rank":
            raise InvalidStateError("Moments can be changed at the rank step")
        return source
