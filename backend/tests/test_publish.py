"""Publish: a finished video's working files are deleted; the video, thumbnail and texts stay."""
from pathlib import Path

import pytest

from app.core.errors import InvalidStateError
from app.modules.studio.services.artifact_service import JobArtifactService


def finished(jobs, brand):
    job = jobs.create(brand, "test topic")
    jobs.run(jobs.next_job().id)
    jobs.advance(job.id, auto=True)
    return jobs.run(jobs.next_job().id)


def test_publish_deletes_working_files_only(jobs, brand):
    job = finished(jobs, brand)
    folder = Path(job.folder)
    deleted = ["scene_01.png", "scene_01.wav", "thumbnail_raw.png"]
    kept = ["final.mp4", "thumbnail.png", "script.txt", "storyboard.json"]
    for name in deleted + kept:
        (folder / name).write_text("x")

    JobArtifactService(jobs).publish(job.id)

    assert not any((folder / n).exists() for n in deleted)
    assert all((folder / n).exists() for n in kept)


def test_publish_only_when_finished(jobs, brand):
    job = jobs.create(brand, "test topic")
    with pytest.raises(InvalidStateError):
        JobArtifactService(jobs).publish(job.id)
