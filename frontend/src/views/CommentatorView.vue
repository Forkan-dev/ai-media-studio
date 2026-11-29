<script setup lang="ts">
/** ClipForge commentator: the voice and persona every Short is commentated with (one for all videos).
 *  Preview plays the current (unsaved) settings; Save is used by every commentary written after it. */
import { computed, onBeforeUnmount, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { ArrowLeft, Mic, Pause, Play, RotateCcw, Upload } from 'lucide-vue-next'
import BaseButton from '@/components/BaseButton.vue'
import BaseCard from '@/components/BaseCard.vue'
import FormField from '@/components/form/FormField.vue'
import SegmentedControl from '@/components/form/SegmentedControl.vue'
import { api, type Commentator, type CommentatorPage } from '@/api'

const EMOTIONS = [
  { label: 'Calm', value: 0.4 },
  { label: 'Natural', value: 0.6 },
  { label: 'Hyped', value: 0.8 },
  { label: 'Max', value: 1 },
]
const PREVIEW_LINE = "No way. No way! He just sent that car straight off the cliff... and it's still flying! That's insane!"

const page = ref<CommentatorPage>()
const form = ref<Commentator>()
const error = ref('')
const load = async () => {
  try {
    page.value = await api.get<CommentatorPage>('/clipforge/commentator')
    form.value = { ...page.value.commentator }
  } catch (e) {
    error.value = (e as Error).message
  }
}
load()
const dirty = computed(() => JSON.stringify(form.value) !== JSON.stringify(page.value?.commentator))

// Kokoro voice ids: a/b = American/British, f/m = female/male, then the name
const groups = computed(() => {
  const label: Record<string, string> = { af: 'US female', am: 'US male', bf: 'UK female', bm: 'UK male' }
  const out: Record<string, { id: string; name: string }[]> = {}
  for (const id of page.value?.kokoro_voices ?? []) {
    ;(out[label[id.slice(0, 2)] ?? 'Other'] ??= []).push({ id, name: id.slice(3).replace(/^\w/, (c) => c.toUpperCase()) })
  }
  return out
})
const sampleName = computed(() => form.value?.voice_ref?.split('/').pop() ?? '')

// ---------- preview (the unsaved settings) ----------
const line = ref(PREVIEW_LINE)
const player = new Audio()
const previewing = ref(false)
const playing = ref(false)
player.onended = () => (playing.value = false)
onBeforeUnmount(() => player.pause())
async function preview() {
  if (playing.value) {
    player.pause()
    playing.value = false
    return
  }
  previewing.value = true
  error.value = ''
  try {
    const { url } = await api.post<{ url: string }>('/clipforge/commentator/preview', {
      voice: form.value,
      text: line.value.trim() || null,
    })
    player.src = url
    await player.play()
    playing.value = true
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    previewing.value = false
  }
}

// ---------- sample to clone ----------
const uploading = ref(false)
async function upload(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  uploading.value = true
  error.value = ''
  try {
    const { path } = await api.upload<{ path: string }>('/clipforge/commentator/sample', file)
    form.value!.voice_ref = path
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    uploading.value = false
    input.value = '' // the same file can be picked again
  }
}

// ---------- save ----------
const saving = ref(false)
const saved = ref(false)
async function save() {
  saving.value = true
  error.value = ''
  try {
    await api.put('/clipforge/commentator', form.value)
    await load()
    saved.value = true
    setTimeout(() => (saved.value = false), 2000)
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div v-if="form && page" class="mx-auto max-w-3xl space-y-5">
    <header class="flex flex-wrap items-center justify-between gap-4">
      <div class="flex min-w-0 items-center gap-3">
        <RouterLink
          to="/clipforge"
          class="grid size-8 shrink-0 place-items-center rounded-lg text-muted hover:bg-surface hover:text-fg"
        >
          <ArrowLeft class="size-4" />
        </RouterLink>
        <div class="min-w-0">
          <h2 class="flex items-center gap-2 text-lg font-semibold tracking-tight">
            <Mic class="size-4 text-accent" />Commentator
          </h2>
          <p class="text-xs text-muted">One voice for every Short. Shorts already recorded keep theirs until written again.</p>
        </div>
      </div>
      <div class="flex items-center gap-2">
        <BaseButton v-if="dirty" variant="ghost" @click="form = { ...page.commentator }">
          <RotateCcw class="size-4" />Reset
        </BaseButton>
        <BaseButton :loading="saving" :disabled="!dirty" @click="save">{{ saved ? 'Saved' : 'Save' }}</BaseButton>
      </div>
    </header>

    <p v-if="error" class="text-sm whitespace-pre-line text-bad">{{ error }}</p>

    <BaseCard title="Voice">
      <div class="space-y-5">
        <FormField label="Engine">
          <SegmentedControl v-model="form.engine" :options="['chatterbox', 'kokoro']" />
          <p class="mt-1.5 text-xs text-muted">
            {{
              form.engine === 'chatterbox'
                ? 'Real emotion and pace, can copy a voice from a recording. Slower to record.'
                : 'Fast, ready-made voices, less emotion.'
            }}
          </p>
        </FormField>

        <template v-if="form.engine === 'chatterbox'">
          <FormField label="Voice">
            <div class="flex items-center gap-2">
              <span class="field flex items-center truncate" :class="!sampleName && 'text-muted'">
                {{ sampleName || 'Built-in voice' }}
              </span>
              <label
                class="flex h-9 shrink-0 cursor-pointer items-center gap-2 rounded-lg bg-raised px-3 text-sm text-muted transition hover:text-accent"
              >
                <span
                  v-if="uploading"
                  class="size-4 animate-spin rounded-full border-2 border-current border-t-transparent"
                />
                <Upload v-else class="size-4" />Upload recording
                <input type="file" accept="audio/*" class="hidden" @change="upload" />
              </label>
              <button
                v-if="sampleName"
                class="h-9 shrink-0 rounded-lg px-2 text-xs text-muted hover:text-fg"
                @click="form.voice_ref = null"
              >
                Built-in
              </button>
            </div>
            <p class="mt-1.5 text-xs text-muted">
              To copy a voice: 10–20 seconds of clear speech, no music. Use your own voice or one you have the rights to.
            </p>
          </FormField>

          <FormField :label="`Emotion · ${form.exaggeration.toFixed(2)}`">
            <div class="mb-2 flex rounded-lg bg-raised p-0.5">
              <button
                v-for="e in EMOTIONS"
                :key="e.label"
                type="button"
                class="h-8 flex-1 rounded-md text-sm transition"
                :class="Math.abs(form.exaggeration - e.value) < 0.01 ? 'bg-surface text-accent shadow-sm' : 'text-muted hover:text-fg'"
                @click="form.exaggeration = e.value"
              >
                {{ e.label }}
              </button>
            </div>
            <input v-model.number="form.exaggeration" type="range" min="0.25" max="1" step="0.05" class="w-full accent-accent" />
          </FormField>

          <FormField :label="`Pace · ${form.cfg_weight.toFixed(2)}`">
            <input v-model.number="form.cfg_weight" type="range" min="0.2" max="0.8" step="0.05" class="w-full accent-accent" />
            <div class="mt-1 flex justify-between text-[11px] text-muted"><span>Fast, dramatic</span><span>Slow, steady</span></div>
          </FormField>
        </template>

        <div v-else class="flex gap-4">
          <FormField label="Voice" class="flex-1">
            <select v-model="form.voice" class="field">
              <optgroup v-for="(voices, group) in groups" :key="group" :label="String(group)">
                <option v-for="v in voices" :key="v.id" :value="v.id">{{ v.name }}</option>
              </optgroup>
            </select>
          </FormField>
          <FormField :label="`Speed · ${form.speed.toFixed(2)}`" class="w-48">
            <input v-model.number="form.speed" type="range" min="0.5" max="2" step="0.05" class="mt-2.5 w-full accent-accent" />
          </FormField>
        </div>

        <FormField label="Try it">
          <div class="flex gap-2">
            <input v-model="line" maxlength="300" class="field" placeholder="A line to hear" />
            <BaseButton variant="ghost" :loading="previewing" class="shrink-0" @click="preview">
              <component :is="playing ? Pause : Play" v-if="!previewing" class="size-4" />Preview
            </BaseButton>
          </div>
          <p v-if="previewing && form.engine === 'chatterbox'" class="mt-1.5 text-xs text-muted">
            The first preview loads the voice model (up to a minute).
          </p>
        </FormField>
      </div>
    </BaseCard>

    <BaseCard title="Personality">
      <div class="space-y-4">
        <FormField label="Name">
          <input v-model="form.name" maxlength="60" class="field" />
        </FormField>
        <FormField label="How they talk (the AI writes the lines like this)">
          <textarea v-model="form.persona" rows="4" maxlength="1000" class="field" />
        </FormField>
      </div>
    </BaseCard>
  </div>
  <p v-else-if="error" class="text-sm text-bad">{{ error }}</p>
</template>
