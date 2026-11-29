"""Download progress: whole percents per part, shown on one line that updates in place."""
from app.core.clients.youtube import _hook


def test_hook_reports_each_whole_percent_once_per_part():
    seen = []
    hook = _hook(seen.append)
    video, audio = {"vcodec": "avc1", "ext": "mp4"}, {"vcodec": "none", "ext": "m4a"}
    for done, info in [(10, video), (11, video), (50, video), (5, audio), (None, video)]:
        hook({"status": "downloading" if done else "finished", "downloaded_bytes": done or 0,
              "total_bytes": 100, "info_dict": info})
    assert [(p.part, p.percent) for p in seen] == [("video", 10), ("video", 11), ("video", 50), ("audio", 5)]
    hook({"status": "downloading", "downloaded_bytes": 50.4, "total_bytes": 100, "info_dict": video})
    assert len(seen) == 4  # same whole percent: not reported again
