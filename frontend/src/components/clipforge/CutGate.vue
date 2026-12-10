<script setup lang="ts">
/** Cut gate: watch the cut; change the title (or ✨ the AI watches the cut and titles it again);
 *  move start / end, also beyond the AI's cut; remove parts from the middle (the preview is made again). */
import { computed, onUnmounted, ref, watch } from 'vue'
import { Sparkles } from 'lucide-vue-next'
import BaseCard from '@/components/BaseCard.vue'
import CutEditor from '@/components/clipforge/CutEditor.vue'
import FrameEditor from '@/components/clipforge/FrameEditor.vue'
import RemoveEditor from '@/components/clipforge/RemoveEditor.vue'
import type { Clip, Frame, Removal } from '@/api'
import { kept, merged, toOutput, toSource } from '@/cut'

const props = defineProps<{
  clip: Clip
  preview: string | null
  wide: string | null // the cut, wide: the frame editor draws on it
  whatHappens: string
  duration: number // of the source video
  pending: string | null // the queued action (recut / retitle)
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
const removed = computed(() => merged(props.clip.removals, props.clip.start, props.clip.end))
const keep = computed(() => kept(removed.value, props.clip.start, props.clip.end))
const now = () => toSource(keep.value, player.value?.currentTime ?? 0)
const at = ref(props.clip.start) // the player's position, source seconds
const track = () => (at.value = now())
function seek(t: number) {
  if (player.value) player.value.currentTime = toOutput(keep.value, t)
  at.value = t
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
</script>

<template>
  <div class="grid items-start gap-5 lg:grid-cols-[auto_minmax(0,1fr)]">
    <BaseCard>
      <div class="relative">
        <video
          v-if="preview"
          ref="player"
          :src="preview"
          controls
          class="h-[34rem] rounded-lg bg-black"
          :class="working && 'opacity-40'"
          @timeupdate="track"
          @seeked="track"
          @loadedmetadata="track"
        />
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

      <BaseCard v-if="!readonly" title="Cut">
        <CutEditor
          :start="cut.start"
          :end="cut.end"
          :duration="duration"
          :removals="clip.removals"
          :now="now"
          :disabled="working"
          @change="changeCut"
        />
      </BaseCard>

      <BaseCard v-if="!readonly" title="Remove a part">
        <RemoveEditor
          :start="clip.start"
          :end="clip.end"
          :removals="clip.removals"
          :at="at"
          :disabled="pending !== null"
          @seek="seek"
          @save="(r) => emit('removals', r)"
        />
      </BaseCard>

      <BaseCard v-if="!readonly" title="Frame">
        <FrameEditor
          :frames="clip.frames"
          :start="clip.start"
          :end="clip.end"
          :wide="wide"
          :removed="removed"
          :pending="working"
          :disabled="pending !== null"
          @save="(f) => emit('frames', f)"
        />
      </BaseCard>
    </div>
  </div>
</template>
