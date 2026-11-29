from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.pipeline import PipelineRepository
from app.modules.studio.models import Job


class JobRepository(PipelineRepository[Job]):
    """Data access for jobs (the pipeline part is shared)."""

    def __init__(self, sessions: sessionmaker[Session]):
        super().__init__(Job, sessions)

    def find(self, brand: str | None = None) -> list[Job]:
        """Newest first."""
        query = select(Job).order_by(Job.id.desc())
        if brand:
            query = query.where(Job.brand == brand)
        with self._sessions() as db:
            return list(db.scalars(query))
