<script setup lang="ts">
/** Frame editor: the cut as it is (wide) with the 9:16 box the Short shows. Split the cut into parts at the
 *  playhead; each part has its own framing (crop: drag the box, zoom; or fit: the whole picture), and can glide
 *  in from the part before. Apply sends all frames; the preview is made again. */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import {
  ChevronLeft,
  ChevronRight,
  Crop,
  Maximize,
  Pause,
  Play,
  Scissors,
  Spline,
  Undo2,
  X,
} from 'lucide-vue-next'
import BaseButton from '@/components/BaseButton.vue'
import type { Frame } from '@/api'
import { box, frameAt, MAX_ZOOM, MIN_PART, partAt, partsOf, toFrames } from '@/framing'
import { clock } from '@/format'

const props = defineProps<{
  frames: Frame[]
  start: number // the cut, in seconds of the source video
  end: number
  wide: string | null
  removed: [number, number][] // parts cut out of the Short (source seconds): shown, not framed
  pending: boolean // the preview is being framed
  disabled: boolean // another change is running
}>()
const emit = defineEmits<{ save: [frames: Frame[]] }>()

const length = computed(() => props.end - props.start)
const saved = computed(() => partsOf(props.frames, props.start, props.end))
const parts = ref<Frame[]>([])
watch(saved, (s) => (parts.value = s.map((p) => ({ ...p }))), { immediate: true })
const key = (ps: Frame[]) => JSON.stringify(toFrames(ps, props.start))
const dirty = computed(() => key(parts.value) !== key(saved.value))

// ---------- the player ----------
const player = ref<HTMLVideoElement>()
const t = ref(0) // seconds from the cut's start
const playing = ref(false)
const aspect = ref(16 / 9)
let raf = 0
function tick() {
  t.value = player.value?.currentTime ?? 0
  if (playing.value) raf = requestAnimationFrame(tick)
}
function toggle() {
  const v = player.value
  if (v) v.paused ? v.play() : v.pause()
}
function seek(s: number) {
  t.value = Math.min(Math.max(0, s), length.value)
  if (player.value) player.value.currentTime = t.value
}
onBeforeUnmount(() => cancelAnimationFrame(raf))
function setPlaying(on: boolean) {
  playing.value = on
  tick()
}

// ---------- the part under the playhead ----------
/** The part starting at the playhead (-1: the playhead is inside a part). */
const startsHere = computed(() => parts.value.findIndex((p) => Math.abs(p.at - t.value) < MIN_PART))
const atStart = computed(() => startsHere.value >= 0 || !canSplit.value)
const selected = computed(() =>
  startsHere.value >= 0 ? startsHere.value : partAt(parts.value, t.value),
)
const part = computed(() => parts.value[selected.value]!)
const partEnd = (i: number) => parts.value[i + 1]?.at ?? length.value
const shown = computed(() => (playing.value ? frameAt(parts.value, t.value) : part.value))
const rect = computed(() => box(shown.value, aspect.value))
/** a glide needs a crop before: the part before this one, or (a new part from here) this one */
const canGlide = computed(
  () =>
    part.value.mode === 'crop' &&
    (!atStart.value || (selected.value > 0 && parts.value[selected.value - 1]!.mode === 'crop')),
)
/** A change at the playhead: to the part starting there, else to a new part from the playhead (like a
 *  keyframe), so framing a later moment never overwrites the framing before it. */
function set(change: Partial<Frame>) {
  const i = atStart.value ? selected.value : split()
  parts.value[i] = { ...parts.value[i]!, ...change }
}
const clamp = (n: number) => Math.min(1, Math.max(0, n))

