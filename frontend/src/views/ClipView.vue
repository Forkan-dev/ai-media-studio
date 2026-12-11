<script setup lang="ts">
/** One clip: analyze -> cut -> audio -> commentary -> render, a gate after each (except analyze). */
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { AlertTriangle, ArrowLeft, Download, RotateCcw } from 'lucide-vue-next'
import BaseButton from '@/components/BaseButton.vue'
import BaseCard from '@/components/BaseCard.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import AudioGate from '@/components/clipforge/AudioGate.vue'
import CommentaryGate from '@/components/clipforge/CommentaryGate.vue'
import CutGate from '@/components/clipforge/CutGate.vue'
import FailedPanel from '@/components/pipeline/FailedPanel.vue'
import GateActions from '@/components/pipeline/GateActions.vue'
import ProgressLog from '@/components/pipeline/ProgressLog.vue'
import StepBar from '@/components/pipeline/StepBar.vue'
import { api, type ClipPage, type Frame, type Removal, type Voices } from '@/api'
import { kept, MAX_SECONDS, merged, total } from '@/cut'
import { isWorking, usePolledPage } from '@/composables/usePolledPage'
import { clock } from '@/format'

const route = useRoute()
const id = computed(() => Number(route.params.id))
const { page, error, load } = usePolledPage<ClipPage>(
  computed(() => `/clipforge/clips/${id.value}`),
  (p) => isWorking(p.clip.status),
)
const clip = computed(() => page.value?.clip)
/** the Short's length: the cut without its removed parts */
const seconds = computed(() => {
  const c = clip.value
  return c ? total(kept(merged(c.removals, c.start, c.end), c.start, c.end)) : 0
})
/** the cut may run long while parts are removed; what goes on is 3 minutes at most */
const tooLong = computed(() => seconds.value > MAX_SECONDS)

/** A past step being viewed (null = the current one). */
const viewing = ref<string | null>(null)
const shown = computed(() => viewing.value ?? clip.value?.stage ?? '')
const past = computed(() => viewing.value !== null)
/** at a gate: waiting for the human, or redoing one thing there (a recut, a line) */
const atGate = computed(() => clip.value?.status === 'waiting' || !!clip.value?.action)
const pending = computed(() => clip.value?.action?.type ?? null)
const flags = computed(() => (clip.value ? (clip.value.flags[clip.value.stage] ?? []) : []))
const acting = ref(false)
const cutDirty = ref(false) // a cut nudge not saved yet: do not approve before it is
const busy = computed(() => acting.value || !!clip.value?.action || cutDirty.value)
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
const base = computed(() => `/clipforge/clips/${id.value}`)
const approve = (auto: boolean) => act(() => api.post(`${base.value}/approve?auto=${auto}`))
/** the commentary line count chosen in the card: used when the step is written again */
const scriptLines = ref(8)
watch(
  () => clip.value?.commentary_lines,
  (n) => {
    if (n != null) scriptLines.value = n
  },
  { immediate: true },
)
const redo = (notes = '') =>
  act(() =>
    api.post(`${base.value}/redo`, {
      notes,
      lines: shown.value === 'commentary' ? scriptLines.value : null,
    }),
  )
const reopen = (stage: string) =>
  act(async () => {
    await api.post(`${base.value}/reopen/${stage}`)
    viewing.value = null
  })
const saveTitle = (title: string) => act(() => api.put(`${base.value}/cut`, { title }))
const saveCut = (start: number, end: number) =>
  act(() => api.put(`${base.value}/cut`, { start, end }))
const saveFrames = (frames: Frame[]) => act(() => api.put(`${base.value}/frames`, { frames }))
const saveRemovals = (removals: Removal[]) =>
  act(() => api.put(`${base.value}/removals`, { removals }))
const retitle = () => act(() => api.post(`${base.value}/title`))
const mix = (voices: Voices, game_volume: number) =>
  act(() => api.put(`${base.value}/mix`, { voices, game_volume }))
const rerecord = (line: number, text: string, emotion?: string) =>
  act(() => api.post(`${base.value}/lines/${line}`, { text, emotion }))

const redoLabels: Record<string, string> = {
  cut: 'Cut again',
  audio: 'Separate again',
  commentary: 'Write again',
  render: 'Render again',
}

const copied = ref(false)
async function copyTitle() {
  await navigator.clipboard.writeText(clip.value!.title)
  copied.value = true
  setTimeout(() => (copied.value = false), 1500)
}
</script>

