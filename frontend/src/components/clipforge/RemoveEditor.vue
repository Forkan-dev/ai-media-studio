<script setup lang="ts">
/** Cut parts out of the middle of the clip (e.g. a face cam popping up): set two pointers, from and to (at the
 *  player's position, or drag them on the bar), then Remove; the parts around it are joined. ✕ brings one back. */
import { computed, ref, watch } from 'vue'
import { ArrowLeftToLine, ArrowRightToLine, Scissors, X } from 'lucide-vue-next'
import type { Removal } from '@/api'
import { kept, merged, MAX_SECONDS, MIN_REMOVAL, MIN_SECONDS, total } from '@/cut'
import { clock } from '@/format'

const props = defineProps<{
  start: number // the cut, in seconds of the source video
  end: number
  removals: Removal[] // saved
  at: number // the player's position, in source seconds
  disabled: boolean // a change is running
}>()
const emit = defineEmits<{ save: [removals: Removal[]]; seek: [t: number] }>()

const length = computed(() => props.end - props.start)
const removed = computed(() => merged(props.removals, props.start, props.end))
const keptSeconds = computed(() => total(kept(removed.value, props.start, props.end)))

// ---------- the two pointers (source seconds) ----------
const from = ref<number | null>(null)
const to = ref<number | null>(null)
watch(
  () => [props.start, props.end, props.removals],
  () => (from.value = to.value = null), // a saved change: start again
)
const round = (t: number) => Math.round(t * 10) / 10
const clampT = (t: number) => Math.min(props.end, Math.max(props.start, t))
function setFrom(t: number) {
  from.value = round(clampT(t))
  if (to.value !== null && to.value <= from.value) to.value = null
}
function setTo(t: number) {
  to.value = round(clampT(t))
  if (from.value !== null && from.value >= to.value) from.value = null
}

/** what the Short would be with the selected part removed too */
const after = computed(() => {
  if (from.value === null || to.value === null) return null
  const next = [...props.removals, { start: from.value, end: to.value }]
  return {
    removals: next,
    seconds: total(kept(merged(next, props.start, props.end), props.start, props.end)),
  }
})
const problem = computed(() => {
  if (from.value === null || to.value === null) return ''
  if (to.value - from.value < MIN_REMOVAL) return `Pick at least ${MIN_REMOVAL} s`
  if (after.value!.seconds < MIN_SECONDS) return `The Short would be under ${MIN_SECONDS} s`
  return ''
})
const canRemove = computed(() => after.value !== null && !problem.value && !props.disabled)
const remove = () => canRemove.value && emit('save', after.value!.removals)
const restore = (i: number) =>
  emit(
    'save',
    removed.value.filter((_, j) => j !== i).map(([start, end]) => ({ start, end })),
  )

// ---------- the bar ----------
const bar = ref<HTMLElement>()
const pct = (t: number) => `${((t - props.start) / length.value) * 100}%`
const timeAt = (x: number) => {
  const r = bar.value!.getBoundingClientRect()
  return props.start + Math.min(1, Math.max(0, (x - r.left) / r.width)) * length.value
}
function drag(which: 'from' | 'to', e: PointerEvent) {
  e.stopPropagation()
  if (props.disabled) return
  const move = (m: PointerEvent) => {
    const t = timeAt(m.clientX)
    if (which === 'from') setFrom(Math.min(t, (to.value ?? props.end) - MIN_REMOVAL))
    else setTo(Math.max(t, (from.value ?? props.start) + MIN_REMOVAL))
    emit('seek', which === 'from' ? from.value! : to.value!)
  }
  const up = () => {
    window.removeEventListener('pointermove', move)
    window.removeEventListener('pointerup', up)
  }
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', up)
}
const rel = (t: number) => clock(t - props.start)
</script>

