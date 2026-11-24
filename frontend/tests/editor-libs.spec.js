import { describe, expect, it } from 'vitest'
import { diffLines, diffStats } from '@/lib/diff'
import {
  asList,
  categoriesFor,
  editorBody,
  extraEntries,
  formatValue,
  mapName,
  mapsOf,
  parseValue,
  touchUpdated,
  withField,
} from '@/lib/frontMatter'
import { optionsFor, wikilinkQuery } from '@/lib/editor/wikilinkComplete'

describe('line diff', () => {
  it('marks lines only in theirs as del and only in mine as add', () => {
    const ops = diffLines('a\nb\nc\n', 'a\nB\nc\nd\n')
    expect(ops).toEqual([
      { kind: 'same', text: 'a' },
      { kind: 'del', text: 'b' },
      { kind: 'add', text: 'B' },
      { kind: 'same', text: 'c' },
      { kind: 'add', text: 'd' },
    ])
    expect(diffStats(ops)).toEqual({ added: 2, removed: 1, changed: true })
  })

  it('handles identical and empty inputs', () => {
    expect(diffLines('x\ny', 'x\ny')).toEqual([
      { kind: 'same', text: 'x' },
      { kind: 'same', text: 'y' },
    ])
    expect(diffLines('', 'new')).toEqual([{ kind: 'add', text: 'new' }])
    expect(diffLines('old', '')).toEqual([{ kind: 'del', text: 'old' }])
    expect(diffStats(diffLines('', ''))).toEqual({ added: 0, removed: 0, changed: false })
  })
})

describe('front matter helpers', () => {
  it('reads maps out of categories and writes them back as wikilinks', () => {
    expect(mapName('[[Vehicles]]')).toBe('Vehicles')
    expect(mapName('[[Vehicles|cars]]')).toBe('Vehicles')
    expect(mapName('People')).toBe('People')
    expect(mapsOf({ categories: ['[[People]]', '[[Family]]'] })).toEqual(['People', 'Family'])
    expect(mapsOf({ categories: '[[Solo]]' })).toEqual(['Solo'])
    expect(mapsOf({})).toEqual([])
    expect(categoriesFor(['People', '[[Family]]'])).toEqual(['[[People]]', '[[Family]]'])
  })

  it('separates the known keys from the extra ones and hides permalink', () => {
    const fm = { title: 'A', type: 'person', permalink: 'a', relationship: 'sister', n: 2 }
    expect(extraEntries(fm)).toEqual([
      ['relationship', 'sister'],
      ['n', 2],
    ])
  })

  it('formats and parses values keeping their shape', () => {
    expect(formatValue(['a', 'b'])).toBe('a, b')
    expect(formatValue({ k: 1 })).toBe('{"k":1}')
    expect(formatValue(3)).toBe('3')
    expect(formatValue(null)).toBe('')
    expect(parseValue('x, y', ['old'])).toEqual(['x', 'y'])
    expect(parseValue('', ['old'])).toEqual([])
    expect(parseValue('{"k":2}', { k: 1 })).toEqual({ k: 2 })
    expect(parseValue('4', 3)).toBe(4)
    expect(parseValue('yes', false)).toBe(true)
    expect(parseValue('text', 'old')).toBe('text')
    expect(asList(null)).toEqual([])
  })

  it('sets, removes and stamps fields without reordering the rest', () => {
    const fm = { title: 'A', updated: '2020-01-01', x: 1 }
    expect(Object.keys(withField(fm, 'updated', '2026-11-24'))).toEqual(['title', 'updated', 'x'])
    expect(withField(fm, 'x', undefined)).toEqual({ title: 'A', updated: '2020-01-01' })
    expect(withField(fm, 'new', 'v')).toEqual({ ...fm, new: 'v' })
    expect(touchUpdated(fm, '2026-11-24').updated).toBe('2026-11-24')
    expect(touchUpdated({ title: 'A' }, '2026-11-24')).toEqual({ title: 'A' })
  })

  it('drops the blank lines between the front matter and the body for the editor', () => {
    expect(editorBody('\n# Title\n\ntext\n')).toBe('# Title\n\ntext\n')
    expect(editorBody('\n  \n\r\n# Title')).toBe('# Title')
    expect(editorBody('# Title\n\n')).toBe('# Title\n\n') // nothing to drop
    expect(editorBody('')).toBe('')
    expect(editorBody(null)).toBe('')
  })
})

describe('wikilink completion', () => {
  it('finds the open [[ before the cursor', () => {
    expect(wikilinkQuery('see [[Ali')).toEqual({ from: 4, query: 'Ali' })
    expect(wikilinkQuery('see [[Alice]] and')).toBeNull()
    expect(wikilinkQuery('plain')).toBeNull()
    expect(wikilinkQuery('[[')).toEqual({ from: 0, query: '' })
  })

  it('offers titles and matching aliases, inserting Title|alias for an alias', () => {
    const results = [
      { title: 'Alice Example', type: 'person', aliases: ['Ali', 'A. Example'] },
      { title: 'Example Town', type: 'place', aliases: [] },
      { title: '2026-11-20', type: 'diary', is_diary_day: true },
    ]
    const opts = optionsFor(results, 'ali')
    expect(opts.map((o) => o.label)).toEqual(['Alice Example', 'Ali', 'Example Town'])
    expect(opts[0].insert).toBe('Alice Example')
    expect(opts[1].insert).toBe('Alice Example|Ali')
    expect(opts[1].detail).toBe('alias of Alice Example')
    expect(opts[0].boost).toBeGreaterThan(opts[2].boost)
  })
})