// ---------- drag the box (or click the picture to centre it there) ----------
const picture = ref<HTMLElement>()
function dragBox(e: PointerEvent) {
  if (part.value.mode !== 'crop' || props.disabled) return
  player.value?.pause()
  const area = picture.value!.getBoundingClientRect()
  const b = box(part.value, aspect.value)
  const inBox = (e.target as HTMLElement).dataset.box !== undefined
  if (!inBox) {
    // centre the box where the picture was clicked
    const fx = (e.clientX - area.left) / area.width
    const fy = (e.clientY - area.top) / area.height
    set({
      x: b.width < 1 ? clamp((fx - b.width / 2) / (1 - b.width)) : 0.5,
      y: b.height < 1 ? clamp((fy - b.height / 2) / (1 - b.height)) : 0.5,
    })
  }
  const from = { x: e.clientX, y: e.clientY, fx: part.value.x, fy: part.value.y }
  const move = (m: PointerEvent) =>
    set({
      x: b.width < 1 ? clamp(from.fx + (m.clientX - from.x) / area.width / (1 - b.width)) : 0.5,
      y:
        b.height < 1
          ? clamp(from.fy + (m.clientY - from.y) / area.height / (1 - b.height))
          : part.value.y,
    })
  const up = () => {
    window.removeEventListener('pointermove', move)
    window.removeEventListener('pointerup', up)
  }
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', up)
}

// ---------- parts ----------
const canSplit = computed(
  () =>
    t.value >= MIN_PART &&
    t.value <= length.value - MIN_PART &&
    parts.value.every((p) => Math.abs(p.at - t.value) >= MIN_PART),
)
/** A new part from the playhead, framed like the part it splits; returns its index. */
function split(): number {
  const at = Math.floor(t.value * 100) / 100 // never after the playhead: the playhead is inside the new part
  const i = partAt(parts.value, t.value) + 1
  parts.value.splice(i, 0, { ...parts.value[i - 1]!, at, glide: false })
  return i
}
/** Jump to a part's start: back = this part's start (or, there already, the part before); next = the next part. */
function step(by: -1 | 1) {
  const back = atStart.value ? selected.value - 1 : selected.value
  const i = Math.min(parts.value.length - 1, Math.max(0, by < 0 ? back : selected.value + 1))
  seek(parts.value[i]!.at)
}
function merge(i: number) {
  parts.value.splice(i, 1) // the part joins the one before it
}

const timeline = ref<HTMLElement>()
const timeAt = (x: number) => {
  const r = timeline.value!.getBoundingClientRect()
  return clamp((x - r.left) / r.width) * length.value
}
function dragSplit(i: number, e: PointerEvent) {
  e.stopPropagation()
  player.value?.pause()
  const lo = parts.value[i - 1]!.at + MIN_PART
  const hi = partEnd(i) - MIN_PART
  const move = (m: PointerEvent) => {
    const at = Math.round(Math.min(hi, Math.max(lo, timeAt(m.clientX))) * 100) / 100
    parts.value[i] = { ...parts.value[i]!, at }
    seek(at)
  }
  const up = () => {
    window.removeEventListener('pointermove', move)
    window.removeEventListener('pointerup', up)
  }
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', up)
}

const pct = (s: number) => `${(s / length.value) * 100}%`
const apply = () => emit('save', toFrames(parts.value, props.start))
const reset = () => (parts.value = saved.value.map((p) => ({ ...p })))
</script>

