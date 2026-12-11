import os
from pathlib import Path

from app.core.worker_launcher import code_stamp


def test_the_worker_sees_a_code_change_but_ignores_other_files(tmp_path: Path):
    first = tmp_path / "first.py"
    first.write_text("")
    stamp = code_stamp(tmp_path)
    assert stamp == first.stat().st_mtime

    (tmp_path / "notes.md").write_text("")
    assert code_stamp(tmp_path) == stamp  # prompts and docs are read when used, not imported

    changed = tmp_path / "second.py"
    changed.write_text("")
    os.utime(changed, (stamp + 5, stamp + 5))
    assert code_stamp(tmp_path) == stamp + 5
