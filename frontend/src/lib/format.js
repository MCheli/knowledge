const MONTHS = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
]
const DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']

/** Parse YYYY-MM-DD as a local date (no timezone shift). */
export function parseDate(iso) {
  if (!iso || !/^\d{4}-\d{2}-\d{2}/.test(iso)) return null
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  return new Date(y, m - 1, d)
}

export function longDate(iso) {
  const d = parseDate(iso)
  if (!d) return iso || ''
  return `${DAYS[d.getDay()]}, ${MONTHS[d.getMonth()]} ${d.getDate()}, ${d.getFullYear()}`
}

export function shortDate(iso) {
  const d = parseDate(iso)
  if (!d) return iso || ''
  return `${MONTHS[d.getMonth()].slice(0, 3)} ${d.getDate()}, ${d.getFullYear()}`
}

export function monthName(index) {
  return MONTHS[index] || ''
}

export function todayIso() {
  const d = new Date()
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

export function monthDay(iso) {
  return (iso || '').slice(5, 10)
}

export function titleCase(s) {
  if (!s) return ''
  return String(s)
    .replace(/[_-]+/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase())
}

/** 'relation:lives_in' -> 'lives in', 'inline' -> 'mention' */
export function kindLabel(kind) {
  if (!kind) return ''
  if (kind.startsWith('relation:')) return kind.slice(9).replace(/_/g, ' ')
  if (kind === 'inline') return 'mention'
  return kind
}

export function plural(n, word, pluralWord) {
  return `${n} ${n === 1 ? word : pluralWord || word + 's'}`
}
