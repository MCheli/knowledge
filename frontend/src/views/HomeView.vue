<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import * as notesApi from '@/api/notes'
import { useSearch } from '@/composables/useSearch'
import { useNoteLinks } from '@/composables/useNoteLinks'
import { todayIso, longDate } from '@/lib/format'
import { noteRoute } from '@/lib/routes'
import SearchResults from '@/components/SearchResults.vue'
import NoteListItem from '@/components/NoteListItem.vue'
import TypeDot from '@/components/TypeDot.vue'

const router = useRouter()
const { query, results, loading } = useSearch({ limit: 8 })
const { handlers } = useNoteLinks()
const onThisDay = ref([])
const recent = ref([])
const maps = ref([])
const today = todayIso()

onMounted(async () => {
  const [otd, rec, mp] = await Promise.allSettled([
    notesApi.onThisDay(today),
    notesApi.recent({ limit: 10 }),
    notesApi.listMaps(),
  ])
  if (otd.status === 'fulfilled') onThisDay.value = otd.value.data.days
  if (rec.status === 'fulfilled') recent.value = rec.value.data.items
  if (mp.status === 'fulfilled') maps.value = mp.value.data.maps
})

function submit() {
  const q = query.value.trim()
  if (results.value[0]) router.push(noteRoute(results.value[0].path))
  else if (q) router.push({ name: 'search', query: { q } })
}
</script>

<template>
  <div class="page" v-on="handlers">
    <header class="mb-6 mt-2">
      <h1 class="text-3xl font-semibold tracking-tight">Knowledge</h1>
      <p class="mt-1 text-sm muted">{{ longDate(today) }}</p>
    </header>

    <form class="relative" @submit.prevent="submit">
      <input
        v-model="query"
        class="input py-3 text-base"
        type="search"
        placeholder="Search people, places, projects, diary…"
        autocomplete="off"
        enterkeyhint="search"
      />
      <span class="kbd-hint absolute right-3 top-3.5 hidden text-xs muted md:block">⌘K</span>
    </form>
    <div v-if="query" class="card mt-2 p-2">
      <SearchResults :results="results" :loading="loading" :query="query" />
      <RouterLink
        v-if="results.length"
        :to="{ name: 'search', query: { q: query } }"
        class="block px-2 py-2 text-sm text-accent-700 hover:underline dark:text-accent-400"
      >
        All results for “{{ query }}” →
      </RouterLink>
    </div>

    <template v-if="!query">
      <RouterLink
        to="/drift"
        class="tile mt-4 flex-row items-center gap-3 py-3"
        data-action="open-drift"
      >
        <span
          class="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#0b1024] text-[#5eead4]"
        >
          <svg
            viewBox="0 0 24 24"
            class="h-6 w-6"
            fill="none"
            stroke="currentColor"
            stroke-width="1.8"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <path
              d="M12 7a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Zm-6.5 13a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Zm13 0a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5ZM10.8 6.9 6.7 13m6.5-6.1 4.1 6.1M8 17.5h8"
            />
          </svg>
        </span>
        <span class="min-w-0">
          <span class="block font-medium">Open Drift</span>
          <span class="block text-xs muted">
            Fly through your notes as a graph: 3D on a desktop, 2D on a phone.
          </span>
        </span>
      </RouterLink>

      <section v-if="onThisDay.length">
        <h2 class="section-title">On this day</h2>
        <ul class="card divide-y divide-paper-200 p-2 dark:divide-ink-700">
          <li v-for="d in onThisDay" :key="d.path">
            <NoteListItem :note="{ ...d, is_diary_day: true, type: 'diary' }" />
          </li>
        </ul>
      </section>

      <section>
        <h2 class="section-title">Maps</h2>
        <div class="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
          <RouterLink
            v-for="m in maps"
            :key="m.path"
            :to="{ name: 'map', params: { name: m.name } }"
            :data-note="m.path"
            class="tile"
          >
            <div class="flex items-center gap-2">
              <TypeDot type="map" />
              <span class="truncate font-medium">{{ m.name }}</span>
            </div>
            <span class="text-xs muted">{{ m.member_count }} notes</span>
          </RouterLink>
        </div>
        <p v-if="!maps.length" class="text-sm muted">No maps in your scope yet.</p>
      </section>

      <section>
        <h2 class="section-title">Recently changed</h2>
        <ul class="card divide-y divide-paper-200 p-2 dark:divide-ink-700">
          <li v-for="n in recent" :key="n.path">
            <NoteListItem :note="n" />
          </li>
          <li v-if="!recent.length" class="px-2 py-3 text-sm muted">Nothing to show.</li>
        </ul>
      </section>
    </template>
  </div>
</template>
