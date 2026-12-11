from enum import StrEnum

from sqlalchemy import CheckConstraint, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import Base
from app.core.pipeline import PipelineMixin
from app.modules.clipforge.models.clip_frame import ClipFrame
from app.modules.clipforge.models.clip_removal import ClipRemoval


class Voices(StrEnum):
    """What happens to the voices in the original audio (Demucs cannot tell the streamer from game characters)."""
    REMOVE = "remove"  # game sound and music only
    QUIET = "quiet"  # voices kept, much quieter
    KEEP = "keep"  # original audio


class Clip(PipelineMixin, Base):
    """One Short cut from a source's moment, made step by step (analyze -> cut -> audio -> commentary -> render).
    The cut, title and mix are columns (the human edits them at the gates); step outputs are files in `folder`."""
    __tablename__ = "clips"
    __table_args__ = (
        UniqueConstraint("source_id", "moment_id"),  # approving a source twice adds no copies
        CheckConstraint("voices IN ('remove', 'quiet', 'keep')", name="clips_voices"),
        CheckConstraint('"end" > start', name="clips_cut"),
        CheckConstraint("commentary_lines BETWEEN 5 AND 15", name="clips_commentary_lines"),
    )

    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), index=True)
    moment_id: Mapped[int] = mapped_column(Integer)  # the ranked moment it came from
    title: Mapped[str] = mapped_column(String(120), default="")
    category: Mapped[str] = mapped_column(String(16), default="")  # funny / interesting / horrible / weird
    start: Mapped[float] = mapped_column(Float)  # seconds in the source video
    end: Mapped[float] = mapped_column(Float)
    voices: Mapped[str] = mapped_column(String(8), default=Voices.REMOVE)
    game_volume: Mapped[float] = mapped_column(Float, default=1.0)  # 0-1.5 under the commentary
    commentary_lines: Mapped[int] = mapped_column(Integer, default=8)  # spoken lines in the Short (intro counts)
    frames: Mapped[list[ClipFrame]] = relationship(order_by=ClipFrame.at, cascade="all, delete-orphan",
                                                   lazy="selectin", passive_deletes=True)
    removals: Mapped[list[ClipRemoval]] = relationship(order_by=ClipRemoval.start, cascade="all, delete-orphan",
                                                       lazy="selectin", passive_deletes=True)
