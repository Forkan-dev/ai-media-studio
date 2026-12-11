<script setup lang="ts">
/** Move a moment's start / end anywhere in the source video: nudge by seconds, type the exact time,
 *  or set it to where the player is. */
import { computed, ref, watch } from 'vue'
import { Crosshair, Minus, Plus } from 'lucide-vue-next'
import type { Removal } from '@/api'
import { kept, merged, MAX_SECONDS, MIN_SECONDS, total } from '@/cut'
import { clock } from '@/format'

const props = withDefaults(
  defineProps<{
    start: number
    end: number
    duration: number
    removals?: Removal[]
    now: () => number
    disabled?: boolean
    allowLong?: boolean // the cut may run past 3 minutes: parts are removed from it later
  }>(),
  { removals: () => [], disabled: false, allowLong: false },
)
const emit = defineEmits<{ change: [start: number, end: number] }>()

/** the Short's length: the cut without its removed parts */
const shortLength = (start: number, end: number) =>
  total(kept(merged(props.removals, start, end), start, end))
const length = computed(() => shortLength(props.start, props.end))

/** The cut if it stays valid (inside the video, 5 s up), else null; the 3 min Short limit applies once
 *  parts are removed (unless the cut itself is the Short). */
function valid(start: number, end: number): [number, number] | null {
  start = Math.max(0, Math.round(start * 10) / 10)
  end = Math.min(props.duration || Infinity, Math.round(end * 10) / 10)
  const len = shortLength(start, end)
  if (len < MIN_SECONDS) return null
  return props.allowLong || len <= MAX_SECONDS ? [start, end] : null
}
const startTo = (t: number) => valid(t, props.end)
const endTo = (t: number) => valid(props.start, t)
function apply(cut: [number, number] | null) {
  if (cut && !props.disabled) emit('change', ...cut)
}

const edges = computed(() => [
  { label: 'Start' as const, value: props.start, to: startTo },
  { label: 'End' as const, value: props.end, to: endTo },
])

// ---------- the times, editable: m:ss, h:mm:ss or plain seconds ----------
type Edge = 'Start' | 'End'
/** "15:10" / "1:02:05.5" / "910" -> seconds, or null if it is not a time. */
function seconds(text: string): number | null {
  const parts = text.trim().split(':')
  if (!text.trim() || parts.length > 3) return null
  let n = 0
  for (const part of parts) {
    if (!/^\d+(\.\d+)?$/.test(part.trim())) return null
    n = n * 60 + Number(part)
  }
  return Number.isFinite(n) ? n : null
}

const edgeValue = (edge: Edge) => (edge === 'Start' ? props.start : props.end)
/** A time for the field: with a tenth when the cut is not on a whole second. */
const show = (t: number) => {
  const r = Math.round(t * 10) / 10
  const whole = Math.floor(r)
  return Number.isInteger(r) ? clock(r) : `${clock(whole)}.${Math.round((r - whole) * 10)}`
}
const drafts = ref<Record<Edge, string>>({ Start: show(props.start), End: show(props.end) })
const editing = ref<Edge | null>(null)
const invalid = ref<Edge | null>(null)
let invalidTimer: ReturnType<typeof setTimeout> | undefined

// the cut can change from elsewhere (a nudge, a drag): show the saved time, unless it is being typed
watch(
  () => [props.start, props.end] as const,
  ([start, end]) => {
    if (editing.value !== 'Start') drafts.value.Start = show(start)
    if (editing.value !== 'End') drafts.value.End = show(end)
  },
)

function commit(edge: Edge) {
  editing.value = null
  clearTimeout(invalidTimer)
  if (props.disabled) {
    drafts.value[edge] = show(edgeValue(edge))
    return
  }
  const t = seconds(drafts.value[edge])
  const cut = t === null ? null : edge === 'Start' ? startTo(t) : endTo(t)
  if (!cut) {
    drafts.value[edge] = show(edgeValue(edge)) // not a time, or would break the cut's length
    invalid.value = edge
    invalidTimer = setTimeout(() => (invalid.value = null), 1500)
    return
  }
  if (cut[0] !== props.start || cut[1] !== props.end) apply(cut) // a blur with no change does nothing
  drafts.value[edge] = show(edge === 'Start' ? cut[0] : cut[1])
  invalid.value = null
}

