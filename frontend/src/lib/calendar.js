/**
 * Build a GitHub-style year grid: an array of weeks (columns), each an array of 7 cells
 * (Sunday first). Cells outside the year are null. Levels 0..4 scale with word count.
 */
export function buildYearGrid(year, days = []) {
  const byDate = new Map(days.map((d) => [d.date, d]))
  const counts = days.map((d) => d.word_count || 0).filter((n) => n > 0)
  const sorted = [...counts].sort((a, b) => a - b)
  const q = (p) =>
    sorted.length ? sorted[Math.min(sorted.length - 1, Math.floor(p * sorted.length))] : 0
  const thresholds = [q(0.25), q(0.5), q(0.75)]
  const level = (wc) => {
    if (!wc) return 0
    if (wc <= thresholds[0]) return 1
    if (wc <= thresholds[1]) return 2
    if (wc <= thresholds[2]) return 3
    return 4
  }
  const first = new Date(year, 0, 1)
  const last = new Date(year, 11, 31)
  const weeks = []
  let week = new Array(first.getDay()).fill(null)
  const p = (n) => String(n).padStart(2, '0')
  for (let d = new Date(first); d <= last; d.setDate(d.getDate() + 1)) {
    const iso = `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
    const entry = byDate.get(iso)
    week.push({
      date: iso,
      month: d.getMonth(),
      day: d.getDate(),
      words: entry ? entry.word_count : 0,
      level: entry ? Math.max(1, level(entry.word_count)) : 0,
      has: Boolean(entry),
    })
    if (week.length === 7) {
      weeks.push(week)
      week = []
    }
  }
  if (week.length) {
    while (week.length < 7) week.push(null)
    weeks.push(week)
  }
  return weeks
}

/** Column indexes where a new month starts, for the month labels above the grid. */
export function monthStarts(weeks) {
  const starts = []
  let seen = -1
  weeks.forEach((week, i) => {
    const firstCell = week.find((c) => c)
    if (firstCell && firstCell.month !== seen) {
      seen = firstCell.month
      starts.push({ column: i, month: firstCell.month })
    }
  })
  return starts
}
