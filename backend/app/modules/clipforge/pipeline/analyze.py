"""Clip step 1: the AI watches the moment (with extra time around it) and sets the exact cut and title.

Frames every few seconds -> the vision model says what happens in each; Whisper says what is heard.
Both make one timeline; the LLM picks start / payoff / end on it and writes a title that matches the cut.
Writes analysis.json (times in seconds of the source video)."""
import json
import tempfile
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from app.core.clients.llm import chat_json
from app.core.clients.whisper import transcribe_words
from app.core.progress import Report, noop
from app.core.prompts import render
from app.modules.clipforge.pipeline.media import audio_part, frame, hard_cuts

PROMPTS = ["clipforge"]
PAD_BEFORE, PAD_AFTER = 20, 20  # seconds looked at around the ranked moment (its cut may grow)
FRAME_EVERY = 2  # seconds between frames
FRAMES_PER_CALL = 8  # the vision model sees this many frames at once
MIN_SECONDS, MAX_SECONDS = 15, 90  # the AI's cut (shorter only when the scene is shorter; the human: 3 min)
END_AFTER_WORD = 0.4  # never cut inside a word: the end moves past it

Category = Literal["funny", "interesting", "horrible", "weird"]


class Seen(BaseModel):
    t: float  # seconds in the source video
    what: str


class Heard(BaseModel):
    text: str
    start: float
    end: float


class Analysis(BaseModel):
    window: tuple[float, float]  # the part that was looked at
    seen: list[Seen]
    heard: list[Heard]
    cuts: list[float] = []  # hard scene changes in the window (a compilation's next clip)
    what_happens: str
    category: Category
    payoff: float
    start: float
    end: float
    title: str


class _Frames(BaseModel):
    lines: list[str]


class _Cut(BaseModel):
    what_happens: str
    category: Category
    payoff: float
    start: float
    end: float
    title: str = Field(min_length=3, max_length=80)


class _Title(BaseModel):
    what_happens: str
    category: Category
    title: str = Field(min_length=3, max_length=80)


# ---------- watching ----------

def watch(video: Path, start: float, end: float, game: str, report: Report = noop,
          every: float = FRAME_EVERY) -> list[Seen]:
    """What happens on screen, one line per frame."""
    times = [start + i * every for i in range(int((end - start) / every) + 1)]
    seen: list[Seen] = []
    with tempfile.TemporaryDirectory() as tmp:
        for b in range(0, len(times), FRAMES_PER_CALL):
            batch = times[b:b + FRAMES_PER_CALL]
            report(f"Watching {b + len(batch)} of {len(times)} frames")
            paths = [frame(video, t, Path(tmp) / f"f{i}.jpg") for i, t in enumerate(batch)]
            system = render(PROMPTS, "frames", game=game, count=len(batch), every=every)
            lines = chat_json(system, "Describe each frame now.", _Frames, temperature=0.2, images=paths).lines
            lines = (lines + ["(not described)"] * len(batch))[:len(batch)]  # exactly one line per frame
            seen += [Seen(t=round(t, 1), what=line.strip()) for t, line in zip(batch, lines)]
    return seen


def listen(audio: Path, start: float, end: float) -> list[Heard]:
    """What is said (Whisper), in source seconds."""
    with tempfile.TemporaryDirectory() as tmp:
        part = audio_part(audio, start, end, Path(tmp) / "part.wav")
        return [Heard(text=w.text, start=round(start + w.start, 2), end=round(start + w.end, 2))
                for w in transcribe_words(part, language="en")]


def timeline(seen: list[Seen], heard: list[Heard], origin: float, cuts: list[float] = ()) -> str:
    """One line per frame: what is seen, and what is heard until the next frame (times from `origin`).
    A hard scene change shows as its own line."""
    lines = []
    for i, s in enumerate(seen):
        before = seen[i - 1].t if i else float("-inf")
        lines += [f"[{c - origin:.0f}s] --- NEW SCENE (another clip) ---" for c in cuts if before < c <= s.t]
        until = seen[i + 1].t if i + 1 < len(seen) else float("inf")
        words = " ".join(w.text for w in heard if s.t <= w.start < until)
        lines.append(f"[{s.t - origin:.0f}s] SEE: {s.what}" + (f" | HEAR: {words}" if words else ""))
    return "\n".join(lines)


