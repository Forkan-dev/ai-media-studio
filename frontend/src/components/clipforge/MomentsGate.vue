<script setup lang="ts">
/** Rank gate: the moments best first. Click one to watch its cut, move its start / end, and tick the ones
 *  to make into clips. Changes save by themselves. */
import { computed, onUnmounted, ref, watch } from 'vue'
import { Check, Pause, Play } from 'lucide-vue-next'
import BaseCard from '@/components/BaseCard.vue'
import ScoreDot from '@/components/ScoreDot.vue'
import CutEditor from '@/components/clipforge/CutEditor.vue'
import type { Moment } from '@/api'
import { clock } from '@/format'

const SAVE_AFTER_MS = 500 // a cut saves once the nudging stops

const props = defineProps<{
  moments: Moment[]
  video: string | null
  duration: number
  readonly?: boolean
}>()
const emit = defineEmits<{
  picks: [ids: number[]]
  cut: [id: number, start: number, end: number]
}>()

const player = ref<HTMLVideoElement>()
const playing = ref(false)
const selectedId = ref(props.moments[0]?.id)
/** cuts changed here, shown at once (saved a moment later) */
const drafts = ref(new Map<number, { start: number; end: number }>())
const view = (m: Moment) => ({ ...m, ...drafts.value.get(m.id) })
const list = computed(() => props.moments.map(view))
const selected = computed(() => list.value.find((m) => m.id === selectedId.value) ?? list.value[0])

const picked = ref(new Set<number>())
watch(
  () => props.moments,
  (moments) => {
    picked.value = new Set(moments.filter((m) => m.picked).map((m) => m.id))
    // a draft goes once the server has it (a pick saved meanwhile must not undo an unsaved cut)
    const saved = new Map(moments.map((m) => [m.id, m]))
    drafts.value = new Map(
      [...drafts.value].filter(
        ([id, d]) => saved.get(id)?.start !== d.start || saved.get(id)?.end !== d.end,
      ),
    )
  },
  { immediate: true },
)

function seek(t: number) {
  if (player.value) player.value.currentTime = t
}
function play(m: Moment) {
  const video = player.value
  if (!video) return
  if (selected.value?.id === m.id && playing.value) return video.pause()
  const cut = view(m)
  if (
    selected.value?.id !== m.id ||
    video.currentTime < cut.start ||
    video.currentTime >= cut.end
  ) {
    video.currentTime = cut.start
  }
  selectedId.value = m.id
  video.play()
}
/** stop at the end of the cut, not the end of a 3-hour video */
function onTime() {
  const video = player.value
  if (video && selected.value && video.currentTime >= selected.value.end) video.pause()
}
function select(m: Moment) {
  selectedId.value = m.id
  player.value?.pause()
  seek(view(m).start)
}
onUnmounted(() => {
  player.value?.pause()
  clearTimeout(saveTimer)
})

let saveTimer: ReturnType<typeof setTimeout> | undefined
function changeCut(start: number, end: number) {
  const id = selected.value!.id
  const before = selected.value!
  drafts.value = new Map(drafts.value).set(id, { start, end })
  seek(start !== before.start ? start : Math.max(start, end - 3)) // show the edge that moved
  clearTimeout(saveTimer)
  saveTimer = setTimeout(() => emit('cut', id, start, end), SAVE_AFTER_MS)
}

function toggle(m: Moment) {
  const next = new Set(picked.value)
  if (next.has(m.id)) next.delete(m.id)
  else next.add(m.id)
  picked.value = next
  emit('picks', [...next])
}
const scoreNames = ['hook', 'payoff', 'standalone'] as const
const count = computed(() => picked.value.size)
</script>

