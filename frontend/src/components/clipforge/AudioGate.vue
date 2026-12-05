<script setup lang="ts">
/** Audio gate: the game sound the commentary goes on. Voices (the streamer AND game characters, the AI
 *  cannot tell them apart): remove, keep quiet, or keep. Changes are mixed again by themselves. */
import { ref, watch } from 'vue'
import BaseCard from '@/components/BaseCard.vue'
import SegmentedControl from '@/components/form/SegmentedControl.vue'
import type { Clip, Voices } from '@/api'

const props = defineProps<{
  clip: Clip
  audio: string | null
  mixing: boolean
  readonly?: boolean
}>()
const emit = defineEmits<{ mix: [voices: Voices, gameVolume: number] }>()

const voices = ref<string>(props.clip.voices)
const volume = ref(props.clip.game_volume)
watch(
  () => [props.clip.voices, props.clip.game_volume] as const,
  ([v, g]) => {
    voices.value = v
    volume.value = g
  },
)
let timer: ReturnType<typeof setTimeout> | undefined
watch([voices, volume], ([v, g]) => {
  if (v === props.clip.voices && g === props.clip.game_volume) return
  clearTimeout(timer)
  timer = setTimeout(() => emit('mix', v as Voices, g), 500)
})

const hints: Record<string, string> = {
  remove: 'Game sound and music only. Cutscene voices are removed too.',
  quiet: 'Voices stay, much quieter, under the commentary.',
  keep: 'The original sound, streamer included.',
}
</script>

<template>
  <BaseCard title="Sound">
    <template #actions>
      <span v-if="mixing" class="flex items-center gap-2 text-xs text-muted">
        <span
          class="size-3 animate-spin rounded-full border-2 border-accent border-t-transparent"
        />Mixing
      </span>
    </template>
    <div class="max-w-xl space-y-5">
      <audio v-if="audio" :key="audio" :src="audio" controls class="w-full" />
      <fieldset :disabled="readonly || mixing" class="space-y-5">
        <div class="space-y-2">
          <p class="text-xs text-muted">Voices</p>
          <SegmentedControl v-model="voices" :options="['remove', 'quiet', 'keep']" />
          <p class="text-xs text-muted">{{ hints[voices] }}</p>
        </div>
        <div class="space-y-2">
          <p class="text-xs text-muted">
            Game volume · <span class="tabular-nums text-fg">{{ Math.round(volume * 100) }}%</span>
          </p>
          <input
            v-model.number="volume"
            type="range"
            min="0"
            max="1.5"
            step="0.05"
            class="w-full accent-accent"
          />
        </div>
      </fieldset>
    </div>
  </BaseCard>
</template>
