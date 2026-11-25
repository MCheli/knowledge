<script setup>
import { ref, watch } from 'vue'
import { typeColor } from '@/lib/noteTypes'

const props = defineProps({
  search: { type: Function, required: true },
})
const emit = defineEmits(['pick'])

const q = ref('')
const results = ref([])
const open = ref(false)
const active = ref(0)
const input = ref(null)

watch(q, (value) => {
  results.value = props.search(value)
  active.value = 0
  open.value = results.value.length > 0
})

function pick(node) {
  emit('pick', node)
  q.value = ''
  open.value = false
  input.value?.blur()
}

function onKey(e) {
  if (!open.value) return
  if (e.key === 'ArrowDown') {
    e.preventDefault()
    active.value = (active.value + 1) % results.value.length
  } else if (e.key === 'ArrowUp') {
    e.preventDefault()
    active.value = (active.value - 1 + results.value.length) % results.value.length
  } else if (e.key === 'Enter') {
    e.preventDefault()
    const node = results.value[active.value]
    if (node) pick(node)
  } else if (e.key === 'Escape') {
    open.value = false
    input.value?.blur()
  }
}

defineExpose({ focus: () => input.value?.focus() })
</script>

<template>
  <div class="pointer-events-auto relative w-full">
    <div class="drift-panel flex items-center gap-2 rounded-full px-3 py-1.5">
      <svg
        viewBox="0 0 24 24"
        class="h-4 w-4 shrink-0 text-white/50"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
      >
        <path d="M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14Zm9 16-4-4" />
      </svg>
      <input
        ref="input"
        v-model="q"
        type="search"
        placeholder="Fly to a note…"
        class="w-full bg-transparent text-sm text-white placeholder:text-white/40 focus:outline-hidden"
        autocomplete="off"
        enterkeyhint="go"
        @focus="open = results.length > 0"
        @blur="setTimeout(() => (open = false), 120)"
        @keydown="onKey"
      />
    </div>
    <ul
      v-if="open"
      class="drift-panel absolute left-0 right-0 top-full z-20 mt-2 max-h-72 overflow-y-auto rounded-2xl p-1 text-sm"
    >
      <li v-for="(n, i) in results" :key="n.id">
        <button
          type="button"
          class="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-left text-white/90"
          :class="i === active ? 'bg-white/10' : 'hover:bg-white/5'"
          @mousedown.prevent="pick(n)"
          @mouseenter="active = i"
        >
          <span
            class="inline-block h-2 w-2 shrink-0 rounded-full"
            :style="{ backgroundColor: typeColor(n.type) }"
          />
          <span class="truncate">{{ n.title }}</span>
          <span class="ml-auto shrink-0 text-xs text-white/40">{{ n.type }}</span>
        </button>
      </li>
    </ul>
  </div>
</template>
