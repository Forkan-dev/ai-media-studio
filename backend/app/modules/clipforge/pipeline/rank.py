"""Step 3: rank the detected moments. The AI LOOKS at each moment (frames across it), reads what is said and
what the scan saw, scores it, tightens the cut and writes a hook title. Final score = its rating + the detect
score (signals over the whole video). Writes ranked.json, best first."""
import json
import tempfile
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from app.core.clients.llm import chat_json
from app.core.progress import Report, noop
from app.core.prompts import render
from app.modules.clipforge.pipeline.detect import Candidate
from app.modules.clipforge.pipeline.media import frame
from app.modules.clipforge.pipeline.source import video_file

PROMPTS = ["clipforge"]
MIN_SECONDS, MAX_SECONDS = 15, 60
LLM_WEIGHT = 0.6  # the rest is the detect score (vision scan, reactions, impacts, sound, chat)
PICKED_BY_DEFAULT = 5
LINE_SECONDS = 5  # transcript lines for the LLM: one per ~5 seconds, with its time
FRAMES = 6  # the AI looks at this many frames across each moment


class _Rating(BaseModel):
    what_happens: str
    category: Literal["funny", "interesting", "horrible", "weird", "none"]
    reason: str
    hook: int = Field(ge=1, le=10)
    payoff: int = Field(ge=1, le=10)
    standalone: int = Field(ge=1, le=10)
    start: float  # seconds from the window start
    end: float
    title: str = Field(min_length=3, max_length=80)


class Moment(BaseModel):
    """A ranked moment: a cut of the source video, ready to become a clip."""
    id: int  # its peak second in the source video (stable when ranked again)
    start: float  # seconds in the source video
    end: float
    title: str
    category: str = ""
    events: list[str] = []  # what the scan saw: car_crash, fail, weird...
    reason: str
    scores: dict[str, int]
    signal: float  # the detect score, 0-1 (relative to the best moment)
    score: float  # final, 0-1
    text: str
    picked: bool = False  # the human's choice at the rank gate


def timed_transcript(c: Candidate) -> str:
    if not c.words:
        return "(no speech)"
    lines: dict[int, list[str]] = {}
    for w in c.words:
        lines.setdefault(int((w.start - c.start) // LINE_SECONDS) * LINE_SECONDS, []).append(w.text)
    return "\n".join(f"[{t}s] {' '.join(words)}" for t, words in lines.items())


def tighten(c: Candidate, start: float, end: float) -> tuple[float, float]:
    """The LLM's cut, kept inside the window and between MIN and MAX seconds (else the whole window)."""
    length = c.end - c.start
    start, end = max(0.0, start), min(length, end)
    if not MIN_SECONDS <= end - start <= MAX_SECONDS:
        start, end = 0.0, min(length, MAX_SECONDS)
    return round(c.start + start, 1), round(c.start + end, 1)


def look(video: Path, c: Candidate, tmp: Path) -> list[Path]:
    """Frames spread over the moment."""
    step = (c.end - c.start) / FRAMES
    return [frame(video, c.start + step * (k + 0.5), tmp / f"r{k}.jpg") for k in range(FRAMES)]


def rate(c: Candidate, video: Path, title: str, best_signal: float) -> Moment:
    system = render(PROMPTS, "rank", title=title, length=int(c.end - c.start), frames=FRAMES,
                    signals=", ".join(f"{k} {v:.2f}" for k, v in c.signals.items()),
                    seen="\n".join(f"- {s}" for s in c.seen) or "(nothing noted)",
                    events=", ".join(c.events) or "none", transcript=timed_transcript(c))
    with tempfile.TemporaryDirectory() as tmp:
        r = chat_json(system, "Rate this moment now.", _Rating, temperature=0.3, images=look(video, c, Path(tmp)))
    scores = {"hook": r.hook, "payoff": r.payoff, "standalone": r.standalone}
    signal = c.score / best_signal if best_signal else 0.0
    llm = sum(scores.values()) / (10 * len(scores))
    if r.category == "none":  # nothing funny, interesting, horrible or weird: not a Short
        llm *= 0.5
    start, end = tighten(c, r.start, r.end)
    return Moment(id=int(c.peak), start=start, end=end, title=r.title.strip(), category=r.category,
                  events=c.events, reason=f"{r.what_happens} {r.reason}".strip(), scores=scores,
                  signal=round(signal, 3), score=round(LLM_WEIGHT * llm + (1 - LLM_WEIGHT) * signal, 3), text=c.text)


def rank(folder: Path, title: str, report: Report = noop) -> list[Moment]:
    candidates = [Candidate.model_validate(c) for c in json.loads((folder / "candidates.json").read_text())]
    best_signal = max((c.score for c in candidates), default=0.0)
    video = video_file(folder)
    moments = []
    for i, c in enumerate(candidates):
        report(f"Looking at moment {i + 1} of {len(candidates)}")
        moments.append(rate(c, video, title, best_signal))
    moments.sort(key=lambda m: m.score, reverse=True)
    for m in moments[:PICKED_BY_DEFAULT]:
        m.picked = True
    save(folder, moments)
    return moments


def load(folder: Path) -> list[Moment]:
    path = folder / "ranked.json"
    return [Moment.model_validate(m) for m in json.loads(path.read_text())] if path.exists() else []


def save(folder: Path, moments: list[Moment]) -> None:
    (folder / "ranked.json").write_text(json.dumps([m.model_dump() for m in moments], indent=1))
