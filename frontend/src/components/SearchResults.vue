<script setup>
import NoteListItem from '@/components/NoteListItem.vue'

defineProps({
  results: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  query: { type: String, default: '' },
  activeIndex: { type: Number, default: -1 },
})
</script>

<template>
  <div>
    <p v-if="loading && !results.length" class="px-2 py-3 text-sm muted">Searching…</p>
    <p v-else-if="query && !results.length && !loading" class="px-2 py-3 text-sm muted">
      No notes match “{{ query }}”.
    </p>
    <ul v-else class="divide-y divide-paper-200 dark:divide-ink-700">
      <li
        v-for="(r, i) in results"
        :key="r.path"
        :class="i === activeIndex ? 'rounded-lg bg-accent-600/10' : ''"
      >
        <NoteListItem :note="r" />
      </li>
    </ul>
  </div>
</template>
