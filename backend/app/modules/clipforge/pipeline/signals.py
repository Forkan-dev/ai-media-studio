"""Cheap per-second signals over the WHOLE video: how loud, how many hard hits in the game sound (crashes,
shots, explosions), scene changes, the streamer's reactions, chat and YouTube replays. Each is an array with
one value per second."""
import json
import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from app.core.config import settings

BASELINE_SECONDS = 120  # "loud" means loud compared with the last/next 2 minutes, not the whole video
REACTIONS = re.compile(  # what people shout when something crazy / funny happens
    r"\b(oh my god|omg|what the|wtf|holy|jesus|no no|wow|insane|crazy|help|ha(ha)+|lo+l|lmao|oh no|"
    r"damn|shit|fuck\w*|let'?s go+|bro what|are you kidding)\b", re.I)


def loudness(audio: Path) -> np.ndarray:
    """RMS loudness in dB per second."""
    sr = sf.info(str(audio)).samplerate
    rms = [np.sqrt(np.mean(b ** 2) + 1e-12) for b in sf.blocks(str(audio), blocksize=sr, dtype="float32")]
    return 20 * np.log10(np.array(rms))


def impacts(audio: Path) -> np.ndarray:
    """Strongest sudden hit per second (spectral flux): crashes, gunshots, explosions, smashes."""
    import librosa

    sr = sf.info(str(audio)).samplerate
    per_second: list[float] = []
    for block in sf.blocks(str(audio), blocksize=sr * 60, dtype="float32"):  # a minute at a time
        onset = librosa.onset.onset_strength(y=block, sr=sr, hop_length=512)
        frames_per_second = sr / 512
        for s in range(int(np.ceil(len(block) / sr))):
            part = onset[int(s * frames_per_second):int((s + 1) * frames_per_second)]
            per_second.append(float(part.max()) if len(part) else 0.0)
    return np.array(per_second)


def scene_changes(video: Path, seconds: int) -> np.ndarray:
    """Max scene-change score (0-1) per second. Only keyframes are decoded, on a tiny frame: fast."""
    out = subprocess.run(
        [settings.ffmpeg_bin, "-hide_banner", "-skip_frame", "nokey", "-i", str(video), "-an",
         "-vf", "scale=160:-2,select='gte(scene,0)',metadata=print:key=lavfi.scene_score:file=-",
         "-fps_mode", "passthrough", "-f", "null", "-"], capture_output=True, text=True, check=True).stdout
    scores = np.zeros(seconds)
    t = 0.0
    for line in out.splitlines():
        if m := re.search(r"pts_time:([\d.]+)", line):
            t = float(m.group(1))
        elif m := re.search(r"lavfi\.scene_score=([\d.]+)", line):
            if int(t) < seconds:
                scores[int(t)] = max(scores[int(t)], float(m.group(1)))
    return scores


def reactions(words: list[dict], seconds: int) -> np.ndarray:
    """Reaction words per second (from the whole transcript), plus fast excited speech."""
    counts = np.zeros(seconds)
    for w in words:
        i = int(w["start"])
        if 0 <= i < seconds:
            counts[i] += 1.0 if REACTIONS.search(w["text"]) else 0.0
            counts[i] += 0.5 if w["text"].endswith(("!", "?!")) else 0.0
    return counts


def heatmap(points: list[dict] | None, seconds: int) -> np.ndarray | None:
    """YouTube "most replayed" (0-1) spread over seconds."""
    if not points:
        return None
    values = np.zeros(seconds)
    for p in points:
        values[int(p["start_time"]):int(p["end_time"]) + 1] = p["value"]
    return values


def chat_rate(chat_file: Path, seconds: int) -> np.ndarray | None:
    """Chat messages per second from a yt-dlp live_chat.json (one JSON object per line)."""
    if not chat_file.exists():
        return None
    counts = np.zeros(seconds)
    for line in chat_file.read_text().splitlines():
        try:
            ms = int(json.loads(line)["replayChatItemAction"]["videoOffsetTimeMsec"])
        except (KeyError, ValueError, json.JSONDecodeError):
            continue
        if 0 <= ms // 1000 < seconds:
            counts[ms // 1000] += 1
    return counts


# ---------- scaling ----------

def rolling(x: np.ndarray, size: int, fn) -> np.ndarray:
    pad = size // 2
    padded = np.pad(x, pad, mode="edge")
    windows = np.lib.stride_tricks.sliding_window_view(padded, size)[: len(x)]
    return fn(windows, axis=1)


def spikes(x: np.ndarray) -> np.ndarray:
    """How far above its local baseline each second is, scaled 0-1."""
    excess = np.clip(x - rolling(x, min(BASELINE_SECONDS, len(x) | 1), np.median), 0, None)
    top = np.percentile(excess, 99.5) or 1.0
    return np.clip(excess / top, 0, 1)


def fit(x: np.ndarray, seconds: int) -> np.ndarray:
    """Same length as the video (signals can be a second shorter or longer)."""
    return np.pad(x, (0, max(0, seconds - len(x))))[:seconds]
