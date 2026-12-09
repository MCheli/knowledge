<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { usePreviewStore } from '@/stores/preview'
import { useNotesStore } from '@/stores/notes'
import { noteRoute } from '@/lib/routes'
import { typeLabel } from '@/lib/noteTypes'
import TypeDot from '@/components/TypeDot.vue'
import PropertyChips from '@/components/PropertyChips.vue'

const preview = usePreviewStore()
const notes = useNotesStore()
const route = useRoute()
const note = ref(null)
const loading = ref(false)

watch(
  () => preview.path,
  async (path) => {
    note.value = null
    if (!path) return
    loading.value = true
    try {
      note.value = await notes.fetch(path)
    } catch {
      note.value = null
    } finally {
      loading.value = false
    }
  }
)

// The card is anchored to where the link was: a route change or a scroll moves it away.
watch(
  () => route?.fullPath,
  () => preview.hide()
)

const chipNote = computed(() =>
  note.value ? { ...note.value, properties: {}, tags: [], updated: null } : null
)

const cardStyle = computed(() => {
  const w = 360
  const x = Math.max(8, Math.min(preview.x, window.innerWidth - w - 8))
  const y = Math.min(preview.y, window.innerHeight - 220)
  return { left: `${x}px`, top: `${y}px`, width: `${w}px` }
})

function onKey(e) {
  if (e.key === 'Escape') preview.hide()
}
function onDocClick(e) {
  if (!preview.path) return
  if (e.target.closest?.('[data-preview-card]')) return
  preview.hide()
}
function onScroll(e) {
  if (!preview.path) return
  if (e.target?.closest?.('[data-preview-card]')) return // scrolling inside the sheet
  preview.hide()
}
onMounted(() => {
  document.addEventListener('keydown', onKey)
  document.addEventListener('click', onDocClick, true)
  document.addEventListener('scroll', onScroll, { capture: true, passive: true })
})
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKey)
  document.removeEventListener('click', onDocClick, true)
  document.removeEventListener('scroll', onScroll, { capture: true })
  preview.cancelHide()
})
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div
        v-if="preview.path"
        data-sheet="preview"
        :class="
          preview.sheet
            ? 'fixed inset-0 z-50 flex items-end bg-black/30'
            : 'pointer-events-none fixed inset-0 z-50'
        "
        @click.self="preview.hide()"
      >
        <div
          data-preview-card
          :class="
            preview.sheet
              ? 'max-h-[70dvh] w-full overflow-y-auto rounded-t-2xl bg-paper-50 p-5 pb-8 shadow-xl safe-bottom dark:bg-ink-800'
              : 'card pointer-events-auto fixed shadow-lg'
          "
          :style="preview.sheet ? undefined : cardStyle"
          @mouseenter="preview.cancelHide()"
          @mouseleave="!preview.sheet && preview.hide()"
        >
          <p v-if="loading" class="text-sm muted">Loading…</p>
          <p v-else-if="!note" class="text-sm muted">Not available.</p>
          <div v-else class="space-y-2">
            <div class="flex items-center gap-2">
              <TypeDot :type="note.type" />
              <span class="text-xs uppercase tracking-wide muted">{{ typeLabel(note.type) }}</span>
            </div>
            <RouterLink
              :to="noteRoute(note.path)"
              class="block text-lg font-semibold tracking-tight hover:underline"
              @click="preview.hide()"
            >
              {{ note.heading || note.title }}
            </RouterLink>
            <p v-if="note.summary_short" class="text-sm leading-6">{{ note.summary_short }}</p>
            <PropertyChips :note="chipNote" />
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
