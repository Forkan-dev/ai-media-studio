<script setup lang="ts">
/** One ClipForge source: its steps (prepare -> detect -> rank) and the rank gate where clips are picked. */
import { computed, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { ArrowLeft, ExternalLink, RotateCcw } from 'lucide-vue-next'
import BaseButton from '@/components/BaseButton.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import ClipList from '@/components/clipforge/ClipList.vue'
import MomentsGate from '@/components/clipforge/MomentsGate.vue'
import FailedPanel from '@/components/pipeline/FailedPanel.vue'
import GateActions from '@/components/pipeline/GateActions.vue'
import ProgressLog from '@/components/pipeline/ProgressLog.vue'
import StepBar from '@/components/pipeline/StepBar.vue'
import { api, type SourcePage } from '@/api'
import { isWorking, usePolledPage } from '@/composables/usePolledPage'
import { length } from '@/format'

const route = useRoute()
const id = computed(() => Number(route.params.id))
const { page, error, load } = usePolledPage<SourcePage>(
  computed(() => `/clipforge/sources/${id.value}`),
  (p) => isWorking(p.source.status) || p.clips.some((c) => isWorking(c.status)),
)
const source = computed(() => page.value?.source)

/** A past step being viewed (null = the current one); it can be run again from there. */
const viewing = ref<string | null>(null)
const shown = computed(() => viewing.value ?? source.value?.stage ?? '')

const acting = ref(false)
const actionError = ref('')
async function act(fn: () => Promise<unknown>) {
  acting.value = true
  actionError.value = ''
  try {
    await fn()
    await load()
  } catch (e) {
    actionError.value = (e as Error).message
  } finally {
    acting.value = false
  }
}
const base = computed(() => `/clipforge/sources/${id.value}`)
const approve = () => act(() => api.post(`${base.value}/approve`))
const redo = () => act(() => api.post(`${base.value}/redo`))
const reopen = (stage: string) =>
  act(async () => {
    await api.post(`${base.value}/reopen/${stage}`)
    viewing.value = null
  })
/** picks save on every tick (no save button) */
const savePicks = (ids: number[]) => act(() => api.put(`${base.value}/picks`, { ids }))
const saveCut = (moment: number, start: number, end: number) =>
  act(() => api.put(`${base.value}/moments/${moment}`, { start, end }))
</script>

<template>
  <p v-if="error && !page" class="text-sm text-bad">{{ error }}</p>

  <div v-if="page && source">
    <header class="mb-6 flex flex-wrap items-center justify-between gap-4">
      <div class="flex min-w-0 items-center gap-3">
        <RouterLink
          to="/clipforge"
          class="grid size-8 shrink-0 place-items-center rounded-lg text-muted hover:bg-surface hover:text-fg"
        >
          <ArrowLeft class="size-4" />
        </RouterLink>
        <div class="min-w-0">
          <h2 class="truncate text-lg font-semibold tracking-tight">{{ source.title || 'New source' }}</h2>
          <p class="flex items-center gap-1 text-xs text-muted">
            <span v-if="source.channel">{{ source.channel }} ·</span>
            <span v-if="source.duration">{{ length(source.duration) }} ·</span>
            <a
              v-if="source.url"
              :href="source.url"
              target="_blank"
              rel="noopener"
              class="inline-flex items-center gap-1 hover:text-fg"
            >
              YouTube <ExternalLink class="size-3" />
            </a>
            <span v-else class="truncate">{{ source.file }}</span>
          </p>
        </div>
      </div>
      <StatusBadge :status="source.status" />
    </header>

    <StepBar
      :stages="page.stages"
      :job="source"
      :shown="shown"
      class="mb-6"
      @select="(s) => (viewing = s === source!.stage && source!.status !== 'done' ? null : s)"
    />
    <p v-if="actionError" class="mb-5 text-sm whitespace-pre-line text-bad">{{ actionError }}</p>

    <!-- a past step: run it again from there -->
    <div
      v-if="viewing"
      class="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface py-2 pr-2 pl-4"
    >
      <p class="text-sm text-muted">
        <span class="text-fg capitalize">{{ viewing }}</span> · reopening it makes the steps after it again
      </p>
      <div class="flex gap-2">
        <BaseButton variant="ghost" @click="viewing = null">Back</BaseButton>
        <BaseButton :disabled="isWorking(source.status)" :loading="acting" @click="reopen(viewing!)">
          <RotateCcw class="size-4" />Reopen
        </BaseButton>
      </div>
    </div>

    <ProgressLog v-else-if="isWorking(source.status)" :lines="source.progress" />
    <FailedPanel v-else-if="source.status === 'failed'" :error="source.error" :busy="acting" @retry="redo" />

    <template v-else>
      <ClipList v-if="page.clips.length" :clips="page.clips" class="mb-5" />
      <MomentsGate
        :moments="page.moments"
        :video="page.video"
        :duration="source.duration"
        :readonly="source.status === 'done'"
        @picks="savePicks"
        @cut="saveCut"
      />
      <GateActions
        v-if="source.status === 'waiting'"
        :busy="acting"
        redo-label="Rank again"
        :run-to-end="false"
        @redo="redo"
        @approve="approve"
      />
    </template>
  </div>
</template>
