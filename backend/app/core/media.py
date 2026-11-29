"""URLs of generated files: everything under storage/ is served at /media (see app.main)."""
from pathlib import Path

from app.core.config import settings


def media_url(path: Path) -> str | None:
    """URL of a file in storage (None if missing); the version changes when the file is rewritten."""
    if not path.exists():
        return None
    return f"/media/{path.relative_to(settings.storage_dir)}?v={int(path.stat().st_mtime)}"
