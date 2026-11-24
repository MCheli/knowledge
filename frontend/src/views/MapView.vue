<script setup>
import { computed, watch } from 'vue'
import * as notesApi from '@/api/notes'
import { useAsync } from '@/composables/useAsync'
import { useNoteLinks } from '@/composables/useNoteLinks'
import PageHeader from '@/components/PageHeader.vue'
import NoteBody from '@/components/NoteBody.vue'
import BaseView from '@/components/BaseView.vue'
import PropertyChips from '@/components/PropertyChips.vue'

const props = defineProps({ name: { type: String, required: true } })
const { data, loading, error, load } = useAsync(async (n) => (await notesApi.getMap(n)).data)
const { handlers } = useNoteLinks()
watch(
  () => props.name,
  (n) => load(n),
  { immediate: true }
)

// The table is shown once, after the curated content, even when the note has no base block.
const hasTableSegment = computed(() =>
  (data.value?.segments || []).some(
    (s) => s.kind === 'base' && data.value.bases[s.index]?.kind === 'map_table'
  )
)
</script>

<template>
  <div class="page" v-on="handlers">
    <p v-if="loading && !data" class="text-sm muted">Loading…</p>
    <p v-else-if="error" class="text-sm text-red-600">{{ error }}</p>
    <template v-else-if="data">
      <PageHeader :title="data.title" :subtitle="`${data.table.rows.length} notes`" />
      <PropertyChips :note="{ ...data, maps: [] }" />
      <div class="mt-4">
        <NoteBody :segments="data.segments" :bases="data.bases" />
        <BaseView v-if="!hasTableSegment" :base="data.table" />
      </div>
    </template>
  </div>
</template>
