"""Database connection only. Tables: app/models. Table changes: Alembic migrations (alembic/)."""
from collections.abc import Iterator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

settings.storage_dir.mkdir(parents=True, exist_ok=True)
engine = create_engine(settings.database_url)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


@event.listens_for(Engine, "connect")
def _sqlite_foreign_keys(connection, _record) -> None:
    """SQLite ignores foreign keys unless asked, per connection (Postgres always enforces them)."""
    if connection.__class__.__module__.startswith("sqlite3"):
        connection.execute("PRAGMA foreign_keys = ON")


def get_db() -> Iterator[Session]:
    """FastAPI dependency."""
    with SessionLocal() as db:
        yield db
