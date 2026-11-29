import { onUnmounted, ref, watch, type Ref } from 'vue'
import { api } from '@/api'

const POLL_MS = 3000

/** A screen's data from one GET; loads again every few seconds while `busy(page)` (work is running). */
export function usePolledPage<T>(path: Ref<string>, busy: (page: T) => boolean) {
  const page = ref<T>()
  const error = ref('')
  let timer: ReturnType<typeof setTimeout> | undefined

  async function load() {
    clearTimeout(timer)
    try {
      page.value = await api.get<T>(path.value)
      error.value = ''
    } catch (e) {
      error.value = (e as Error).message
    }
    if (page.value && busy(page.value as T)) timer = setTimeout(load, POLL_MS)
  }

  watch(path, load, { immediate: true })
  onUnmounted(() => clearTimeout(timer))

  return { page: page as Ref<T | undefined>, error, load }
}

/** queued or running: the worker is on it */
export const isWorking = (status: string) => status === 'queued' || status === 'running'
