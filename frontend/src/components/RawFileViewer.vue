<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { downloadUrl } from '@/api/raw'
import { formatBytes, rawShareUrl } from '@/lib/raw'
import { shortDate } from '@/lib/format'
import RawCrumbs from '@/components/RawCrumbs.vue'

// One raw file (the /raw/file payload): breadcrumbs back to its folders, copy, link, download.
const props = defineProps({ file: { type: Object, required: true } })
const router = useRouter()

const copied = ref('')
async function copyText(what, text) {
  try {
    await navigator.clipboard.writeText(text)
    copied.value = what
    setTimeout(() => copied.value === what && (copied.value = ''), 1500)
  } catch {
    copied.value = ''
  }
}
const copy = () => props.file.content != null && copyText('content', props.file.content)
const copyLink = () => copyText('link', rawShareUrl(router, props.file.path))

// A transcript file links to its day in the date browser.
const transcriptDate = computed(() => {
  const m = /^house-transcripts\/(?:.*\/)?(\d{4}-\d{2}-\d{2})\.(?:md|txt)$/.exec(
    props.file.path || ''
  )
  return m ? m[1] : null
})
</script>

<template>
  <div>
    <RawCrumbs :crumbs="file.breadcrumbs" file class="mb-3" />
    <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
      <p class="text-sm muted">{{ formatBytes(file.size) }} · {{ shortDate(file.modified) }}</p>
      <div class="flex flex-wrap items-center gap-1">
        <RouterLink
          v-if="transcriptDate"
          :to="{ name: 'raw-transcript-day', params: { date: transcriptDate } }"
          class="btn-ghost px-2 py-1 text-sm"
          >As transcript</RouterLink
        >
        <button
          v-if="file.content != null"
          type="button"
          class="btn-ghost px-2 py-1 text-sm"
          data-action="copy"
          @click="copy"
        >
          {{ copied === 'content' ? 'Copied' : 'Copy' }}
        </button>
        <button
          type="button"
          class="btn-ghost px-2 py-1 text-sm"
          data-action="copy-link"
          @click="copyLink"
        >
          {{ copied === 'link' ? 'Link copied' : 'Copy link' }}
        </button>
        <a
          :href="downloadUrl(file.path)"
          class="btn-ghost px-2 py-1 text-sm"
          :download="file.name"
          data-action="download"
          >Download</a
        >
      </div>
    </div>
    <pre
      v-if="file.content != null"
      class="card overflow-x-hidden whitespace-pre-wrap wrap-break-word p-3 font-mono text-xs leading-5 sm:text-sm"
      data-test="raw-content"
      >{{ file.content }}</pre>
    <p v-else-if="file.too_large" class="card text-sm muted">
      Too large to show here ({{ formatBytes(file.size) }}). Use Download.
    </p>
    <p v-else class="card text-sm muted">Not a text file. Use Download to open it.</p>
  </div>
</template>
