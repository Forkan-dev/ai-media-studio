<script setup lang="ts">
/** Cut gate: watch the cut; change the title (or ✨ the AI watches the cut and titles it again);
 *  move start / end, also beyond the AI's cut (the preview is made again). */
import { ref, watch } from 'vue'
import { Sparkles } from 'lucide-vue-next'
import BaseCard from '@/components/BaseCard.vue'
import CutEditor from '@/components/clipforge/CutEditor.vue'
import FrameEditor from '@/components/clipforge/FrameEditor.vue'
import type { Clip, Frame } from '@/api'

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
  retitle: []
  frames: [frames: Frame[]]
}>()

const player = ref<HTMLVideoElement>()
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
watch(
  () => [props.clip.start, props.clip.end],
  ([start, end]) => (cut.value = { start: start!, end: end! }),
)
let timer: ReturnType<typeof setTimeout> | undefined
function changeCut(start: number, end: number) {
  cut.value = { start, end }
  clearTimeout(timer)
  timer = setTimeout(() => emit('cut', start, end), 700)
}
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
          :class="(pending === 'recut' || pending === 'reframe') && 'opacity-40'"
        />
        <div
          v-if="pending === 'recut' || pending === 'reframe'"
          class="absolute inset-0 grid place-items-center text-sm text-fg"
        >
          <span class="flex items-center gap-2 rounded-full bg-surface/90 px-3 py-1.5 ring-1 ring-accent/30">
            <span class="size-3.5 animate-spin rounded-full border-2 border-accent border-t-transparent" />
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
          :now="() => cut.start + (player?.currentTime ?? 0)"
          @change="changeCut"
        />
      </BaseCard>

      <BaseCard v-if="!readonly" title="Frame">
        <FrameEditor
          :frames="clip.frames"
          :start="clip.start"
          :end="clip.end"
          :wide="wide"
          :pending="pending === 'reframe' || pending === 'recut'"
          :disabled="pending !== null"
          @save="(f) => emit('frames', f)"
        />
      </BaseCard>
    </div>
  </div>
</template>
