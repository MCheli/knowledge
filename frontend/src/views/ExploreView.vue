<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import * as notesApi from '@/api/notes'
import { useSearch } from '@/composables/useSearch'
import { useNoteLinks } from '@/composables/useNoteLinks'
import { typeLabel } from '@/lib/noteTypes'
import { noteRoute } from '@/lib/routes'
import PageHeader from '@/components/PageHeader.vue'
import NoteListItem from '@/components/NoteListItem.vue'
import NoteChip from '@/components/NoteChip.vue'
import TypeDot from '@/components/TypeDot.vue'

const { handlers } = useNoteLinks()
const facets = ref(null)
const filters = reactive({
  type: '',
  map: '',
  tag: '',
  status: '',
  from: '',
  to: '',
  include_diary: false,
})
const sort = ref('updated')
const result = ref({ total: 0, items: [] })
const loading = ref(false)
const mode = ref('filters') // filters | co-mentions

async function loadFacets() {
  try {
    facets.value = (await notesApi.facets()).data
  } catch {
    facets.value = null
  }
}

async function run() {
  loading.value = true
  try {
    const params = { sort: sort.value, limit: 100 }
    for (const [k, v] of Object.entries(filters)) if (v) params[k] = v
    result.value = (await notesApi.explore(params)).data
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  loadFacets()
  run()
})
watch([filters, sort], run, { deep: true })

function toggle(key, value) {
  filters[key] = filters[key] === value ? '' : value
}
function pickYear(y) {
  if (filters.from === `${y}-01-01`) {
    filters.from = ''
    filters.to = ''
  } else {
    filters.from = `${y}-01-01`
    filters.to = `${y}-12-31`
  }
}
const yearSelected = computed(() => (filters.from ? filters.from.slice(0, 4) : ''))

// --- co-mentions ------------------------------------------------------------
const picked = ref([])
const { query: pickQuery, results: pickResults } = useSearch({ limit: 8 })
const co = ref({ days: [], related: [] })
const coLoading = ref(false)

function addPick(note) {
  if (!picked.value.some((p) => p.path === note.path)) picked.value.push(note)
  pickQuery.value = ''
}
function removePick(path) {
  picked.value = picked.value.filter((p) => p.path !== path)
}
watch(
  picked,
  async (list) => {
    if (!list.length) {
      co.value = { days: [], related: [] }
      return
    }
    coLoading.value = true
    try {
      co.value = (await notesApi.coMentions(list.map((p) => p.path))).data
    } finally {
      coLoading.value = false
    }
  },
  { deep: true }
)
</script>

