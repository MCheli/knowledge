/** Helpers for the Raw area: sizes, the transcript month calendar, room chips and filters. */

export function formatBytes(n) {
  if (n == null) return ''
  if (n < 1024) return `${n} B`
  const units = ['KB', 'MB', 'GB']
  let v = n / 1024
  let i = 0
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024
    i++
  }
  return `${v < 10 ? v.toFixed(1) : Math.round(v)} ${units[i]}`
}

/**
 * The route of a raw folder or file: /raw?path=<path> for both ("" is the top of the area).
 * vue-router encodes the value, so spaces, &, # and + survive the round trip.
 */
export function rawLink(path = '') {
  return { name: 'raw', query: path ? { path } : {} }
}

/** The absolute, shareable URL of a raw folder or file. */
export function rawShareUrl(router, path, origin = window.location.origin) {
  return new URL(router.resolve(rawLink(path)).href, origin).href
}

const p = (n) => String(n).padStart(2, '0')

/**
 * One month as weeks (rows) of 7 cells, Sunday first; cells outside the month are null.
 * `days` is [{date, size}]; shading levels 1..4 follow size quartiles across all of them.
 */
export function buildMonthGrid(year, month, days = []) {
  const byDate = new Map(days.map((d) => [d.date, d]))
  const sizes = days.map((d) => d.size || 0).sort((a, b) => a - b)
  const q = (f) =>
    sizes.length ? sizes[Math.min(sizes.length - 1, Math.floor(f * sizes.length))] : 0
  const cuts = [q(0.25), q(0.5), q(0.75)]
  const level = (size) => (size <= cuts[0] ? 1 : size <= cuts[1] ? 2 : size <= cuts[2] ? 3 : 4)
  const first = new Date(year, month, 1)
  const count = new Date(year, month + 1, 0).getDate()
  const cells = new Array(first.getDay()).fill(null)
  for (let day = 1; day <= count; day++) {
    const date = `${year}-${p(month + 1)}-${p(day)}`
    const entry = byDate.get(date)
    cells.push({
      date,
      day,
      has: Boolean(entry),
      size: entry?.size || 0,
      level: entry ? level(entry.size) : 0,
    })
  }
  while (cells.length % 7) cells.push(null)
  const weeks = []
  for (let i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7))
  return weeks
}

/** {year, month} of a YYYY-MM-DD date, month 0-based. */
export function monthOf(iso) {
  return { year: Number(iso.slice(0, 4)), month: Number(iso.slice(5, 7)) - 1 }
}

/** Step a {year, month} by delta months. */
export function addMonths({ year, month }, delta) {
  const d = new Date(year, month + delta, 1)
  return { year: d.getFullYear(), month: d.getMonth() }
}

const ROOM_CLASSES = [
  'bg-sky-100 text-sky-800 dark:bg-sky-900/50 dark:text-sky-200',
  'bg-amber-100 text-amber-800 dark:bg-amber-900/50 dark:text-amber-200',
  'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-200',
  'bg-rose-100 text-rose-800 dark:bg-rose-900/50 dark:text-rose-200',
  'bg-violet-100 text-violet-800 dark:bg-violet-900/50 dark:text-violet-200',
  'bg-lime-100 text-lime-800 dark:bg-lime-900/50 dark:text-lime-200',
  'bg-orange-100 text-orange-800 dark:bg-orange-900/50 dark:text-orange-200',
  'bg-teal-100 text-teal-800 dark:bg-teal-900/50 dark:text-teal-200',
]

const ROOM_DOTS = [
  'bg-sky-500',
  'bg-amber-500',
  'bg-emerald-500',
  'bg-rose-500',
  'bg-violet-500',
  'bg-lime-500',
  'bg-orange-500',
  'bg-teal-500',
]

/**
 * Chip and dot classes per room, by the room's place in the sorted list of a day's rooms: no
 * two of the first eight share a colour, and a house's usual rooms keep theirs day to day.
 */
export function roomColours(names) {
  const sorted = [...new Set(names)].sort((a, b) => a.localeCompare(b))
  return new Map(
    sorted.map((name, i) => [
      name,
      { chip: ROOM_CLASSES[i % ROOM_CLASSES.length], dot: ROOM_DOTS[i % ROOM_DOTS.length] },
    ])
  )
}

/** Lines in the chosen rooms (empty set = all) whose text or room contains `text`. */
export function filterLines(lines, { rooms = new Set(), text = '' } = {}) {
  const needle = text.trim().toLowerCase()
  return lines.filter(
    (l) =>
      (!rooms.size || rooms.has(l.room)) &&
      (!needle || l.text.toLowerCase().includes(needle) || l.room.toLowerCase().includes(needle))
  )
}
