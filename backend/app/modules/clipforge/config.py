"""ClipForge settings: the Short's look (presets/clipforge.yaml); the commentator's voice (saved in the database,
set on the Voice page; the defaults here are the first one)."""
from functools import cache
from typing import Literal

import yaml
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.errors import InvalidInputError

SHORT_MIN_SECONDS, SHORT_MAX_SECONDS = 5, 180  # a YouTube Short: up to 3 minutes (compilation scenes can be short)
COMMENTARY_MIN_LINES, COMMENTARY_MAX_LINES = 5, 15  # spoken lines per Short (the intro counts)


def check_length(seconds: float) -> None:
    """A moment picked at the source gate must be a valid Short."""
    if not SHORT_MIN_SECONDS <= seconds <= SHORT_MAX_SECONDS:
        raise InvalidInputError(f"A clip is {SHORT_MIN_SECONDS} seconds to {SHORT_MAX_SECONDS // 60} minutes")


def check_commentary_lines(lines: int) -> None:
    """How many spoken lines a Short gets (the intro counts as one)."""
    if not COMMENTARY_MIN_LINES <= lines <= COMMENTARY_MAX_LINES:
        raise InvalidInputError(
            f"A Short has {COMMENTARY_MIN_LINES} to {COMMENTARY_MAX_LINES} commentary lines")


def check_min_length(seconds: float) -> None:
    """A cut being edited may run long (parts are removed from it later); it must still make a Short."""
    if seconds < SHORT_MIN_SECONDS:
        raise InvalidInputError(f"A clip is at least {SHORT_MIN_SECONDS} seconds")


def _clock(seconds: float) -> str:
    """Seconds as m:ss, the way the UI shows a time."""
    whole = int(round(seconds))
    return f"{whole // 60}:{whole % 60:02d}"


def check_short_length(seconds: float) -> None:
    """What goes on from the cut gate: a Short is at most 3 minutes, however it was cut and trimmed."""
    if seconds > SHORT_MAX_SECONDS:
        raise InvalidInputError(
            f"The Short is {_clock(seconds)} — remove parts to make it {SHORT_MAX_SECONDS // 60}:00 or less")
    if seconds < SHORT_MIN_SECONDS:
        raise InvalidInputError(f"The Short is under {SHORT_MIN_SECONDS} seconds")


DEFAULT_PERSONA = (
    "A high-energy adult gaming streamer reacting live. Loud, quick, genuinely hyped; laughs at fails, gasps at "
    "crashes, roasts bad plays with dry humour. Short punchy lines, natural slang, never robotic. Never reads what "
    "is on screen, never explains controls, never says \"subscribe\".")


class Commentator(BaseModel):
    """The voice and persona of the commentary (a value: the pipeline gets it, the database keeps it)."""
    persona: str = Field(DEFAULT_PERSONA, min_length=10, max_length=1000)
    engine: Literal["kokoro", "chatterbox"] = "chatterbox"
    voice: str = "am_fenrir"  # kokoro
    voice_ref: str | None = None  # chatterbox: a sample to clone (None = its own voice)
    speed: float = Field(1.1, ge=0.5, le=2)  # kokoro
    exaggeration: float = Field(0.8, ge=0.25, le=1)  # chatterbox: emotion
    cfg_weight: float = Field(0.3, ge=0, le=1)  # chatterbox: pace (lower = faster, more dramatic)


class Look(BaseModel):
    width: int = 1080
    height: int = 1920
    caption_font_size: int = 90
    caption_max_words: int = 3
    duck_volume: float = Field(0.3, ge=0, le=1)
    voice_volume: float = Field(1.6, ge=0.5, le=3)


class ClipForgeConfig(BaseModel):
    look: Look = Look()


@cache
def config() -> ClipForgeConfig:
    return ClipForgeConfig.model_validate(yaml.safe_load((settings.presets_dir / "clipforge.yaml").read_text()))
