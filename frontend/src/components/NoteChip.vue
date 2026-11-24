<script setup>
import { computed } from 'vue'
import { noteRoute } from '@/lib/routes'
import TypeDot from '@/components/TypeDot.vue'

const props = defineProps({
  path: { type: String, default: null },
  title: { type: String, required: true },
  type: { type: String, default: '' },
  muted: { type: Boolean, default: false },
})
const route = computed(() => (props.path ? noteRoute(props.path) : null))
</script>

<template>
  <RouterLink
    v-if="route"
    :to="route"
    :data-note="path"
    class="chip hover:border-accent-500 hover:text-accent-700 dark:hover:text-accent-400"
  >
    <TypeDot :type="type" size="h-2 w-2" />
    <span class="truncate">{{ title }}</span>
  </RouterLink>
  <span v-else class="chip opacity-70" :title="muted ? 'Not in your scope' : 'No note'">
    <span class="truncate">{{ title }}</span>
  </span>
</template>
