"""ClipForge settings (presets/clipforge.yaml): the commentator's voice and persona, and the Short's look."""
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


class Commentator(BaseModel):
    persona: str
    engine: Literal["kokoro", "chatterbox"] = "chatterbox"
    voice: str = "am_puck"
    voice_ref: str | None = None
    speed: float = Field(1.0, ge=0.5, le=2)
    exaggeration: float = Field(0.7, ge=0.25, le=1)
    cfg_weight: float = Field(0.3, ge=0, le=1)


class Look(BaseModel):
    width: int = 1080
    height: int = 1920
    caption_font_size: int = 90
    caption_max_words: int = 3
    duck_volume: float = Field(0.3, ge=0, le=1)
    voice_volume: float = Field(1.6, ge=0.5, le=3)


class ClipForgeConfig(BaseModel):
    commentator: Commentator
    look: Look = Look()


@cache
def config() -> ClipForgeConfig:
    return ClipForgeConfig.model_validate(yaml.safe_load((settings.presets_dir / "clipforge.yaml").read_text()))
