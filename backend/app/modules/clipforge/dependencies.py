"""Builds ClipForge services with their dependencies. Used by the API (FastAPI Depends), the worker and the CLI."""
from app.core import worker_launcher
from app.core.config import settings
from app.core.db import SessionLocal
from app.modules.clipforge.config import config
from app.modules.clipforge.repositories import ClipRepository, SourceRepository
from app.modules.clipforge.services.clip_service import ClipService
from app.modules.clipforge.services.source_service import SourceService


def clip_service() -> ClipService:
    return ClipService(ClipRepository(SessionLocal), SourceRepository(SessionLocal), config,
                       worker_launcher.ensure_running)


def source_service() -> SourceService:
    """Approving a source's picks makes its clips; a source is not deleted while its clips are being made."""
    clips = clip_service()
    return SourceService(SourceRepository(SessionLocal), settings.storage_dir / "clipforge",
                         worker_launcher.ensure_running, on_approved=clips.create_for, clips_working=clips.working)