<template>
  <div class="space-y-3 rounded-lg border border-line bg-bg/40 p-3">
    <!-- the cut: removed parts hatched, the selected part in the accent colour, the player's position -->
    <div
      ref="bar"
      class="relative mt-2 h-8 cursor-pointer rounded-md bg-raised"
      @pointerdown="(e) => emit('seek', timeAt(e.clientX))"
    >
      <div
        v-for="([a, b], i) in removed"
        :key="i"
        class="removed absolute inset-y-0 rounded-sm"
        :style="{ left: pct(a), width: pct(props.start + b - a) }"
      />
      <div
        v-if="from !== null && to !== null"
        class="absolute inset-y-0 bg-accent/25 ring-1 ring-accent/60 ring-inset"
        :style="{ left: pct(from), width: pct(props.start + to - from) }"
      />
      <template
        v-for="[which, t] in [
          ['from', from],
          ['to', to],
        ] as const"
        :key="which"
      >
        <div
          v-if="t !== null"
          class="absolute inset-y-[-6px] z-10 -ml-2 w-4 cursor-ew-resize"
          :style="{ left: pct(t) }"
          @pointerdown="(e) => drag(which, e)"
        >
          <span
            class="absolute inset-y-0 left-1/2 w-1 -translate-x-1/2 rounded-full bg-accent shadow-[0_0_8px] shadow-accent/60"
          />
        </div>
      </template>
      <span
        class="pointer-events-none absolute inset-y-0 z-20 w-px bg-fg shadow-[0_0_6px] shadow-fg/50"
        :style="{ left: pct(at) }"
      />
    </div>

    <div class="flex flex-wrap items-center gap-2">
      <button
        class="tool"
        :disabled="disabled"
        title="The part to remove starts at the player's position"
        @click="setFrom(at)"
      >
        <ArrowRightToLine class="size-3.5" />From here
        <span v-if="from !== null" class="text-fg tabular-nums">{{ rel(from) }}</span>
      </button>
      <button
        class="tool"
        :disabled="disabled"
        title="The part to remove ends at the player's position"
        @click="setTo(at)"
      >
        <ArrowLeftToLine class="size-3.5" />To here
        <span v-if="to !== null" class="text-fg tabular-nums">{{ rel(to) }}</span>
      </button>
      <button
        class="tool ml-auto bg-bad/10 text-bad hover:text-bad disabled:bg-raised"
        :disabled="!canRemove"
        @click="remove"
      >
        <Scissors class="size-3.5" />Remove{{
          from !== null && to !== null ? ` ${round(to - from)}s` : ''
        }}
      </button>
    </div>
    <p v-if="problem" class="text-xs text-warn">{{ problem }}</p>

    <ul v-if="removed.length" class="space-y-1">
      <li
        v-for="([a, b], i) in removed"
        :key="i"
        class="flex items-center gap-2 rounded-md bg-raised px-2.5 py-1 text-xs text-muted"
      >
        <span class="removed size-3 shrink-0 rounded-sm" />
        <button
          class="tabular-nums hover:text-fg"
          title="Show where it was cut"
          @click="emit('seek', a)"
        >
          {{ rel(a) }}–{{ rel(b) }} · {{ round(b - a) }}s
        </button>
        <button
          class="ml-auto grid size-5 place-items-center rounded hover:text-fg"
          title="Bring it back"
          :disabled="disabled"
          @click="restore(i)"
        >
          <X class="size-3" />
        </button>
      </li>
    </ul>

    <p class="flex flex-wrap items-center justify-end gap-x-3 text-right text-xs text-muted">
      <span>
        Short
        <span class="tabular-nums" :class="keptSeconds > MAX_SECONDS ? 'text-warn' : 'text-fg'">{{
          clock(keptSeconds)
        }}</span>
        <template v-if="removed.length"> · {{ clock(length - keptSeconds) }} removed</template>
      </span>
      <span v-if="keptSeconds > MAX_SECONDS" class="text-warn">
        remove {{ clock(keptSeconds - MAX_SECONDS) }} more to fit 3 min
      </span>
    </p>
  </div>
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
  @apply flex h-8 items-center gap-1.5 rounded-lg bg-raised px-2.5 text-xs text-muted transition hover:text-accent disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:text-muted;
}
</style>
