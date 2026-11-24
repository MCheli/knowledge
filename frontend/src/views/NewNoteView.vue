<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import * as editorApi from '@/api/editor'
import { useNotesStore } from '@/stores/notes'
import { TYPE_OPTIONS } from '@/lib/frontMatter'
import ChipInput from '@/components/editor/ChipInput.vue'
import PageHeader from '@/components/PageHeader.vue'

const route = useRoute()
const router = useRouter()
const notes = useNotesStore()

const config = ref(null)
const folder = ref(String(route.query.folder || 'knowledge'))
const title = ref('')
const type = ref(String(route.query.type || ''))
const maps = ref(route.query.map ? [String(route.query.map)] : [])
const error = ref('')
const creating = ref(false)

const types = computed(() => [...new Set([...TYPE_OPTIONS, ...(config.value?.types || [])])].sort())
const template = computed(() => {
  const list = config.value?.templates || []
  const f = folder.value.split('/')[0].toLowerCase()
  return (
    list.find((t) => t.name.toLowerCase() === f) ||
    list.find((t) => type.value && t.name.toLowerCase() === type.value.toLowerCase()) ||
    list.find(
      (t) => type.value && t.types.map((x) => x.toLowerCase()).includes(type.value.toLowerCase())
    ) ||
    null
  )
})

onMounted(async () => {
  try {
    const { data } = await editorApi.editorConfig()
    config.value = data
    if (!data.enabled) error.value = 'Editing is turned off on this deployment.'
    else if (!data.can_edit) error.value = 'You do not have edit access.'
    else if (data.folders.length && !data.folders.includes(folder.value)) {
      folder.value = data.folders.includes('knowledge') ? 'knowledge' : data.folders[0]
    }
  } catch (e) {
    error.value = editorApi.errorMessage(e, 'Could not load the editor settings.')
  }
})

async function create() {
  if (creating.value) return
  error.value = ''
  creating.value = true
  try {
    const { data } = await editorApi.createNote({
      folder: folder.value.trim(),
      title: title.value.trim(),
      type: type.value.trim() || null,
      maps: maps.value,
    })
    notes.invalidate()
    router.push({ name: 'note-edit', params: { path: data.path } })
  } catch (e) {
    error.value = editorApi.errorMessage(e, 'Could not create the note.')
  } finally {
    creating.value = false
  }
}
</script>

<template>
  <div class="page">
    <PageHeader
      title="New note"
      subtitle="A note is created from the matching template, then opened in the editor."
    />
    <form class="card max-w-xl space-y-3 text-sm" @submit.prevent="create">
      <label class="block">
        <span class="mb-1 block text-xs font-medium muted">Title</span>
        <input
          v-model="title"
          class="input"
          required
          autofocus
          placeholder="Who, what or where"
          data-field="title"
        />
      </label>
      <div class="grid gap-3 sm:grid-cols-2">
        <label class="block">
          <span class="mb-1 block text-xs font-medium muted">Folder</span>
          <input
            v-model="folder"
            class="input"
            list="new-note-folders"
            required
            autocapitalize="off"
            data-field="folder"
          />
          <datalist id="new-note-folders">
            <option v-for="f in config?.folders || []" :key="f" :value="f" />
          </datalist>
        </label>
        <label class="block">
          <span class="mb-1 block text-xs font-medium muted">Type</span>
          <input
            v-model="type"
            class="input"
            list="new-note-types"
            autocapitalize="off"
            data-field="type"
          />
          <datalist id="new-note-types">
            <option v-for="t in types" :key="t" :value="t" />
          </datalist>
        </label>
      </div>
      <div>
        <span class="mb-1 block text-xs font-medium muted">Maps</span>
        <ChipInput
          v-model="maps"
          prefix="map "
          placeholder="Add to a map…"
          :suggestions="config?.maps || []"
          list-id="new-note-maps"
        />
      </div>
      <p class="text-xs muted">
        <template v-if="template">Template: {{ template.path }}</template>
        <template v-else>No template fits; the note starts with title, type and maps.</template>
      </p>
      <p
        v-if="error"
        class="rounded-lg bg-red-50 p-2 text-red-700 dark:bg-red-950/40 dark:text-red-300"
      >
        {{ error }}
      </p>
      <div class="flex gap-2">
        <button type="submit" class="btn-primary" :disabled="creating || !config?.can_edit">
          {{ creating ? 'Creating…' : 'Create and edit' }}
        </button>
        <button type="button" class="btn-ghost" @click="router.back()">Cancel</button>
      </div>
    </form>
  </div>
</template>
