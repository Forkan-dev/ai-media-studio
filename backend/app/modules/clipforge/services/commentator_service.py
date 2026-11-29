"""The commentator every ClipForge video uses: its voice and persona, a preview of unsaved settings, and voice
samples to clone. The clip pipeline asks for the current settings at its commentary step."""
import hashlib
import re
from pathlib import Path

from app.core.clients.tts import KOKORO_VOICES, synthesize
from app.core.errors import InvalidInputError
from app.modules.clipforge.config import Commentator
from app.modules.clipforge.models import CommentatorVoice
from app.modules.clipforge.repositories import CommentatorRepository

DEFAULT_NAME = "Hype streamer"
PREVIEW_TEXT = "No way. No way! He just sent that car straight off the cliff... and it's still flying! That's insane!"
SAMPLE_TYPES = (".wav", ".mp3", ".m4a", ".flac")
MAX_SAMPLE_BYTES = 20 * 1024 * 1024  # a clone needs only 10-20 seconds of speech


class CommentatorService:
    def __init__(self, repo: CommentatorRepository, storage: Path):
        self._repo = repo
        self._previews = storage / "previews"
        self._samples = storage / "voices"

    def current(self) -> CommentatorVoice:
        """The saved commentator (made with the defaults the first time)."""
        return self._repo.default() or self._repo.save(CommentatorVoice(name=DEFAULT_NAME, **Commentator().model_dump()))

    def settings(self) -> Commentator:
        """What the commentary step records with."""
        return Commentator.model_validate(self.current(), from_attributes=True)

    def update(self, name: str, voice: Commentator) -> CommentatorVoice:
        self._check(voice)
        row = self.current()
        for key, value in voice.model_dump().items():
            setattr(row, key, value)
        row.name = name.strip() or DEFAULT_NAME
        return self._repo.save(row)

    def preview(self, voice: Commentator, text: str | None = None) -> Path:
        """A short clip with these (maybe unsaved) settings; the same settings give the same file."""
        self._check(voice)
        text = (text or PREVIEW_TEXT).strip()[:300]
        key = hashlib.sha1(f"{voice.model_dump_json(exclude={'persona'})}|{text}".encode()).hexdigest()[:16]
        path = self._previews / f"{key}.wav"
        if not path.exists():
            self._previews.mkdir(parents=True, exist_ok=True)
            synthesize(text, path, engine=voice.engine, voice=voice.voice, speed=voice.speed,
                       voice_ref=voice.voice_ref, exaggeration=voice.exaggeration, cfg_weight=voice.cfg_weight)
        return path

    def save_sample(self, filename: str, data: bytes) -> Path:
        """A recording to clone (Chatterbox): 10-20 seconds of clear speech, no music."""
        suffix = Path(filename).suffix.lower()
        if suffix not in SAMPLE_TYPES:
            raise InvalidInputError(f"Use an audio file: {', '.join(SAMPLE_TYPES)}")
        if len(data) > MAX_SAMPLE_BYTES:
            raise InvalidInputError("The file is too large (max 20 MB); 10-20 seconds of speech is enough")
        name = re.sub(r"[^a-z0-9_-]+", "_", Path(filename).stem.lower()).strip("_") or "voice"
        path = self._samples / f"{name}{suffix}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def _check(self, voice: Commentator) -> None:
        if voice.engine == "kokoro" and voice.voice not in KOKORO_VOICES:
            raise InvalidInputError(f"Unknown voice '{voice.voice}'")
        if voice.engine == "chatterbox" and voice.voice_ref and not Path(voice.voice_ref).is_file():
            raise InvalidInputError("The voice sample is missing: upload it again")
