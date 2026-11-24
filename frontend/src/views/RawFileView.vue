<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import * as rawApi from '@/api/raw'
import { useAsync } from '@/composables/useAsync'
import { formatBytes } from '@/lib/raw'
import { shortDate } from '@/lib/format'
import RawCrumbs from '@/components/RawCrumbs.vue'

const route = useRoute()
const path = computed(() => String(route.query.path || ''))
const { data, loading, error, load } = useAsync(async (p) => (await rawApi.file(p)).data)
watch(path, (p) => p && load(p), { immediate: true })

const copied = ref(false)
async function copy() {
  if (!data.value?.content) return
  try {
    await navigator.clipboard.writeText(data.value.content)
    copied.value = true
    setTimeout(() => (copied.value = false), 1500)
  } catch {
    copied.value = false
  }
}

// A transcript file links to its day in the date browser.
const transcriptDate = computed(() => {
  const m = /^house-transcripts\/(?:.*\/)?(\d{4}-\d{2}-\d{2})\.(?:md|txt)$/.exec(
    data.value?.path || ''
  )
  return m ? m[1] : null
})
</script>

<template>
  <div class="page">
    <p v-if="loading && !data" class="text-sm muted">Loading…</p>
    <p v-else-if="error" class="text-sm text-red-600">{{ error }}</p>
    <template v-else-if="data">
      <RawCrumbs :crumbs="data.breadcrumbs" file class="mb-3" />
      <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
        <p class="text-sm muted">{{ formatBytes(data.size) }} · {{ shortDate(data.modified) }}</p>
        <div class="flex flex-wrap items-center gap-1">
          <RouterLink
            v-if="transcriptDate"
            :to="{ name: 'raw-transcript-day', params: { date: transcriptDate } }"
            class="btn-ghost px-2 py-1 text-sm"
            >As transcript</RouterLink
          >
          <button
            v-if="data.content != null"
            type="button"
            class="btn-ghost px-2 py-1 text-sm"
            data-action="copy"
            @click="copy"
          >
            {{ copied ? 'Copied' : 'Copy' }}
          </button>
          <a
            :href="rawApi.downloadUrl(data.path)"
            class="btn-ghost px-2 py-1 text-sm"
            :download="data.name"
            data-action="download"
            >Download</a
          >
        </div>
      </div>
      <pre
        v-if="data.content != null"
        class="card overflow-x-hidden whitespace-pre-wrap break-words p-3 font-mono text-xs leading-5 sm:text-sm"
        data-test="raw-content"
        >{{ data.content }}</pre>
      <p v-else-if="data.too_large" class="card text-sm muted">
        Too large to show here ({{ formatBytes(data.size) }}). Use Download.
      </p>
      <p v-else class="card text-sm muted">Not a text file. Use Download to open it.</p>
    </template>
  </div>
</template>
