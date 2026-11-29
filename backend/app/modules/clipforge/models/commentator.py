from sqlalchemy import CheckConstraint, Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base


class CommentatorVoice(Base):
    """Who talks over the Shorts: voice + persona. One row for all videos for now (later: one per source)."""
    __tablename__ = "commentators"
    __table_args__ = (
        CheckConstraint("engine IN ('kokoro', 'chatterbox')", name="commentators_engine"),
        CheckConstraint("speed BETWEEN 0.5 AND 2", name="commentators_speed"),
        CheckConstraint("exaggeration BETWEEN 0.25 AND 1", name="commentators_exaggeration"),
        CheckConstraint("cfg_weight BETWEEN 0 AND 1", name="commentators_cfg_weight"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    engine: Mapped[str] = mapped_column(String(12))
    voice: Mapped[str] = mapped_column(String(40))  # kokoro preset voice
    voice_ref: Mapped[str | None] = mapped_column(String(500))  # chatterbox: a sample to clone (None = its own)
    speed: Mapped[float] = mapped_column(Float)  # kokoro
    exaggeration: Mapped[float] = mapped_column(Float)  # chatterbox: emotion
    cfg_weight: Mapped[float] = mapped_column(Float)  # chatterbox: pace (lower = faster, more dramatic)
    persona: Mapped[str] = mapped_column(Text)  # how the lines are written
