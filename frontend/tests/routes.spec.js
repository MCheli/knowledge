import { describe, expect, it } from 'vitest'
import { noteRoute, routeForHref, diaryDateFromPath } from '@/lib/routes'
import { encodePath } from '@/api/notes'
import { kindLabel, longDate, monthDay } from '@/lib/format'

describe('routes for vault paths', () => {
  it('sends diary days to the diary route and everything else to notes', () => {
    expect(noteRoute('03-diary/2026/11/2026-11-20.md')).toEqual({
      name: 'diary-day',
      params: { date: '2026-11-20' },
    })
    expect(noteRoute('knowledge/Alice Example.md')).toEqual({
      name: 'note',
      params: { path: 'knowledge/Alice Example.md' },
    })
    expect(diaryDateFromPath('03-diary/2026/_year-summary.md')).toBeNull()
  })

  it('maps server-rendered hrefs back to routes', () => {
    expect(routeForHref('/diary/2026-11-20')).toEqual({
      name: 'diary-day',
      params: { date: '2026-11-20' },
    })
    expect(routeForHref('/notes/knowledge/Alice%20Example.md')).toEqual({
      name: 'note',
      params: { path: 'knowledge/Alice Example.md' },
    })
    expect(routeForHref('https://example.com')).toBeNull()
    expect(routeForHref(null)).toBeNull()
  })

  it('encodes path segments but keeps slashes', () => {
    expect(encodePath('knowledge/Alice Example.md')).toBe('knowledge/Alice%20Example.md')
    expect(encodePath('maps/Index – B.md')).toBe('maps/Index%20%E2%80%93%20B.md')
  })
})

describe('formatting helpers', () => {
  it('formats dates without timezone drift', () => {
    expect(longDate('2026-11-20')).toBe('Friday, November 20, 2026')
    expect(monthDay('2026-11-20')).toBe('11-20')
  })
  it('labels link kinds', () => {
    expect(kindLabel('relation:lives_in')).toBe('lives in')
    expect(kindLabel('inline')).toBe('mention')
    expect(kindLabel('category')).toBe('category')
  })
})
