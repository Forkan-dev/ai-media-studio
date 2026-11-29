"""Video jobs: make one video step by step (the step engine is app.core.pipeline).
This class only says what a video's steps are, what they get, and what happens when it is done."""
import json
from collections.abc import Callable
from pathlib import Path

from app.core.pipeline import PipelineService
from app.core.progress import Report
from app.modules.studio.brand import Brand
from app.modules.studio.models import Job, JobStatus
from app.modules.studio.pipeline.produce import cleanup, video_folder
from app.modules.studio.repositories import JobRepository
from app.modules.studio.services.stages import Stage, StageContext
from app.modules.studio.services.topic_service import TopicService


class JobService(PipelineService[Job, StageContext]):
    kind = "job"

    def __init__(self, jobs: JobRepository, topics: TopicService, stages_for: Callable[[Brand], list[Stage]],
                 brand: Callable[[str], Brand], wake: Callable[[], None] = lambda: None):
        """`stages_for(brand)`: the brand's steps in order (fiction brands have no research step).
        `brand(slug)`: looks up a brand's config."""
        super().__init__(jobs, wake)
        self._jobs = jobs
        self._topics = topics
        self._stages_for = stages_for
        self._brand = brand

    # ---------- the pipeline hooks ----------

    def stages(self, job: Job) -> list[Stage]:
        return self._stages_for(self.brand_of(job))

    def context(self, job: Job, report: Report) -> StageContext:
        return StageContext(self.brand_of(job), job.topic, job.style, Path(job.folder), report)

    def on_finish(self, job: Job) -> None:
        """Delete temp files, write the summary into the folder."""
        out = Path(job.folder)
        cleanup(out)
        has_flags = any(job.flags.values())
        (out / "review.json").write_text(json.dumps(
            {"status": "needs_attention" if has_flags else "ready_for_review", "flags": job.flags}, indent=1))

    # ---------- video jobs ----------

    def list_jobs(self, brand: str | None = None) -> list[Job]:
        return self._jobs.find(brand)

    def brand_of(self, job: Job) -> Brand:
        return self._brand(job.brand)

    def create(self, brand: Brand, topic: str, style: str | None = None, auto: bool = False) -> Job:
        style = style or brand.images.default_style
        brand.images.style(style)  # fails early on an unknown style
        folder = video_folder(brand, topic, style)
        folder.mkdir(parents=True, exist_ok=True)
        self._topics.mark_used(brand, topic)
        job = self._jobs.save(Job(brand=brand.slug, topic=topic, style=style, folder=str(folder),
                                  stage=self._stages_for(brand)[0].name, status=JobStatus.QUEUED, auto=auto))
        self._wake()
        return job
