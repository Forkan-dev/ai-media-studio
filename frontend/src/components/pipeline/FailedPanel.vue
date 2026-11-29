<script setup lang="ts">
/** A failed step: what went wrong, and Retry. */
import { AlertTriangle, RotateCcw } from 'lucide-vue-next'
import BaseButton from '@/components/BaseButton.vue'

defineProps<{ error: string; busy?: boolean }>()
const emit = defineEmits<{ retry: [] }>()
</script>

<template>
  <div class="grid place-items-center gap-4 py-20 text-center">
    <AlertTriangle class="size-6 text-bad" />
    <p class="max-w-xl text-sm text-muted">{{ error }}</p>
    <BaseButton :loading="busy" @click="emit('retry')"><RotateCcw class="size-4" />Retry</BaseButton>
  </div>
</template>
