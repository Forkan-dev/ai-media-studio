"""Clip step 3: split the cut's sound into voices and the game (Demucs), then mix them as the human chose.

Demucs hears every voice as "vocals": the streamer AND game characters. So the choice is per clip:
remove all voices, keep them quiet, or keep the original."""
from functools import cache
from pathlib import Path

import numpy as np
import soundfile as sf

from app.modules.clipforge.models import Voices
from app.modules.clipforge.pipeline.cut import Cut
from app.modules.clipforge.pipeline.media import audio_part, keep_audio

MODEL = "htdemucs"
VOICE_LEVEL = {Voices.REMOVE: 0.0, Voices.QUIET: 0.25, Voices.KEEP: 1.0}
GAME, VOCALS, BED = "game.wav", "vocals.wav", "bed.wav"  # BED: the mix the commentary goes on


@cache
def _demucs():
    import torch
    from demucs.pretrained import get_model

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    return get_model(MODEL).to(device).eval(), device


def separate(video: Path, cut: Cut, folder: Path) -> None:
    """folder/game.wav (drums + bass + other) and folder/vocals.wav of the cut's kept parts, both stereo at the
    model's rate."""
    import torch
    from demucs.apply import apply_model

    model, device = _demucs()
    raw = audio_part(video, cut.start, cut.end, folder / "raw.wav", rate=model.samplerate, channels=2,
                     keep=keep_audio(cut))
    audio, sr = sf.read(raw, dtype="float32")
    raw.unlink()
    with torch.no_grad():
        stems = apply_model(model, torch.from_numpy(audio.T)[None].to(device), device=device)[0].cpu().numpy()
    vocals = model.sources.index("vocals")
    sf.write(folder / VOCALS, stems[vocals].T, sr)
    sf.write(folder / GAME, np.delete(stems, vocals, axis=0).sum(0).T, sr)


def mix(folder: Path, voices: str, game_volume: float) -> Path:
    """folder/bed.wav: the game sound (at game_volume) + the voices at the chosen level."""
    game, sr = sf.read(folder / GAME, dtype="float32")
    vocals, _ = sf.read(folder / VOCALS, dtype="float32")
    bed = game * game_volume + vocals * VOICE_LEVEL[Voices(voices)]
    peak = np.abs(bed).max()
    sf.write(folder / BED, bed / peak * 0.98 if peak > 0.98 else bed, sr)  # no clipping
    return folder / BED
