"""A clip's steps: analyze (AI watches, sets cut + title) -> cut (gate) -> audio (gate) -> commentary (gate)
-> render (gate). Each stage reads the clip's columns (cut, title, mix), so the human's edits are used."""
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from app.core.clients.llm import unload
from app.core.pipeline import NOTES_FILE, Stage
from app.core.progress import Report, noop
from app.modules.clipforge.config import ClipForgeConfig, Commentator
from app.modules.clipforge.models import Clip, Source
from app.modules.clipforge.pipeline import analyze, commentary, separate
from app.modules.clipforge.pipeline.cut import Cut, Removal
from app.modules.clipforge.pipeline.final import FINAL, render_final
from app.modules.clipforge.pipeline.framing import Frame
from app.modules.clipforge.pipeline.media import preview, wide
from app.modules.clipforge.pipeline.source import video_file

PREVIEW, WIDE = "preview.mp4", "wide.mp4"
RETITLE = "retitle.json"  # the AI's new title + category, copied into the clip by the service
EDGE_SECONDS = 4  # a peak this close to the end of the watched part may continue after it


@dataclass(frozen=True)
class ClipContext:
    clip: Clip
    source: Source
    folder: Path
    config: ClipForgeConfig
    commentator: Callable[[], Commentator]  # read when the commentary is recorded (the Voice page may change it)
    report: Report = field(default=noop)

    @property
    def video(self) -> Path:
        return video_file(Path(self.source.folder))

    @property
    def audio(self) -> Path:  # 16 kHz mono of the whole source (for Whisper)
        return Path(self.source.folder) / "audio.wav"

    @property
    def frames(self) -> list[Frame]:
        return [Frame.model_validate(f, from_attributes=True) for f in self.clip.frames]

    @property
    def cut(self) -> Cut:  # start..end minus the removed parts
        removals = [Removal.model_validate(r, from_attributes=True) for r in self.clip.removals]
        return Cut.of(self.clip.start, self.clip.end, removals)

    @property
    def length(self) -> float:  # of the joined video
        return self.cut.length

    def notes(self) -> str:
        path = self.folder / NOTES_FILE
        return path.read_text() if path.exists() else ""


class AnalyzeStage(Stage[ClipContext]):
    name = "analyze"
    outputs = ("analysis.json",)
    redo_clean = outputs

    def run(self, ctx: ClipContext) -> list[str]:
        c = ctx.clip
        result = analyze.analyze(ctx.video, ctx.audio, ctx.source.duration, ctx.source.title, c.start, c.end,
                                 c.title, ctx.report)
        analyze.save(ctx.folder, result)
        at_edge = result.window[1] - result.payoff < EDGE_SECONDS and result.window[1] < ctx.source.duration
        return ["The peak is at the end of what the AI watched: check the end, maybe extend it"] if at_edge else []


class CutStage(Stage[ClipContext]):
    """Gate: watch the cut, move start / end, remove parts, frame it, change the title (or let the AI title it
    again)."""
    name = "cut"
    gate = True
    outputs = (PREVIEW, WIDE)
    redo_clean = outputs

    def run(self, ctx: ClipContext) -> list[str]:
        ctx.report("Cutting the preview")
        c = ctx.clip
        wide(ctx.video, c.start, c.end, ctx.folder / WIDE)
        preview(ctx.video, ctx.cut, ctx.frames, ctx.folder / PREVIEW)
        return []

    def run_action(self, ctx: ClipContext, action: dict) -> None:
        if action["type"] == "recut":  # the clip's start / end were changed
            self.run(ctx)
        elif action["type"] in ("reframe", "trim"):  # framing / removed parts: the wide copy stays (made if missing)
            ctx.report("Framing the preview" if action["type"] == "reframe" else "Cutting the preview")
            c = ctx.clip
            if not (ctx.folder / WIDE).exists():
                wide(ctx.video, c.start, c.end, ctx.folder / WIDE)
            preview(ctx.video, ctx.cut, ctx.frames, ctx.folder / PREVIEW)
        elif action["type"] == "retitle":  # the AI watches the cut as it is now and titles it again
            c = ctx.clip
            result = analyze.retitle(ctx.video, ctx.audio, ctx.source.title, c.start, c.end, c.title, ctx.report)
            (ctx.folder / RETITLE).write_text(result.model_dump_json())
        else:
            super().run_action(ctx, action)


class AudioStage(Stage[ClipContext]):
    """Gate: listen; remove / quiet / keep the voices, and set the game volume."""
    name = "audio"
    gate = True
    outputs = (separate.BED, separate.GAME, separate.VOCALS)
    redo_clean = outputs

    def run(self, ctx: ClipContext) -> list[str]:
        if not (ctx.folder / separate.GAME).exists():
            ctx.report("Separating the voices from the game sound")
            unload()  # 16 GB: the LLM's memory is needed for Demucs
            separate.separate(ctx.video, ctx.cut, ctx.folder)
        ctx.report("Mixing")
        separate.mix(ctx.folder, ctx.clip.voices, ctx.clip.game_volume)
        return []

    def run_action(self, ctx: ClipContext, action: dict) -> None:
        if action["type"] != "remix":
            return super().run_action(ctx, action)
        separate.mix(ctx.folder, ctx.clip.voices, ctx.clip.game_volume)


class CommentaryStage(Stage[ClipContext]):
    """Gate: listen to each line; edit and record one again, or write all again with notes."""
    name = "commentary"
    gate = True
    outputs = ("commentary.json", "line_*.wav")
    redo_clean = outputs

    def run(self, ctx: ClipContext) -> list[str]:
        a = analyze.load(ctx.folder)
        if a is None:
            raise FileNotFoundError("No analysis: reopen the analyze step")
        c, voice = ctx.clip, ctx.commentator()
        a = analyze.cover(a, ctx.video, ctx.audio, ctx.source.title, c.start, c.end, ctx.report)
        analyze.save(ctx.folder, a)
        ctx.report("Writing the commentary")
        lines = commentary.write(a, ctx.cut, c.title, c.category, ctx.source.title, voice.persona,
                                 count=c.commentary_lines, notes=ctx.notes())
        unload()  # memory for the voice model
        lines = commentary.record(lines, ctx.folder, voice, ctx.length, ctx.report)
        return commentary.overflow(lines, ctx.length)

    def run_action(self, ctx: ClipContext, action: dict) -> None:
        if action["type"] != "rerecord":
            return super().run_action(ctx, action)
        commentary.rerecord(ctx.folder, action["line"], action.get("text", ""), ctx.commentator(),
                            action.get("emotion"))


class RenderStage(Stage[ClipContext]):
    name = "render"
    gate = True
    outputs = (FINAL,)
    redo_clean = outputs

    def run(self, ctx: ClipContext) -> list[str]:
        ctx.report("Rendering the Short")
        render_final(ctx.video, ctx.cut, ctx.frames, ctx.folder, ctx.config.look)
        return commentary.overflow(commentary.load(ctx.folder), ctx.length)


def clip_stages() -> list[Stage[ClipContext]]:
    return [AnalyzeStage(), CutStage(), AudioStage(), CommentaryStage(), RenderStage()]
