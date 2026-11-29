"""ClipForge settings: the Short's look (presets/clipforge.yaml); the commentator's voice (saved in the database,
set on the Voice page; the defaults here are the first one)."""
from functools import cache
from typing import Literal

import yaml
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.errors import InvalidInputError

SHORT_MIN_SECONDS, SHORT_MAX_SECONDS = 5, 180  # a YouTube Short: up to 3 minutes (compilation scenes can be short)


def check_length(start: float, end: float) -> None:
    """A cut the human made must be a valid Short."""
    if not SHORT_MIN_SECONDS <= end - start <= SHORT_MAX_SECONDS:
        raise InvalidInputError(f"A clip is {SHORT_MIN_SECONDS} seconds to {SHORT_MAX_SECONDS // 60} minutes")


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
