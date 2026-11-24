<script setup>
import { onMounted } from 'vue'
import * as notesApi from '@/api/notes'
import { useAsync } from '@/composables/useAsync'
import { useNoteLinks } from '@/composables/useNoteLinks'
import PageHeader from '@/components/PageHeader.vue'
import TypeDot from '@/components/TypeDot.vue'

const { data, loading, error, load } = useAsync(async () => (await notesApi.listMaps()).data.maps)
const { handlers } = useNoteLinks()
onMounted(load)
</script>

<template>
  <div class="page" v-on="handlers">
    <PageHeader title="Maps" subtitle="Hub pages, one per area of life." />
    <p v-if="loading" class="text-sm muted">Loading…</p>
    <p v-else-if="error" class="text-sm text-red-600">{{ error }}</p>
    <div v-else class="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
      <RouterLink
        v-for="m in data"
        :key="m.path"
        :to="{ name: 'map', params: { name: m.name } }"
        :data-note="m.path"
        class="tile"
      >
        <div class="flex items-center gap-2">
          <TypeDot type="map" />
          <span class="font-medium">{{ m.name }}</span>
          <span class="ml-auto text-xs muted">{{ m.member_count }}</span>
        </div>
        <p class="line-clamp-2 text-sm muted">{{ m.summary_short }}</p>
      </RouterLink>
      <p v-if="data && !data.length" class="text-sm muted">No maps in your scope.</p>
    </div>
  </div>
</template>
