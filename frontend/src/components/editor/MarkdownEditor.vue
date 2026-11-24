<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { EditorState, Compartment } from '@codemirror/state'
import {
  EditorView,
  keymap,
  drawSelection,
  highlightActiveLine,
  placeholder as placeholderExt,
} from '@codemirror/view'
import {
  defaultKeymap,
  history,
  historyKeymap,
  indentWithTab,
  redo,
  undo,
} from '@codemirror/commands'
import { markdown, markdownLanguage } from '@codemirror/lang-markdown'
import { autocompletion, closeBrackets, startCompletion } from '@codemirror/autocomplete'
import { livePreview, WikiLinkExtension } from '@/lib/editor/livePreview'
import { wikilinkCompletionSource } from '@/lib/editor/wikilinkComplete'
import '@/assets/editor.css'

const props = defineProps({
  modelValue: { type: String, default: '' },
  placeholder: { type: String, default: 'Write…' },
  autofocus: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue', 'save', 'cancel'])

const host = ref(null)
let view = null
const readOnly = new Compartment()

function createView() {
  const state = EditorState.create({
    doc: props.modelValue,
    extensions: [
      history(),
      drawSelection(),
      highlightActiveLine(),
      closeBrackets(),
      markdown({ base: markdownLanguage, extensions: [WikiLinkExtension] }),
      livePreview(),
      autocompletion({
        override: [wikilinkCompletionSource()],
        activateOnTyping: true,
        icons: false,
      }),
      placeholderExt(props.placeholder),
      keymap.of([
        {
          key: 'Mod-s',
          preventDefault: true,
          run: () => {
            emit('save')
            return true
          },
        },
        { key: 'Mod-b', run: () => wrap('**') },
        { key: 'Mod-i', run: () => wrap('*') },
        { key: 'Mod-e', run: () => wrap('`') },
        indentWithTab,
        ...historyKeymap,
        ...defaultKeymap,
      ]),
      EditorView.updateListener.of((update) => {
        if (update.docChanged) emit('update:modelValue', update.state.doc.toString())
      }),
      readOnly.of(EditorState.readOnly.of(false)),
    ],
  })
  view = new EditorView({ state, parent: host.value })
  if (props.autofocus) view.focus()
}

onMounted(createView)
onBeforeUnmount(() => view?.destroy())

watch(
  () => props.modelValue,
  (value) => {
    if (!view || value === view.state.doc.toString()) return
    view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: value } })
  }
)

// --- toolbar actions ----------------------------------------------------------------------

function wrap(mark, closing = mark) {
  if (!view) return false
  const { from, to } = view.state.selection.main
  const selected = view.state.sliceDoc(from, to)
  const before = view.state.sliceDoc(Math.max(0, from - mark.length), from)
  const after = view.state.sliceDoc(to, to + closing.length)
  if (before === mark && after === closing) {
    view.dispatch({
      changes: [
        { from: from - mark.length, to: from, insert: '' },
        { from: to, to: to + closing.length, insert: '' },
      ],
      selection: { anchor: from - mark.length, head: to - mark.length },
    })
  } else {
    view.dispatch({
      changes: { from, to, insert: `${mark}${selected}${closing}` },
      selection: { anchor: from + mark.length, head: to + mark.length },
    })
  }
  view.focus()
  return true
}

/** Toggle a line prefix (`## `, `- `, `- [ ] `, `> `) on every selected line. */
function togglePrefix(prefix, { family = null } = {}) {
  if (!view) return
  const { from, to } = view.state.selection.main
  const doc = view.state.doc
  const first = doc.lineAt(from).number
  const last = doc.lineAt(to).number
  const changes = []
  const re = family || new RegExp(`^${prefix.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}`)
  let allHave = true
  for (let n = first; n <= last; n++) {
    if (!re.test(doc.line(n).text)) allHave = false
  }
  for (let n = first; n <= last; n++) {
    const line = doc.line(n)
    const m = re.exec(line.text)
    if (allHave && m) {
      changes.push({ from: line.from, to: line.from + m[0].length, insert: '' })
    } else if (!allHave) {
      changes.push({
        from: line.from + (m ? m[0].length : 0),
        to: line.from + (m ? m[0].length : 0),
        insert: '',
      })
      changes[changes.length - 1] = {
        from: line.from,
        to: line.from + (m ? m[0].length : 0),
        insert: prefix,
      }
    }
  }
  if (changes.length) view.dispatch({ changes })
  view.focus()
}

function insert(text, cursorOffset = text.length) {
  if (!view) return
  const { from, to } = view.state.selection.main
  view.dispatch({ changes: { from, to, insert: text }, selection: { anchor: from + cursorOffset } })
  view.focus()
}

function wikilink() {
  if (!view) return
  const { from, to } = view.state.selection.main
  const selected = view.state.sliceDoc(from, to)
  view.dispatch({
    changes: { from, to, insert: `[[${selected}]]` },
    selection: { anchor: from + 2 + selected.length },
  })
  view.focus()
  startCompletion(view)
}

const HEADING_RE = /^#{1,6}\s/
const LIST_RE = /^(\s*)[-*+]\s(\[[ xX]\]\s)?/
const QUOTE_RE = /^>\s?/

defineExpose({
  bold: () => wrap('**'),
  italic: () => wrap('*'),
  code: () => wrap('`'),
  strike: () => wrap('~~'),
  heading: (level = 2) => togglePrefix('#'.repeat(level) + ' ', { family: HEADING_RE }),
  bullet: () => togglePrefix('- ', { family: LIST_RE }),
  task: () => togglePrefix('- [ ] ', { family: LIST_RE }),
  quote: () => togglePrefix('> ', { family: QUOTE_RE }),
  callout: () => insert('> [!note] ', 10),
  table: () => insert('\n| Column | Column |\n| --- | --- |\n|  |  |\n', 3),
  wikilink,
  insert,
  undo: () => view && undo(view),
  redo: () => view && redo(view),
  focus: () => view?.focus(),
  getText: () => view?.state.doc.toString() ?? '',
})
</script>

<template>
  <div ref="host" class="md-editor" data-editor></div>
</template>
