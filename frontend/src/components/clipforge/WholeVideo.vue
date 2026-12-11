<script setup lang="ts">
/** The whole source video with the cut in context: watch anywhere in it, set the cut's edges at the player's
 *  position, or drag them on a timeline (a zoomed bar around the cut, with the whole video as a strip above). */
import { computed, ref } from 'vue'
import { ArrowLeftToLine, ArrowRightToLine, Pause, Play } from 'lucide-vue-next'
import BaseCard from '@/components/BaseCard.vue'
import type { Removal } from '@/api'
import { kept, MAX_SECONDS, merged, MIN_SECONDS, total } from '@/cut'
import { clock } from '@/format'

const props = withDefaults(
  defineProps<{
    video: string | null
    source: string // the source video's title
    duration: number
    start: number
    end: number
    removals?: Removal[]
    disabled?: boolean
  }>(),
  { removals: () => [], disabled: false },
)
const emit = defineEmits<{ change: [start: number, end: number]; play: [] }>()

const player = ref<HTMLVideoElement>()
const at = ref(props.start) // the source's position, in seconds
const cutPlaying = ref(false)

const round = (t: number) => Math.round(t * 10) / 10
const clamp01 = (n: number) => Math.min(1, Math.max(0, n))
const shortLength = (start: number, end: number) =>
  total(kept(merged(props.removals, start, end), start, end))
const cutSeconds = computed(() => shortLength(props.start, props.end))
const removed = computed(() => merged(props.removals, props.start, props.end))

/** The cut if it stays valid (inside the video, 5 s up), else null; a longer cut is fine while parts are
 *  removed from it, and the 3 min Short limit is checked before approving. */
function valid(start: number, end: number): [number, number] | null {
  start = Math.max(0, round(start))
  end = Math.min(props.duration || Infinity, round(end))
  return end > start && shortLength(start, end) >= MIN_SECONDS ? [start, end] : null
}

// ---------- the player ----------
function seek(t: number) {
  at.value = t
  if (player.value) player.value.currentTime = t
}
function playCut() {
  const v = player.value
  if (!v) return
  if (cutPlaying.value) return v.pause()
  v.currentTime = props.start
  cutPlaying.value = true
  emit('play')
  void v.play()
}
function onTime() {
  const v = player.value
  if (!v) return
  at.value = v.currentTime
  if (cutPlaying.value && v.currentTime >= props.end) {
    v.pause()
    cutPlaying.value = false
  }
}
/** Opens at the cut's first frame, so the picture shows where the Short starts. */
function onLoaded() {
  at.value = props.start
  if (player.value) player.value.currentTime = props.start
}
function onPlay() {
  emit('play')
}
function onPause() {
  cutPlaying.value = false
}
function pause() {
  player.value?.pause()
}
defineExpose({ pause })

// ---------- the timelines ----------
/** A window around the cut, so its edges can be grabbed (the whole video is the strip above). */
const room = computed(() => Math.max((props.end - props.start) * 0.8, 12))
const view = computed<[number, number]>(() => {
  const length = props.duration || props.end + room.value
  return [Math.max(0, props.start - room.value), Math.min(length, props.end + room.value)]
})
/** the bar's window, held still while an edge is dragged (so it does not slide under the pointer) */
const frozen = ref<[number, number] | null>(null)
const barView = computed(() => frozen.value ?? view.value)

const pctFull = (t: number) => `${clamp01(t / (props.duration || 1)) * 100}%`
const widthFull = (a: number, b: number) => `${clamp01((b - a) / (props.duration || 1)) * 100}%`
const pctBar = (t: number) =>
  `${clamp01((t - barView.value[0]) / (barView.value[1] - barView.value[0] || 1)) * 100}%`
const widthBar = (a: number, b: number) =>
  `${clamp01((b - a) / (barView.value[1] - barView.value[0] || 1)) * 100}%`

const bar = ref<HTMLElement>()
const overview = ref<HTMLElement>()
function timeAt(el: HTMLElement | undefined, from: number, to: number, x: number) {
  const r = el!.getBoundingClientRect()
  return from + clamp01((x - r.left) / r.width) * (to - from)
}
function clickBar(e: PointerEvent) {
  if (bar.value) seek(round(timeAt(bar.value, barView.value[0], barView.value[1], e.clientX)))
}
function clickOverview(e: PointerEvent) {
  if (overview.value) seek(round(timeAt(overview.value, 0, props.duration, e.clientX)))
}