<template>
  <p v-if="error && !page" class="text-sm text-bad">{{ error }}</p>

  <div v-if="page && clip">
    <header class="mb-6 flex flex-wrap items-center justify-between gap-4">
      <div class="flex min-w-0 items-center gap-3">
        <RouterLink
          :to="`/clipforge/${clip.source_id}`"
          class="grid size-8 shrink-0 place-items-center rounded-lg text-muted hover:bg-surface hover:text-fg"
        >
          <ArrowLeft class="size-4" />
        </RouterLink>
        <div class="min-w-0">
          <h2 class="truncate text-lg font-semibold tracking-tight">{{ clip.title }}</h2>
          <p class="truncate text-xs text-muted">
            {{ page.source.title }} · {{ clock(clip.start) }} · {{ Math.round(seconds) }}s
          </p>
        </div>
      </div>
      <StatusBadge :status="clip.status" />
    </header>

    <StepBar
      :stages="page.stages"
      :job="clip"
      :shown="shown"
      class="mb-6"
      @select="(s) => (viewing = s === clip!.stage && clip!.status !== 'done' ? null : s)"
    />

    <div v-if="flags.length && atGate && !past" class="mb-5 space-y-1">
      <p v-for="f in flags" :key="f" class="flex items-start gap-2 text-sm text-warn">
        <AlertTriangle class="mt-0.5 size-4 shrink-0" />{{ f }}
      </p>
    </div>
    <p v-if="actionError" class="mb-5 text-sm whitespace-pre-line text-bad">{{ actionError }}</p>

    <ProgressLog v-if="!past && !atGate && isWorking(clip.status)" :lines="clip.progress" />
    <FailedPanel
      v-else-if="!past && clip.status === 'failed'"
      :error="clip.error"
      :busy="acting"
      @retry="redo()"
    />

    <!-- finished: the Short -->
    <div
      v-else-if="!past && clip.status === 'done'"
      class="grid items-start gap-5 lg:grid-cols-[auto_minmax(0,1fr)]"
    >
      <BaseCard>
        <video v-if="page.video" :src="page.video" controls class="h-[36rem] rounded-lg bg-black" />
        <a
          v-if="page.video"
          :href="page.video"
          download
          class="mt-3 flex items-center justify-center gap-2 text-xs text-muted hover:text-fg"
        >
          <Download class="size-3.5" />Download
        </a>
      </BaseCard>
      <BaseCard title="Title">
        <template #actions>
          <BaseButton variant="ghost" @click="copyTitle">{{
            copied ? 'Copied' : 'Copy'
          }}</BaseButton>
        </template>
        <p class="text-sm">{{ clip.title }}</p>
      </BaseCard>
    </div>

    <!-- the current gate, or a past step (read-only, can be reopened) -->
    <template v-else>
      <div
        v-if="past"
        class="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface py-2 pr-2 pl-4"
      >
        <p class="text-sm text-muted">
          <span class="text-fg capitalize">{{ viewing }}</span> · reopening it makes the steps after
          it again
        </p>
        <div class="flex gap-2">
          <BaseButton variant="ghost" @click="viewing = null">Back</BaseButton>
          <BaseButton
            :disabled="isWorking(clip.status) || !!clip.action"
            :loading="acting"
            @click="reopen(viewing!)"
          >
            <RotateCcw class="size-4" />Reopen
          </BaseButton>
        </div>
      </div>

      <CutGate
        v-if="shown === 'cut' || shown === 'analyze'"
        :clip="clip"
        :preview="page.preview"
        :wide="page.wide"
        :source-video="page.source_video"
        :source-title="page.source.title"
        :what-happens="page.what_happens"
        :duration="page.source.duration"
        :pending="pending"
        :readonly="past"
        @title="saveTitle"
        @cut="saveCut"
        @dirty="cutDirty = $event"
        @retitle="retitle"
        @frames="saveFrames"
        @removals="saveRemovals"
      />
      <AudioGate
        v-else-if="shown === 'audio'"
        :clip="clip"
        :audio="page.audio"
        :mixing="pending === 'remix'"
        :readonly="past"
        @mix="mix"
      />
      <CommentaryGate
        v-else-if="shown === 'commentary'"
        v-model:count="scriptLines"
        :lines="page.lines"
        :pending="pending === 'rerecord' ? (clip.action?.line ?? null) : null"
        :readonly="past"
        @rerecord="rerecord"
      />
      <BaseCard v-else-if="shown === 'render' && page.video" title="Short">
        <video :src="page.video" controls class="mx-auto h-[36rem] rounded-lg bg-black" />
      </BaseCard>
      <p v-else class="py-16 text-center text-sm text-muted">No result to show for this step</p>

      <p
        v-if="!past && shown === 'cut' && tooLong"
        class="mt-4 flex items-start gap-2 rounded-lg border border-warn/25 bg-warn/10 px-3 py-2 text-sm text-warn"
      >
        <AlertTriangle class="mt-0.5 size-4 shrink-0" />
        <span>
          The Short is {{ clock(seconds) }}. Remove parts in the Cut card to make it 3 min or less
          before approving.
        </span>
      </p>

      <GateActions
        v-if="!past"
        :busy="busy"
        :blocked="shown === 'cut' && tooLong"
        :notes="clip.stage === 'commentary' ? '' : null"
        :redo-label="redoLabels[clip.stage] ?? 'Redo'"
        @redo="redo"
        @approve="approve"
      />
    </template>
  </div>
</template>