function begin(edge: Edge, event: FocusEvent) {
  editing.value = edge
  invalid.value = null
  const input = event.target as HTMLInputElement
  requestAnimationFrame(() => input.select()) // type over the whole time
}

function cancel(edge: Edge, event: KeyboardEvent) {
  drafts.value[edge] = show(edgeValue(edge))
  ;(event.target as HTMLInputElement).blur()
}

function bump(edge: Edge, by: number) {
  const cut = edge === 'Start' ? startTo(edgeValue(edge) + by) : endTo(edgeValue(edge) + by)
  apply(cut)
  drafts.value[edge] = show(cut ? (edge === 'Start' ? cut[0] : cut[1]) : edgeValue(edge))
  invalid.value = null
}
</script>

<template>
  <div class="space-y-2 rounded-lg border border-line bg-bg/40 p-3">
    <div v-for="e in edges" :key="e.label" class="flex items-center gap-2">
      <span class="w-10 text-xs text-muted">{{ e.label }}</span>
      <div class="flex items-center rounded-lg bg-raised">
        <button
          v-for="step in [-5, -1]"
          :key="step"
          class="nudge"
          :disabled="disabled || !e.to(e.value + step)"
          :title="`${step} s`"
          @click="apply(e.to(e.value + step))"
        >
          <Minus v-if="step === -1" class="size-3" /><span v-else>−5</span>
        </button>
        <input
          :value="drafts[e.label]"
          type="text"
          class="time"
          :class="invalid === e.label && 'ring-1 ring-bad'"
          :disabled="disabled"
          :aria-label="`${e.label} time`"
          title="Type m:ss (e.g. 15:10), h:mm:ss or seconds"
          spellcheck="false"
          autocomplete="off"
          @input="drafts[e.label] = ($event.target as HTMLInputElement).value"
          @focus="begin(e.label, $event)"
          @blur="commit(e.label)"
          @keydown.enter.prevent="($event.target as HTMLInputElement).blur()"
          @keydown.esc.prevent="cancel(e.label, $event)"
          @keydown.up.prevent="bump(e.label, $event.shiftKey ? 5 : 1)"
          @keydown.down.prevent="bump(e.label, $event.shiftKey ? -5 : -1)"
        />
        <button
          v-for="step in [1, 5]"
          :key="step"
          class="nudge"
          :disabled="disabled || !e.to(e.value + step)"
          :title="`+${step} s`"
          @click="apply(e.to(e.value + step))"
        >
          <Plus v-if="step === 1" class="size-3" /><span v-else>+5</span>
        </button>
      </div>
      <button
        class="nudge ml-auto gap-1.5 rounded-lg px-2.5"
        :disabled="disabled || !e.to(now())"
        title="Set to the player's position"
        @click="apply(e.to(now()))"
      >
        <Crosshair class="size-3.5" />Here
      </button>
    </div>
    <p class="flex flex-wrap justify-between gap-x-3 text-xs text-muted">
      <span>Click a time to type it (m:ss) · ↑↓ 1s</span>
      <span v-if="length > MAX_SECONDS" class="text-warn">
        Short <span class="tabular-nums">{{ clock(length) }}</span> · remove parts to fit 3 min
      </span>
      <span v-else>
        Short <span class="tabular-nums text-fg">{{ clock(length) }}</span> · 5s to 3 min
      </span>
    </p>
  </div>
</template>

<style scoped>
@reference '../../assets/main.css';

.nudge {
  @apply flex h-8 min-w-8 items-center justify-center text-xs text-muted transition hover:text-accent disabled:cursor-not-allowed disabled:opacity-30 disabled:hover:text-muted;
}

.time {
  @apply h-8 w-20 rounded-md bg-bg/50 px-1 text-center text-sm tabular-nums text-fg outline-none transition hover:bg-bg/70 focus:bg-bg focus:ring-2 focus:ring-accent/40 disabled:cursor-not-allowed;
}
</style>
