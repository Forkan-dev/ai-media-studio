<script setup lang="ts">
/** The steps of a pipeline item (a video job, a ClipForge source). Reached steps can be clicked to view. */
import { computed } from 'vue'
import { Check } from 'lucide-vue-next'
import type { PipelineItem, StageInfo } from '@/api'

const props = defineProps<{ stages: StageInfo[]; job: PipelineItem; shown: string }>()
const emit = defineEmits<{ select: [stage: string] }>()

const current = computed(() =>
  props.job.status === 'done'
    ? props.stages.length
    : props.stages.findIndex((s) => s.name === props.job.stage),
)
</script>

<template>
  <ol class="flex flex-wrap items-center gap-2">
    <li v-for="(s, i) in stages" :key="s.name" class="flex items-center gap-2">
      <button
        class="flex h-7 items-center gap-1.5 rounded-full px-3 text-xs capitalize transition disabled:cursor-default"
        :disabled="i > current || (i === stages.length && job.status === 'done')"
        :class="[
          i < current
            ? 'text-muted hover:bg-surface hover:text-fg'
            : i === current
              ? job.status === 'failed'
                ? 'bg-bad/15 text-bad'
                : 'bg-accent/15 text-accent ring-1 ring-accent/25'
              : 'text-muted/50',
          s.name === shown && i < current && 'bg-surface text-fg ring-1 ring-line',
        ]"
        @click="emit('select', s.name)"
      >
        <Check v-if="i < current" class="size-3.5 text-good" />
        {{ s.name }}
      </button>
      <span v-if="i < stages.length - 1" class="h-px w-4" :class="i < current ? 'bg-accent/40' : 'bg-line'" />
    </li>
  </ol>
</template>
