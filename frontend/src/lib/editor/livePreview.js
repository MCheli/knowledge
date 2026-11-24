/**
 * Obsidian-like live preview for CodeMirror 6: the Markdown stays editable, but away from the
 * cursor its markup is hidden and the line is styled as it will render. Headings grow, bold and
 * italic show as such, list bullets become dots, checkboxes become real checkboxes you can
 * toggle, callouts get a title bar, tables keep aligned columns, wikilinks look like links.
 */
import { Decoration, EditorView, ViewPlugin, WidgetType } from '@codemirror/view'
import { syntaxTree } from '@codemirror/language'
import { HighlightStyle, syntaxHighlighting } from '@codemirror/language'
import { tags as t } from '@lezer/highlight'

/** `[[Target]]`, `[[Target|alias]]` as inline nodes for @codemirror/lang-markdown. */
export const WikiLinkExtension = {
  defineNodes: [
    { name: 'WikiLink', style: t.link },
    { name: 'WikiLinkMark', style: t.processingInstruction },
  ],
  parseInline: [
    {
      name: 'WikiLink',
      before: 'Link',
      parse(cx, next, pos) {
        if (next !== 91 /* [ */ || cx.char(pos + 1) !== 91) return -1
        let end = pos + 2
        for (;;) {
          if (end >= cx.end) return -1
          const ch = cx.char(end)
          if (ch === 10 || ch === 91) return -1
          if (ch === 93 /* ] */ && cx.char(end + 1) === 93) break
          end++
        }
        if (end === pos + 2) return -1
        return cx.addElement(
          cx.elt('WikiLink', pos, end + 2, [
            cx.elt('WikiLinkMark', pos, pos + 2),
            cx.elt('WikiLinkMark', end, end + 2),
          ])
        )
      },
    },
  ],
}

export const CALLOUT_RE = /^>\s*\[!([A-Za-z0-9_-]+)\]([+-]?)\s*(.*)$/

const highlight = HighlightStyle.define([
  { tag: t.heading1, class: 'cm-md-heading cm-md-h1' },
  { tag: t.heading2, class: 'cm-md-heading cm-md-h2' },
  { tag: t.heading3, class: 'cm-md-heading cm-md-h3' },
  { tag: t.heading4, class: 'cm-md-heading cm-md-h4' },
  { tag: t.heading5, class: 'cm-md-heading cm-md-h5' },
  { tag: t.heading6, class: 'cm-md-heading cm-md-h6' },
  { tag: t.strong, class: 'cm-md-strong' },
  { tag: t.emphasis, class: 'cm-md-em' },
  { tag: t.strikethrough, class: 'cm-md-strike' },
  { tag: t.link, class: 'cm-md-link' },
  { tag: t.url, class: 'cm-md-url' },
  { tag: t.monospace, class: 'cm-md-mono' },
  { tag: t.quote, class: 'cm-md-quote-text' },
  { tag: t.processingInstruction, class: 'cm-md-mark' },
  { tag: t.meta, class: 'cm-md-mark' },
  { tag: t.contentSeparator, class: 'cm-md-mark' },
  { tag: t.list, class: 'cm-md-list-mark' },
  { tag: t.labelName, class: 'cm-md-mark' },
])

class CheckboxWidget extends WidgetType {
  constructor(checked) {
    super()
    this.checked = checked
  }
  eq(other) {
    return other.checked === this.checked
  }
  toDOM() {
    const box = document.createElement('input')
    box.type = 'checkbox'
    box.className = 'cm-md-checkbox'
    box.checked = this.checked
    box.setAttribute('aria-label', this.checked ? 'Done' : 'To do')
    return box
  }
  ignoreEvent() {
    return false
  }
}

class TextWidget extends WidgetType {
  constructor(text, className) {
    super()
    this.text = text
    this.className = className
  }
  eq(other) {
    return other.text === this.text && other.className === this.className
  }
  toDOM() {
    const span = document.createElement('span')
    span.className = this.className
    span.textContent = this.text
    return span
  }
  ignoreEvent() {
    return true
  }
}

class RuleWidget extends WidgetType {
  toDOM() {
    const hr = document.createElement('span')
    hr.className = 'cm-md-hr'
    return hr
  }
  ignoreEvent() {
    return true
  }
}

const hide = Decoration.replace({})
const bullet = Decoration.replace({ widget: new TextWidget('•', 'cm-md-bullet') })
const rule = Decoration.replace({ widget: new RuleWidget() })

function activeLines(view) {
  const lines = new Set()
  if (!view.hasFocus) return lines
  for (const range of view.state.selection.ranges) {
    const from = view.state.doc.lineAt(range.from).number
    const to = view.state.doc.lineAt(range.to).number
    for (let n = from; n <= to; n++) lines.add(n)
  }
  return lines
}

