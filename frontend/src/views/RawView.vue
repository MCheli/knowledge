<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import * as rawApi from '@/api/raw'
import { useAsync } from '@/composables/useAsync'
import { formatBytes, rawLink } from '@/lib/raw'
import { shortDate } from '@/lib/format'
import PageHeader from '@/components/PageHeader.vue'
import RawCrumbs from '@/components/RawCrumbs.vue'
import RawFileViewer from '@/components/RawFileViewer.vue'

// /raw?path=<folder or file>: the one shareable link shape. The list endpoint answers a file
// path with the file itself (kind "file"), so a cold load, the login return and back/forward
// all land on the same view.
const route = useRoute()
const router = useRouter()
const path = computed(() => String(route.query.path || ''))
const { data, loading, error, load } = useAsync(async (p) => (await rawApi.list(p)).data)
watch(path, (p) => load(p), { immediate: true })

const isFile = computed(() => data.value?.kind === 'file')
const showTranscripts = computed(
  () =>
    !isFile.value &&
    data.value?.has_transcripts &&
    (!path.value || path.value.startsWith('house-transcripts'))
)

// On-demand grep, scoped to the folder on screen.
const query = ref(String(route.query.q || ''))
const results = ref(null)
const searching = ref(false)
const searchError = ref('')

async function runSearch() {
  const q = query.value.trim()
  if (q.length < 2) {
    results.value = null
    return
  }
  searching.value = true
  searchError.value = ''
  try {
    const { data: d } = await rawApi.search(q, path.value)
    results.value = d
  } catch (e) {
    results.value = null
    searchError.value = e?.response?.data?.detail || 'Search failed.'
  } finally {
    searching.value = false
  }
}
function clearSearch() {
  query.value = ''
  results.value = null
}
watch(path, () => (results.value = null))

function open(entry) {
  router.push(rawLink(entry.path))
}
</script>

<template>
  <div v-if="isFile" class="page">
    <RawFileViewer :file="data" />
  </div>
  <div v-else class="page">
    <PageHeader title="Raw files" subtitle="Read-only dumps, not part of the notes or search." />

    <RawCrumbs v-if="data" :crumbs="data.breadcrumbs" class="mb-4" />

    <RouterLink
      v-if="showTranscripts"
      :to="{ name: 'raw-transcripts' }"
      class="tile mb-4 flex-row items-center justify-between"
      data-action="raw-transcripts"
    >
      <span>
        <span class="block font-medium">House transcripts by date</span>
        <span class="block text-sm muted">Calendar of days with a transcript</span>
      </span>
      <span class="muted" aria-hidden="true">→</span>
    </RouterLink>

    <form class="mb-4 flex gap-2" role="search" @submit.prevent="runSearch">
      <input
        v-model="query"
        type="search"
        class="input"
        :placeholder="path ? `Search in ${path}` : 'Search raw files'"
        aria-label="Search raw files"
        enterkeyhint="search"
        minlength="2"
        maxlength="200"
      />
      <button type="submit" class="btn-ghost shrink-0" :disabled="searching">
        {{ searching ? 'Searching…' : 'Search' }}
      </button>
    </form>

    <section v-if="results || searchError" class="mb-6">
      <div class="mb-2 flex items-center justify-between gap-2 text-sm">
        <span class="muted">
          <template v-if="searchError">{{ searchError }}</template>
          <template v-else>
            {{ results.results.length }} match{{ results.results.length === 1 ? '' : 'es' }} in
            {{ results.files_scanned }} files<template v-if="results.truncated">
              · first {{ results.results.length }} shown</template
            ><template v-if="results.timed_out"> · stopped early (time limit)</template>
          </template>
        </span>
        <button type="button" class="btn-ghost px-2 py-1 text-xs" @click="clearSearch">
          Clear
        </button>
      </div>
      <ul
        v-if="results?.results.length"
        class="card divide-y divide-paper-200 p-0 dark:divide-ink-700"
      >
        <li v-for="(r, i) in results.results" :key="i">
          <RouterLink
            :to="rawLink(r.path)"
            class="block px-3 py-2 hover:bg-paper-100 dark:hover:bg-ink-700"
          >
            <span class="block break-all text-xs muted">{{ r.path }}:{{ r.line }}</span>
            <span class="block whitespace-pre-wrap wrap-break-word font-mono text-xs">{{
              r.text
            }}</span>
          </RouterLink>
        </li>
      </ul>
    </section>

    <p v-if="loading && !data" class="text-sm muted">Loading…</p>
    <p v-else-if="error" class="text-sm text-red-600">{{ error }}</p>
    <ul
      v-else-if="data"
      class="card divide-y divide-paper-200 p-0 dark:divide-ink-700"
      data-test="raw-entries"
    >
      <li v-if="!data.entries.length" class="px-3 py-3 text-sm muted">Empty folder.</li>
      <li v-for="e in data.entries" :key="e.path">
        <button
          type="button"
          class="flex w-full items-center gap-3 px-3 py-2 text-left hover:bg-paper-100 dark:hover:bg-ink-700"
          @click="open(e)"
        >
          <svg
            viewBox="0 0 24 24"
            class="h-5 w-5 shrink-0 muted"
            fill="none"
            stroke="currentColor"
            stroke-width="1.8"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
          >
            <path
              v-if="e.kind === 'dir'"
              d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z"
            />
            <path v-else d="M6 3h8l4 4v14H6V3Zm8 0v4h4" />
          </svg>
          <span class="min-w-0 flex-1 break-all text-sm">{{ e.name }}</span>
          <span class="shrink-0 text-xs muted">
            <template v-if="e.kind === 'file'">{{ formatBytes(e.size) }} · </template
            >{{ shortDate(e.modified) }}
          </span>
        </button>
      </li>
    </ul>
  </div>
</template>
