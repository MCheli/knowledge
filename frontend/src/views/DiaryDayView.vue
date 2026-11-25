<script setup>
import { ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import * as notesApi from '@/api/notes'
import { useAsync } from '@/composables/useAsync'
import { useNoteLinks } from '@/composables/useNoteLinks'
import { useSwipe } from '@/composables/useSwipe'
import { useAuthStore } from '@/stores/auth'
import { longDate } from '@/lib/format'
import NoteBody from '@/components/NoteBody.vue'
import NoteChip from '@/components/NoteChip.vue'
import PropertyChips from '@/components/PropertyChips.vue'
import BacklinksList from '@/components/BacklinksList.vue'

const props = defineProps({ date: { type: String, required: true } })
const router = useRouter()
const auth = useAuthStore()
const { data, loading, error, load } = useAsync(async (d) => (await notesApi.diaryDay(d)).data)
const { handlers } = useNoteLinks()
const page = ref(null)
const backlinks = ref([])
const showBacklinks = ref(false)

watch(
  () => props.date,
  (d) => {
    showBacklinks.value = false
    backlinks.value = []
    load(d)
  },
  { immediate: true }
)

function go(date) {
  if (date) router.push({ name: 'diary-day', params: { date } })
}
useSwipe(page, { onLeft: () => go(data.value?.next), onRight: () => go(data.value?.prev) })

async function loadBacklinks() {
  showBacklinks.value = true
  try {
    const { data: d } = await notesApi.getBacklinks(data.value.path)
    backlinks.value = d.backlinks
  } catch {
    backlinks.value = []
  }
}
</script>

<template>
  <div ref="page" class="page" v-on="handlers">
    <nav class="mb-4 flex items-center justify-between gap-2 text-sm">
      <button
        type="button"
        class="btn-ghost min-w-0 px-2 sm:px-3"
        :disabled="!data?.prev"
        :class="!data?.prev ? 'opacity-40' : ''"
        @click="go(data?.prev)"
      >
        <span class="truncate">← {{ data?.prev || 'Earlier' }}</span>
      </button>
      <RouterLink
        :to="{ name: 'diary', query: { year: date.slice(0, 4) } }"
        class="btn-ghost shrink-0 px-2 sm:px-3"
      >
        Calendar
      </RouterLink>
      <button
        type="button"
        class="btn-ghost min-w-0 px-2 sm:px-3"
        :disabled="!data?.next"
        :class="!data?.next ? 'opacity-40' : ''"
        @click="go(data?.next)"
      >
        <span class="truncate">{{ data?.next || 'Later' }} →</span>
      </button>
    </nav>

    <p v-if="loading && !data" class="text-sm muted">Loading…</p>
    <p v-else-if="error" class="text-sm text-red-600">{{ error }}</p>
    <article v-else-if="data">
      <div class="flex flex-wrap items-end justify-between gap-2">
        <h1 class="text-2xl font-semibold tracking-tight sm:text-3xl">
          {{ data.heading || longDate(date) }}
        </h1>
        <RouterLink
          v-if="data.can_edit && auth.canEdit"
          :to="{ name: 'note-edit', params: { path: data.path } }"
          class="btn-ghost text-sm"
          data-action="edit"
        >
          Edit
        </RouterLink>
      </div>
      <div class="mt-2 flex flex-wrap gap-1.5 text-sm">
        <RouterLink
          v-if="data.summaries.month"
          :to="{ name: 'note', params: { path: data.summaries.month.path } }"
          class="chip hover:border-accent-500"
        >
          {{ data.summaries.month.heading || 'Month summary' }}
        </RouterLink>
        <RouterLink
          v-if="data.summaries.year"
          :to="{ name: 'note', params: { path: data.summaries.year.path } }"
          class="chip hover:border-accent-500"
        >
          {{ data.summaries.year.heading || 'Year summary' }}
        </RouterLink>
      </div>
      <div class="mt-3">
        <PropertyChips :note="{ ...data, type: null, title: null }" />
      </div>

      <section v-if="data.linked.length" class="mt-4">
        <div class="flex flex-wrap gap-1.5">
          <NoteChip
            v-for="o in data.linked"
            :key="o.path"
            :path="o.path"
            :title="o.title"
            :type="o.type"
          />
        </div>
      </section>

      <div class="mt-5">
        <NoteBody :segments="data.segments" :bases="data.bases" />
      </div>

      <section>
        <h2 class="section-title">Linked from · {{ data.backlinks_count }}</h2>
        <button v-if="!showBacklinks" type="button" class="btn-ghost -ml-3" @click="loadBacklinks">
          Show backlinks
        </button>
        <BacklinksList v-else :backlinks="backlinks" />
      </section>
    </article>
  </div>
</template>
