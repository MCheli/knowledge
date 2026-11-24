/**
 * Wikilink autocomplete: typing `[[` offers notes from /api/search, aliases included.
 * Picking a title inserts `[[Title]]`; picking an alias inserts `[[Title|alias]]`.
 */
import * as notesApi from '@/api/notes'

const OPEN_RE = /\[\[([^[\]]*)$/

/** The text typed after the last unclosed `[[`, or null. Exported for tests. */
export function wikilinkQuery(textBeforeCursor) {
  const m = OPEN_RE.exec(textBeforeCursor)
  return m ? { from: m.index, query: m[1] } : null
}

/** Turn search results into completion options; aliases that match get their own entry. */
export function optionsFor(results, query) {
  const q = query.trim().toLowerCase()
  const out = []
  for (const r of results) {
    if (r.is_diary_day) continue
    const title = r.title
    out.push({
      label: title,
      type: r.type || 'note',
      detail: r.type || '',
      insert: title,
      boost: title.toLowerCase().startsWith(q) ? 2 : 0,
    })
    for (const alias of r.aliases || []) {
      if (!q || alias.toLowerCase().includes(q)) {
        out.push({
          label: alias,
          type: r.type || 'note',
          detail: `alias of ${title}`,
          insert: `${title}|${alias}`,
          boost: alias.toLowerCase().startsWith(q) ? 1 : -1,
        })
      }
    }
  }
  return out
}

export function wikilinkCompletionSource(search = notesApi.search) {
  return async (context) => {
    const line = context.state.doc.lineAt(context.pos)
    const before = line.text.slice(0, context.pos - line.from)
    const open = wikilinkQuery(before)
    if (!open) return null
    const q = open.query
    if (!q.trim() && !context.explicit) return null
    let results = []
    if (q.trim()) {
      try {
        const { data } = await search(q, { limit: 12, include_diary: false })
        results = data.results || []
      } catch {
        results = []
      }
    }
    const after = line.text.slice(context.pos - line.from)
    const closes = after.startsWith(']]')
    return {
      from: line.from + open.from + 2,
      to: context.pos,
      filter: false,
      options: optionsFor(results, q).map((o) => ({
        label: o.label,
        type: o.type,
        detail: o.detail,
        boost: o.boost,
        apply: (view, _completion, from, to) => {
          const insert = closes ? o.insert : `${o.insert}]]`
          view.dispatch({
            changes: { from, to, insert },
            selection: { anchor: from + insert.length + (closes ? 2 : 0) },
          })
        },
      })),
    }
  }
}
