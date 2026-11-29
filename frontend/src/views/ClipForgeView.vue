<script setup lang="ts">
/** ClipForge home: paste a long video (YouTube link or a file on this Mac); the list of sources. */
import { computed, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { ChevronRight, Film, Link, Mic, Plus, Trash2 } from 'lucide-vue-next'
import BaseButton from '@/components/BaseButton.vue'
import BaseCard from '@/components/BaseCard.vue'
import BaseDialog from '@/components/BaseDialog.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { api, type Source } from '@/api'
import { isWorking, usePolledPage } from '@/composables/usePolledPage'
import { length } from '@/format'

const router = useRouter()
const { page: sources, error, load } = usePolledPage<Source[]>(
  computed(() => '/clipforge/sources'),
  (list) => list.some((s) => isWorking(s.status)),
)

const input = ref('')
const adding = ref(false)
const addError = ref('')
/** A link is a YouTube video; anything else is a path to a video file on this machine. */
const isLink = computed(() => /^https?:\/\//.test(input.value.trim()))

/** Delete: the source, its clips and their files (to start again fresh); asked first. */
const deleting = ref<Source | null>(null)
const removing = ref(false)
const deleteError = ref('')
const confirmOpen = computed({
  get: () => deleting.value !== null,
  set: (open) => {
    if (!open) deleting.value = null
  },
})
function askDelete(s: Source) {
  deleteError.value = ''
  deleting.value = s
}
async function remove() {
  removing.value = true
  try {
    await api.delete(`/clipforge/sources/${deleting.value!.id}`)
    deleting.value = null
    await load()
  } catch (e) {
    deleteError.value = (e as Error).message
  } finally {
    removing.value = false
  }
}

async function add() {
  const value = input.value.trim()
  if (!value) return
  adding.value = true
  addError.value = ''
  try {
    const source = await api.post<Source>('/clipforge/sources', isLink.value ? { url: value } : { file: value })
    router.push(`/clipforge/${source.id}`)
  } catch (e) {
    addError.value = (e as Error).message
  } finally {
    adding.value = false
  }
}
</script>

<template>
  <div class="space-y-5">
    <BaseCard>
      <form class="flex gap-2" @submit.prevent="add">
        <div class="relative flex-1">
          <component
            :is="isLink || !input ? Link : Film"
            class="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted"
          />
          <input
            v-model="input"
            class="field pl-9"
            placeholder="YouTube link or a video file path (a stream, a long gameplay video…)"
          />
        </div>
        <BaseButton type="submit" :loading="adding" :disabled="!input.trim()">
          <Plus class="size-4" />Add
        </BaseButton>
      </form>
      <p v-if="addError" class="mt-3 text-sm whitespace-pre-line text-bad">{{ addError }}</p>
    </BaseCard>

    <BaseCard title="Sources">
      <template #actions>
        <RouterLink
          to="/clipforge/voice"
          class="flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs text-muted transition hover:bg-raised hover:text-accent"
        >
          <Mic class="size-3.5" />Commentator voice
        </RouterLink>
      </template>
      <p v-if="error" class="text-sm text-bad">{{ error }}</p>
      <ul class="-my-2 divide-y divide-line">
        <li v-for="s in sources" :key="s.id">
          <RouterLink :to="`/clipforge/${s.id}`" class="group flex items-center gap-4 py-3">
            <div class="min-w-0 flex-1">
              <p class="truncate text-sm font-medium">{{ s.title || s.url || s.file }}</p>
              <p class="mt-0.5 text-xs text-muted">
                <span v-if="s.channel">{{ s.channel }} · </span>
                <span v-if="s.duration">{{ length(s.duration) }} · </span>
                <span class="capitalize">{{ s.stage }}</span>
              </p>
            </div>
            <StatusBadge :status="s.status" />
            <button
              class="grid size-8 place-items-center rounded-lg text-muted opacity-0 transition group-hover:opacity-100 hover:bg-bad/10 hover:text-bad focus:opacity-100"
              title="Delete"
              @click.prevent.stop="askDelete(s)"
            >
              <Trash2 class="size-4" />
            </button>
            <ChevronRight
              class="size-4 text-muted transition group-hover:translate-x-0.5 group-hover:text-fg"
            />
          </RouterLink>
        </li>
        <li v-if="sources && !sources.length" class="py-10 text-center text-sm text-muted">
          Add a long video to find its best moments
        </li>
      </ul>
    </BaseCard>
  </div>

  <BaseDialog v-model="confirmOpen" title="Delete source">
    <p class="text-sm text-muted">
      <span class="text-fg">{{ deleting?.title || deleting?.url }}</span> and all its clips and files will be
      deleted. A video file on this Mac stays where it is.
    </p>
    <p v-if="deleteError" class="mt-3 text-sm text-bad">{{ deleteError }}</p>
    <div class="mt-4 flex justify-end gap-2">
      <BaseButton variant="ghost" @click="deleting = null">Cancel</BaseButton>
      <button
        class="inline-flex h-9 items-center gap-2 rounded-lg bg-bad px-3.5 text-sm font-medium text-bg transition hover:brightness-110 disabled:opacity-50"
        :disabled="removing"
        @click="remove"
      >
        <Trash2 class="size-4" />Delete
      </button>
    </div>
  </BaseDialog>
</template>
