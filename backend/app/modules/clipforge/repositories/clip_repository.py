from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.pipeline import PipelineRepository
from app.modules.clipforge.models import Clip, ClipFrame


class ClipRepository(PipelineRepository[Clip]):
    """Data access for clips (the pipeline part is shared)."""

    def __init__(self, sessions: sessionmaker[Session]):
        super().__init__(Clip, sessions)

    def of_source(self, source_id: int) -> list[Clip]:
        with self._sessions() as db:
            return list(db.scalars(select(Clip).where(Clip.source_id == source_id).order_by(Clip.id)))

    def replace_frames(self, clip_id: int, frames: list[ClipFrame]) -> None:
        """The clip's frames become `frames`, in one transaction (the old ones are deleted first: the new ones
        may start at the same seconds)."""
        with self._sessions() as db:
            db.execute(delete(ClipFrame).where(ClipFrame.clip_id == clip_id))
            db.add_all(frames)
            db.commit()
