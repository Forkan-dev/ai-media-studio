"""Clip step 4: the AI commentator. An intro, spoken BEFORE the gameplay starts (over a still of its first
frame), says in short what the viewer is about to see; then short reactions on the key moments of the gameplay.
Each line is recorded and placed so lines never overlap. Writes commentary.json + line_NN.wav (line 0 = intro)."""
import json
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field, create_model

from app.core.clients.llm import chat_json
from app.core.clients.tts import synthesize
from app.core.prompts import render
from app.modules.clipforge.config import COMMENTARY_MAX_LINES, Commentator
from app.modules.clipforge.pipeline.analyze import Analysis, Heard, Seen, timeline
from app.modules.clipforge.pipeline.cut import Cut

PROMPTS = ["clipforge"]
INTRO_AT = 0.3  # seconds into the intro part
INTRO_TAIL = 0.4  # silence after the intro before the gameplay starts
GAP = 0.3  # min silence between two lines
LAST_LINE_BEFORE = 2.5  # seconds before the end


class Emotion(StrEnum):
    """How a line is delivered; the voice settings follow it, so every line is not the same shout."""
    CALM = "calm"
    SERIOUS = "serious"
    TENSE = "tense"
    EXCITED = "excited"
    HYPED = "hyped"
    SHOCKED = "shocked"
    AMUSED = "amused"
    DISGUSTED = "disgusted"


# Per line, around the voice configured on the Voice page: Chatterbox exaggeration (intensity) and
# cfg_weight (pace), plus a Kokoro speed factor (Kokoro has no emotion control of its own).
EMOTION_TUNING: dict[Emotion, tuple[float, float, float]] = {
    Emotion.CALM: (-0.20, 0.05, 0.94),
    Emotion.SERIOUS: (-0.12, 0.03, 0.96),
    Emotion.TENSE: (-0.04, 0.00, 0.98),
    Emotion.EXCITED: (0.06, -0.03, 1.04),
    Emotion.HYPED: (0.12, -0.06, 1.08),
    Emotion.SHOCKED: (0.16, -0.08, 1.02),
    Emotion.AMUSED: (0.03, -0.02, 1.05),
    Emotion.DISGUSTED: (0.08, 0.00, 0.97),
}


class Line(BaseModel):
    at: float  # seconds: the intro from the start of the intro part, the others from the start of the gameplay
    text: str
    emotion: Emotion = Emotion.EXCITED  # how it is spoken (saved, so a rerecord keeps it)
    seconds: float = 0  # length once recorded
    intro: bool = False


class _Line(BaseModel):
    at: float
    emotion: Emotion
    text: str = Field(min_length=2, max_length=120)


def _script_schema(reactions: int) -> type[BaseModel]:
    """Schema that forces exactly `reactions` lines (Ollama enforces the min/max items)."""
    return create_model(
        "Script",
        intro=(str, Field(min_length=3, max_length=140)),
        lines=(list[_Line], Field(min_length=reactions, max_length=reactions)),
    )


def write(a: Analysis, cut: Cut, title: str, category: str, game: str, persona: str,
          count: int = 8, notes: str = "") -> list[Line]:
    """The lines for the kept parts only, timed in seconds of the joined video."""
    length, at = cut.length, cut.to_output
    seen = [Seen(t=at(s.t), what=s.what) for s in a.seen if cut.covers(s.t)]
    heard = [Heard(text=w.text, start=at(w.start), end=at(w.end)) for w in a.heard if cut.covers(w.start)]
    cuts = [at(c) for c in a.cuts if cut.covers(c)]
    reactions = max(1, min(count - 1, COMMENTARY_MAX_LINES - 1))  # the intro is one of the lines
    system = render(PROMPTS, "commentary", persona=persona, length=int(length), game=game, title=title,
                    category=category, what_happens=a.what_happens, payoff=round(at(a.payoff)),
                    last=int(length - LAST_LINE_BEFORE), timeline=timeline(seen, heard, 0, cuts), lines=reactions,
                    notes=f"Wishes from the creator: {notes}" if notes.strip() else "")
    script = chat_json(system, "Write the voice-over now.", _script_schema(reactions), temperature=0.8)
    lines = [Line(at=INTRO_AT, text=script.intro.strip(), emotion=Emotion.EXCITED, intro=True)]
    lines += [Line(at=max(0.0, min(l.at, length)), text=l.text.strip(), emotion=l.emotion) for l in script.lines]
    return lines


