<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useSearch } from '@/composables/useSearch'
import { noteRoute } from '@/lib/routes'
import SearchResults from '@/components/SearchResults.vue'

const router = useRouter()
const open = ref(false)
const input = ref(null)
const active = ref(-1)
const { query, results, loading } = useSearch({ limit: 10 })
// No shortcut hint in the placeholder on a touch screen (the help line hides by CSS).
const touch = window.matchMedia?.('(hover: none) and (pointer: coarse)').matches
const placeholder = touch ? 'Search notes…' : 'Search notes… (⌘K)'

function show() {
  open.value = true
  active.value = -1
  nextTick(() => input.value?.focus())
}
function hide() {
  open.value = false
}
function onKey(e) {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    open.value ? hide() : show()
  } else if (e.key === 'Escape' && open.value) {
    hide()
  }
}
function go(note) {
  hide()
  router.push(noteRoute(note.path))
}
function onInputKey(e) {
  if (e.key === 'ArrowDown') {
    e.preventDefault()
    active.value = Math.min(results.value.length - 1, active.value + 1)
  } else if (e.key === 'ArrowUp') {
    e.preventDefault()
    active.value = Math.max(-1, active.value - 1)
  } else if (e.key === 'Enter') {
    e.preventDefault()
    const pick = results.value[active.value] || results.value[0]
    if (pick) go(pick)
    else if (query.value.trim()) {
      hide()
      router.push({ name: 'search', query: { q: query.value.trim() } })
    }
  }
}
watch(results, () => {
  active.value = -1
})
watch(open, (v) => {
  if (!v) query.value = ''
})
onMounted(() => document.addEventListener('keydown', onKey))
onBeforeUnmount(() => document.removeEventListener('keydown', onKey))

defineExpose({ show })
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div
        v-if="open"
        data-sheet="palette"
        class="fixed inset-0 z-50 flex items-start justify-center bg-black/30 px-3 pt-[12dvh]"
        @click.self="hide"
      >
        <div
          class="w-full max-w-xl overflow-hidden rounded-2xl bg-paper-50 shadow-2xl dark:bg-ink-800"
          @click="(e) => e.target.closest('a') && hide()"
        >
          <input
            ref="input"
            v-model="query"
            class="w-full border-b border-paper-200 bg-transparent px-4 py-3 text-base outline-hidden dark:border-ink-700"
            type="search"
            :placeholder="placeholder"
            autocomplete="off"
            enterkeyhint="search"
            @keydown="onInputKey"
          />
          <div class="max-h-[60dvh] overflow-y-auto p-2">
            <SearchResults
              :results="results"
              :loading="loading"
              :query="query"
              :active-index="active"
            />
            <p v-if="!query" class="kbd-hint px-2 py-3 text-xs muted">
              Type to search titles, aliases and text. ↑↓ to choose, Enter to open, Esc to close.
            </p>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
