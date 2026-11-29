"""ClipForge commentator controller: HTTP only, the work is in CommentatorService."""
from pathlib import Path

from fastapi import APIRouter, Depends, UploadFile

from app.core.clients.tts import KOKORO_VOICES
from app.core.media import media_url
from app.modules.clipforge.config import Commentator
from app.modules.clipforge.dependencies import commentator_service
from app.modules.clipforge.schemas import CommentatorEdit, CommentatorOut, VoicePreview
from app.modules.clipforge.services.commentator_service import MAX_SAMPLE_BYTES, CommentatorService

router = APIRouter(prefix="/commentator", tags=["clipforge"])


@router.get("")
def get_commentator(voices: CommentatorService = Depends(commentator_service)) -> dict:
    """The commentator every video uses, and the choices for the form."""
    row = voices.current()
    return {"commentator": CommentatorOut.model_validate(row),
            "sample": media_url(Path(row.voice_ref)) if row.voice_ref else None,  # samples are in storage
            "kokoro_voices": KOKORO_VOICES}


@router.put("", response_model=CommentatorOut)
def update_commentator(body: CommentatorEdit, voices: CommentatorService = Depends(commentator_service)):
    """Used by every Short's commentary from now on (recorded Shorts keep theirs until written again)."""
    return voices.update(body.name, Commentator.model_validate(body.model_dump(exclude={"name"})))


@router.post("/preview")
def preview(body: VoicePreview, voices: CommentatorService = Depends(commentator_service)) -> dict:
    """A short clip with these settings (a few seconds; Chatterbox loads its model the first time)."""
    return {"url": media_url(voices.preview(body.voice, body.text))}


@router.post("/sample")
async def upload_sample(file: UploadFile, voices: CommentatorService = Depends(commentator_service)) -> dict:
    """A recording to clone; returns the path for voice_ref."""
    data = await file.read(MAX_SAMPLE_BYTES + 1)  # never reads more than the limit into memory
    path = voices.save_sample(file.filename or "voice.wav", data)
    return {"path": str(path), "url": media_url(path)}

