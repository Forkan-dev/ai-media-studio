"""A source's steps: prepare (download + audio) -> detect (hot moments) -> rank (gate: the human picks clips).
Each step reuses its file if it is already there (the worker stopped later), so hours of work are not redone."""
from dataclasses import dataclass, field
from pathlib import Path

from app.core.pipeline import Stage
from app.core.progress import Report, noop
from app.modules.clipforge.models import Source
from app.modules.clipforge.pipeline.detect import detect
from app.modules.clipforge.pipeline.rank import rank
from app.modules.clipforge.pipeline.source import is_prepared, prepare_file, prepare_url


@dataclass(frozen=True)
class SourceContext:
    source: Source
    folder: Path
    report: Report = field(default=noop)


class PrepareStage(Stage[SourceContext]):
    name = "prepare"
    outputs = ("info.json", "audio.wav")
    redo_clean = outputs

    def run(self, ctx: SourceContext) -> list[str]:
        if is_prepared(ctx.folder):
            return []
        s = ctx.source
        if s.url:
            prepare_url(s.url, ctx.folder, ctx.report)
        else:
            ctx.report("Linking the video file")
            prepare_file(Path(s.file), ctx.folder)
        return []


class DetectStage(Stage[SourceContext]):
    name = "detect"
    outputs = ("candidates.json",)
    redo_clean = outputs

    def run(self, ctx: SourceContext) -> list[str]:
        if not (ctx.folder / "candidates.json").exists():
            detect(ctx.folder, ctx.source.title, ctx.report)
        return []


class RankStage(Stage[SourceContext]):
    name = "rank"
    gate = True
    outputs = ("ranked.json",)
    redo_clean = outputs

    def run(self, ctx: SourceContext) -> list[str]:
        moments = rank(ctx.folder, ctx.source.title, ctx.report)
        return [] if moments else ["No moments found"]


def source_stages() -> list[Stage[SourceContext]]:
    return [PrepareStage(), DetectStage(), RankStage()]