<template>
  <div class="grid items-start gap-5 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
    <!-- preview: the selected moment's cut -->
    <BaseCard class="lg:sticky lg:top-5">
      <video
        v-if="video"
        ref="player"
        :src="video"
        preload="metadata"
        controls
        class="aspect-video w-full rounded-lg bg-black"
        @timeupdate="onTime"
        @play="playing = true"
        @pause="playing = false"
        @loadedmetadata="selected && seek(selected.start)"
      />
      <div v-if="selected" class="mt-4 space-y-3">
        <div class="flex items-start justify-between gap-3">
          <h3 class="font-medium">{{ selected.title }}</h3>
          <span class="shrink-0 text-xs tabular-nums text-muted">
            {{ clock(selected.start) }} · {{ Math.round(selected.end - selected.start) }}s
          </span>
        </div>
        <div class="flex flex-wrap gap-x-4 gap-y-1">
          <span
            v-for="name in scoreNames"
            :key="name"
            class="flex items-center gap-1.5 text-xs text-muted"
          >
            <span class="capitalize">{{ name }}</span>
            <ScoreDot :score="selected.scores[name] ?? 0" />
          </span>
          <span class="flex items-center gap-1.5 text-xs text-muted">
            Signals
            <span class="h-1 w-12 overflow-hidden rounded-full bg-raised">
              <span
                class="block h-full rounded-full bg-accent"
                :style="{ width: `${selected.signal * 100}%` }"
              />
            </span>
          </span>
        </div>
        <CutEditor
          v-if="!readonly"
          :start="selected.start"
          :end="selected.end"
          :duration="duration"
          :now="() => player?.currentTime ?? selected!.start"
          @change="changeCut"
        />
        <p class="text-sm text-muted">{{ selected.reason }}</p>
      </div>
    </BaseCard>

    <!-- the moments, best first -->
    <BaseCard title="Moments">
      <template #actions>
        <span class="text-xs text-muted">
          <span class="text-accent tabular-nums">{{ count }}</span> picked
        </span>
      </template>
      <ol class="-mx-2 -my-2 space-y-1">
        <li
          v-for="(m, i) in list"
          :key="m.id"
          class="group flex cursor-pointer items-center gap-3 rounded-lg px-2 py-2 transition"
          :class="
            selected?.id === m.id ? 'bg-accent/10 ring-1 ring-accent/30' : 'hover:bg-raised/60'
          "
          @click="select(m)"
        >
          <span class="w-5 text-right text-xs tabular-nums text-muted">{{ i + 1 }}</span>
          <button
            class="grid size-8 shrink-0 place-items-center rounded-full transition"
            :class="
              selected?.id === m.id && playing ? 'bg-accent text-bg' : 'bg-raised hover:text-fg'
            "
            :disabled="!video"
            title="Play this cut"
            @click.stop="play(m)"
          >
            <component :is="selected?.id === m.id && playing ? Pause : Play" class="size-3.5" />
          </button>
          <div class="min-w-0 flex-1">
            <p class="truncate text-sm" :class="picked.has(m.id) ? 'text-fg' : 'text-muted'">
              {{ m.title }}
            </p>
            <p class="text-xs tabular-nums text-muted">
              {{ clock(m.start) }} · {{ Math.round(m.end - m.start) }}s
            </p>
          </div>
          <ScoreDot :score="m.score * 10" />
          <button
            v-if="!readonly"
            class="grid size-6 shrink-0 place-items-center rounded-md border transition"
            :class="
              picked.has(m.id)
                ? 'border-accent bg-accent text-bg shadow-[0_0_10px] shadow-accent/40'
                : 'border-line text-transparent hover:border-muted'
            "
            :title="picked.has(m.id) ? 'Picked: will be a clip' : 'Pick as a clip'"
            @click.stop="toggle(m)"
          >
            <Check class="size-3.5" />
          </button>
          <Check v-else-if="picked.has(m.id)" class="size-4 text-accent" />
        </li>
        <li v-if="!list.length" class="py-10 text-center text-sm text-muted">No moments found</li>
      </ol>
    </BaseCard>
  </div>
</template>
