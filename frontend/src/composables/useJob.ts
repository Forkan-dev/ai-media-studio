import { computed, type Ref } from 'vue'
import type { JobPage } from '@/api'
import { isWorking, usePolledPage } from './usePolledPage'

/** The job screen data; polls while the job is queued or working (a stage, or one image / voice line). */
export function useJob(id: Ref<number>) {
  return usePolledPage<JobPage>(
    computed(() => `/studio/jobs/${id.value}`),
    (p) => isWorking(p.job.status),
  )
}
