<script setup>
import { computed } from 'vue'
import { typeColor, onTypeColor, typeLabel } from '@/lib/noteTypes'
import { titleCase } from '@/lib/format'

const props = defineProps({
  note: { type: Object, required: true },
})

const HIDDEN = new Set(['source', 'permalink'])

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
</script>

<template>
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
    <span v-for="p in extra" :key="p.key" class="chip" :title="p.key">
      <span class="muted">{{ p.label }}</span> {{ p.value }}
    </span>
    <span v-if="note.updated" class="chip"
      ><span class="muted">updated</span> {{ note.updated }}</span
    >
  </div>
</template>
