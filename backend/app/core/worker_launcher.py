"""Starts the worker process when work is queued and it is not running, so nobody has to start it by hand.
The worker writes a heartbeat file; a lock file makes sure only one worker ever runs."""
import fcntl
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import IO

from app.core.config import ROOT, settings

APP = Path(__file__).resolve().parents[1]  # backend/app: the code the worker imports
HEARTBEAT = settings.storage_dir / "worker.heartbeat"
LOCK = settings.storage_dir / "worker.lock"
LOG = settings.storage_dir / "logs" / "worker.log"
ALIVE_SECONDS = 10  # the worker beats every ~2 s


def is_alive() -> bool:
    return HEARTBEAT.exists() and time.time() - HEARTBEAT.stat().st_mtime < ALIVE_SECONDS


def beat() -> None:
    """Called by the worker on every loop."""
    HEARTBEAT.touch()


def ensure_running() -> None:
    """Start the worker in the background if it is not alive (a second one would exit on the lock)."""
    if is_alive():
        return
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a") as log:
        subprocess.Popen([sys.executable, "-m", "app.worker"], cwd=ROOT / "backend", stdout=log, stderr=log,
                         stdin=subprocess.DEVNULL, start_new_session=True)  # keeps running if the API restarts
    HEARTBEAT.touch()  # counts as alive while it starts, so the next requests do not start more


def hold_lock() -> IO | None:
    """Worker: an exclusive lock for its whole life. None if another worker already runs."""
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    handle = LOCK.open("w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle


def code_stamp(root: Path = APP) -> float:
    """The newest Python file. A change since startup means this worker runs old code (the API reloads itself,
    the worker does not)."""
    return max((p.stat().st_mtime for p in root.rglob("*.py")), default=0.0)


def restart(lock: IO) -> None:
    """Replace this process with a fresh worker, between two items, so changed code is loaded. Does not return."""
    beat()  # a launcher must not start a second worker during the hand-over
    lock.close()  # exec does not keep the lock; the new process takes it again
    os.execv(sys.executable, [sys.executable, "-m", "app.worker"])
