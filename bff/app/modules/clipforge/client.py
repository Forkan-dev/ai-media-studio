"""Calls to the system backend's ClipForge module."""
from typing import Any

from app.core.system import system

BASE = "/clipforge"


async def sources() -> list[dict]:
    return await system.get(f"{BASE}/sources")


async def source(source_id: int) -> dict:
    return await system.get(f"{BASE}/sources/{source_id}")


async def moments(source_id: int) -> dict:
    return await system.get(f"{BASE}/sources/{source_id}/moments")


async def add_source(body: dict[str, Any]) -> dict:
    return await system.post(f"{BASE}/sources", body)


async def delete_source(source_id: int) -> None:
    await system.delete(f"{BASE}/sources/{source_id}")


async def set_picks(source_id: int, ids: list[int]) -> None:
    await system.put_empty(f"{BASE}/sources/{source_id}/picks", {"ids": ids})


async def set_cut(source_id: int, moment_id: int, start: float, end: float) -> None:
    await system.put_empty(f"{BASE}/sources/{source_id}/moments/{moment_id}", {"start": start, "end": end})


async def approve(source_id: int) -> dict:
    return await system.post(f"{BASE}/sources/{source_id}/approve")


async def redo(source_id: int) -> dict:
    return await system.post(f"{BASE}/sources/{source_id}/redo")


async def reopen(source_id: int, stage: str) -> dict:
    return await system.post(f"{BASE}/sources/{source_id}/reopen/{stage}")


# ---------- clips ----------

async def source_clips(source_id: int) -> list[dict]:
    return await system.get(f"{BASE}/sources/{source_id}/clips")


async def clip(clip_id: int) -> dict:
    return await system.get(f"{BASE}/clips/{clip_id}")


async def clip_artifacts(clip_id: int) -> dict:
    return await system.get(f"{BASE}/clips/{clip_id}/artifacts")


async def edit_cut(clip_id: int, body: dict[str, Any]) -> dict:
    return await system.put(f"{BASE}/clips/{clip_id}/cut", body)


async def set_frames(clip_id: int, body: dict[str, Any]) -> dict:
    return await system.put(f"{BASE}/clips/{clip_id}/frames", body)


async def set_removals(clip_id: int, body: dict[str, Any]) -> dict:
    return await system.put(f"{BASE}/clips/{clip_id}/removals", body)


async def retitle(clip_id: int) -> dict:
    return await system.post(f"{BASE}/clips/{clip_id}/title")


async def set_mix(clip_id: int, body: dict[str, Any]) -> dict:
    return await system.put(f"{BASE}/clips/{clip_id}/mix", body)


async def rerecord(clip_id: int, line: int, text: str, emotion: str | None = None) -> dict:
    return await system.post(f"{BASE}/clips/{clip_id}/lines/{line}", {"text": text, "emotion": emotion})


async def approve_clip(clip_id: int, auto: bool) -> dict:
    return await system.post(f"{BASE}/clips/{clip_id}/approve?auto={str(auto).lower()}")


async def redo_clip(clip_id: int, notes: str, lines: int | None = None) -> dict:
    return await system.post(f"{BASE}/clips/{clip_id}/redo", {"notes": notes, "lines": lines})


async def reopen_clip(clip_id: int, stage: str) -> dict:
    return await system.post(f"{BASE}/clips/{clip_id}/reopen/{stage}")


# ---------- commentator ----------

async def commentator() -> dict:
    return await system.get(f"{BASE}/commentator")


async def update_commentator(body: dict[str, Any]) -> dict:
    return await system.put(f"{BASE}/commentator", body)


async def preview_voice(body: dict[str, Any]) -> dict:
    return await system.post(f"{BASE}/commentator/preview", body)


async def upload_voice_sample(filename: str, data: bytes, content_type: str) -> dict:
    return await system.post_file(f"{BASE}/commentator/sample", filename, data, content_type)