<template>
  <div v-if="!wide" class="flex flex-col items-center gap-3 py-6 text-center">
    <p class="max-w-xs text-sm text-muted">
      Pick what the vertical Short shows: move, zoom or fit the picture, part by part.
    </p>
    <BaseButton :loading="pending" :disabled="disabled" @click="apply"
      ><Crop class="size-4" />Open the frame editor</BaseButton
    >
  </div>

  <div v-else class="space-y-4">
    <!-- the wide picture with the 9:16 box -->
    <div
      ref="picture"
      class="relative overflow-hidden rounded-lg bg-black select-none"
      :class="part.mode === 'crop' && !disabled && 'cursor-crosshair'"
      @pointerdown="dragBox"
    >
      <video
        ref="player"
        :src="wide"
        muted
        playsinline
        preload="auto"
        class="pointer-events-none block w-full"
        @loadedmetadata="aspect = player!.videoWidth / player!.videoHeight || 16 / 9"
        @play="setPlaying(true)"
        @pause="setPlaying(false)"
        @ended="playing = false"
        @seeked="tick"
      />
      <div
        v-if="shown.mode === 'crop'"
        data-box
        class="absolute cursor-move rounded-sm ring-2 ring-accent shadow-[0_0_0_9999px_rgba(0,0,0,0.55),0_0_16px] shadow-accent/40"
        :style="{
          left: `${rect.left * 100}%`,
          top: `${rect.top * 100}%`,
          width: `${rect.width * 100}%`,
          height: `${rect.height * 100}%`,
        }"
      />
      <div
        v-else
        class="pointer-events-none absolute inset-0 rounded-lg ring-2 ring-accent ring-inset"
      >
        <span class="absolute top-2 left-2 rounded bg-black/60 px-2 py-0.5 text-[11px] text-accent"
          >Fit · whole picture</span
        >
      </div>
      <div v-if="pending" class="absolute inset-0 grid place-items-center bg-black/40">
        <span
          class="flex items-center gap-2 rounded-full bg-surface/90 px-3 py-1.5 text-sm ring-1 ring-accent/30"
        >
          <span
            class="size-3.5 animate-spin rounded-full border-2 border-accent border-t-transparent"
          />Framing
        </span>
      </div>
    </div>

    <!-- play, time, split -->
    <div class="flex items-center gap-2">
      <button class="tool" :title="playing ? 'Pause' : 'Play'" @click="toggle">
        <Pause v-if="playing" class="size-4" /><Play v-else class="size-4" />
      </button>
      <span class="text-xs text-muted tabular-nums">{{ clock(t) }} / {{ clock(length) }}</span>
      <button
        class="tool ml-auto gap-1.5 px-2.5 text-xs"
        :disabled="!canSplit || disabled"
        title="A new part from here, with its own framing"
        @click="split"
      >
        <Scissors class="size-3.5" />Split here
      </button>
    </div>

    <!-- the parts -->
    <div
      ref="timeline"
      class="relative h-9 cursor-pointer rounded-lg bg-raised"
      @pointerdown="(e) => seek(timeAt(e.clientX))"
    >
      <div
        v-for="(p, i) in parts"
        :key="i"
        class="absolute inset-y-0 flex items-center gap-1 overflow-hidden px-2 text-[11px] transition-colors"
        :class="[
          i === selected ? 'bg-accent/20 text-accent' : 'text-muted hover:bg-surface',
          i === 0 && 'rounded-l-lg',
          i === parts.length - 1 && 'rounded-r-lg',
        ]"
        :style="{ left: pct(p.at), width: pct(partEnd(i) - p.at) }"
      >
        <Maximize v-if="p.mode === 'fit'" class="size-3 shrink-0" />
        <Crop v-else class="size-3 shrink-0" />
        <span v-if="p.mode === 'crop' && p.zoom > 1.01" class="tabular-nums"
          >{{ p.zoom.toFixed(1) }}×</span
        >
        <Spline v-if="p.glide && i > 0" class="size-3 shrink-0" />
      </div>
      <!-- split points: drag to move, × to remove -->
      <div
        v-for="i in parts.length - 1"
        :key="`s${i}`"
        class="group absolute inset-y-0 z-10 -ml-1.5 w-3 cursor-ew-resize"
        :style="{ left: pct(parts[i]!.at) }"
        @pointerdown="(e) => !disabled && dragSplit(i, e)"
      >
        <span
          class="absolute inset-y-1 left-1/2 w-0.5 -translate-x-1/2 rounded bg-fg/60 group-hover:bg-accent"
        />
        <button
          v-if="!disabled"
          class="absolute -top-2.5 left-1/2 hidden size-4 -translate-x-1/2 place-items-center rounded-full bg-surface text-muted ring-1 ring-line group-hover:grid hover:text-bad"
          title="Remove this split"
          @pointerdown.stop
          @click.stop="merge(i)"
        >
          <X class="size-2.5" />
        </button>
      </div>
      <div
        v-for="([a, b], i) in removed"
        :key="`r${i}`"
        class="removed pointer-events-none absolute inset-y-0 z-[5]"
        :style="{ left: pct(a - start), width: pct(b - a) }"
        title="Removed from the Short"
      />
      <span
        class="pointer-events-none absolute inset-y-0 z-20 w-px bg-fg shadow-[0_0_6px] shadow-fg/50"
        :style="{ left: pct(t) }"
      />
    </div>

    <!-- the selected part's framing -->
    <div class="space-y-3 rounded-lg border border-line bg-bg/40 p-3">
      <div class="flex items-center gap-1 text-xs text-muted">
        <button
          class="step"
          title="Start of the part before"
          :disabled="selected === 0 && atStart"
          @click="step(-1)"
        >
          <ChevronLeft class="size-3.5" />
        </button>
        <span>
          Part {{ selected + 1 }} of {{ parts.length }} ·
          <span class="tabular-nums">{{ clock(part.at) }}–{{ clock(partEnd(selected)) }}</span>
        </span>
        <button
          class="step"
          title="Start of the next part"
          :disabled="selected === parts.length - 1"
          @click="step(1)"
        >
          <ChevronRight class="size-3.5" />
        </button>
        <span v-if="!atStart" class="ml-auto text-accent"
          >A change starts a new part at {{ clock(t) }}</span
        >
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <div class="flex rounded-lg bg-raised p-0.5">
          <button
            v-for="m in ['crop', 'fit'] as const"
            :key="m"
            class="flex h-7 items-center gap-1.5 rounded-md px-2.5 text-xs capitalize transition"
            :class="
              part.mode === m ? 'bg-surface text-accent shadow-sm' : 'text-muted hover:text-fg'
            "
            :disabled="disabled"
            @click="set({ mode: m, glide: m === 'fit' ? false : part.glide })"
          >
            <Crop v-if="m === 'crop'" class="size-3.5" /><Maximize v-else class="size-3.5" />{{ m }}
          </button>
        </div>
        <template v-if="part.mode === 'crop'">
          <div class="flex rounded-lg bg-raised p-0.5">
            <button
              v-for="[label, x] in [
                ['Left', 0],
                ['Center', 0.5],
                ['Right', 1],
              ] as const"
              :key="label"
              class="h-7 rounded-md px-2.5 text-xs transition"
              :class="
                Math.abs(part.x - x) < 0.01
                  ? 'bg-surface text-accent shadow-sm'
                  : 'text-muted hover:text-fg'
              "
              :disabled="disabled"
              @click="set({ x })"
            >
              {{ label }}
            </button>
          </div>
          <button
            v-if="selected > 0 || !atStart"
            class="flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs transition disabled:opacity-40"
            :class="part.glide ? 'bg-accent/15 text-accent' : 'bg-raised text-muted hover:text-fg'"
            :disabled="!canGlide || disabled"
            title="Pan smoothly from the part before (instead of a jump)"
            @click="set({ glide: !part.glide })"
          >
            <Spline class="size-3.5" />Glide in
          </button>
        </template>
      </div>
      <label v-if="part.mode === 'crop'" class="flex items-center gap-3 text-xs text-muted">
        Zoom
        <input
          type="range"
          min="1"
          :max="MAX_ZOOM"
          step="0.05"
          class="flex-1 accent-[var(--color-accent)]"
          :value="part.zoom"
          :disabled="disabled"
          @input="set({ zoom: Number(($event.target as HTMLInputElement).value) })"
        />
        <span class="w-9 text-right text-fg tabular-nums">{{ part.zoom.toFixed(1) }}×</span>
      </label>
    </div>

    <div class="flex items-center justify-end gap-2">
      <BaseButton v-if="dirty" variant="ghost" :disabled="disabled" @click="reset"
        ><Undo2 class="size-4" />Reset</BaseButton
      >
      <BaseButton :loading="pending" :disabled="!dirty || disabled" @click="apply"
        ><Crop class="size-4" />Apply framing</BaseButton
      >
    </div>
  </div>
</template>

<style scoped>
@reference '../../assets/main.css';

.removed {
  background: repeating-linear-gradient(
    -45deg,
    color-mix(in oklab, var(--color-bad) 45%, transparent) 0 4px,
    color-mix(in oklab, var(--color-bad) 12%, transparent) 4px 8px
  );
}

.step {
  @apply grid size-6 place-items-center rounded-md hover:bg-raised hover:text-accent disabled:opacity-30 disabled:hover:bg-transparent disabled:hover:text-muted;
}

.tool {
  @apply flex h-8 min-w-8 items-center justify-center rounded-lg bg-raised text-muted transition hover:text-accent disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:text-muted;
}
</style>
