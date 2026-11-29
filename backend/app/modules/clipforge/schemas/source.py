from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_PICKS = 100


class SourceCreate(BaseModel):
    """Exactly one: a YouTube URL or a path to a video file on this machine."""
    url: str | None = Field(None, max_length=500)
    file: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def one_input(self):
        if bool(self.url) == bool(self.file):
            raise ValueError("give either url or file")
        return self


class Picks(BaseModel):
    """The moments (ids from the rank step) the human wants as clips."""
    ids: list[int] = Field(max_length=MAX_PICKS)


class Cut(BaseModel):
    """A moment's start / end in seconds of the source video."""
    start: float = Field(ge=0)
    end: float = Field(gt=0)


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    url: str
    file: str
    title: str
    channel: str
    duration: float
    stage: str
    status: str
    flags: dict[str, list[str]]
    progress: list[str]
    error: str
    created_at: datetime