# ---------- deciding ----------

def snap(start: float, end: float, payoff: float, heard: list[Heard], window: tuple[float, float],
         cuts: list[float] = ()) -> tuple[float, float]:
    """The LLM's cut made safe: inside the scene of the payoff (never across a hard cut: in a compilation that is
    another clip), after the payoff, never inside a word, MIN-MAX long (shorter only if the scene is)."""
    lo = max([c for c in cuts if c <= payoff] + [window[0]])
    hi = min([c for c in cuts if c > payoff] + [window[1]])
    start = min(max(lo, start), payoff - 2)
    end = max(end, payoff + 2)
    for w in heard:  # a word still being said at the end: wait for it
        if w.start < end < w.end:
            end = w.end + END_AFTER_WORD
    start, end = max(lo, start), min(hi, end)
    if end - start < MIN_SECONDS:
        end = min(hi, start + MIN_SECONDS)
        start = max(lo, end - MIN_SECONDS)
    if end - start > MAX_SECONDS:
        start = max(lo, end - MAX_SECONDS)
    return round(start, 1), round(end, 1)


def analyze(video: Path, audio: Path, duration: float, game: str, start: float, end: float, guess: str,
            report: Report = noop) -> Analysis:
    window = (max(0.0, start - PAD_BEFORE), min(duration, end + PAD_AFTER))
    seen = watch(video, *window, game, report)
    report("Listening")
    heard = listen(audio, *window)
    cuts = hard_cuts(video, *window)
    report("Choosing the cut and title")
    system = render(PROMPTS, "cut", game=game, length=int(window[1] - window[0]), guess=guess,
                    timeline=timeline(seen, heard, window[0], cuts), min=MIN_SECONDS, max=MAX_SECONDS)
    cut = chat_json(system, "Cut the Short now.", _Cut, temperature=0.3)
    payoff = min(max(window[0], window[0] + cut.payoff), window[1])
    a, b = snap(window[0] + cut.start, window[0] + cut.end, payoff, heard, window, cuts)
    return Analysis(window=window, seen=seen, heard=heard, cuts=cuts, what_happens=cut.what_happens,
                    category=cut.category, payoff=round(payoff, 1), start=a, end=b, title=cut.title.strip())


def retitle(video: Path, audio: Path, game: str, start: float, end: float, avoid: str = "",
            report: Report = noop) -> _Title:
    """Watch the cut as it is now (the human may have moved it) and title it again."""
    seen = watch(video, start, end, game, report, every=3)
    report("Listening")
    heard = listen(audio, start, end)
    report("Writing the title")
    system = render(PROMPTS, "title", game=game, length=int(end - start), timeline=timeline(seen, heard, start),
                    avoid=f'Write a different title than "{avoid}".' if avoid else "")
    return chat_json(system, "Title it now.", _Title, temperature=0.8)


def cover(a: Analysis, video: Path, audio: Path, game: str, start: float, end: float,
          report: Report = noop) -> Analysis:
    """The cut was moved outside the watched part: watch and listen to the whole cut again."""
    if a.window[0] <= start and end <= a.window[1]:
        return a
    seen = watch(video, start, end, game, report)
    report("Listening")
    return a.model_copy(update={"window": (start, end), "seen": seen, "heard": listen(audio, start, end)})


def load(folder: Path) -> Analysis | None:
    path = folder / "analysis.json"
    return Analysis.model_validate_json(path.read_text()) if path.exists() else None


def save(folder: Path, analysis: Analysis) -> None:
    (folder / "analysis.json").write_text(json.dumps(analysis.model_dump(), indent=1))
