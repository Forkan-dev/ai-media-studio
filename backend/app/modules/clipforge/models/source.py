from sqlalchemy import Float, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base
from app.core.pipeline import PipelineMixin


class Source(PipelineMixin, Base):
    """ClipForge: one long video (stream / gameplay) that clips are cut from, prepared step by step
    (prepare -> detect -> rank, see app.core.pipeline). Files are in `folder`."""
    __tablename__ = "sources"

    url: Mapped[str] = mapped_column(String(500), default="")  # YouTube URL, or ""
    file: Mapped[str] = mapped_column(String(500), default="")  # local video path, or ""
    title: Mapped[str] = mapped_column(String(300), default="")
    channel: Mapped[str] = mapped_column(String(200), default="")
    duration: Mapped[float] = mapped_column(Float, default=0)  # seconds
