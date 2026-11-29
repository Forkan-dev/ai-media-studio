<script setup lang="ts">
/** Finished video: player, thumbnail, the publishing text with copy buttons, and Publish (frees the working files). */
import { computed, ref } from 'vue'
import { Check, Copy, Download, Send } from 'lucide-vue-next'
import BaseButton from '@/components/BaseButton.vue'
import BaseCard from '@/components/BaseCard.vue'
import BaseDialog from '@/components/BaseDialog.vue'
import type { JobPage } from '@/api'

const props = defineProps<{ page: JobPage; vertical: boolean; publishing: boolean }>()
const emit = defineEmits<{ publish: [] }>()
const copied = ref('')
const confirm = ref(false)
/** Scene images / voice clips still on disk (gone after Publish). */
const hasWorkFiles = computed(() => props.page.scenes.some((s) => s.image || s.audio))

async function copy(label: string, text: string) {
  await navigator.clipboard.writeText(text)
  copied.value = label
  setTimeout(() => (copied.value = ''), 1500)
}
function publish() {
  confirm.value = false
  emit('publish')
}
</script>

<template>
  <div class="grid gap-5 lg:grid-cols-[auto_1fr]">
    <BaseCard>
      <video
        v-if="page.video"
        :src="page.video"
        controls
        class="rounded-lg bg-black"
        :class="vertical ? 'h-[32rem]' : 'w-[36rem]'"
      />
      <a
        v-if="page.video"
        :href="page.video"
        download
        class="mt-3 flex items-center justify-center gap-2 text-xs text-muted hover:text-fg"
      >
        <Download class="size-3.5" />Download
      </a>
    </BaseCard>

    <div class="space-y-5">
      <BaseCard v-if="page.metadata" title="Publishing">
        <template #actions>
          <BaseButton v-if="hasWorkFiles" :loading="publishing" @click="confirm = true">
            <Send class="size-4" />Publish
          </BaseButton>
          <span v-else class="flex items-center gap-1.5 text-xs text-good"><Check class="size-3.5" />Published</span>
        </template>
        <div class="space-y-4 text-sm">
          <div v-for="[label, text] in [
            ['Title', page.metadata.youtube_title],
            ['Description', page.metadata.youtube_description],
            ['Tags', page.metadata.tags.join(', ')],
          ]" :key="label" class="group">
            <div class="mb-1 flex items-center justify-between">
              <span class="text-xs text-muted">{{ label }}</span>
              <button class="text-muted hover:text-fg" @click="copy(label!, text!)">
                <Check v-if="copied === label" class="size-3.5 text-good" />
                <Copy v-else class="size-3.5" />
              </button>
            </div>
            <p class="whitespace-pre-line">{{ text }}</p>
          </div>
        </div>
      </BaseCard>

      <BaseCard v-if="page.thumbnail?.image" title="Thumbnail">
        <img :src="page.thumbnail.image" class="rounded-lg" :class="vertical ? 'h-64' : 'w-80'" />
      </BaseCard>
    </div>
  </div>

  <BaseDialog v-model="confirm" title="Publish">
    <p class="text-sm text-muted">
      Deletes the scene images and voice clips to free space. The video, thumbnail and texts stay.
    </p>
    <div class="mt-4 flex justify-end gap-2">
      <BaseButton variant="ghost" @click="confirm = false">Cancel</BaseButton>
      <BaseButton @click="publish"><Send class="size-4" />Publish</BaseButton>
    </div>
  </BaseDialog>
</template>
