"""Step 2: find the best moments in a long video.

Over the WHOLE video, per second:
- vision: the AI watches it (sweep.py) - crashes, explosions, kills, fails, glitches, weird things
- reactions: the streamer's "oh my god", laughing, swearing (from the full transcript)
- impacts: hard hits in the game sound (crashes, shots, explosions)
- loudness, scene changes, chat replay, YouTube "most replayed" (when the video has them)
The peaks of the weighted mix become candidates (a setup + reaction window each). Writes candidates.json;
the expensive parts (transcript.json, sweep.json) are kept, so detecting again is fast."""
import json
from pathlib import Path

import numpy as np
from pydantic import BaseModel

from app.core.clients.whisper import to_dicts, transcribe_words
from app.core.progress import Report, noop
from app.modules.clipforge.pipeline import signals, sweep
from app.modules.clipforge.pipeline.source import video_file

WINDOW_BEFORE = 25  # seconds of setup before the peak
WINDOW_AFTER = 20  # seconds of reaction after it
MIN_GAP = 45  # candidates at least this far apart (one per moment)
MAX_CANDIDATES = 40
SMOOTH_SECONDS = 5
# weight per signal; signals a video does not have are left out and the rest re-weighted
WEIGHTS = {"vision": 0.45, "reactions": 0.15, "impacts": 0.12, "heatmap": 0.12, "chat": 0.1,
           "loudness": 0.06, "scene": 0.04}


class Word(BaseModel):
    text: str
    start: float  # seconds in the source video
    end: float


class Candidate(BaseModel):
    start: float
    end: float
    peak: float
    score: float  # 0-1, from the signals
    signals: dict[str, float]  # each signal's value at the peak, for the ranking step and the UI
    text: str = ""
    words: list[Word] = []
    seen: list[str] = []  # what the AI saw in this window (sweep), in order
    events: list[str] = []  # e.g. car_crash, fail, weird


def transcript(folder: Path, report: Report = noop) -> list[dict]:
    """Every word of the whole video (kept in transcript.json: the reactions and the ranking use it)."""
    path = folder / "transcript.json"
    if not path.exists():
        report("Transcribing the whole video")
        path.write_text(json.dumps(to_dicts(transcribe_words(folder / "audio.wav", language="en"))))
    return json.loads(path.read_text())


def combine(parts: dict[str, np.ndarray]) -> np.ndarray:
    """Weighted sum of the available signals, smoothed."""
    total = sum(WEIGHTS[k] for k in parts)
    score = sum(WEIGHTS[k] / total * v for k, v in parts.items())
    return signals.rolling(score, SMOOTH_SECONDS, np.mean)


def pick_windows(score: np.ndarray, parts: dict[str, np.ndarray]) -> list[Candidate]:
    """Highest peaks first, one per moment (MIN_GAP apart), each a setup + reaction window."""
    peaks: list[int] = []
    for i in np.argsort(score)[::-1]:
        if len(peaks) == MAX_CANDIDATES or score[i] <= 0:  # nothing happens in the rest
            break
        if all(abs(i - p) >= MIN_GAP for p in peaks):
            peaks.append(int(i))
    n = len(score)
    return [Candidate(start=max(0, p - WINDOW_BEFORE), end=min(n, p + WINDOW_AFTER), peak=p,
                      score=round(float(score[p]), 3), signals={k: round(float(v[p]), 3) for k, v in parts.items()})
            for p in sorted(peaks)]


def describe(c: Candidate, words: list[dict], blocks: list[sweep.Block]) -> Candidate:
    """What is said and seen in the window."""
    said = [Word(**w) for w in words if c.start <= w["start"] < c.end]
    seen = sweep.at(blocks, c.start, c.end)
    events = sorted({e for b in seen for e in b.events} & sweep.HOT)
    return c.model_copy(update={"words": said, "text": " ".join(w.text for w in said),
                                "seen": [b.what for b in seen], "events": events})


def detect(folder: Path, game: str = "", report: Report = noop) -> list[Candidate]:
    """folder has the video, audio.wav, info.json (step 1). Writes candidates.json."""
    info = json.loads((folder / "info.json").read_text())
    video, audio = video_file(folder), folder / "audio.wav"
    words = transcript(folder, report)
    report("Measuring the sound")
    loud = signals.loudness(audio)
    n = len(loud)
    blocks = sweep.load(folder)
    if blocks is None:
        blocks = sweep.sweep(video, n, game or info.get("title", ""), report)
        sweep.save(folder, blocks)
    report("Finding scene changes")
    raw = {"loudness": loud, "impacts": signals.impacts(audio), "scene": signals.scene_changes(video, n),
           "reactions": signals.reactions(words, n), "heatmap": signals.heatmap(info.get("heatmap"), n),
           "chat": signals.chat_rate(folder / "video.live_chat.json", n)}
    # vision and heatmap are already 0-1 levels; the rest: spikes vs their local baseline
    parts = {k: signals.spikes(signals.fit(v, n)) if k not in ("heatmap",) else signals.fit(v, n)
             for k, v in raw.items() if v is not None}
    parts["vision"] = sweep.per_second(blocks, n)
    candidates = [describe(c, words, blocks) for c in pick_windows(combine(parts), parts)]
    report(f"Found {len(candidates)} moments")
    (folder / "candidates.json").write_text(json.dumps([c.model_dump() for c in candidates], indent=1))
    return candidates