function buildDecorations(view) {
  const decorations = []
  const doc = view.state.doc
  const active = activeLines(view)
  const lineDone = new Set()

  const lineClass = (pos, cls, attrs) => {
    const line = doc.lineAt(pos)
    const key = `${line.number}:${cls}`
    if (lineDone.has(key)) return
    lineDone.add(key)
    decorations.push(Decoration.line({ class: cls, attributes: attrs }).range(line.from))
  }
  const isActive = (pos) => active.has(doc.lineAt(pos).number)
  const hideRange = (from, to) => {
    if (to > from) decorations.push(hide.range(from, to))
  }

  for (const { from, to } of view.visibleRanges) {
    syntaxTree(view.state).iterate({
      from,
      to,
      enter(node) {
        const name = node.name
        if (/^ATXHeading[1-6]$/.test(name)) {
          lineClass(node.from, `cm-md-line-h cm-md-line-h${name.slice(-1)}`)
          return
        }
        if (name === 'HeaderMark') {
          const line = doc.lineAt(node.from)
          if (!isActive(node.from) && line.text.charAt(node.to - line.from) === ' ') {
            hideRange(node.from, node.to + 1)
          } else if (!isActive(node.from) && node.to === line.to) {
            hideRange(node.from, node.to)
          }
          return
        }
        if (name === 'EmphasisMark' || name === 'StrikethroughMark' || name === 'CodeMark') {
          const parent = node.node.parent
          if (parent && parent.name === 'FencedCode') return
          if (!isActive(node.from)) hideRange(node.from, node.to)
          return
        }
        if (name === 'WikiLink') {
          const text = doc.sliceString(node.from, node.to)
          const bar = text.indexOf('|')
          if (!isActive(node.from)) {
            hideRange(node.from, node.from + 2)
            if (bar !== -1) hideRange(node.from + 2, node.from + bar + 1)
            hideRange(node.to - 2, node.to)
          }
          return false
        }
        if (name === 'LinkMark' || name === 'URL') {
          const parent = node.node.parent
          if (
            parent &&
            (parent.name === 'Link' || parent.name === 'Image') &&
            !isActive(node.from)
          ) {
            // Keep [text], hide the (url) part and the brackets.
            if (name === 'LinkMark') {
              const ch = doc.sliceString(node.from, node.to)
              if (ch === '(' || ch === ')' || ch === '[' || ch === ']' || ch === '![') {
                hideRange(node.from, node.to)
              }
            } else {
              hideRange(node.from, node.to)
            }
          }
          return
        }
        if (name === 'TaskMarker') {
          const text = doc.sliceString(node.from, node.to)
          const checked = /x/i.test(text)
          decorations.push(
            Decoration.replace({ widget: new CheckboxWidget(checked) }).range(node.from, node.to)
          )
          lineClass(node.from, checked ? 'cm-md-line-task cm-md-line-done' : 'cm-md-line-task')
          return
        }
        if (name === 'ListMark') {
          const text = doc.sliceString(node.from, node.to)
          if (/^[-*+]$/.test(text) && !isActive(node.from)) {
            decorations.push(bullet.range(node.from, node.to))
          }
          lineClass(node.from, 'cm-md-line-list')
          return
        }
        if (name === 'Blockquote') {
          for (let pos = node.from; pos <= node.to;) {
            const line = doc.lineAt(pos)
            const m = CALLOUT_RE.exec(line.text)
            if (m && line.from === doc.lineAt(node.from).from) {
              lineClass(line.from, 'cm-md-line-quote cm-md-line-callout-title', {
                'data-callout': m[1].toLowerCase(),
              })
            } else {
              lineClass(line.from, 'cm-md-line-quote')
            }
            if (line.to + 1 > node.to) break
            pos = line.to + 1
          }
          return
        }
        if (name === 'QuoteMark') {
          const line = doc.lineAt(node.from)
          if (!isActive(node.from)) {
            const next = line.text.charAt(node.to - line.from)
            hideRange(node.from, next === ' ' ? node.to + 1 : node.to)
            const m = CALLOUT_RE.exec(line.text)
            if (m) {
              const start = line.from + line.text.indexOf('[!')
              hideRange(start, start + m[1].length + 3 + m[2].length)
              decorations.push(
                Decoration.widget({
                  widget: new TextWidget(m[1].toLowerCase(), 'cm-md-callout-kind'),
                  side: -1,
                }).range(start)
              )
            }
          }
          return
        }
        if (name === 'FencedCode' || name === 'CodeBlock') {
          for (let pos = node.from; pos <= node.to;) {
            const line = doc.lineAt(pos)
            lineClass(line.from, 'cm-md-line-code')
            if (line.to + 1 > node.to) break
            pos = line.to + 1
          }
          return
        }
        if (name === 'Table') {
          for (let pos = node.from; pos <= node.to;) {
            const line = doc.lineAt(pos)
            lineClass(line.from, 'cm-md-line-table')
            if (line.to + 1 > node.to) break
            pos = line.to + 1
          }
          return
        }
        if (name === 'HorizontalRule') {
          if (!isActive(node.from)) decorations.push(rule.range(node.from, node.to))
          return
        }
        if (name === 'Comment' || name === 'CommentBlock') {
          lineClass(node.from, 'cm-md-line-comment')
        }
        return undefined
      },
    })
  }
  return Decoration.set(decorations, true)
}

const livePreviewPlugin = ViewPlugin.fromClass(
  class {
    constructor(view) {
      this.decorations = buildDecorations(view)
    }
    update(update) {
      if (
        update.docChanged ||
        update.viewportChanged ||
        update.selectionSet ||
        update.focusChanged
      ) {
        this.decorations = buildDecorations(update.view)
      }
    }
  },
  {
    decorations: (v) => v.decorations,
    eventHandlers: {
      mousedown(event, view) {
        const target = event.target
        if (target instanceof HTMLInputElement && target.classList.contains('cm-md-checkbox')) {
          return toggleCheckbox(view, view.posAtDOM(target))
        }
        return false
      },
    },
  }
)

/** Flip `[ ]` <-> `[x]` at a position inside a task marker. Exported for tests. */
export function toggleCheckbox(view, pos) {
  const line = view.state.doc.lineAt(pos)
  const m = /^(\s*(?:[-*+]|\d+[.)])\s+)\[( |x|X)\]/.exec(line.text)
  if (!m) return false
  const from = line.from + m[1].length
  const checked = m[2] !== ' '
  view.dispatch({ changes: { from, to: from + 3, insert: checked ? '[ ]' : '[x]' } })
  return true
}

export function livePreview() {
  return [syntaxHighlighting(highlight), livePreviewPlugin, EditorView.lineWrapping]
}
