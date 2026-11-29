"""ClipForge rank step and the source pipeline: ranking order, default picks, cuts, picks at the gate."""
import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.errors import InvalidInputError, InvalidStateError
from app.core.models import Base
from app.core.pipeline import PipelineStatus
from app.modules.clipforge.pipeline import rank as rank_mod
from app.modules.clipforge.pipeline.detect import Candidate, Word
from app.modules.clipforge.repositories import SourceRepository
from app.modules.clipforge.services import stages as stages_mod
from app.modules.clipforge.services.source_service import SourceService


def candidate(start: float, score: float) -> Candidate:
    return Candidate(start=start, end=start + 60, peak=start + 35, score=score, signals={"loudness": score},
                     text="boom", words=[Word(text="boom", start=start + 12, end=start + 13)])


def fake_rating(hook: int, start: float = 5, end: float = 40):
    return rank_mod._Rating(what_happens="w", category="funny", reason="r", hook=hook, payoff=hook, standalone=hook,
                            start=start, end=end, title=" T ")


def test_rank_sorts_picks_the_best_and_keeps_cuts_valid(tmp_path: Path, monkeypatch):
    cands = [candidate(i * 100, score=0.5) for i in range(7)]
    (tmp_path / "candidates.json").write_text(json.dumps([c.model_dump() for c in cands]))
    ratings = iter([fake_rating(h) for h in (3, 9, 5, 7, 2, 8, 4)])
    monkeypatch.setattr(rank_mod, "chat_json", lambda *a, **k: next(ratings))
    monkeypatch.setattr(rank_mod, "video_file", lambda folder: folder / "video.mp4")
    monkeypatch.setattr(rank_mod, "look", lambda video, c, tmp: [])  # no frames: no video in tests

    moments = rank_mod.rank(tmp_path, "video")

    assert [m.id for m in moments][:3] == [135, 535, 335]  # best LLM scores first; id = the peak second
    assert [m.picked for m in moments] == [True] * 5 + [False] * 2
    assert (moments[0].start, moments[0].end, moments[0].title) == (105.0, 140.0, "T")
    assert rank_mod.load(tmp_path) == moments


def test_a_bad_cut_falls_back_to_the_window():
    c = candidate(100, 0.5)
    assert rank_mod.tighten(c, 10, 14) == (100.0, 160.0)  # too short
    assert rank_mod.tighten(c, -5, 999) == (100.0, 160.0)  # outside -> clamped to the window
    assert "[10s] boom" in rank_mod.timed_transcript(c)


@pytest.fixture
def sources(tmp_path: Path, monkeypatch) -> SourceService:
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    # fake steps: prepare writes info.json, detect/rank write their files (no downloads, no models)
    monkeypatch.setattr(stages_mod, "is_prepared", lambda folder: False)
    monkeypatch.setattr(stages_mod, "prepare_url", lambda url, folder, report: (folder / "info.json").write_text(
        json.dumps({"title": "Stream", "channel": "Ch", "duration": 3600})))
    monkeypatch.setattr(stages_mod, "detect", lambda folder, game, report: (folder / "candidates.json").write_text("[]"))

    def fake_rank(folder, title, report):
        moments = [rank_mod.Moment(id=i, start=0, end=30, title="t", reason="", scores={}, signal=0, score=0,
                                   text="", picked=i == 0) for i in range(3)]
        rank_mod.save(folder, moments)
        return moments
    monkeypatch.setattr(stages_mod, "rank", fake_rank)
    return SourceService(SourceRepository(sessionmaker(engine, expire_on_commit=False)), tmp_path / "clipforge")


def test_source_runs_to_the_rank_gate_and_saves_picks(sources):
    s = sources.add(url="https://youtube.com/watch?v=x")
    with pytest.raises(InvalidStateError):
        sources.set_picks(s.id, [1])  # not at the rank gate yet
    s = sources.run(sources.next_job().id)
    assert (s.stage, s.status, s.title, s.duration) == ("rank", PipelineStatus.WAITING, "Stream", 3600)

    sources.set_picks(s.id, [1, 2, 99])
    assert [m["picked"] for m in sources.view(s.id)["moments"]] == [False, True, True]


def test_a_cut_can_move_anywhere_in_the_video_within_limits(sources):
    s = sources.run(sources.add(url="https://youtube.com/watch?v=x").id)
    sources.set_cut(s.id, 1, 10, 130)  # longer than the AI's 60 s, outside its window
    m = next(m for m in sources.view(s.id)["moments"] if m["id"] == 1)
    assert (m["start"], m["end"]) == (10, 130)
    for start, end in [(0, 3), (0, 400), (3590, 3700), (50, 40)]:  # too short, too long, past the end, reversed
        with pytest.raises(InvalidInputError):
            sources.set_cut(s.id, 1, start, end)


def test_delete_removes_the_source_and_its_files_but_not_while_working(sources):
    s = sources.add(url="https://youtube.com/watch?v=x")
    folder = Path(s.folder)
    with pytest.raises(InvalidStateError):
        sources.delete(s.id)  # queued: the worker may be on it
    s = sources.run(sources.next_job().id)
    sources._clips_working = lambda _: True
    with pytest.raises(InvalidStateError):
        sources.delete(s.id)  # a clip is being made
    sources._clips_working = lambda _: False
    sources.delete(s.id)
    assert not folder.exists() and sources.list_sources() == []
