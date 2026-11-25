<script setup>
import { computed, reactive } from 'vue'
import { typeColor, onTypeColor, typeLabel } from '@/lib/noteTypes'
import { titleCase } from '@/lib/format'

const props = defineProps({
  note: { type: Object, required: true },
})

const HIDDEN = new Set(['source', 'permalink'])
// A value longer than this is a sentence, not a tag: it gets a labelled block, not a pill.
const LONG = 48
// Past this many characters the block starts collapsed behind "Show more".
const COLLAPSE = 240

function fmt(value) {
  if (Array.isArray(value)) return value.map(fmt).join(', ')
  if (value && typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

const extra = computed(() =>
  Object.entries(props.note.properties || {})
    .filter(
      ([k, v]) => !HIDDEN.has(k) && v !== null && v !== '' && !(Array.isArray(v) && !v.length)
    )
    .map(([k, v]) => ({ key: k, label: titleCase(k), value: fmt(v) }))
)
const short = computed(() => extra.value.filter((p) => p.value.length <= LONG))
const long = computed(() => extra.value.filter((p) => p.value.length > LONG))
const expanded = reactive({})
</script>

<template>
  <div>
    <div class="flex flex-wrap items-center gap-1.5">
      <span
        v-if="note.type"
        class="chip border-transparent"
        :style="{ backgroundColor: typeColor(note.type), color: onTypeColor(typeColor(note.type)) }"
      >
        {{ typeLabel(note.type) }}
      </span>
      <span v-if="note.status" class="chip">{{ note.status }}</span>
      <RouterLink
        v-for="m in note.maps || []"
        :key="m"
        :to="{ name: 'map', params: { name: m } }"
        class="chip hover:border-accent-500"
      >
        <span class="muted">map</span> {{ m }}
      </RouterLink>
      <span v-for="a in note.aliases || []" :key="a" class="chip">
        <span class="muted">aka</span> {{ a }}
      </span>
      <span v-for="t in note.tags || []" :key="t" class="chip">#{{ t }}</span>
      <span v-for="p in short" :key="p.key" class="chip" :title="p.key">
        <span class="muted">{{ p.label }}</span> {{ p.value }}
      </span>
      <span v-if="note.updated" class="chip"
        ><span class="muted">updated</span> {{ note.updated }}</span
      >
    </div>
    <dl v-if="long.length" class="mt-2 flex flex-col gap-1.5">
      <div
        v-for="p in long"
        :key="p.key"
        class="rounded-lg border border-paper-300 bg-paper-100 px-3 py-2 dark:border-ink-600 dark:bg-ink-700"
        :data-property-block="p.key"
      >
        <dt class="text-[11px] font-semibold uppercase tracking-wide muted">{{ p.label }}</dt>
        <dd
          class="mt-0.5 text-sm text-ink-700 [overflow-wrap:anywhere] dark:text-paper-200"
          :class="p.value.length > COLLAPSE && !expanded[p.key] ? 'line-clamp-3' : ''"
        >
          {{ p.value }}
        </dd>
        <button
          v-if="p.value.length > COLLAPSE"
          type="button"
          class="mt-1 text-xs font-medium text-accent-700 hover:underline dark:text-accent-400"
          :aria-expanded="!!expanded[p.key]"
          @click="expanded[p.key] = !expanded[p.key]"
        >
          {{ expanded[p.key] ? 'Show less' : 'Show more' }}
        </button>
      </div>
    </dl>
  </div>
</template>
