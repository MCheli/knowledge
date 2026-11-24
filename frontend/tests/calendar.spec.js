import { describe, expect, it } from 'vitest'
import { buildYearGrid, monthStarts } from '@/lib/calendar'

describe('diary heat map grid', () => {
  const days = [
    { date: '2026-11-20', word_count: 100 },
    { date: '2026-11-21', word_count: 400 },
    { date: '2026-01-01', word_count: 10 },
  ]
  const weeks = buildYearGrid(2026, days)

  it('covers the whole year in 7-day columns', () => {
    const cells = weeks.flat().filter(Boolean)
    expect(cells.length).toBe(365)
    expect(weeks.every((w) => w.length === 7)).toBe(true)
    expect(cells[0].date).toBe('2026-01-01')
    expect(cells[cells.length - 1].date).toBe('2026-12-31')
  })

  it('marks days with entries and scales the level by words', () => {
    const cells = Object.fromEntries(
      weeks
        .flat()
        .filter(Boolean)
        .map((c) => [c.date, c])
    )
    expect(cells['2026-11-20'].has).toBe(true)
    expect(cells['2026-11-19'].has).toBe(false)
    expect(cells['2026-11-19'].level).toBe(0)
    expect(cells['2026-11-21'].level).toBeGreaterThan(cells['2026-01-01'].level)
  })

  it('finds the column where each month starts', () => {
    const starts = monthStarts(weeks)
    expect(starts.length).toBe(12)
    expect(starts[0]).toEqual({ column: 0, month: 0 })
  })
})
