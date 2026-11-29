from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.pipeline import PipelineRepository
from app.modules.clipforge.models import Source


class SourceRepository(PipelineRepository[Source]):
    """Data access for ClipForge sources (the pipeline part is shared)."""

    def __init__(self, sessions: sessionmaker[Session]):
        super().__init__(Source, sessions)

    def find(self) -> list[Source]:
        """Newest first."""
        with self._sessions() as db:
            return list(db.scalars(select(Source).order_by(Source.id.desc())))
