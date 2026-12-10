<script setup lang="ts">
/** Move a moment's start / end anywhere in the source video: nudge by seconds, or set to where the player is. */
import { computed } from 'vue'
import { Crosshair, Minus, Plus } from 'lucide-vue-next'
import type { Removal } from '@/api'
import { kept, merged, MIN_SECONDS, total } from '@/cut'
import { clock } from '@/format'

const MAX_SECONDS = 180 // YouTube Shorts: up to 3 minutes

const props = withDefaults(
  defineProps<{
    start: number
    end: number
    duration: number
    removals?: Removal[]
    now: () => number
    disabled?: boolean
  }>(),
  { removals: () => [], disabled: false },
)
const emit = defineEmits<{ change: [start: number, end: number] }>()

/** the Short's length: the cut without its removed parts */
const shortLength = (start: number, end: number) =>
  total(kept(merged(props.removals, start, end), start, end))
const length = computed(() => shortLength(props.start, props.end))

/** The cut if it stays valid (inside the video, 5 s to 3 min), else null. */
function valid(start: number, end: number): [number, number] | null {
  start = Math.max(0, Math.round(start * 10) / 10)
  end = Math.min(props.duration || Infinity, Math.round(end * 10) / 10)
  const len = shortLength(start, end)
  return len >= MIN_SECONDS && len <= MAX_SECONDS ? [start, end] : null
}
const startTo = (t: number) => valid(t, props.end)
const endTo = (t: number) => valid(props.start, t)
function apply(cut: [number, number] | null) {
  if (cut && !props.disabled) emit('change', ...cut)
}

const edges = computed(() => [
  { label: 'Start', value: props.start, to: startTo },
  { label: 'End', value: props.end, to: endTo },
])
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
        <span class="w-16 text-center text-sm tabular-nums">{{ clock(e.value) }}</span>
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
    <p class="text-right text-xs text-muted">
      Length <span class="tabular-nums text-fg">{{ Math.round(length) }}s</span> · 5s to 3 min
    </p>
  </div>
</template>

<style scoped>
@reference '../../assets/main.css';

.nudge {
  @apply flex h-8 min-w-8 items-center justify-center text-xs text-muted transition hover:text-accent disabled:cursor-not-allowed disabled:opacity-30 disabled:hover:text-muted;
}
</style>
