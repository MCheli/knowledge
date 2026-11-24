import { beforeAll, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { EditorState } from '@codemirror/state'
import { EditorView } from '@codemirror/view'
import { markdown, markdownLanguage } from '@codemirror/lang-markdown'
import { syntaxTree } from '@codemirror/language'
import MarkdownEditor from '@/components/editor/MarkdownEditor.vue'
import { WikiLinkExtension, toggleCheckbox, CALLOUT_RE } from '@/lib/editor/livePreview'

// CodeMirror measures the DOM; jsdom has no layout, so give it harmless answers.
beforeAll(() => {
  const rect = { x: 0, y: 0, top: 0, left: 0, right: 0, bottom: 0, width: 0, height: 0 }
  Range.prototype.getClientRects = () => [rect]
  Range.prototype.getBoundingClientRect = () => rect
  Element.prototype.getClientRects = () => [rect]
  document.createRange = () => {
    const range = new Range()
    range.getBoundingClientRect = () => rect
    range.getClientRects = () => [rect]
    return range
  }
})

const DOC = [
  '# Title',
  '',
  'Plain **bold** and *italic* with [[Alice Example|Ali]].',
  '',
  '- [ ] open task',
  '- [x] done task',
  '',
  '> [!warning] Careful',
  '> body of the callout',
  '',
  '| a | b |',
  '| --- | --- |',
  '| 1 | 2 |',
  '',
].join('\n')

function names(doc) {
  const state = EditorState.create({
    doc,
    extensions: [markdown({ base: markdownLanguage, extensions: [WikiLinkExtension] })],
  })
  const out = []
  syntaxTree(state).iterate({
    enter(node) {
      out.push(node.name)
    },
  })
  return out
}

describe('markdown live preview', () => {
  it('parses [[wikilinks]] as their own inline node', () => {
    const found = names('See [[Alice Example|Ali]] and [not a link](x).')
    expect(found).toContain('WikiLink')
    expect(found.filter((n) => n === 'WikiLinkMark')).toHaveLength(2)
    expect(found).toContain('Link')
    expect(names('a [[ b')).not.toContain('WikiLink')
  })

  it('recognises callout titles', () => {
    expect(CALLOUT_RE.exec('> [!warning] Careful')[1]).toBe('warning')
    expect(CALLOUT_RE.exec('> [!note]')[1]).toBe('note')
    expect(CALLOUT_RE.test('> plain quote')).toBe(false)
  })

  it('mounts CodeMirror and decorates the document', async () => {
    const w = mount(MarkdownEditor, { props: { modelValue: DOC }, attachTo: document.body })
    await new Promise((r) => setTimeout(r, 0))
    const root = w.element
    expect(root.querySelector('.cm-editor')).not.toBeNull()
    expect(root.querySelector('.cm-md-line-h1')).not.toBeNull()
    expect(root.querySelector('.cm-md-strong')).not.toBeNull()
    expect(root.querySelector('.cm-md-em')).not.toBeNull()
    expect(root.querySelector('.cm-md-link')).not.toBeNull()
    const boxes = root.querySelectorAll('input.cm-md-checkbox')
    expect(boxes).toHaveLength(2)
    expect(boxes[0].checked).toBe(false)
    expect(boxes[1].checked).toBe(true)
    expect(root.querySelector('.cm-md-line-callout-title')?.dataset.callout).toBe('warning')
    expect(root.querySelectorAll('.cm-md-line-table')).toHaveLength(3)
    // Markup away from the cursor is hidden: the heading's "# " is replaced, not shown.
    const h1 = root.querySelector('.cm-md-line-h1')
    expect(h1.textContent).not.toContain('#')
    w.unmount()
  })

  it('emits the new text when the document changes and toggles checkboxes', async () => {
    const w = mount(MarkdownEditor, {
      props: { modelValue: '- [ ] task\n' },
      attachTo: document.body,
    })
    await new Promise((r) => setTimeout(r, 0))
    const view = EditorView.findFromDOM(w.element.querySelector('.cm-editor'))
    expect(view).not.toBeNull()
    expect(toggleCheckbox(view, 2)).toBe(true)
    expect(w.emitted('update:modelValue').at(-1)[0]).toBe('- [x] task\n')
    expect(toggleCheckbox(view, 2)).toBe(true)
    expect(w.emitted('update:modelValue').at(-1)[0]).toBe('- [ ] task\n')
    // Toolbar actions through the exposed API.
    view.dispatch({ selection: { anchor: 6, head: 10 } })
    w.vm.bold()
    expect(w.emitted('update:modelValue').at(-1)[0]).toBe('- [ ] **task**\n')
    w.unmount()
  })
})
