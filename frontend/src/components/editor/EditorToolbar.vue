<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'

/**
 * Formatting buttons for the Markdown editor. On phones it sits just above the tab bar and
 * follows the visual viewport, so it stays just above the keyboard (which covers the tab bar);
 * on wide screens it is a normal bar above the editor.
 */
const props = defineProps({
  editor: { type: Object, default: null },
  phone: { type: Boolean, default: false },
})
const emit = defineEmits(['save'])

const bottom = ref(0)

function track() {
  const vv = window.visualViewport
  if (!vv) return
  // Space between the visual viewport's bottom edge and the layout viewport's bottom edge.
  const gap = window.innerHeight - vv.height - vv.offsetTop
  bottom.value = Math.max(0, Math.round(gap))
}

onMounted(() => {
  if (!props.phone || !window.visualViewport) return
  window.visualViewport.addEventListener('resize', track)
  window.visualViewport.addEventListener('scroll', track)
  track()
})
onBeforeUnmount(() => {
  window.visualViewport?.removeEventListener('resize', track)
  window.visualViewport?.removeEventListener('scroll', track)
})

const buttons = [
  { id: 'bold', label: 'B', title: 'Bold (⌘B)', cls: 'font-bold' },
  { id: 'italic', label: 'I', title: 'Italic (⌘I)', cls: 'italic' },
  { id: 'heading', label: 'H2', title: 'Heading' },
  { id: 'bullet', label: '•', title: 'List' },
  { id: 'task', label: '☑', title: 'Checkbox' },
  { id: 'wikilink', label: '[[', title: 'Link to a note' },
  { id: 'code', label: '`', title: 'Code (⌘E)', cls: 'font-mono' },
  { id: 'quote', label: '❝', title: 'Quote' },
  { id: 'callout', label: '!', title: 'Callout' },
  { id: 'table', label: '▦', title: 'Table' },
  { id: 'undo', label: '↶', title: 'Undo' },
  { id: 'redo', label: '↷', title: 'Redo' },
]

function run(id) {
  props.editor?.[id]?.()
}
</script>

<template>
  <div
    class="editor-toolbar flex items-center gap-0.5 overflow-x-auto border-paper-200 bg-paper-50/95 px-2 py-1 backdrop-blur-sm dark:border-ink-700 dark:bg-ink-900/95"
    :class="phone ? 'fixed inset-x-0 z-40 border-t safe-bottom' : 'rounded-lg border'"
    :style="phone ? { bottom: `max(${bottom}px, var(--tabbar-top))` } : undefined"
    role="toolbar"
    aria-label="Formatting"
  >
    <button
      v-for="b in buttons"
      :key="b.id"
      type="button"
      class="btn-ghost h-9 min-w-9 shrink-0 px-2 py-1 text-sm"
      :class="b.cls"
      :title="b.title"
      :aria-label="b.title"
      :data-tool="b.id"
      @mousedown.prevent
      @click="run(b.id)"
    >
      {{ b.label }}
    </button>
    <button
      v-if="phone"
      type="button"
      class="btn-primary ml-auto h-9 shrink-0 px-3 py-1 text-sm"
      data-tool="save"
      @click="emit('save')"
    >
      Save
    </button>
  </div>
</template>
