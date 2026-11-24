<script setup>
import { computed, ref } from 'vue'
import {
  STATUS_OPTIONS,
  TYPE_OPTIONS,
  asList,
  categoriesFor,
  extraEntries,
  formatValue,
  mapsOf,
  parseValue,
  withField,
} from '@/lib/frontMatter'
import ChipInput from '@/components/editor/ChipInput.vue'

const props = defineProps({
  modelValue: { type: Object, required: true },
  /** Known maps (names) and types for suggestions. */
  maps: { type: Array, default: () => [] },
  types: { type: Array, default: () => [] },
  /** A unique id prefix so several panels on a page do not share datalists. */
  uid: { type: String, default: 'props' },
})
const emit = defineEmits(['update:modelValue'])

const fm = computed(() => props.modelValue || {})
const typeOptions = computed(() => [...new Set([...TYPE_OPTIONS, ...props.types])].sort())
const extras = computed(() => extraEntries(fm.value))
const newKey = ref('')
const newValue = ref('')

function set(key, value) {
  emit('update:modelValue', withField(fm.value, key, value))
}
function setList(key, list) {
  set(key, list)
}
function setMaps(list) {
  set('categories', categoriesFor(list))
}
function setExtra(key, text) {
  set(key, parseValue(text, fm.value[key]))
}
function removeExtra(key) {
  set(key, undefined)
}
function addExtra() {
  const key = newKey.value.trim()
  if (!key || key in fm.value) return
  set(key, newValue.value.trim())
  newKey.value = ''
  newValue.value = ''
}
</script>

<template>
  <div class="space-y-3 text-sm">
    <div class="grid gap-3 sm:grid-cols-2">
      <label class="block">
        <span class="mb-1 block text-xs font-medium muted">Title</span>
        <input
          class="input py-1.5"
          :value="fm.title ?? ''"
          data-field="title"
          @input="set('title', $event.target.value)"
        />
      </label>
      <label class="block">
        <span class="mb-1 block text-xs font-medium muted">Type</span>
        <input
          class="input py-1.5"
          :value="fm.type ?? ''"
          :list="`${uid}-types`"
          data-field="type"
          autocapitalize="off"
          @change="set('type', $event.target.value.trim())"
        />
        <datalist :id="`${uid}-types`">
          <option v-for="t in typeOptions" :key="t" :value="t" />
        </datalist>
      </label>
      <label class="block">
        <span class="mb-1 block text-xs font-medium muted">Status</span>
        <input
          class="input py-1.5"
          :value="fm.status ?? ''"
          :list="`${uid}-status`"
          data-field="status"
          autocapitalize="off"
          @change="set('status', $event.target.value.trim())"
        />
        <datalist :id="`${uid}-status`">
          <option v-for="s in STATUS_OPTIONS" :key="s" :value="s" />
        </datalist>
      </label>
      <label class="block">
        <span class="mb-1 block text-xs font-medium muted">Updated</span>
        <input
          class="input py-1.5"
          :value="fm.updated ?? ''"
          data-field="updated"
          placeholder="YYYY-MM-DD"
          @change="set('updated', $event.target.value.trim())"
        />
      </label>
    </div>

    <div>
      <span class="mb-1 block text-xs font-medium muted">Maps</span>
      <ChipInput
        :model-value="mapsOf(fm)"
        prefix="map "
        placeholder="Add a map…"
        :suggestions="maps"
        :list-id="`${uid}-maps`"
        data-field="maps"
        @update:model-value="setMaps"
      />
    </div>
    <div>
      <span class="mb-1 block text-xs font-medium muted">Tags</span>
      <ChipInput
        :model-value="asList(fm.tags)"
        prefix="#"
        placeholder="Add a tag…"
        data-field="tags"
        @update:model-value="setList('tags', $event)"
      />
    </div>
    <div>
      <span class="mb-1 block text-xs font-medium muted">Aliases</span>
      <ChipInput
        :model-value="asList(fm.aliases)"
        prefix="aka "
        placeholder="Add an alias…"
        data-field="aliases"
        @update:model-value="setList('aliases', $event)"
      />
    </div>

    <div>
      <span class="mb-1 block text-xs font-medium muted">Other properties</span>
      <div class="space-y-1.5">
        <div v-for="[key, value] in extras" :key="key" class="flex items-center gap-2">
          <code class="w-32 shrink-0 truncate text-xs" :title="key">{{ key }}</code>
          <input
            class="input py-1"
            :value="formatValue(value)"
            :data-field="`extra:${key}`"
            @change="setExtra(key, $event.target.value)"
          />
          <button
            type="button"
            class="btn-ghost px-2 py-1 text-xs"
            :aria-label="`Remove ${key}`"
            @click="removeExtra(key)"
          >
            ×
          </button>
        </div>
        <form class="flex items-center gap-2" @submit.prevent="addExtra">
          <input
            v-model="newKey"
            class="input w-32 shrink-0 py-1 text-xs"
            placeholder="key"
            data-field="new-key"
            autocapitalize="off"
          />
          <input v-model="newValue" class="input py-1" placeholder="value" data-field="new-value" />
          <button type="submit" class="btn-ghost px-2 py-1 text-xs">Add</button>
        </form>
      </div>
    </div>
  </div>
</template>
