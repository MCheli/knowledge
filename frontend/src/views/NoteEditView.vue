<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRouter } from 'vue-router'
import * as editorApi from '@/api/editor'
import { useNotesStore } from '@/stores/notes'
import { noteRoute } from '@/lib/routes'
import { editorBody, touchUpdated } from '@/lib/frontMatter'
import { PHONE_QUERY } from '@/lib/nav'
import MarkdownEditor from '@/components/editor/MarkdownEditor.vue'
import EditorToolbar from '@/components/editor/EditorToolbar.vue'
import PropertiesPanel from '@/components/editor/PropertiesPanel.vue'
import MergeView from '@/components/editor/MergeView.vue'

const props = defineProps({ path: { type: String, required: true } })
const router = useRouter()
const notes = useNotesStore()

const loading = ref(true)
const loadError = ref('')
const raw = ref(null) // what we loaded: { text, hash, front_matter, body, ... }
const frontMatter = ref({})
const body = ref('')
const config = ref({ maps: [], types: [] })
const editor = ref(null)
const showProps = ref(false)
const saving = ref(false)
const saveError = ref('')
const conflict = ref(null) // the 409 detail's `current`
const phone = ref(false)
let leaving = false

const title = computed(() => frontMatter.value.title || raw.value?.path?.split('/').pop() || '')
const dirty = computed(
  () =>
    !!raw.value &&
    (body.value !== raw.value.body ||
      JSON.stringify(frontMatter.value) !== JSON.stringify(raw.value.front_matter))
)

function detectPhone() {
  phone.value = window.matchMedia?.(PHONE_QUERY).matches ?? false
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const [{ data }, cfg] = await Promise.all([
      editorApi.getRaw(props.path),
      editorApi.editorConfig().catch(() => ({ data: { maps: [], types: [] } })),
    ])
    if (!data.can_edit) {
      loadError.value = 'You cannot edit this note.'
    } else if (!data.editor_enabled) {
      loadError.value = 'Editing is turned off on this deployment (no basic-memory endpoint).'
    }
    raw.value = { ...data, body: editorBody(data.body) }
    frontMatter.value = { ...data.front_matter }
    body.value = raw.value.body
    config.value = cfg.data
  } catch (e) {
    loadError.value = editorApi.errorMessage(e, 'Could not load the note.')
  } finally {
    loading.value = false
  }
}

async function save(overrideHash = null) {
  if (saving.value || !raw.value) return
  saving.value = true
  saveError.value = ''
  const fm = touchUpdated(frontMatter.value)
  try {
    const { data } = await editorApi.saveNote(props.path, {
      front_matter: fm,
      body: body.value,
      base_hash: overrideHash || raw.value.hash,
    })
    raw.value = { ...data, body: editorBody(data.body ?? body.value) }
    frontMatter.value = { ...(data.front_matter || fm) }
    body.value = raw.value.body
    notes.invalidate()
    leaving = true
    router.push(noteRoute(data.path || props.path))
  } catch (e) {
    const detail = editorApi.conflictOf(e)
    if (detail && detail.current) {
      conflict.value = { ...detail.current, body: editorBody(detail.current.body) }
    } else if (detail) {
      saveError.value = 'The note was deleted while you were editing it.'
    } else {
      saveError.value = editorApi.errorMessage(e, 'Save failed.')
    }
  } finally {
    saving.value = false
  }
}

function resolveConflict({ body: mergedBody, frontMatter: fm }) {
  body.value = mergedBody
  if (fm) frontMatter.value = { ...fm }
  const theirsHash = conflict.value.hash
  conflict.value = null
  save(theirsHash)
}

function cancel() {
  leaving = true
  router.push(noteRoute(props.path))
}

function guardUnload(e) {
  if (dirty.value && !leaving) {
    e.preventDefault()
    e.returnValue = ''
  }
}

onBeforeRouteLeave(() => {
  if (leaving || !dirty.value) return true
  return window.confirm('You have unsaved changes. Leave without saving?')
})

onMounted(() => {
  detectPhone()
  window.addEventListener('resize', detectPhone)
  window.addEventListener('beforeunload', guardUnload)
  load()
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', detectPhone)
  window.removeEventListener('beforeunload', guardUnload)
})
watch(() => props.path, load)
</script>

<template>
  <div class="flex h-dvh flex-col bg-paper-50 dark:bg-ink-900">
    <header
      class="flex items-center gap-2 border-b border-paper-200 px-3 py-2 safe-top dark:border-ink-700"
    >
      <button
        type="button"
        class="btn-ghost px-2 py-1 text-sm"
        data-action="cancel"
        @click="cancel"
      >
        Cancel
      </button>
      <h1 class="min-w-0 flex-1 truncate text-center text-sm font-semibold sm:text-base">
        {{ title }}<span v-if="dirty" class="muted"> •</span>
      </h1>
      <button
        type="button"
        class="btn-ghost px-2 py-1 text-sm"
        :class="showProps ? 'text-accent-700 dark:text-accent-400' : ''"
        data-action="toggle-properties"
        @click="showProps = !showProps"
      >
        Properties
      </button>
      <button
        type="button"
        class="btn-primary px-3 py-1 text-sm"
        :disabled="saving || !raw || !!loadError"
        data-action="save"
        @click="save()"
      >
        {{ saving ? 'Saving…' : 'Save' }}
      </button>
    </header>

    <p v-if="loading" class="p-4 text-sm muted">Loading…</p>
    <p
      v-else-if="loadError"
      class="m-4 rounded-lg bg-red-50 p-3 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300"
    >
      {{ loadError }}
    </p>

    <template v-else-if="conflict">
      <div class="mx-auto w-full max-w-5xl flex-1 overflow-y-auto px-4 py-4">
        <MergeView
          :theirs="conflict.body"
          :mine="body"
          :theirs-front-matter="conflict.front_matter"
          :mine-front-matter="frontMatter"
          @resolve="resolveConflict"
          @cancel="conflict = null"
        />
      </div>
    </template>

    <template v-else-if="raw">
      <div class="mx-auto flex w-full max-w-5xl flex-1 flex-col overflow-hidden px-3 sm:px-6">
        <p
          v-if="saveError"
          class="mt-2 rounded-lg bg-red-50 p-2 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300"
        >
          {{ saveError }}
        </p>
        <div v-if="showProps" class="card mt-3 max-h-[45dvh] overflow-y-auto">
          <PropertiesPanel
            v-model="frontMatter"
            :maps="config.maps"
            :types="config.types"
            uid="edit"
          />
        </div>
        <EditorToolbar v-if="!phone" :editor="editor" class="mt-3" />
        <!-- On a phone, room for the formatting toolbar and the tab bar below it. -->
        <div
          class="min-h-0 flex-1 overflow-hidden"
          :class="phone ? 'pb-[calc(var(--tabbar-top)+3.5rem)]' : 'mt-2'"
        >
          <MarkdownEditor ref="editor" v-model="body" class="h-full" autofocus @save="save()" />
        </div>
      </div>
      <EditorToolbar v-if="phone" :editor="editor" phone @save="save()" />
    </template>
  </div>
</template>
