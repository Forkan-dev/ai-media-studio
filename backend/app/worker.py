"""Worker: runs queued work one item at a time, separate from the API (restarting the API never stops it).
It serves every module's pipeline (Studio video jobs, ClipForge sources and clips), oldest-first per pipeline.

uv run python -m app.worker    (or nothing: the API starts it when work is queued)
"""
import logging
import time

from app.core.pipeline import PipelineService
from app.core.worker_launcher import beat, code_stamp, hold_lock, restart
from app.modules.clipforge.dependencies import clip_service, source_service
from app.modules.studio.dependencies import job_service

POLL_SECONDS = 2
log = logging.getLogger("worker")


def pipelines() -> list[PipelineService]:
    """Every module's pipeline the worker runs."""
    return [job_service(), source_service(), clip_service()]


def run_next(services: list[PipelineService]) -> bool:
    """Run one queued item of the first pipeline that has one. False: nothing to do."""
    for service in services:
        item = service.next_job()
        if item is None:
            continue
        log.info("%s %s: %s", service.kind, item.id, item.stage)
        try:
            service.run(item.id)
        except Exception:  # saved on the item by run(); keep the worker alive for the next one
            log.exception("%s %s failed", service.kind, item.id)
        return True
    return False


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    lock = hold_lock()  # kept open for the worker's life
    if lock is None:
        log.info("another worker is already running")
        return
    services = pipelines()
    for service in services:
        if interrupted := service.recover_interrupted():
            log.warning("%ss cut off by the last stop, marked failed (retry them): %s", service.kind, interrupted)
    stamp = code_stamp()
    log.info("worker ready")
    while True:
        beat()
        if (now := code_stamp()) != stamp:  # a code change between items: reload instead of running stale code
            log.info("code changed, restarting the worker")
            restart(lock)  # does not return
        if not run_next(services):
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
