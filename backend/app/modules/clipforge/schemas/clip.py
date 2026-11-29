from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.clipforge.models import Voices
from app.modules.clipforge.pipeline.framing import Frame

MAX_FRAMES = 30


class FrameOut(Frame):
    model_config = ConfigDict(from_attributes=True)


class ClipOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_id: int
    moment_id: int
    title: str
    category: str
    start: float
    end: float
    voices: str
    game_volume: float
    frames: list[FrameOut]  # how it turns vertical, in time order (none: centre crop)
    stage: str
    status: str
    flags: dict[str, list[str]]
    progress: list[str]
    action: dict | None
    error: str
    created_at: datetime


class CutEdit(BaseModel):
    """Cut gate: any of the title, start, end (seconds in the source video)."""
    title: str | None = Field(None, max_length=120)
    start: float | None = Field(None, ge=0)
    end: float | None = Field(None, gt=0)


class Framing(BaseModel):
    """Cut gate: all the clip's frames (replaces the ones it has; [] = centre crop)."""
    frames: list[Frame] = Field(max_length=MAX_FRAMES)


class Mix(BaseModel):
    voices: Voices
    game_volume: float = Field(ge=0, le=1.5)


class LineEdit(BaseModel):
    text: str = Field("", max_length=160)  # "" = the same words again


class Notes(BaseModel):
    notes: str = Field("", max_length=2000)  # instructions for a redo (the commentary uses them)
