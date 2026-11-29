<script setup lang="ts">
/** Live progress of a working step: one line per action, the last one is happening now. */
defineProps<{ lines: string[] }>()
</script>

<template>
  <div class="mx-auto max-w-md py-16">
    <span
      v-if="!lines.length"
      class="mx-auto block size-5 animate-spin rounded-full border-2 border-accent border-t-transparent"
    />
    <ol class="space-y-2.5 border-l border-line pl-5">
      <li
        v-for="(line, i) in lines"
        :key="i"
        class="relative text-sm"
        :class="i === lines.length - 1 ? 'text-fg' : 'text-muted'"
      >
        <span
          class="absolute top-1.5 -left-[23px] size-1.5 rounded-full"
          :class="i === lines.length - 1 ? 'animate-pulse bg-accent shadow-[0_0_8px] shadow-accent' : 'bg-good'"
        />
        {{ line }}
      </li>
    </ol>
  </div>
</template>
