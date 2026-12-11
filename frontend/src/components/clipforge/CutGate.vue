<script setup lang="ts">
/** Cut gate: watch the cut; change the title (or ✨ the AI watches the cut and titles it again);
 *  move start / end on the whole video; remove parts from the middle (the preview is made again);
 *  and pick what the vertical Short shows, part by part. */
import { computed, onUnmounted, ref, watch } from 'vue'
import { Crop, Scissors, Slice, Sparkles } from 'lucide-vue-next'
import BaseCard from '@/components/BaseCard.vue'
import CutEditor from '@/components/clipforge/CutEditor.vue'
import FrameEditor from '@/components/clipforge/FrameEditor.vue'
import RemoveEditor from '@/components/clipforge/RemoveEditor.vue'
import WholeVideo from '@/components/clipforge/WholeVideo.vue'
import type { Clip, Frame, Removal } from '@/api'
import { kept, merged, total, toOutput, toSource } from '@/cut'

const props = defineProps<{
  clip: Clip
  preview: string | null
  wide: string | null // the cut, wide: the frame editor draws on it
  sourceVideo: string | null // the whole source video: where the cut is picked
  sourceTitle: string
  whatHappens: string
  duration: number // of the source video
  pending: string | null // the queued action (recut / reframe)
  readonly?: boolean
}>()
const emit = defineEmits<{
  title: [title: string]
  cut: [start: number, end: number]
  dirty: [dirty: boolean]
  retitle: []
  frames: [frames: Frame[]]
  removals: [removals: Removal[]]
}>()

/** the preview plays the kept parts joined: its time is mapped to / from the source's time */
const player = ref<HTMLVideoElement>()
const whole = ref<InstanceType<typeof WholeVideo>>()
const removed = computed(() => merged(props.clip.removals, props.clip.start, props.clip.end))
const keep = computed(() => kept(removed.value, props.clip.start, props.clip.end))
const cutSeconds = computed(() => total(keep.value))
const now = () => toSource(keep.value, player.value?.currentTime ?? 0)
const at = ref(props.clip.start) // the player's position, source seconds
const track = () => (at.value = now())
function seek(t: number) {
  if (player.value) player.value.currentTime = toOutput(keep.value, t)
  at.value = t
}
function pausePreview() {
  player.value?.pause()
}
const working = computed(() => ['recut', 'reframe', 'trim'].includes(props.pending ?? ''))
const title = ref(props.clip.title)
watch(
  () => props.clip.title,
  (t) => (title.value = t),
)
function saveTitle() {
  const t = title.value.trim()
  if (t && t !== props.clip.title) emit('title', t)
  else title.value = props.clip.title
}

/** the cut shown at once; saved (and the preview made again) after the nudging stops */
const cut = ref({ start: props.clip.start, end: props.clip.end })
const dirty = ref(false) // a cut change is waiting to be saved
let timer: ReturnType<typeof setTimeout> | undefined

function markDirty(value: boolean) {
  if (dirty.value === value) return
  dirty.value = value
  emit('dirty', value)
}

/** Send the draft cut. Held while a previous recut / trim / reframe is still running. */
function flush() {
  clearTimeout(timer)
  if (!dirty.value || props.pending) return
  markDirty(false)
  emit('cut', cut.value.start, cut.value.end)
}

function changeCut(start: number, end: number) {
  if (props.pending) return // a change is already being made; the editor is disabled then
  cut.value = { start, end }
  markDirty(true)
  clearTimeout(timer)
  timer = setTimeout(flush, 700)
}

// the server's cut is the truth once nothing is waiting to be saved
watch(
  () => [props.clip.start, props.clip.end],
  ([start, end]) => {
    if (!dirty.value) cut.value = { start: start!, end: end! }
    else if (start === cut.value.start && end === cut.value.end) markDirty(false) // saved
  },
)
// a change made just as a recut started: save it when that one finishes
watch(
  () => props.pending,
  (pending) => {
    if (!pending && dirty.value) {
      clearTimeout(timer)
      timer = setTimeout(flush, 200)
    }
  },
)
onUnmounted(() => {
  clearTimeout(timer)
  if (dirty.value) emit('dirty', false) // leaving the step drops an unsaved nudge
})

// ---------- one card for the edits, a tab each ----------
type Tool = 'cut' | 'remove' | 'frame'
const tool = ref<Tool>('cut')
const tools = [
  { id: 'cut', label: 'Cut', icon: Scissors, hint: 'Where the Short starts and ends.' },
  {
    id: 'remove',
    label: 'Remove a part',
    icon: Slice,
    hint: 'Cut a part out of the middle; the two sides join.',
  },
  {
    id: 'frame',
    label: 'Frame',
    icon: Crop,
    hint: 'What the vertical Short shows, moment by moment.',
  },
] as const
const activeTool = computed(() => tools.find((t) => t.id === tool.value)!)
watch(tool, (t) => {
  if (t === 'frame') pausePreview() // the frame editor has its own picture
})
</script>

