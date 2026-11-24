/**
 * Front matter helpers for the properties panel. The panel edits a plain object (what the API
 * returns from /raw and takes back in PUT); these functions keep the vault's conventions:
 * maps live in `categories` as "[[Map]]" strings, tags/aliases are lists, `type`/`status` are
 * strings, and everything else is shown as key/value.
 */

export const KNOWN_KEYS = ['title', 'type', 'status', 'categories', 'tags', 'aliases', 'updated']
export const HIDDEN_KEYS = ['permalink']
export const TYPE_OPTIONS = [
  'person',
  'place',
  'organisation',
  'project',
  'thing',
  'technology',
  'topic',
  'event',
  'hobby',
  'note',
]
export const STATUS_OPTIONS = ['active', 'past', 'retired', 'superseded', 'draft']

/** "[[Vehicles]]" or "[[Vehicles|cars]]" -> "Vehicles"; plain text passes through. */
export function mapName(value) {
  const s = String(value ?? '').trim()
  const m = /^\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]$/.exec(s)
  return (m ? m[1] : s.replace(/^\[\[|\]\]$/g, '').split('|')[0]).trim()
}

export function asList(value) {
  if (value === null || value === undefined || value === '') return []
  if (Array.isArray(value)) return value.map((v) => String(v).trim()).filter(Boolean)
  return [String(value).trim()].filter(Boolean)
}

export function mapsOf(frontMatter) {
  return asList(frontMatter?.categories).map(mapName).filter(Boolean)
}

export function categoriesFor(maps) {
  return asList(maps).map((m) => `[[${mapName(m)}]]`)
}

/** Extra fields: everything that is not edited by a dedicated control. */
export function extraEntries(frontMatter) {
  return Object.entries(frontMatter || {}).filter(
    ([k]) => !KNOWN_KEYS.includes(k) && !HIDDEN_KEYS.includes(k)
  )
}

/** Show a value in a text input: lists comma-separated, objects as JSON, scalars as text. */
export function formatValue(value) {
  if (value === null || value === undefined) return ''
  if (Array.isArray(value)) {
    return value.every((v) => v === null || typeof v !== 'object')
      ? value.map((v) => String(v)).join(', ')
      : JSON.stringify(value)
  }
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

/**
 * Read a text input back into a value, keeping the shape of the previous value: a list stays a
 * list (split on commas), an object stays JSON, a number stays a number, a boolean a boolean.
 */
export function parseValue(text, previous) {
  const s = String(text ?? '').trim()
  if (Array.isArray(previous)) {
    if (!s) return []
    if (s.startsWith('[')) {
      try {
        const v = JSON.parse(s)
        if (Array.isArray(v)) return v
      } catch {
        /* fall through to comma split */
      }
    }
    return s
      .split(',')
      .map((x) => x.trim())
      .filter(Boolean)
  }
  if (previous && typeof previous === 'object') {
    try {
      return JSON.parse(s)
    } catch {
      return s
    }
  }
  if (typeof previous === 'number' && s !== '' && !Number.isNaN(Number(s))) return Number(s)
  if (typeof previous === 'boolean') {
    if (/^(true|yes)$/i.test(s)) return true
    if (/^(false|no)$/i.test(s)) return false
  }
  return s
}

/** A new object with `key` set (or removed when value is undefined), keys kept in order. */
export function withField(frontMatter, key, value) {
  const out = {}
  let placed = false
  for (const [k, v] of Object.entries(frontMatter || {})) {
    if (k === key) {
      if (value !== undefined) out[k] = value
      placed = true
    } else {
      out[k] = v
    }
  }
  if (!placed && value !== undefined) out[key] = value
  return out
}

export function todayIso(date = new Date()) {
  const p = (n) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${p(date.getMonth() + 1)}-${p(date.getDate())}`
}

/** Before saving: stamp `updated` with today when the note tracks it. */
export function touchUpdated(frontMatter, today = todayIso()) {
  if (!frontMatter || !('updated' in frontMatter)) return frontMatter
  return withField(frontMatter, 'updated', today)
}

/**
 * The body as the editor shows it: without the blank line(s) that separate it from the front
 * matter in the file. Otherwise the cursor starts on an empty first line and its active-line
 * highlight draws a stray bar above the heading. The server puts the blank line back on save.
 */
export function editorBody(body) {
  return String(body ?? '').replace(/^(?:[ \t]*\r?\n)+/, '')
}
