<script setup>
import { ref } from 'vue'

const props = defineProps({
  modelValue: { type: Array, default: () => [] },
  placeholder: { type: String, default: 'Add…' },
  suggestions: { type: Array, default: () => [] },
  prefix: { type: String, default: '' },
  listId: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue'])
const draft = ref('')

function add(raw) {
  const parts = String(raw ?? draft.value)
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean)
  if (!parts.length) return
  const next = [...props.modelValue]
  for (const p of parts) if (!next.includes(p)) next.push(p)
  emit('update:modelValue', next)
  draft.value = ''
}
function remove(index) {
  const next = props.modelValue.filter((_, i) => i !== index)
  emit('update:modelValue', next)
}
function onKey(e) {
  if (e.key === 'Enter' || e.key === ',') {
    e.preventDefault()
    add()
  } else if (e.key === 'Backspace' && !draft.value && props.modelValue.length) {
    remove(props.modelValue.length - 1)
  }
}
</script>

<template>
  <div
    class="flex flex-wrap items-center gap-1.5 rounded-lg border border-paper-300 bg-white px-2 py-1.5 dark:border-ink-600 dark:bg-ink-800"
  >
    <span v-for="(item, i) in modelValue" :key="item" class="chip" data-chip>
      <span v-if="prefix" class="muted">{{ prefix }}</span>{{ item }}
      <button
        type="button"
        class="ml-0.5 muted hover:text-red-600"
        :aria-label="`Remove ${item}`"
        @click="remove(i)"
      >
        ×
      </button>
    </span>
    <input
      v-model="draft"
      class="min-w-[8rem] flex-1 bg-transparent py-0.5 text-sm outline-none placeholder:text-ink-400"
      :placeholder="placeholder"
      :list="listId || undefined"
      autocomplete="off"
      autocapitalize="off"
      enterkeyhint="done"
      @keydown="onKey"
      @blur="add()"
      @change="listId && add()"
    />
    <datalist v-if="listId" :id="listId">
      <option v-for="s in suggestions" :key="s" :value="s" />
    </datalist>
  </div>
</template>
