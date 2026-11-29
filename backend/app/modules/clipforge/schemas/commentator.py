from pydantic import BaseModel, ConfigDict, Field

from app.modules.clipforge.config import Commentator


class CommentatorOut(Commentator):
    model_config = ConfigDict(from_attributes=True)

    name: str


class CommentatorEdit(Commentator):
    name: str = Field("", max_length=60)


class VoicePreview(BaseModel):
    voice: Commentator
    text: str | None = Field(None, max_length=300)
