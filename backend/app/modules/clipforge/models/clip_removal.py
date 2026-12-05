from sqlalchemy import CheckConstraint, Float, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base


class ClipRemoval(Base):
    """A part cut out of the middle of a clip (start..end in seconds of the source video); the parts before and
    after it are joined."""
    __tablename__ = "clip_removals"
    __table_args__ = (
        UniqueConstraint("clip_id", "start"),
        CheckConstraint('"end" > start AND start >= 0', name="clip_removals_span"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    clip_id: Mapped[int] = mapped_column(ForeignKey("clips.id", ondelete="CASCADE"), index=True)
    start: Mapped[float] = mapped_column(Float)
    end: Mapped[float] = mapped_column(Float)
