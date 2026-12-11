"""Migrations on SQLite copy a table (create, copy, drop, rename). Dropping the old table with foreign keys on
cascades into the child tables, so the env turns them off around the copy: rows must survive."""
import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.core.config import settings

BACKEND = Path(__file__).resolve().parents[1]


def _upgrade(db: Path, revision: str) -> None:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(cfg, revision)


def test_a_batch_migration_keeps_the_rows_that_point_at_the_table(tmp_path: Path, monkeypatch):
    db = tmp_path / "studio.db"
    monkeypatch.setattr(settings, "database_url", f"sqlite:///{db}")
    _upgrade(db, "c3ebde1cfdf1")  # the revision before the batch that adds commentary_lines
    with sqlite3.connect(db) as c:
        c.execute("""INSERT INTO clips (source_id, moment_id, title, category, start, "end", voices,
                     game_volume, folder, stage, status, flags, progress, auto, error, created_at, updated_at)
                     VALUES (1, 1, '', '', 0, 10, 'remove', 1, '', 'cut', 'waiting', '[]', '[]', 0, '',
                             datetime('now'), datetime('now'))""")
        clip = c.execute("SELECT id FROM clips").fetchone()[0]
        c.execute('INSERT INTO clip_removals (clip_id, start, "end") VALUES (?, 2, 4)', (clip,))
        c.execute("""INSERT INTO clip_frames (clip_id, at, mode, x, y, zoom, glide)
                     VALUES (?, 1, 'crop', 0.5, 0.5, 1, 0)""", (clip,))
        c.commit()

    _upgrade(db, "head")

    with sqlite3.connect(db) as c:
        assert c.execute("SELECT count(*) FROM clip_removals").fetchone()[0] == 1
        assert c.execute("SELECT count(*) FROM clip_frames").fetchone()[0] == 1
