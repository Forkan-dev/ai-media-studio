<script setup lang="ts">
/** The clips made from a source's picked moments. */
import { RouterLink } from 'vue-router'
import { ChevronRight } from 'lucide-vue-next'
import BaseCard from '@/components/BaseCard.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import type { Clip } from '@/api'
import { clock } from '@/format'

defineProps<{ clips: Clip[] }>()
</script>

<template>
  <BaseCard title="Clips">
    <ul class="-my-2 divide-y divide-line">
      <li v-for="c in clips" :key="c.id">
        <RouterLink :to="`/clipforge/clips/${c.id}`" class="group flex items-center gap-4 py-3">
          <div class="min-w-0 flex-1">
            <p class="truncate text-sm font-medium">{{ c.title }}</p>
            <p class="mt-0.5 flex items-center gap-2 text-xs text-muted">
              <span
                v-if="c.category"
                class="rounded-full bg-accent/10 px-2 py-px text-[11px] text-accent capitalize"
                >{{ c.category }}</span
              >
              <span class="tabular-nums"
                >{{ clock(c.start) }} · {{ Math.round(c.end - c.start) }}s</span
              >
              <span class="capitalize">· {{ c.stage }}</span>
            </p>
          </div>
          <StatusBadge :status="c.status" />
          <ChevronRight
            class="size-4 text-muted transition group-hover:translate-x-0.5 group-hover:text-fg"
          />
        </RouterLink>
      </li>
    </ul>
  </BaseCard>
</template>
