from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.pipeline.model import PipelineMixin, PipelineStatus


class PipelineRepository[T: PipelineMixin]:
    """Data access for one pipeline table. Each call uses its own short session (stages run for minutes)."""

    def __init__(self, model: type[T], sessions: sessionmaker[Session]):
        self._model = model
        self._sessions = sessions

    def get(self, item_id: int) -> T | None:
        with self._sessions() as db:
            return db.get(self._model, item_id)

    def running(self) -> list[T]:
        with self._sessions() as db:
            return list(db.scalars(select(self._model).where(self._model.status == PipelineStatus.RUNNING)))

    def claim(self, item_id: int) -> bool:
        """queued -> running, atomically: only one worker (or CLI) gets the item."""
        with self._sessions() as db:
            result = db.execute(update(self._model)
                                .where(self._model.id == item_id, self._model.status == PipelineStatus.QUEUED)
                                .values(status=PipelineStatus.RUNNING))
            db.commit()
            return result.rowcount == 1

    def oldest_queued(self) -> T | None:
        with self._sessions() as db:
            return db.scalar(select(self._model).where(self._model.status == PipelineStatus.QUEUED)
                             .order_by(self._model.updated_at))

    def delete(self, item_id: int) -> None:
        """The row only (rows that reference it go by their foreign keys' ON DELETE)."""
        with self._sessions() as db:
            if item := db.get(self._model, item_id):
                db.delete(item)
                db.commit()

    def save(self, item: T) -> T:
        """Insert or update."""
        with self._sessions() as db:
            item = db.merge(item)
            db.commit()
            return item
