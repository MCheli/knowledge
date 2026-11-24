<script setup>
import { useNoteLinks } from '@/composables/useNoteLinks'
import BaseView from '@/components/BaseView.vue'

defineProps({
  segments: { type: Array, default: () => [] },
  bases: { type: Array, default: () => [] },
})
const { handlers } = useNoteLinks()
</script>

<template>
  <div v-on="handlers">
    <template v-for="(seg, i) in segments" :key="i">
      <div v-if="seg.kind === 'html'" class="prose-note" v-html="seg.html" />
      <BaseView v-else-if="seg.kind === 'base' && bases[seg.index]" :base="bases[seg.index]" />
    </template>
  </div>
</template>
