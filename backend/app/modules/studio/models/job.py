from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base
from app.core.pipeline import PipelineMixin, PipelineStatus

JobStatus = PipelineStatus  # a job's statuses are the shared pipeline ones


class Job(PipelineMixin, Base):
    """One video being made, step by step (see app.core.pipeline)."""
    __tablename__ = "jobs"

    brand: Mapped[str] = mapped_column(String(64), index=True)
    topic: Mapped[str] = mapped_column(String(200))
    style: Mapped[str] = mapped_column(String(64))
