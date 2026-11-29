from fastapi import APIRouter

from app.modules.clipforge.api import clips, commentator, sources

router = APIRouter()
router.include_router(sources.router)
router.include_router(clips.router)
router.include_router(commentator.router)
