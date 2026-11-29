"""The AI watches the WHOLE video: a frame every few seconds, four per image (2x2 grid), several images per
call. For each image it says what happens, which events (crash, explosion, kill, fail, glitch, weird...) and
how intense it is. This finds what sound alone cannot: a silent crash, a weird glitch, a brutal kill.
Writes sweep.json (reused if there: it takes minutes)."""
import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Literal

import numpy as np
from PIL import Image
from pydantic import BaseModel, Field

from app.core.clients.llm import chat_json
from app.core.config import settings
from app.core.progress import Report, noop
from app.core.prompts import render

PROMPTS = ["clipforge"]
MIN_EVERY = 5  # seconds between frames (more for long videos, see every())
MAX_FRAMES = 1200  # a 3-hour stream: a frame every 9 s, ~25 minutes of scanning
GRID = 2  # 2x2 frames per image
IMAGES_PER_CALL = 6
TILE_WIDTH = 384

Event = Literal["car_crash", "explosion", "shootout", "fight", "kill_or_death", "chase", "police", "stunt",
                "fail", "glitch", "funny", "weird", "gore_or_scary", "cutscene", "driving", "walking",
                "menu_or_loading", "other"]
HOT = {"car_crash", "explosion", "shootout", "fight", "kill_or_death", "chase", "stunt", "fail", "glitch",
       "funny", "weird", "gore_or_scary"}  # what Shorts are made of
DULL = {"cutscene", "walking", "menu_or_loading"}


class Block(BaseModel):
    start: float  # seconds in the video
    end: float
    what: str
    events: list[str]
    intensity: int


class _Seen(BaseModel):
    what: str
    events: list[Event]
    intensity: int = Field(ge=1, le=10)


class _Scan(BaseModel):
    images: list[_Seen]


def every(duration: float) -> float:
    return max(MIN_EVERY, duration / MAX_FRAMES)


def frames(video: Path, step: float, out: Path) -> list[tuple[float, Path]]:
    """A small frame about every `step` seconds (keyframes only: fast even for hours of video)."""
    result = subprocess.run(
        [settings.ffmpeg_bin, "-hide_banner", "-skip_frame", "nokey", "-i", str(video), "-an", "-vf",
         f"select='isnan(prev_selected_t)+gte(t-prev_selected_t\\,{step - 0.5})',scale={TILE_WIDTH}:-2,showinfo",
         "-fps_mode", "passthrough", "-strict", "unofficial", "-q:v", "4", str(out / "f%05d.jpg")],
        capture_output=True, text=True, check=True)
    times = [float(t) for t in re.findall(r"pts_time:([\d.]+)", result.stderr)]
    return list(zip(times, sorted(out.glob("f*.jpg"))))


def grid(paths: list[Path], out: Path) -> Path:
    tiles = [Image.open(p) for p in paths]
    w, h = tiles[0].size
    sheet = Image.new("RGB", (w * GRID, h * GRID))
    for i, tile in enumerate(tiles):
        sheet.paste(tile, ((i % GRID) * w, (i // GRID) * h))
    sheet.save(out, quality=85)
    return out


def sweep(video: Path, duration: float, game: str, report: Report = noop) -> list[Block]:
    step = every(duration)
    per_image = GRID * GRID
    blocks: list[Block] = []
    with tempfile.TemporaryDirectory() as tmp:
        report("Taking frames from the whole video")
        shots = frames(video, step, Path(tmp))
        groups = [shots[i:i + per_image] for i in range(0, len(shots), per_image)]
        images = [grid([p for _, p in g], Path(tmp) / f"grid{i:04d}.jpg") for i, g in enumerate(groups)]
        for b in range(0, len(images), IMAGES_PER_CALL):
            batch = images[b:b + IMAGES_PER_CALL]
            report(f"Watching the video: {min(100, round(100 * (b + len(batch)) / len(images)))}%")
            system = render(PROMPTS, "sweep", game=game, count=len(batch), every=round(step),
                            span=round(step * per_image))
            seen = chat_json(system, "Scan the images now.", _Scan, temperature=0.2, images=batch).images
            for i, image in enumerate(batch):
                g = groups[b + i]
                s = seen[i] if i < len(seen) else _Seen(what="(not seen)", events=["other"], intensity=1)
                blocks.append(Block(start=g[0][0], end=g[-1][0] + step, what=s.what, events=list(s.events),
                                    intensity=s.intensity))
    return blocks


def per_second(blocks: list[Block], seconds: int) -> np.ndarray:
    """0-1 per second: the block's intensity, a bit more for hot events, much less for dull ones."""
    values = np.zeros(seconds)
    for b in blocks:
        v = b.intensity / 10
        if HOT & set(b.events):
            v = min(1.0, v + 0.1)
        elif DULL & set(b.events):
            v *= 0.5
        values[int(b.start):int(np.ceil(b.end))] = np.maximum(values[int(b.start):int(np.ceil(b.end))], v)
    return values


def at(blocks: list[Block], start: float, end: float) -> list[Block]:
    """The blocks overlapping a part of the video."""
    return [b for b in blocks if b.start < end and b.end > start]


def load(folder: Path) -> list[Block] | None:
    path = folder / "sweep.json"
    return [Block.model_validate(b) for b in json.loads(path.read_text())] if path.exists() else None


def save(folder: Path, blocks: list[Block]) -> None:
    (folder / "sweep.json").write_text(json.dumps([b.model_dump() for b in blocks], indent=1))
