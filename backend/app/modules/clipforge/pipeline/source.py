"""Step 1: a long video -> folder with video.mp4, audio.wav (16 kHz mono) and info.json."""
import json
import subprocess
from pathlib import Path

from app.core.clients.youtube import Progress, VideoInfo, download, fetch_info
from app.core.config import settings
from app.core.progress import Report, noop

AUDIO_RATE = 16000  # Whisper and loudness analysis both work on 16 kHz mono
VIDEO_SUFFIXES = {".mp4", ".mkv", ".mov", ".webm"}


def video_file(folder: Path) -> Path:
    """The source video in a prepared folder (video.mp4, or video.mkv/.mov for a local file)."""
    for f in folder.glob("video.*"):
        if f.suffix in VIDEO_SUFFIXES:
            return f
    raise FileNotFoundError(f"No video in {folder}")


def is_prepared(folder: Path) -> bool:
    """Prepared before (e.g. the worker stopped later): the hours-long download is not repeated."""
    return (folder / "info.json").exists() and (folder / "audio.wav").exists()


def probe_duration(video: Path) -> float:
    out = subprocess.run(
        [settings.ffmpeg_bin.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(video)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def extract_audio(video: Path, out: Path) -> Path:
    subprocess.run([settings.ffmpeg_bin, "-y", "-loglevel", "error", "-i", str(video), "-vn",
                    "-ac", "1", "-ar", str(AUDIO_RATE), str(out)], check=True)
    return out


def prepare_url(url: str, folder: Path, report: Report = noop) -> VideoInfo:
    """Download (720p) + chat replay for past streams + audio. Saves info.json (with the heatmap)."""
    report("Reading the video info")
    info = fetch_info(url)
    report("Downloading the video")

    def show(p: Progress) -> None:  # one line, updated in place
        size = f" · {p.done_mb:.0f} of {p.total_mb:.0f} MB" if p.part != "chat" else ""
        report(f"Downloading the {p.part} · {p.percent}%{size}", replace=True)

    video = download(url, folder, live_chat=info.was_live, progress=show)
    report("Extracting the audio")
    extract_audio(video, folder / "audio.wav")
    (folder / "info.json").write_text(json.dumps(info.__dict__, indent=1))
    return info


def prepare_file(path: Path, folder: Path) -> VideoInfo:
    """A video on this machine: linked (not copied: streams are many GB) + audio."""
    if not path.exists():
        raise FileNotFoundError(f"No video file at {path}")
    video = folder / f"video{path.suffix.lower()}"
    video.unlink(missing_ok=True)
    video.symlink_to(path.resolve())
    info = VideoInfo(title=path.stem, channel="", duration=probe_duration(video), was_live=False, heatmap=None)
    extract_audio(video, folder / "audio.wav")
    (folder / "info.json").write_text(json.dumps(info.__dict__, indent=1))
    return info
