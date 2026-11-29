<script setup lang="ts">
/** Commentary gate: the commentator's lines (intro first). Listen; edit the words and record a line again. */
import { onUnmounted, ref } from 'vue'
import { Pause, Pencil, Play, RotateCcw } from 'lucide-vue-next'
import BaseButton from '@/components/BaseButton.vue'
import BaseCard from '@/components/BaseCard.vue'
import BaseDialog from '@/components/BaseDialog.vue'
import type { CommentaryLine } from '@/api'
import { clock } from '@/format'

const props = defineProps<{ lines: CommentaryLine[]; pending: number | null; readonly?: boolean }>()
const emit = defineEmits<{ rerecord: [line: number, text: string] }>()

const player = new Audio()
const playing = ref<number | null>(null)
function play(i: number) {
  if (playing.value === i) return stop()
  const src = props.lines[i]?.audio
  if (!src) return
  playing.value = i
  player.src = src
  player.play()
}
function stop() {
  player.pause()
  playing.value = null
}
player.onended = stop
onUnmounted(stop)

const editing = ref<number | null>(null)
const text = ref('')
const dialog = ref(false)
function edit(i: number) {
  editing.value = i
  text.value = props.lines[i]!.text
  dialog.value = true
}
function record() {
  if (editing.value !== null) emit('rerecord', editing.value, text.value)
  dialog.value = false
}
</script>

<template>
  <BaseCard title="Commentary">
    <ol class="-my-2 divide-y divide-line">
      <li v-for="(l, i) in lines" :key="i" class="flex items-center gap-4 py-2.5">
        <button
          class="grid size-9 shrink-0 place-items-center rounded-full transition"
          :class="playing === i ? 'bg-accent text-bg' : 'bg-raised hover:text-fg'"
          :disabled="!l.audio || pending === i"
          @click="play(i)"
        >
          <span
            v-if="pending === i"
            class="size-4 animate-spin rounded-full border-2 border-current border-t-transparent"
          />
          <component :is="playing === i ? Pause : Play" v-else class="size-4" />
        </button>
        <span class="w-10 text-xs tabular-nums text-muted">{{ clock(l.at) }}</span>
        <p class="flex-1 text-sm" :class="playing === i ? 'text-fg' : 'text-muted'">
          <span
            v-if="i === 0"
            class="mr-2 rounded bg-accent/10 px-1.5 py-0.5 text-[11px] text-accent ring-1 ring-accent/20"
            >Intro</span
          >{{ l.text }}
        </p>
        <div v-if="!readonly" class="flex">
          <button
            class="grid size-8 place-items-center rounded-lg text-muted hover:bg-raised hover:text-fg"
            title="Record again"
            :disabled="pending !== null"
            @click="emit('rerecord', i, '')"
          >
            <RotateCcw class="size-4" />
          </button>
          <button
            class="grid size-8 place-items-center rounded-lg text-muted hover:bg-raised hover:text-fg"
            title="Edit words and record"
            :disabled="pending !== null"
            @click="edit(i)"
          >
            <Pencil class="size-4" />
          </button>
        </div>
      </li>
      <li v-if="!lines.length" class="py-10 text-center text-sm text-muted">No lines</li>
    </ol>
  </BaseCard>

  <BaseDialog v-model="dialog" :title="editing === 0 ? 'Intro' : `Line ${editing}`">
    <textarea v-model="text" rows="3" maxlength="160" class="field" />
    <div class="mt-4 flex justify-end">
      <BaseButton @click="record"><RotateCcw class="size-4" />Record</BaseButton>
    </div>
  </BaseDialog>
</template>
