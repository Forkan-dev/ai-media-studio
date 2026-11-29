from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.modules.clipforge.models import CommentatorVoice


class CommentatorRepository:
    def __init__(self, sessions: sessionmaker[Session]):
        self._sessions = sessions

    def default(self) -> CommentatorVoice | None:
        """The commentator every video uses (the first one; per-source commentators come later)."""
        with self._sessions() as db:
            return db.scalar(select(CommentatorVoice).order_by(CommentatorVoice.id))

    def save(self, voice: CommentatorVoice) -> CommentatorVoice:
        with self._sessions() as db:
            voice = db.merge(voice)
            db.commit()
            return voice
