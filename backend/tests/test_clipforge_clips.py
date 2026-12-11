"""ClipForge clips: made from the picked moments once, the human's edits at the gates, the AI's results copied
into the clip, and commentary lines that never overlap."""
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.errors import InvalidInputError, InvalidStateError
from app.core.models import Base
from app.core.pipeline import PipelineStatus
from app.modules.clipforge.config import ClipForgeConfig, Commentator
from app.modules.clipforge.models import Clip, ClipFrame, ClipRemoval, Source, Voices
from app.modules.clipforge.pipeline import analyze, commentary, framing, rank
from app.modules.clipforge.pipeline.cut import Cut, Removal
from app.modules.clipforge.pipeline.framing import Frame
from app.modules.clipforge.repositories import ClipRepository, SourceRepository
from app.modules.clipforge.services.clip_service import ClipService

CONFIG = ClipForgeConfig()


@pytest.fixture
def sessions(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys = ON"))
    Base.metadata.create_all(engine)
    return sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
def source(sessions, tmp_path: Path) -> Source:
    folder = tmp_path / "source"
    folder.mkdir()
    rank.save(folder, [rank.Moment(id=i, start=100 * i, end=100 * i + 40, title=f"m{i}", reason="", scores={},
                                   signal=0, score=0, text="", picked=i < 2) for i in range(3)])
    return SourceRepository(sessions).save(Source(url="u", title="Game", duration=3600, folder=str(folder),
                                                  stage="rank", status=PipelineStatus.DONE))


@pytest.fixture
def clips(sessions) -> ClipService:
    return ClipService(ClipRepository(sessions), SourceRepository(sessions), lambda: CONFIG, Commentator)


def at(clips: ClipService, clip: Clip, stage: str) -> Clip:
    clip.stage, clip.status = stage, PipelineStatus.WAITING
    return clips._clips.save(clip)


def test_a_clip_per_picked_moment_and_never_twice(clips, source):
    made = clips.create_for(source)
    assert [(c.moment_id, c.title, c.start, c.end, c.stage) for c in made] == [
        (0, "m0", 0, 40, "analyze"), (1, "m1", 100, 140, "analyze")]
    assert all(Path(c.folder).is_dir() for c in made)
    assert clips.create_for(source) == []  # approving again makes no copies


def test_the_ais_cut_and_title_go_into_the_clip(clips, source):
    clip = clips.create_for(source)[0]
    analyze.save(Path(clip.folder), analyze.Analysis(
        window=(0, 60), seen=[], heard=[], what_happens="x", category="weird", payoff=30, start=12, end=41,
        title="AI title"))
    clips.after_stage(clip, "analyze")
    assert (clip.start, clip.end, clip.title, clip.category) == (12, 41, "AI title", "weird")


def test_cut_gate_edits(clips, source):
    clip = at(clips, clips.create_for(source)[0], "cut")
    clip = clips.edit_cut(clip.id, "My title", None, None)  # title only: nothing to make again
    assert (clip.title, clip.action) == ("My title", None)
    clip = clips.edit_cut(clip.id, None, 0, 150)  # extended past the AI's cut: the preview is made again
    assert (clip.end, clip.action, clip.status) == (150, {"type": "recut"}, PipelineStatus.QUEUED)

    clip = at(clips, clip, "cut")
    for start, end in [(0, 3), (3590, 3700)]:  # too short, past the video's end
        with pytest.raises(InvalidInputError):
            clips.edit_cut(clip.id, None, start, end)
    with pytest.raises(InvalidInputError):
        clips.edit_cut(clip.id, "   ", None, None)
    with pytest.raises(InvalidStateError):
        clips.set_mix(clip.id, Voices.QUIET, 1)  # not at the audio gate


def test_a_long_cut_is_allowed_but_must_be_trimmed_before_it_is_approved(clips, source):
    clip = at(clips, clips.create_for(source)[0], "cut")
    clip = clips.edit_cut(clip.id, None, 0, 200)  # 3 min 20 s: fine while parts are still to be removed
    assert (clip.end, clip.action) == (200, {"type": "recut"})

    with pytest.raises(InvalidInputError):  # too long to send on
        clips.advance(at(clips, clip, "cut").id)
    clip = at(clips, clip, "cut")
    clip = clips.set_removals(clip.id, [Removal(start=0, end=21)])  # 179 s left
    assert clip.status == PipelineStatus.QUEUED
    assert clips.advance(at(clips, clip, "cut").id).stage == "audio"  # a Short now


def test_mix_and_retitle_are_queued(clips, source):
    clip = at(clips, clips.create_for(source)[0], "audio")
    clip = clips.set_mix(clip.id, Voices.QUIET, 0.8)
    assert (clip.voices, clip.game_volume, clip.action) == ("quiet", 0.8, {"type": "remix"})
    clip = at(clips, clip, "cut")
    assert clips.retitle(clip.id).action == {"type": "retitle"}


def test_clips_go_with_their_source(sessions, clips, source):
    clips.create_for(source)
    with sessions() as db:
        db.delete(db.get(Source, source.id))
        db.commit()
    assert clips.of_source(source.id) == []


def test_a_commentary_script_lists_exactly_the_chosen_number_of_lines():
    schema = commentary._script_schema(7)
    line = {"at": 0, "emotion": "excited", "text": "Go"}
    with pytest.raises(ValidationError):
        schema.model_validate({"intro": "Intro", "lines": [line] * 6})
    script = schema.model_validate({"intro": "Intro", "lines": [line] * 7})
    assert len(script.lines) == 7


def test_every_emotion_has_a_delivery_and_bends_the_configured_voice(monkeypatch):
    assert set(commentary.EMOTION_TUNING) == set(commentary.Emotion)
    heard = {}

    def fake(text, out, **settings):
        heard.update(text=text, **settings)
        return 1.5

    monkeypatch.setattr(commentary, "synthesize", fake)
    voice = Commentator(exaggeration=0.8, cfg_weight=0.3, speed=1.1)
    line = commentary.Line(at=0, text="Oh no", emotion=commentary.Emotion.CALM)
    recorded = commentary.record_line(line, Path("line.wav"), voice)
    assert recorded.seconds == 1.5
    assert heard["exaggeration"] == pytest.approx(0.6)  # calmer than the configured 0.8
    assert heard["cfg_weight"] == pytest.approx(0.35)
    assert heard["speed"] == pytest.approx(1.1 * 0.94)


def test_a_line_can_get_another_emotion_when_rerecorded(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(commentary, "synthesize", lambda *a, **k: 1.2)
    commentary.save(tmp_path, [commentary.Line(at=0, text="a", seconds=1),
                               commentary.Line(at=3, text="b", seconds=1)])
    lines = commentary.rerecord(tmp_path, 1, "", Commentator(), "shocked")
    assert (lines[1].text, lines[1].emotion, lines[1].seconds) == ("b", commentary.Emotion.SHOCKED, 1.2)


def test_the_commentary_line_count_is_chosen_and_bounded(clips, source):
    clip = at(clips, clips.create_for(source)[0], "commentary")
    assert clip.commentary_lines == 8  # the default for a new clip
    for lines in (4, 16):
        with pytest.raises(InvalidInputError):
            clips.redo(clip.id, "", lines)
    clip = clips.redo(clip.id, "", 12)
    assert (clip.commentary_lines, clip.status) == (12, PipelineStatus.QUEUED)

    commentary.save(Path(clip.folder), [commentary.Line(at=0, text="a", seconds=1)])
    clip = at(clips, clip, "commentary")
    clip = clips.rerecord(clip.id, 0, "", "shocked")
    assert clip.action == {"type": "rerecord", "line": 0, "text": "", "emotion": "shocked"}
    with pytest.raises(InvalidInputError):
        clips.rerecord(at(clips, clip, "commentary").id, 0, "", "angry")


def test_commentary_lines_never_overlap():
    lines = [commentary.Line(at=0.3, text="a", seconds=4), commentary.Line(at=2, text="b", seconds=2),
             commentary.Line(at=20, text="c", seconds=3)]
    placed = commentary.reflow(lines)
    assert [l.at for l in placed] == [0.3, 4.6, 20]
    assert commentary.overflow(placed, 22) == ['"c" runs past the end']


def test_a_cut_never_ends_inside_a_word():
    heard = [analyze.Heard(text="noooo", start=39.0, end=41.5)]
    assert analyze.snap(10, 40, 35, heard, (0, 100)) == (10, 41.9)
    assert analyze.snap(50, 52, 51, [], (0, 100)) == (49, 64)  # too short: made 15 s, start before the peak


def test_the_intro_comes_before_the_gameplay():
    lines = [commentary.Line(at=0.3, text="intro", seconds=3, intro=True),
             commentary.Line(at=0, text="a", seconds=2), commentary.Line(at=1, text="b", seconds=2)]
    assert commentary.preroll(lines) == 3.7  # 0.3 + 3 + 0.4 of silence
    placed = commentary.reflow(lines)
    assert [(l.text, l.at) for l in placed] == [("intro", 0.3), ("a", 0), ("b", 2.3)]  # reactions: gameplay time
    assert commentary.overflow(placed, 4) == ['"b" runs past the end']  # the intro never counts

    from app.modules.clipforge.pipeline.final import timed
    assert [l.at for l in timed(placed)] == [0.3, 3.7, 6.0]  # in the final video


def test_a_cut_stays_inside_the_scene_of_its_peak():
    cuts = [20.0, 48.0]  # a compilation: three clips in this window
    assert analyze.snap(5, 70, 35, [], (0, 100), cuts) == (20, 48)  # neither the clip before nor after
    assert analyze.snap(22, 30, 25, [], (0, 100), [20.0, 31.0]) == (20, 31)  # an 11 s scene stays 11 s


def test_framing_replaces_the_frames_and_makes_the_preview_again(sessions, clips, source):
    clip = at(clips, clips.create_for(source)[0], "cut")
    clip = clips.set_frames(clip.id, [Frame(at=10, x=0.2), Frame(at=0, mode="fit")])
    assert [(f.at, f.mode, f.x) for f in clip.frames] == [(0, "fit", 0.5), (10, "crop", 0.2)]  # in time order
    assert clip.action == {"type": "reframe"}

    clip = clips.set_frames(at(clips, clip, "cut").id, [Frame(at=0, zoom=2), Frame(at=7)])  # the old frames go,
    assert [(f.at, f.zoom) for f in clips.get(clip.id).frames] == [(0, 2), (7, 1)]  # also one at the same second
    for bad in ([Frame(at=5), Frame(at=5.001)], [Frame(at=4000)]):  # same second, after the video's end
        with pytest.raises(InvalidInputError):
            clips.set_frames(at(clips, clip, "cut").id, bad)
    with sessions() as s:  # deleting the clip deletes its frames
        s.delete(s.get(Clip, clip.id))
        s.commit()
        assert s.query(ClipFrame).count() == 0


def test_the_frame_in_effect_at_the_cut_start_comes_first():
    frames = [Frame(at=90, x=0), Frame(at=105, x=1, glide=True), Frame(at=200, x=0.3)]
    ps = framing.parts(frames, Cut(100, 140))  # 90 is before the start: it holds until 105; 200 is after the end
    assert [(p.at, p.x, p.glide) for p in ps] == [(0, 0, False), (5, 1, True)]
    assert framing.parts([], Cut(100, 140)) == [Frame(at=0)]  # no frames: centre crop
    expr = framing.curve(ps, "x", "t")
    assert expr.startswith("if(lt(t,5.0),0.0,if(lt(t,5.600),0.0+(1.0000)*")  # holds, then eases over 0.6 s


def test_a_graph_has_fit_only_where_a_fit_frame_is():
    crop = framing.vertical([Frame(at=0)], Cut(0, 10), (540, 960), 16 / 9, 30)
    assert "zoompan" in crop and "overlay" not in crop
    mixed = framing.vertical([Frame(at=0), Frame(at=4, mode="fit")], Cut(0, 10), (540, 960), 16 / 9, 30)
    assert "enable='between(t,4.0,9.999)'" in mixed and "select" not in mixed


def test_a_removed_part_is_cut_out_and_the_rest_joined():
    cut = Cut.of(100, 140, [Removal(start=110, end=114), Removal(start=113, end=118), Removal(start=150, end=160)])
    assert cut.removed == ((110, 118),)  # overlapping parts joined; one outside the cut is left out
    assert (cut.kept, cut.length) == ([(100, 110), (118, 140)], 32)
    assert [cut.to_output(t) for t in (100, 105, 112, 120, 140)] == [0, 5, 10, 12, 32]  # removed time: where cut
    assert (cut.covers(112), cut.covers(120)) == (False, True)
    assert cut.select() == "gte(t,0.000)*lt(t,10.000)+gte(t,18.000)*lt(t,40.000)"
    assert Cut(100, 140).select() is None  # nothing removed: no filter

    frames = [Frame(at=100), Frame(at=111, x=0), Frame(at=116, x=1), Frame(at=125, mode="fit")]
    ps = framing.parts(frames, cut)  # 111 and 116 both land where the part was cut: the later one wins
    assert [(p.at, p.x, p.mode) for p in ps] == [(0, 0.5, "crop"), (10, 1, "crop"), (17, 0.5, "fit")]
    graph = framing.vertical(frames, cut, (540, 960), 16 / 9, 30)
    assert "select='gte(t,0.000)" in graph and "between(t,17.0,31.999)" in graph


def test_removing_parts_at_the_cut_gate(sessions, clips, source):
    clip = at(clips, clips.create_for(source)[0], "cut")  # 0..40
    clip = clips.set_removals(clip.id, [Removal(start=20, end=25), Removal(start=5, end=8)])
    assert [(r.start, r.end) for r in clip.removals] == [(5, 8), (20, 25)]  # in time order
    assert clip.action == {"type": "trim"}
    clip = clips.set_removals(at(clips, clip, "cut").id, [Removal(start=5, end=9)])  # replaces them all
    assert [(r.start, r.end) for r in clips.get(clip.id).removals] == [(5, 9)]

    clip = at(clips, clip, "cut")
    for bad in ([Removal(start=5, end=5.1)],  # a slip of the mouse
                [Removal(start=30, end=50)],  # outside the cut
                [Removal(start=1, end=37)]):  # leaves less than 5 s
        with pytest.raises(InvalidInputError):
            clips.set_removals(clip.id, bad)
    with pytest.raises(InvalidInputError):  # a shorter cut is checked without its removed part (4 s left)
        clips.edit_cut(clip.id, None, 3, 11)  # 8 s, minus 4 s removed
    with sessions() as s:  # deleting the clip deletes its removed parts
        s.delete(s.get(Clip, clip.id))
        s.commit()
        assert s.query(ClipRemoval).count() == 0


def test_one_commentator_for_all_videos_and_its_checks(sessions, tmp_path):
    from app.modules.clipforge.repositories import CommentatorRepository
    from app.modules.clipforge.services.commentator_service import CommentatorService
    voices = CommentatorService(CommentatorRepository(sessions), tmp_path)
    assert voices.settings() == Commentator()  # first time: the defaults (hype streamer)
    voices.update("Calm", Commentator(exaggeration=0.4))
    assert (voices.current().name, voices.settings().exaggeration) == ("Calm", 0.4)
    assert len({voices.current().id, voices.current().id}) == 1  # still one row
    for bad in (Commentator(engine="kokoro", voice="nope"), Commentator(voice_ref=str(tmp_path / "gone.wav"))):
        with pytest.raises(InvalidInputError):
            voices.update("x", bad)
    with pytest.raises(InvalidInputError):
        voices.save_sample("notes.txt", b"x")
    assert voices.save_sample("My Voice!.wav", b"x").name == "my_voice.wav"
