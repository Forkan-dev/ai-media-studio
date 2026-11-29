"""Re-recording one voice line: edited words are saved and recorded."""
from pathlib import Path

from app.modules.studio.pipeline.storyboard import Scene, Storyboard
from app.modules.studio.services.stages import voice as voice_stage
from app.modules.studio.services.stages.base import StageContext


def test_rerecord_saves_the_edited_words(tmp_path: Path, monkeypatch, brand):
    sb = Storyboard(style="round_cartoon", scenes=[
        Scene(narration="old line", image_prompt="p", motion="zoom_in", transition="fade")])
    (tmp_path / "storyboard.json").write_text(sb.model_dump_json())
    recorded = []
    monkeypatch.setattr(voice_stage, "record_scene", lambda b, scene, path: recorded.append(scene.narration))

    ctx = StageContext(brand, "topic", "round_cartoon", tmp_path)
    voice_stage.VoiceStage().run_action(ctx, {"type": "rerecord", "scene": 1, "text": "new line"})

    assert recorded == ["new line"]
    assert Storyboard.model_validate_json((tmp_path / "storyboard.json").read_text()).scenes[0].narration == "new line"
