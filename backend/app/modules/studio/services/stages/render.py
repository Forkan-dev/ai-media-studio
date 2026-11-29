from app.modules.studio.pipeline.produce import render_final
from app.modules.studio.services.stages.base import Stage, StageContext


class RenderStage(Stage):
    """Approved voice + captions + scene images -> final.mp4. Gate: watch it; re-render or go back to voice."""
    name = "render"
    gate = True
    redo_clean = ("final.mp4", "captions.ass")
    outputs = ("final.mp4", "captions.ass")

    def run(self, ctx: StageContext) -> list[str]:
        render_final(ctx.brand, ctx.storyboard(), ctx.folder, ctx.report)
        return []
