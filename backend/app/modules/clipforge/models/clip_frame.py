from enum import StrEnum

from sqlalchemy import Boolean, CheckConstraint, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base

MAX_ZOOM = 3.0


class FrameMode(StrEnum):
    CROP = "crop"  # a 9:16 part of the wide picture
    FIT = "fit"  # the whole wide picture, on a blurred copy of itself


class ClipFrame(Base):
    """How a clip turns the wide video vertical, from `at` until the next frame (no frames: centre crop).
    `at` is in seconds of the source video, so the framing stays on the same action when the cut moves."""
    __tablename__ = "clip_frames"
    __table_args__ = (
        UniqueConstraint("clip_id", "at"),
        CheckConstraint("mode IN ('crop', 'fit')", name="clip_frames_mode"),
        CheckConstraint("x BETWEEN 0 AND 1 AND y BETWEEN 0 AND 1", name="clip_frames_position"),
        CheckConstraint(f"zoom BETWEEN 1 AND {MAX_ZOOM}", name="clip_frames_zoom"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    clip_id: Mapped[int] = mapped_column(ForeignKey("clips.id", ondelete="CASCADE"), index=True)
    at: Mapped[float] = mapped_column(Float)
    mode: Mapped[str] = mapped_column(String(4), default=FrameMode.CROP)
    x: Mapped[float] = mapped_column(Float, default=0.5)  # 0 = left edge, 1 = right edge
    y: Mapped[float] = mapped_column(Float, default=0.5)  # 0 = top, 1 = bottom (moves only when zoomed in)
    zoom: Mapped[float] = mapped_column(Float, default=1.0)
    glide: Mapped[bool] = mapped_column(Boolean, default=False)  # pan smoothly from the frame before