def preroll(lines: list[Line]) -> float:
    """Seconds of intro before the gameplay (0 without an intro)."""
    intro = next((l for l in lines if l.intro), None)
    return round(intro.at + intro.seconds + INTRO_TAIL, 2) if intro else 0.0


def path(folder: Path, i: int) -> Path:
    return folder / f"line_{i:02d}.wav"


def record_line(line: Line, out: Path, voice: Commentator) -> Line:
    """Record one line with its emotion: the configured voice is the base, the emotion bends it."""
    bump, pace, rate = EMOTION_TUNING[line.emotion]
    seconds = synthesize(
        line.text, out, engine=voice.engine, voice=voice.voice,
        speed=min(2.0, max(0.5, voice.speed * rate)),  # kokoro
        voice_ref=voice.voice_ref,
        exaggeration=min(1.0, max(0.25, voice.exaggeration + bump)),  # chatterbox: intensity
        cfg_weight=min(1.0, max(0.0, voice.cfg_weight + pace)),  # chatterbox: pace
    )
    return line.model_copy(update={"seconds": round(seconds, 2)})


def reflow(lines: list[Line]) -> list[Line]:
    """The intro first; then the reactions in time order, each after the one before has finished
    (an edited line may be longer)."""
    placed, free = [l for l in lines if l.intro], 0.0
    for line in sorted((l for l in lines if not l.intro), key=lambda l: l.at):
        at = round(max(line.at, free), 2)
        placed.append(line.model_copy(update={"at": at}))
        free = at + line.seconds + GAP
    return placed


def overflow(lines: list[Line], length: float) -> list[str]:
    """Flags for reactions that would still be talking when the gameplay ends."""
    return [f'"{l.text[:40]}" runs past the end' for l in lines
            if not l.intro and l.at + l.seconds > length - GAP]


def record(lines: list[Line], folder: Path, voice: Commentator, length: float, report=lambda _: None) -> list[Line]:
    """Record every line (intro first); reactions that no longer fit before the end are dropped.
    Files: line_00.wav (intro), line_01.wav, ..."""
    for f in folder.glob("line_*.wav"):
        f.unlink()
    ordered = [l for l in lines if l.intro] + sorted((l for l in lines if not l.intro), key=lambda l: l.at)
    placed: list[Line] = []
    free = 0.0
    for i, line in enumerate(ordered):
        report(f"Recording line {i + 1} of {len(ordered)}")
        take = folder / "take.wav"
        line = record_line(line, take, voice)
        if not line.intro:
            line = line.model_copy(update={"at": round(max(line.at, free), 2)})
            if line.at + line.seconds > length - GAP:
                take.unlink()
                continue
            free = line.at + line.seconds + GAP
        take.rename(path(folder, len(placed)))
        placed.append(line)
    save(folder, placed)
    return placed


def rerecord(folder: Path, i: int, text: str, voice: Commentator, emotion: Emotion | None = None) -> list[Line]:
    """One line again (same or edited words, optionally another emotion); the reactions after it move if it
    got longer."""
    lines = load(folder)
    line = lines[i].model_copy(update={"text": text.strip() or lines[i].text})
    if emotion is not None:
        line = line.model_copy(update={"emotion": Emotion(emotion)})
    lines[i] = record_line(line, path(folder, i), voice)
    lines = reflow(lines)
    save(folder, lines)
    return lines


def load(folder: Path) -> list[Line]:
    p = folder / "commentary.json"
    return [Line.model_validate(l) for l in json.loads(p.read_text())] if p.exists() else []


def save(folder: Path, lines: list[Line]) -> None:
    (folder / "commentary.json").write_text(json.dumps([l.model_dump() for l in lines], indent=1))
