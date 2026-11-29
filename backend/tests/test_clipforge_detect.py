"""ClipForge detection: reactions, the vision scan's per-second level, and how candidates are picked."""
import numpy as np
from PIL import Image

from app.modules.clipforge.pipeline import detect, signals, sweep


def test_reactions_count_strong_words_only():
    words = [{"text": "Oh", "start": 1.2}, {"text": "WTF!", "start": 3.5}, {"text": "hahaha", "start": 3.9},
             {"text": "what", "start": 5.0}, {"text": "walk", "start": 6.0}]
    assert list(signals.reactions(words, 8)) == [0, 0, 0, 2.5, 0, 0, 0, 0]  # wtf + "!" + laugh; "what" is no reaction


def test_vision_level_favours_hot_events_and_damps_dull_ones():
    blocks = [sweep.Block(start=0, end=4, what="", events=["car_crash"], intensity=8),
              sweep.Block(start=4, end=8, what="", events=["walking"], intensity=8),
              sweep.Block(start=8, end=10, what="", events=["driving"], intensity=5)]
    v = sweep.per_second(blocks, 10)
    assert (round(v[0], 2), round(v[5], 2), round(v[9], 2)) == (0.9, 0.4, 0.5)
    assert [b.what for b in sweep.at(blocks, 3, 5)] == ["", ""] and len(sweep.at(blocks, 9, 20)) == 1


def test_a_grid_puts_four_frames_in_reading_order(tmp_path):
    paths = []
    for i, color in enumerate(["red", "green", "blue", "white"]):
        paths.append(tmp_path / f"{i}.jpg")
        Image.new("RGB", (40, 20), color).save(paths[-1])
    sheet = Image.open(sweep.grid(paths, tmp_path / "g.jpg"))
    assert sheet.size == (80, 40)
    r, g, b = sheet.getpixel((60, 30))  # bottom right = the 4th frame (white)
    assert min(r, g, b) > 200


def test_peaks_are_one_per_moment_and_the_signals_the_video_lacks_are_left_out():
    score = np.zeros(300)
    score[[50, 60, 200]] = [1.0, 0.9, 0.8]  # 60 is the same moment as 50
    picked = detect.pick_windows(score, {"vision": score})
    assert [c.peak for c in picked] == [50, 200]
    assert (picked[0].start, picked[0].end) == (25, 70)
    combined = detect.combine({"vision": np.ones(20), "chat": np.zeros(20)})  # only these two: re-weighted
    assert round(float(combined[10]), 2) == round(0.45 / 0.55, 2)
