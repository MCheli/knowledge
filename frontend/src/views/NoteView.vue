<script setup>
import { ref, watch } from 'vue'
import * as notesApi from '@/api/notes'
import { useAsync } from '@/composables/useAsync'
import { useNoteLinks } from '@/composables/useNoteLinks'
import { useAuthStore } from '@/stores/auth'
import { useNotesStore } from '@/stores/notes'
import PageHeader from '@/components/PageHeader.vue'
import NoteBody from '@/components/NoteBody.vue'
import PropertyChips from '@/components/PropertyChips.vue'
import RelationsCards from '@/components/RelationsCards.vue'
import ObservationsList from '@/components/ObservationsList.vue'
import DiaryTimeline from '@/components/DiaryTimeline.vue'
import BacklinksList from '@/components/BacklinksList.vue'
import NoteChip from '@/components/NoteChip.vue'

const props = defineProps({ path: { type: String, required: true } })
const notes = useNotesStore()
const auth = useAuthStore()
const { data, loading, error, load } = useAsync((p) => notes.fetch(p, { force: true }))
const { handlers } = useNoteLinks()
const backlinks = ref([])
const showBacklinks = ref(false)

watch(
  () => props.path,
  async (p) => {
    showBacklinks.value = false
    backlinks.value = []
    await load(p)
  },
  { immediate: true }
)

async function loadBacklinks() {
  showBacklinks.value = true
  try {
    const { data: d } = await notesApi.getBacklinks(props.path)
    backlinks.value = d.backlinks
  } catch {
    backlinks.value = []
  }
}
</script>

<template>
  <div class="page" v-on="handlers">
    <p v-if="loading && !data" class="text-sm muted">Loading…</p>
    <p v-else-if="error" class="text-sm text-red-600">{{ error }}</p>
    <article v-else-if="data">
      <PageHeader :title="data.title">
        <RouterLink
          v-if="data.can_edit && auth.canEdit"
          :to="{ name: 'note-edit', params: { path: data.path } }"
          class="btn-ghost text-sm"
          data-action="edit"
        >
          Edit
        </RouterLink>
      </PageHeader>
      <PropertyChips :note="data" />
      <p
        v-if="data.front_matter_error"
        class="mt-3 rounded-lg bg-amber-50 p-2 text-xs text-amber-800 dark:bg-amber-950/40 dark:text-amber-300"
      >
        Front matter could not be parsed: {{ data.front_matter_error }}
      </p>

      <div class="mt-5">
        <NoteBody :segments="data.segments" :bases="data.bases" />
      </div>

      <RelationsCards :relations="data.relations" />
      <ObservationsList :observations="data.observations" />

      <DiaryTimeline v-if="data.diary" :days="data.diary.days" />

      <section v-if="data.outgoing.length || data.unresolved.length">
        <h2 class="section-title">Links from this note</h2>
        <div class="flex flex-wrap gap-1.5">
          <NoteChip
            v-for="o in data.outgoing"
            :key="o.path"
            :path="o.path"
            :title="o.title"
            :type="o.type"
          />
          <NoteChip v-for="u in data.unresolved" :key="u" :title="u" :path="null" />
        </div>
      </section>

      <section>
        <h2 class="section-title">Linked from · {{ data.backlinks_count }}</h2>
        <button v-if="!showBacklinks" type="button" class="btn-ghost -ml-3" @click="loadBacklinks">
          Show {{ data.backlinks_count }} backlinks
        </button>
        <BacklinksList v-else :backlinks="backlinks" />
      </section>

      <p class="mt-10 text-xs muted">{{ data.path }} · {{ data.word_count }} words</p>
    </article>
  </div>
</template>
