"""ClipForge endpoints shaped for the UI screens. No business logic: it calls the system backend."""
import asyncio

from typing import Any

from fastapi import APIRouter, UploadFile
from pydantic import BaseModel

from app.modules.clipforge import client

router = APIRouter(prefix="/clipforge", tags=["clipforge"])
MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # same as the system's voice sample limit


class SourceCreate(BaseModel):
    url: str | None = None
    file: str | None = None


class Picks(BaseModel):
    ids: list[int]


class Cut(BaseModel):
    start: float
    end: float


@router.get("/sources")
async def list_sources():
    return await client.sources()


@router.get("/sources/{source_id}")
async def source_page(source_id: int):
    """The source screen in one call: the source, its ranked moments and the clips made from them."""
    source, moments, clips = await asyncio.gather(
        client.source(source_id), client.moments(source_id), client.source_clips(source_id))
    return {"source": source, **moments, "clips": clips}


@router.post("/sources", status_code=202)
async def add_source(body: SourceCreate):
    return await client.add_source(body.model_dump())


@router.delete("/sources/{source_id}", status_code=204)
async def delete_source(source_id: int):
    await client.delete_source(source_id)


@router.put("/sources/{source_id}/picks", status_code=204)
async def set_picks(source_id: int, body: Picks):
    await client.set_picks(source_id, body.ids)


@router.put("/sources/{source_id}/moments/{moment_id}", status_code=204)
async def set_cut(source_id: int, moment_id: int, body: Cut):
    await client.set_cut(source_id, moment_id, body.start, body.end)


@router.post("/sources/{source_id}/approve", status_code=202)
async def approve(source_id: int):
    return await client.approve(source_id)


@router.post("/sources/{source_id}/redo", status_code=202)
async def redo(source_id: int):
    return await client.redo(source_id)


@router.post("/sources/{source_id}/reopen/{stage}")
async def reopen(source_id: int, stage: str):
    return await client.reopen(source_id, stage)


# ---------- clips ----------

class CutEdit(BaseModel):
    title: str | None = None
    start: float | None = None
    end: float | None = None


class Frame(BaseModel):
    at: float
    mode: str = "crop"
    x: float = 0.5
    y: float = 0.5
    zoom: float = 1.0
    glide: bool = False


class Framing(BaseModel):
    frames: list[Frame]


class Removal(BaseModel):
    start: float
    end: float


class Removals(BaseModel):
    removals: list[Removal]


class Mix(BaseModel):
    voices: str
    game_volume: float


class LineEdit(BaseModel):
    text: str = ""
    emotion: str | None = None


class Notes(BaseModel):
    notes: str = ""
    lines: int | None = None


@router.get("/clips/{clip_id}")
async def clip_page(clip_id: int):
    """The clip screen in one call: the clip and each step's result."""
    clip, artifacts = await asyncio.gather(client.clip(clip_id), client.clip_artifacts(clip_id))
    return {"clip": clip, **artifacts}


@router.put("/clips/{clip_id}/cut")
async def edit_cut(clip_id: int, body: CutEdit):
    return await client.edit_cut(clip_id, body.model_dump(exclude_none=True))


@router.put("/clips/{clip_id}/frames", status_code=202)
async def set_frames(clip_id: int, body: Framing):
    return await client.set_frames(clip_id, body.model_dump())


@router.put("/clips/{clip_id}/removals", status_code=202)
async def set_removals(clip_id: int, body: Removals):
    return await client.set_removals(clip_id, body.model_dump())


@router.post("/clips/{clip_id}/title", status_code=202)
async def retitle(clip_id: int):
    return await client.retitle(clip_id)


@router.put("/clips/{clip_id}/mix", status_code=202)
async def set_mix(clip_id: int, body: Mix):
    return await client.set_mix(clip_id, body.model_dump())


@router.post("/clips/{clip_id}/lines/{line}", status_code=202)
async def rerecord(clip_id: int, line: int, body: LineEdit):
    return await client.rerecord(clip_id, line, body.text, body.emotion)


@router.post("/clips/{clip_id}/approve", status_code=202)
async def approve_clip(clip_id: int, auto: bool = False):
    return await client.approve_clip(clip_id, auto)


@router.post("/clips/{clip_id}/redo", status_code=202)
async def redo_clip(clip_id: int, body: Notes | None = None):
    return await client.redo_clip(clip_id, body.notes if body else "", body.lines if body else None)


@router.post("/clips/{clip_id}/reopen/{stage}")
async def reopen_clip(clip_id: int, stage: str):
    return await client.reopen_clip(clip_id, stage)


# ---------- commentator (one for all videos) ----------

@router.get("/commentator")
async def commentator():
    return await client.commentator()


@router.put("/commentator")
async def update_commentator(body: dict[str, Any]):
    return await client.update_commentator(body)


@router.post("/commentator/preview")
async def preview_voice(body: dict[str, Any]):
    return await client.preview_voice(body)


@router.post("/commentator/sample")
async def upload_voice_sample(file: UploadFile):
    data = await file.read(MAX_UPLOAD_BYTES + 1)  # the system rejects anything over its limit
    return await client.upload_voice_sample(file.filename or "voice.wav", data,
                                            file.content_type or "application/octet-stream")