<template>
  <div class="page" v-on="handlers">
    <PageHeader
      title="Explore"
      subtitle="Filter by type, map, tag, status and year, or find days that mention several notes together."
    >
      <div class="flex rounded-lg border border-paper-300 p-0.5 text-sm dark:border-ink-600">
        <button
          type="button"
          class="rounded-md px-3 py-1"
          :class="mode === 'filters' ? 'bg-accent-600 text-white' : ''"
          @click="mode = 'filters'"
        >
          Filters
        </button>
        <button
          type="button"
          class="rounded-md px-3 py-1"
          :class="mode === 'co-mentions' ? 'bg-accent-600 text-white' : ''"
          @click="mode = 'co-mentions'"
        >
          Co-mentions
        </button>
      </div>
    </PageHeader>

    <template v-if="mode === 'filters'">
      <div v-if="facets" class="space-y-3">
        <div class="flex flex-wrap gap-1.5">
          <button
            v-for="f in facets.type"
            :key="f.value"
            type="button"
            class="chip"
            :class="
              filters.type === f.value
                ? 'border-accent-500 text-accent-700 dark:text-accent-400'
                : ''
            "
            @click="toggle('type', f.value)"
          >
            <TypeDot :type="f.value" size="h-2 w-2" /> {{ typeLabel(f.value) }}
            <span class="muted">{{ f.count }}</span>
          </button>
        </div>
        <div class="flex flex-wrap gap-1.5">
          <button
            v-for="f in facets.map"
            :key="f.value"
            type="button"
            class="chip"
            :class="
              filters.map === f.value
                ? 'border-accent-500 text-accent-700 dark:text-accent-400'
                : ''
            "
            @click="toggle('map', f.value)"
          >
            {{ f.value }} <span class="muted">{{ f.count }}</span>
          </button>
        </div>
        <div class="flex flex-wrap gap-1.5">
          <button
            v-for="f in facets.status"
            :key="f.value"
            type="button"
            class="chip"
            :class="
              filters.status === f.value
                ? 'border-accent-500 text-accent-700 dark:text-accent-400'
                : ''
            "
            @click="toggle('status', f.value)"
          >
            {{ f.value }} <span class="muted">{{ f.count }}</span>
          </button>
          <button
            v-for="f in facets.year"
            :key="f.value"
            type="button"
            class="chip"
            :class="
              yearSelected === String(f.value)
                ? 'border-accent-500 text-accent-700 dark:text-accent-400'
                : ''
            "
            @click="pickYear(f.value)"
          >
            {{ f.value }} <span class="muted">{{ f.count }}</span>
          </button>
        </div>
        <details class="text-sm">
          <summary class="cursor-pointer muted">Tags ({{ facets.tag.length }})</summary>
          <div class="mt-2 flex flex-wrap gap-1.5">
            <button
              v-for="f in facets.tag"
              :key="f.value"
              type="button"
              class="chip"
              :class="
                filters.tag === f.value
                  ? 'border-accent-500 text-accent-700 dark:text-accent-400'
                  : ''
              "
              @click="toggle('tag', f.value)"
            >
              #{{ f.value }} <span class="muted">{{ f.count }}</span>
            </button>
          </div>
        </details>
        <div class="flex flex-wrap items-center gap-3 text-sm">
          <label class="flex items-center gap-1"
            ><input v-model="filters.include_diary" type="checkbox" /> include diary days</label
          >
          <label class="flex items-center gap-1"
            >from <input v-model="filters.from" type="date" class="input w-auto py-1"
          /></label>
          <label class="flex items-center gap-1"
            >to <input v-model="filters.to" type="date" class="input w-auto py-1"
          /></label>
          <select v-model="sort" class="input w-auto py-1">
            <option value="updated">Recently updated</option>
            <option value="title">Title</option>
            <option value="date">Date</option>
            <option value="words">Longest</option>
          </select>
        </div>
      </div>

      <section class="mt-4">
        <h2 class="section-title">{{ result.total }} notes</h2>
        <ul class="card divide-y divide-paper-200 p-2 dark:divide-ink-700">
          <li v-for="n in result.items" :key="n.path"><NoteListItem :note="n" /></li>
          <li v-if="!result.items.length" class="px-2 py-3 text-sm muted">
            {{ loading ? 'Loading…' : 'No notes match.' }}
          </li>
        </ul>
      </section>
    </template>

    <template v-else>
      <div class="card">
        <p class="mb-2 text-sm muted">
          Pick two or more notes; the diary days that mention all of them appear below, with what
          else those days mention.
        </p>
        <div class="flex flex-wrap gap-1.5">
          <span v-for="p in picked" :key="p.path" class="chip">
            <TypeDot :type="p.type" size="h-2 w-2" /> {{ p.title }}
            <button type="button" class="ml-1 muted hover:text-red-600" @click="removePick(p.path)">
              ×
            </button>
          </span>
        </div>
        <input
          v-model="pickQuery"
          class="input mt-2"
          placeholder="Add a note…"
          autocomplete="off"
        />
        <ul
          v-if="pickQuery && pickResults.length"
          class="mt-1 divide-y divide-paper-200 rounded-lg border border-paper-200 dark:divide-ink-700 dark:border-ink-700"
        >
          <li v-for="r in pickResults.filter((x) => !x.is_diary_day)" :key="r.path">
            <button
              type="button"
              class="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-paper-100 dark:hover:bg-ink-700"
              @click="addPick(r)"
            >
              <TypeDot :type="r.type" size="h-2 w-2" /> {{ r.title }}
            </button>
          </li>
        </ul>
      </div>

      <section v-if="picked.length" class="mt-4">
        <h2 class="section-title">{{ co.days.length }} days mention all of them</h2>
        <ul class="card divide-y divide-paper-200 p-2 dark:divide-ink-700">
          <li v-for="d in co.days" :key="d.path">
            <RouterLink
              :to="noteRoute(d.path)"
              :data-note="d.path"
              class="block rounded-lg px-2 py-2 hover:bg-paper-100 dark:hover:bg-ink-800"
            >
              <span class="font-medium">{{ d.heading || d.date }}</span>
              <p class="line-clamp-2 text-sm muted">{{ d.summary_short }}</p>
            </RouterLink>
          </li>
          <li v-if="!co.days.length" class="px-2 py-3 text-sm muted">
            {{ coLoading ? 'Loading…' : 'No day mentions all of these together.' }}
          </li>
        </ul>
        <h2 v-if="co.related.length" class="section-title">Also mentioned on those days</h2>
        <div class="flex flex-wrap gap-1.5">
          <NoteChip
            v-for="r in co.related"
            :key="r.path"
            :path="r.path"
            :title="`${r.title} · ${r.days}`"
            :type="r.type"
          />
        </div>
      </section>
    </template>
  </div>
</template>
