"""YouTube via yt-dlp: video info, "most replayed" heatmap, live chat replay and download."""
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import yt_dlp

# YouTube throttles downloads unless a JS challenge is solved: yt-dlp runs its solver script (fetched once from
# yt-dlp's GitHub, then cached) with Deno. Without it a long stream downloads at ~0.4 MB/s.
BASE = {"quiet": True, "remote_components": ["ejs:github"]}


@dataclass
class VideoInfo:
    title: str
    channel: str
    duration: float  # seconds
    was_live: bool
    heatmap: list[dict] | None  # [{start_time, end_time, value 0-1}], None when YouTube has none


def fetch_info(url: str) -> VideoInfo:
    with yt_dlp.YoutubeDL(BASE | {"skip_download": True}) as ydl:
        info = ydl.extract_info(url, download=False)
    return VideoInfo(
        title=info.get("title", ""), channel=info.get("channel", ""), duration=float(info.get("duration") or 0),
        was_live=bool(info.get("was_live")), heatmap=info.get("heatmap"),
    )


@dataclass
class Progress:
    part: str  # "video", "audio" or "chat" (yt-dlp downloads them one after another)
    percent: int
    done_mb: float
    total_mb: float


def download(url: str, folder: Path, max_height: int = 720, live_chat: bool = False,
             progress: Callable[[Progress], None] | None = None) -> Path:
    """Video as folder/video.mp4 (max_height: smaller files, enough for Shorts).
    live_chat: also save the chat replay as folder/video.live_chat.json.
    progress: called each time a part's percent goes up."""
    opts = BASE | {
        "noprogress": True,
        "format": f"bv*[height<={max_height}][ext=mp4]+ba[ext=m4a]/b[height<={max_height}]",
        "merge_output_format": "mp4",
        "outtmpl": str(folder / "video.%(ext)s"),
    }
    if progress:
        opts["progress_hooks"] = [_hook(progress)]
    if live_chat:
        opts |= {"writesubtitles": True, "subtitleslangs": ["live_chat"]}
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([url])
    return folder / "video.mp4"


def _hook(progress: Callable[[Progress], None]) -> Callable[[dict], None]:
    """yt-dlp calls this many times a second: pass it on only when the whole percent changes."""
    last: dict[str, int] = {}

    def hook(d: dict) -> None:
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if d.get("status") != "downloading" or not total:
            return
        info = d.get("info_dict") or {}
        part = "chat" if info.get("ext") == "json" else "audio" if info.get("vcodec") == "none" else "video"
        percent = min(100, int(d.get("downloaded_bytes", 0) * 100 / total))
        if last.get(part) != percent:
            last[part] = percent
            progress(Progress(part, percent, d.get("downloaded_bytes", 0) / 2**20, total / 2**20))
    return hook
