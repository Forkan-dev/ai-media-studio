<script setup lang="ts">
/** Render gate: watch the video (captions, timing, sound) before the thumbnail step. */
import BaseCard from '@/components/BaseCard.vue'

defineProps<{ video: string; vertical: boolean }>()
</script>

<template>
  <BaseCard title="Video">
    <video
      :src="video"
      controls
      class="mx-auto rounded-lg bg-black"
      :class="vertical ? 'h-[36rem]' : 'w-full max-w-3xl'"
    />
  </BaseCard>
</template>
