from fastapi import APIRouter

from app.modules.clipforge.api import clips, sources

router = APIRouter()
router.include_router(sources.router)
router.include_router(clips.router)
