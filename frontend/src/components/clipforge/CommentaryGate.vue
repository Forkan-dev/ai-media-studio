<script setup lang="ts">
/** Commentary gate: the commentator's lines (intro first). Listen; edit the words and their emotion and record
 *  a line again. The number of lines (5 to 15, intro included) is chosen here and used when writing again. */
import { onUnmounted, ref } from 'vue'
import { Minus, Pause, Pencil, Play, Plus, RotateCcw } from 'lucide-vue-next'
import BaseButton from '@/components/BaseButton.vue'
import BaseCard from '@/components/BaseCard.vue'
import BaseDialog from '@/components/BaseDialog.vue'
import type { CommentaryLine } from '@/api'
import { clock } from '@/format'

const MIN_LINES = 5
const MAX_LINES = 15

const EMOTIONS = [
  { value: 'calm', label: 'Calm' },
  { value: 'serious', label: 'Serious' },
  { value: 'tense', label: 'Tense' },
  { value: 'excited', label: 'Excited' },
  { value: 'hyped', label: 'Hyped' },
  { value: 'shocked', label: 'Shocked' },
  { value: 'amused', label: 'Amused' },
  { value: 'disgusted', label: 'Disgusted' },
] as const
type Emotion = (typeof EMOTIONS)[number]['value']
const tone: Record<string, string> = {
  calm: 'bg-raised text-muted ring-line',
  serious: 'bg-raised text-muted ring-line',
  tense: 'bg-warn/10 text-warn ring-warn/25',
  excited: 'bg-accent/10 text-accent ring-accent/20',
  hyped: 'bg-accent/15 text-accent ring-accent/30',
  shocked: 'bg-bad/10 text-bad ring-bad/25',
  amused: 'bg-accent/10 text-accent ring-accent/20',
  disgusted: 'bg-warn/10 text-warn ring-warn/25',
}

const props = defineProps<{ lines: CommentaryLine[]; pending: number | null; readonly?: boolean }>()
const emit = defineEmits<{ rerecord: [line: number, text: string, emotion?: string] }>()
const count = defineModel<number>('count', { required: true })
const setCount = (by: number) =>
  (count.value = Math.min(MAX_LINES, Math.max(MIN_LINES, count.value + by)))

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
const emotion = ref<Emotion>('excited')
const dialog = ref(false)
function edit(i: number) {
  editing.value = i
  text.value = props.lines[i]!.text
  emotion.value = (props.lines[i]!.emotion as Emotion) ?? 'excited'
  dialog.value = true
}
function record() {
  if (editing.value !== null) emit('rerecord', editing.value, text.value, emotion.value)
  dialog.value = false
}
</script>

<template>
  <BaseCard title="Commentary">
    <template #actions>
      <div v-if="!readonly" class="flex items-center gap-2 text-xs">
        <span class="text-muted">Lines</span>
        <div class="flex items-center rounded-lg border border-line bg-surface">
          <button
            class="grid size-7 place-items-center text-muted hover:text-fg disabled:opacity-40"
            :disabled="count <= MIN_LINES"
            title="One line fewer"
            @click="setCount(-1)"
          >
            <Minus class="size-3.5" />
          </button>
          <span class="w-6 text-center tabular-nums text-fg">{{ count }}</span>
          <button
            class="grid size-7 place-items-center text-muted hover:text-fg disabled:opacity-40"
            :disabled="count >= MAX_LINES"
            title="One line more"
            @click="setCount(1)"
          >
            <Plus class="size-3.5" />
          </button>
        </div>
        <span class="hidden text-muted sm:inline">5–15 · intro included</span>
      </div>
    </template>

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
            v-if="l.intro || i === 0"
            class="mr-2 rounded bg-accent/10 px-1.5 py-0.5 text-[11px] text-accent ring-1 ring-accent/20"
            >Intro</span
          >
          <span
            class="mr-2 rounded px-1.5 py-0.5 text-[11px] ring-1"
            :class="tone[l.emotion] ?? tone.excited"
            >{{ l.emotion ?? 'excited' }}</span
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

    <p v-if="!readonly" class="mt-3 text-xs text-muted">
      Choose a count, then <span class="text-fg">Write again</span> to write the script. The
      commentator calls the action from the timeline, often a beat before it happens, with a
      different emotion for each moment.
    </p>
  </BaseCard>

  <BaseDialog v-model="dialog" :title="editing === 0 ? 'Intro' : `Line ${editing}`">
    <textarea v-model="text" rows="3" maxlength="160" class="field" />
    <label class="mt-3 block">
      <span class="text-xs text-muted">Emotion</span>
      <select v-model="emotion" class="field mt-1">
        <option v-for="e in EMOTIONS" :key="e.value" :value="e.value">{{ e.label }}</option>
      </select>
    </label>
    <div class="mt-4 flex justify-end">
      <BaseButton @click="record"><RotateCcw class="size-4" />Record</BaseButton>
    </div>
  </BaseDialog>
</template>