<template>
  <div class="space-y-5">
    <WholeVideo
      v-if="!readonly"
      ref="whole"
      :video="sourceVideo"
      :source="sourceTitle"
      :duration="duration"
      :start="cut.start"
      :end="cut.end"
      :removals="clip.removals"
      :disabled="working"
      @change="changeCut"
      @play="pausePreview"
    />

    <div class="grid items-start gap-5 xl:grid-cols-[minmax(15rem,20rem)_minmax(0,1fr)]">
      <BaseCard class="xl:sticky xl:top-5" title="Preview">
        <template #actions>
          <span class="text-[11px] text-muted">9:16</span>
        </template>
        <div class="relative">
          <video
            v-if="preview"
            ref="player"
            :src="preview"
            controls
            class="mx-auto block w-full max-w-[18rem] rounded-lg bg-black"
            :class="working && 'opacity-40'"
            @timeupdate="track"
            @seeked="track"
            @loadedmetadata="track"
            @play="whole?.pause()"
          />
          <div
            v-else
            class="grid h-72 place-items-center rounded-lg bg-bg/40 text-center text-sm text-muted"
          >
            The preview is being made
          </div>
          <div v-if="working" class="absolute inset-0 grid place-items-center text-sm text-fg">
            <span
              class="flex items-center gap-2 rounded-full bg-surface/90 px-3 py-1.5 ring-1 ring-accent/30"
            >
              <span
                class="size-3.5 animate-spin rounded-full border-2 border-accent border-t-transparent"
              />
              {{ pending === 'reframe' ? 'Framing' : 'Cutting' }}
            </span>
          </div>
        </div>
        <p class="mt-3 text-center text-[11px] text-muted">
          The cut, vertical · {{ Math.round(cutSeconds) }}s
        </p>
      </BaseCard>

      <div class="space-y-5">
        <BaseCard title="Title">
          <template #actions>
            <span
              v-if="clip.category"
              class="rounded-full bg-accent/10 px-2.5 py-0.5 text-xs text-accent capitalize ring-1 ring-accent/20"
            >
              {{ clip.category }}
            </span>
          </template>
          <div class="flex gap-2">
            <input
              v-model="title"
              class="field"
              maxlength="120"
              :disabled="readonly || pending === 'retitle'"
              @blur="saveTitle"
              @keydown.enter="($event.target as HTMLInputElement).blur()"
            />
            <button
              v-if="!readonly"
              class="grid size-9 shrink-0 place-items-center rounded-lg bg-raised text-muted transition hover:text-accent disabled:opacity-50"
              title="AI: watch the cut and write a new title"
              :disabled="pending !== null"
              @click="emit('retitle')"
            >
              <span
                v-if="pending === 'retitle'"
                class="size-4 animate-spin rounded-full border-2 border-accent border-t-transparent"
              />
              <Sparkles v-else class="size-4" />
            </button>
          </div>
          <p v-if="whatHappens" class="mt-3 text-sm text-muted">{{ whatHappens }}</p>
        </BaseCard>

        <BaseCard v-if="!readonly">
          <!-- one card, a tab each: nothing to scroll past -->
          <div
            class="mb-3 grid grid-cols-3 gap-1 rounded-xl bg-bg/50 p-1 ring-1 ring-line/60"
            role="tablist"
          >
            <button
              v-for="t in tools"
              :key="t.id"
              role="tab"
              :aria-selected="tool === t.id"
              class="flex h-9 min-w-0 items-center justify-center gap-1.5 rounded-lg px-2 text-xs font-medium transition"
              :class="
                tool === t.id
                  ? 'bg-surface text-accent shadow-sm ring-1 ring-accent/20'
                  : 'text-muted hover:bg-surface/60 hover:text-fg'
              "
              @click="tool = t.id"
            >
              <component :is="t.icon" class="size-3.5 shrink-0" />
              <span class="truncate">{{ t.label }}</span>
            </button>
          </div>
          <p class="mb-4 text-xs text-muted">{{ activeTool.hint }}</p>

          <div>
            <KeepAlive>
              <CutEditor
                v-if="tool === 'cut'"
                :start="cut.start"
                :end="cut.end"
                :duration="duration"
                :removals="clip.removals"
                :now="now"
                :disabled="working"
                allow-long
                @change="changeCut"
              />

              <RemoveEditor
                v-else-if="tool === 'remove'"
                :start="clip.start"
                :end="clip.end"
                :removals="clip.removals"
                :at="at"
                :disabled="pending !== null"
                @seek="seek"
                @save="(r) => emit('removals', r)"
              />

              <FrameEditor
                v-else
                :frames="clip.frames"
                :start="clip.start"
                :end="clip.end"
                :wide="wide"
                :removed="removed"
                :pending="working"
                :disabled="pending !== null"
                @save="(f) => emit('frames', f)"
              />
            </KeepAlive>
          </div>
        </BaseCard>
      </div>
    </div>
  </div>
</template>
