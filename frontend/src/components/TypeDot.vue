<script setup>
import { computed } from 'vue'
import { typeColor } from '@/lib/noteTypes'

const props = defineProps({
  type: { type: String, default: '' },
  size: { type: String, default: 'h-2.5 w-2.5' },
})
const color = computed(() => typeColor(props.type))
</script>

<template>
  <span
    class="inline-block shrink-0 rounded-full"
    :class="size"
    :style="{ backgroundColor: color }"
    :title="type"
  />
</template>
