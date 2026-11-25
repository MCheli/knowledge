<script setup>
import { onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useSearch } from '@/composables/useSearch'
import { useNoteLinks } from '@/composables/useNoteLinks'
import { NOTE_TYPE_COLORS, typeLabel } from '@/lib/noteTypes'
import SearchResults from '@/components/SearchResults.vue'
import PageHeader from '@/components/PageHeader.vue'

const route = useRoute()
const router = useRouter()
const { query, results, loading, params } = useSearch({ limit: 50 })
const { handlers } = useNoteLinks()
const input = ref(null)
const types = [
  'person',
  'place',
  'project',
  'technology',
  'organisation',
  'event',
  'topic',
  'thing',
  'map',
  'diary',
]
const selectedType = ref('')
const includeDiary = ref(true)

onMounted(() => {
  query.value = String(route.query.q || '')
  input.value?.focus()
})
watch(query, (q) => {
  const next = q.trim() ? { q: q.trim() } : {}
  if ((route.query.q || '') !== (next.q || '')) router.replace({ name: 'search', query: next })
})
watch([selectedType, includeDiary], () => {
  params.value = {
    ...(selectedType.value ? { type: selectedType.value } : {}),
    include_diary: includeDiary.value,
  }
})
</script>

<template>
  <div class="page" v-on="handlers">
    <PageHeader title="Search" />
    <input
      ref="input"
      v-model="query"
      type="search"
      class="input py-3 text-base"
      placeholder="Search titles, aliases and text…"
      autocomplete="off"
      enterkeyhint="search"
    />
    <div class="mt-3 flex flex-wrap items-center gap-1.5">
      <button
        type="button"
        class="chip"
        :class="!selectedType ? 'border-accent-500 text-accent-700 dark:text-accent-400' : ''"
        @click="selectedType = ''"
      >
        All
      </button>
      <button
        v-for="t in types"
        :key="t"
        type="button"
        class="chip"
        :class="selectedType === t ? 'border-accent-500 text-accent-700 dark:text-accent-400' : ''"
        @click="selectedType = selectedType === t ? '' : t"
      >
        <span class="h-2 w-2 rounded-full" :style="{ backgroundColor: NOTE_TYPE_COLORS[t] }" />
        {{ typeLabel(t) }}
      </button>
      <label class="ml-auto flex items-center gap-1 text-xs muted">
        <input v-model="includeDiary" type="checkbox" /> diary days
      </label>
    </div>
    <div class="card mt-3 p-2">
      <SearchResults :results="results" :loading="loading" :query="query" />
      <p v-if="!query" class="px-2 py-3 text-sm muted">
        Results rank title and alias matches first; the last word matches as a prefix.
      </p>
    </div>
  </div>
</template>
