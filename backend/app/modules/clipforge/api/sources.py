"""ClipForge sources controller: HTTP only, the work is in SourceService.
Steps take minutes to an hour: the API only queues them, the worker runs them; the UI polls GET /sources/{id}."""
from fastapi import APIRouter, Depends, status

from app.modules.clipforge.dependencies import source_service
from app.modules.clipforge.schemas import Cut, Picks, SourceCreate, SourceOut
from app.modules.clipforge.services.source_service import SourceService

router = APIRouter(prefix="/sources", tags=["clipforge"])


@router.get("", response_model=list[SourceOut])
def list_sources(sources: SourceService = Depends(source_service)):
    return sources.list_sources()


@router.get("/{source_id}", response_model=SourceOut)
def get_source(source_id: int, sources: SourceService = Depends(source_service)):
    return sources.get(source_id)


@router.post("", response_model=SourceOut, status_code=status.HTTP_202_ACCEPTED)
def add_source(body: SourceCreate, sources: SourceService = Depends(source_service)):
    """Queue a long video: download, find hot moments, rank them (then it waits for your picks)."""
    return sources.add(url=body.url, file=body.file)


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(source_id: int, sources: SourceService = Depends(source_service)):
    """The source, its clips and all their files (a local video file itself is never deleted)."""
    sources.delete(source_id)


@router.get("/{source_id}/moments")
def get_moments(source_id: int, sources: SourceService = Depends(source_service)):
    """The ranked moments (best first) and the video to preview them."""
    return sources.view(source_id)


@router.put("/{source_id}/picks", status_code=status.HTTP_204_NO_CONTENT)
def set_picks(source_id: int, body: Picks, sources: SourceService = Depends(source_service)):
    sources.set_picks(source_id, body.ids)


@router.put("/{source_id}/moments/{moment_id}", status_code=status.HTTP_204_NO_CONTENT)
def set_cut(source_id: int, moment_id: int, body: Cut, sources: SourceService = Depends(source_service)):
    """Move a moment's start / end (anywhere in the source video)."""
    sources.set_cut(source_id, moment_id, body.start, body.end)


@router.post("/{source_id}/approve", response_model=SourceOut, status_code=status.HTTP_202_ACCEPTED)
def approve_source(source_id: int, sources: SourceService = Depends(source_service)):
    return sources.advance(source_id)


@router.post("/{source_id}/redo", response_model=SourceOut, status_code=status.HTTP_202_ACCEPTED)
def redo_source(source_id: int, sources: SourceService = Depends(source_service)):
    """Run the current step again (e.g. rank again), or retry a failed one."""
    return sources.prepare_redo(source_id)


@router.post("/{source_id}/reopen/{stage}", response_model=SourceOut)
def reopen_source(source_id: int, stage: str, sources: SourceService = Depends(source_service)):
    return sources.reopen(source_id, stage)
