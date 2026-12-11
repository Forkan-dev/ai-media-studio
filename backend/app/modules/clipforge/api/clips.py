"""ClipForge clips controller: HTTP only, the work is in ClipService. Steps are queued; the worker runs them."""
from fastapi import APIRouter, Depends, status

from app.modules.clipforge.dependencies import clip_service
from app.modules.clipforge.schemas import ClipOut, CutEdit, Framing, LineEdit, Mix, Notes, Removals
from app.modules.clipforge.services.clip_service import ClipService

router = APIRouter(tags=["clipforge"])


@router.get("/sources/{source_id}/clips", response_model=list[ClipOut])
def source_clips(source_id: int, clips: ClipService = Depends(clip_service)):
    return clips.of_source(source_id)


@router.get("/clips/{clip_id}", response_model=ClipOut)
def get_clip(clip_id: int, clips: ClipService = Depends(clip_service)):
    return clips.get(clip_id)


@router.get("/clips/{clip_id}/artifacts")
def clip_artifacts(clip_id: int, clips: ClipService = Depends(clip_service)):
    """Each step's result (preview, mix, commentary lines, final video) for the clip screen."""
    return clips.view(clip_id)


@router.put("/clips/{clip_id}/cut", response_model=ClipOut)
def edit_cut(clip_id: int, body: CutEdit, clips: ClipService = Depends(clip_service)):
    """Cut gate: change the title and / or move start / end (the preview is made again)."""
    return clips.edit_cut(clip_id, body.title, body.start, body.end)


@router.put("/clips/{clip_id}/frames", response_model=ClipOut, status_code=status.HTTP_202_ACCEPTED)
def set_frames(clip_id: int, body: Framing, clips: ClipService = Depends(clip_service)):
    """Cut gate: how the clip turns vertical, part by part (the preview is made again)."""
    return clips.set_frames(clip_id, body.frames)


@router.put("/clips/{clip_id}/removals", response_model=ClipOut, status_code=status.HTTP_202_ACCEPTED)
def set_removals(clip_id: int, body: Removals, clips: ClipService = Depends(clip_service)):
    """Cut gate: cut parts out of the middle; the parts around each are joined (the preview is made again)."""
    return clips.set_removals(clip_id, body.removals)


@router.post("/clips/{clip_id}/title", response_model=ClipOut, status_code=status.HTTP_202_ACCEPTED)
def retitle(clip_id: int, clips: ClipService = Depends(clip_service)):
    """Cut gate: the AI watches the cut and writes a new title."""
    return clips.retitle(clip_id)


@router.put("/clips/{clip_id}/mix", response_model=ClipOut, status_code=status.HTTP_202_ACCEPTED)
def set_mix(clip_id: int, body: Mix, clips: ClipService = Depends(clip_service)):
    return clips.set_mix(clip_id, body.voices, body.game_volume)


@router.post("/clips/{clip_id}/lines/{line}", response_model=ClipOut, status_code=status.HTTP_202_ACCEPTED)
def rerecord(clip_id: int, line: int, body: LineEdit, clips: ClipService = Depends(clip_service)):
    """Commentary gate: record one line again (same or edited words, optionally another emotion)."""
    return clips.rerecord(clip_id, line, body.text, body.emotion)


@router.post("/clips/{clip_id}/approve", response_model=ClipOut, status_code=status.HTTP_202_ACCEPTED)
def approve(clip_id: int, auto: bool = False, clips: ClipService = Depends(clip_service)):
    return clips.advance(clip_id, auto)


@router.post("/clips/{clip_id}/redo", response_model=ClipOut, status_code=status.HTTP_202_ACCEPTED)
def redo(clip_id: int, body: Notes | None = None, clips: ClipService = Depends(clip_service)):
    """Run the current step again (the commentary takes instructions and a line count)."""
    return clips.redo(clip_id, body.notes if body else "", body.lines if body else None)


@router.post("/clips/{clip_id}/reopen/{stage}", response_model=ClipOut)
def reopen(clip_id: int, stage: str, clips: ClipService = Depends(clip_service)):
    return clips.reopen(clip_id, stage)
