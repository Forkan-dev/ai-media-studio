"""FFmpeg helpers for cutting a part out of the source video."""
import re
import subprocess
from pathlib import Path

from app.core.config import settings
from app.modules.clipforge.pipeline.cut import Cut
from app.modules.clipforge.pipeline.framing import Frame, vertical

PREVIEW_SIZE, PREVIEW_FPS = (540, 960), 30  # gate previews: small, fast to make
WIDE_WIDTH = 640  # the frame editor's wide copy of the cut


def ffmpeg(*args: str) -> None:
    subprocess.run([settings.ffmpeg_bin, "-y", "-loglevel", "error", *args], check=True)


def keep_audio(cut: Cut) -> list[str]:
    """FFmpeg args: only the cut's kept parts of the sound, joined (none when nothing is removed)."""
    keep = cut.select()
    return ["-af", f"aselect='{keep}',asetpts=N/SR/TB"] if keep else []


def audio_part(media: Path, start: float, end: float, out: Path, rate: int = 16000, channels: int = 1,
               keep: list[str] | None = None) -> Path:
    ffmpeg("-ss", f"{start:.2f}", "-to", f"{end:.2f}", "-i", str(media), "-vn", *(keep or []),
           "-ac", str(channels), "-ar", str(rate), str(out))
    return out


def hard_cuts(video: Path, start: float, end: float, threshold: float = 0.4) -> list[float]:
    """Seconds (in the video) where the picture changes completely: in a compilation, the next clip."""
    out = subprocess.run(
        [settings.ffmpeg_bin, "-hide_banner", "-ss", f"{start:.2f}", "-to", f"{end:.2f}", "-i", str(video), "-an",
         "-vf", f"scale=160:-2,select='gt(scene,{threshold})',metadata=print:file=-", "-f", "null", "-"],
        capture_output=True, text=True, check=True).stdout
    return [round(start + float(t), 2) for t in re.findall(r"pts_time:([\d.]+)", out)]


def frame(video: Path, t: float, out: Path, width: int = 512) -> Path:
    """One frame as a small JPEG (for the vision model)."""
    ffmpeg("-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "4", str(out))
    return out


def aspect(video: Path) -> float:
    """Width / height of the picture."""
    out = subprocess.run(
        [settings.ffmpeg_bin.replace("ffmpeg", "ffprobe"), "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=p=0", str(video)],
        capture_output=True, text=True, check=True).stdout
    w, h = (int(v) for v in out.strip().split(",")[:2])
    return w / h


def preview(video: Path, cut: Cut, frames: list[Frame], out: Path) -> Path:
    """The cut (its kept parts, joined) as a small vertical video, framed like the Short, with its original sound."""
    graph = vertical(frames, cut, PREVIEW_SIZE, aspect(video), PREVIEW_FPS)
    ffmpeg("-ss", f"{cut.start:.2f}", "-to", f"{cut.end:.2f}", "-i", str(video), "-filter_complex", graph,
           "-map", "[v]", "-map", "0:a?", *keep_audio(cut), "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out))
    return out


def wide(video: Path, start: float, end: float, out: Path) -> Path:
    """The cut as it is (wide), small and silent: the frame editor draws the 9:16 box on it."""
    ffmpeg("-ss", f"{start:.2f}", "-to", f"{end:.2f}", "-i", str(video), "-an", "-vf", f"scale={WIDE_WIDTH}:-2",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", "-g", "15", "-movflags", "+faststart", str(out))
    return out