function dragEdge(which: 'start' | 'end', e: PointerEvent) {
  if (props.disabled || !bar.value) return
  e.preventDefault()
  e.stopPropagation()
  const from = barView.value[0]
  const to = barView.value[1]
  frozen.value = barView.value
  player.value?.pause()
  const move = (m: PointerEvent) => {
    const t = round(timeAt(bar.value, from, to, m.clientX))
    const cut = which === 'start' ? valid(t, props.end) : valid(props.start, t)
    if (!cut) return
    seek(which === 'start' ? cut[0] : cut[1])
    emit('change', ...cut)
  }
  const up = () => {
    frozen.value = null
    window.removeEventListener('pointermove', move)
    window.removeEventListener('pointerup', up)
  }
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', up)
}

// ---------- set an edge to the player's position ----------
const canStartHere = computed(() => !!valid(at.value, props.end))
const canEndHere = computed(() => !!valid(props.start, at.value))
function setHere(which: 'start' | 'end') {
  const cut = which === 'start' ? valid(at.value, props.end) : valid(props.start, at.value)
  if (cut && !props.disabled) emit('change', ...cut)
}
</script>

<template>
  <BaseCard title="Whole video">
    <template #actions>
      <div class="flex items-center gap-3">
        <span class="hidden max-w-48 truncate text-xs text-muted md:inline">{{ source }}</span>
        <span
          class="rounded-full px-2.5 py-1 text-[11px] font-medium tabular-nums ring-1"
          :class="
            cutSeconds > MAX_SECONDS
              ? 'bg-warn/10 text-warn ring-warn/25'
              : 'bg-accent/10 text-accent ring-accent/20'
          "
          :title="
            cutSeconds > MAX_SECONDS
              ? 'Remove parts to make the Short 3 minutes or less'
              : undefined
          "
        >
          {{ clock(start) }} – {{ clock(end) }} · {{ clock(cutSeconds) }}
        </span>
      </div>
    </template>

    <div
      class="relative mx-auto w-fit max-w-full overflow-hidden rounded-lg bg-black ring-1 ring-line/60"
    >
      <video
        v-if="video"
        ref="player"
        :src="video"
        preload="metadata"
        controls
        playsinline
        class="block max-h-[26rem] max-w-full"
        @timeupdate="onTime"
        @seeked="onTime"
        @loadedmetadata="onLoaded"
        @play="onPlay"
        @pause="onPause"
      />
      <p v-else class="grid h-40 w-[min(40rem,100%)] place-items-center text-sm text-muted">
        The source video is not available
      </p>
    </div>

    <div class="mt-4">
      <div class="mb-2.5 flex flex-wrap items-center gap-2">
        <button
          class="tool gap-1.5 px-2.5"
          :class="cutPlaying ? 'bg-accent text-bg hover:text-bg' : 'bg-accent/10 text-accent'"
          :disabled="!video"
          title="Play the whole range as it is in the source"
          @click="playCut"
        >
          <Pause v-if="cutPlaying" class="size-3.5" /><Play v-else class="size-3.5" />
          {{ cutPlaying ? 'Pause' : 'Play range' }}
        </button>
        <button
          class="tool gap-1.5 px-2.5"
          :disabled="disabled || !canStartHere"
          title="The cut starts at the player's position"
          @click="setHere('start')"
        >
          <ArrowRightToLine class="size-3.5" />Start at {{ clock(at) }}
        </button>
        <button
          class="tool gap-1.5 px-2.5"
          :disabled="disabled || !canEndHere"
          title="The cut ends at the player's position"
          @click="setHere('end')"
        >
          <ArrowLeftToLine class="size-3.5" />End at {{ clock(at) }}
        </button>
        <span class="ml-auto hidden text-[11px] text-muted sm:inline">
          Drag the orange edges · click to watch
        </span>
      </div>

      <!-- the whole video -->
      <div class="mb-1 flex items-center justify-between text-[11px] text-muted">
        <span>Whole video</span>
        <span class="tabular-nums">{{ clock(at) }} / {{ clock(duration) }}</span>
      </div>
      <div
        ref="overview"
        class="relative h-2.5 cursor-pointer overflow-hidden rounded-full bg-raised"
        title="The whole video"
        @pointerdown="clickOverview"
      >
        <div
          class="absolute inset-y-0 bg-accent/60"
          :style="{ left: pctFull(start), width: widthFull(start, end) }"
        />
        <div
          v-for="([a, b], i) in removed"
          :key="i"
          class="removed absolute inset-y-0 z-[5]"
          :style="{ left: pctFull(a), width: widthFull(a, b) }"
        />
        <span
          class="pointer-events-none absolute inset-y-0 z-10 w-px bg-fg/90"
          :style="{ left: pctFull(at) }"
        />
      </div>

      <!-- the cut, zoomed, with its edges to drag -->
      <div
        ref="bar"
        class="relative mt-2.5 h-14 cursor-crosshair touch-none overflow-hidden rounded-lg bg-raised select-none"
        @pointerdown="clickBar"
      >
        <div class="absolute inset-y-0 bg-bg/55" :style="{ left: 0, width: pctBar(start) }" />
        <div class="absolute inset-y-0 bg-bg/55" :style="{ left: pctBar(end), right: 0 }" />
        <div
          class="absolute inset-y-0 bg-accent/10 ring-1 ring-accent/40 ring-inset"
          :style="{ left: pctBar(start), width: widthBar(start, end) }"
        />
        <div
          v-for="([a, b], i) in removed"
          :key="i"
          class="removed absolute inset-y-0 z-[5]"
          :style="{ left: pctBar(a), width: widthBar(a, b) }"
          title="Removed from the Short"
        />
        <div
          class="absolute inset-y-0 z-20 -ml-2 w-4 cursor-ew-resize touch-none"
          :class="disabled && 'cursor-not-allowed'"
          :style="{ left: pctBar(start) }"
          title="Move where the cut starts"
          @pointerdown="dragEdge('start', $event)"
          @click.stop
        >
          <span
            class="absolute inset-y-0 left-1/2 w-[3px] -translate-x-1/2 rounded-full bg-accent shadow-[0_0_10px] shadow-accent/50"
          />
          <span
            class="absolute top-1 left-1/2 size-2.5 -translate-x-1/2 rounded-full bg-accent ring-2 ring-bg"
          />
        </div>
        <div
          class="absolute inset-y-0 z-20 -ml-2 w-4 cursor-ew-resize touch-none"
          :class="disabled && 'cursor-not-allowed'"
          :style="{ left: pctBar(end) }"
          title="Move where the cut ends"
          @pointerdown="dragEdge('end', $event)"
          @click.stop
        >
          <span
            class="absolute inset-y-0 left-1/2 w-[3px] -translate-x-1/2 rounded-full bg-accent shadow-[0_0_10px] shadow-accent/50"
          />
          <span
            class="absolute top-1 left-1/2 size-2.5 -translate-x-1/2 rounded-full bg-accent ring-2 ring-bg"
          />
        </div>
        <span
          v-if="at >= barView[0] && at <= barView[1]"
          class="pointer-events-none absolute inset-y-0 z-30 w-px bg-fg shadow-[0_0_8px] shadow-fg/60"
          :style="{ left: pctBar(at) }"
        >
          <span class="absolute top-1 left-1/2 size-2 -translate-x-1/2 rounded-full bg-fg" />
        </span>
      </div>

      <div class="mt-1 flex justify-between text-[11px] tabular-nums text-muted">
        <span>{{ clock(barView[0]) }}</span>
        <span>{{ clock(barView[1]) }}</span>
      </div>
    </div>
  </BaseCard>
</template>

<style scoped>
@reference '../../assets/main.css';

.removed {
  background: repeating-linear-gradient(
    -45deg,
    color-mix(in oklab, var(--color-bad) 55%, transparent) 0 4px,
    color-mix(in oklab, var(--color-bad) 20%, transparent) 4px 8px
  );
}

.tool {
  @apply flex h-8 items-center rounded-lg text-xs transition disabled:cursor-not-allowed disabled:opacity-40;
}
</style>
