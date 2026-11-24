import { describe, expect, it } from 'vitest'
import {
  applyFilters,
  applySizeMode,
  buildGraph,
  edgeFamily,
  edgeStyle,
  idOf,
  interestingNodes,
  logRadius,
  MAX_RADIUS,
  MIN_RADIUS,
  neighbourhood,
  searchNodes,
} from '@/lib/drift/graphData'
import { NOTE_TYPE_COLORS } from '@/lib/noteTypes'
import { syntheticGraph } from './helpers/syntheticGraph'

const sample = {
  scope: 'default',
  include_diary: true,
  nodes: [
    {
      id: 'knowledge/Kei Truck.md',
      title: 'Kei Truck',
      type: 'thing',
      maps: ['Vehicles'],
      status: 'active',
      size_words: 92,
      degree: 5,
      summary_short: 'A tiny pickup…',
      updated: '2026-11-20',
    },
    {
      id: 'knowledge/Old Hatchback.md',
      title: 'Old Hatchback',
      type: 'thing',
      maps: ['Vehicles'],
      status: 'superseded',
      size_words: 40,
      degree: 2,
      summary_short: '',
      updated: '2026-01-01',
    },
    {
      id: 'knowledge/Alice Example.md',
      title: 'Alice Example',
      type: 'person',
      maps: ['People', 'Family'],
      status: 'active',
      size_words: 400,
      degree: 9,
      summary_short: 'Sister.',
      updated: '2026-11-22',
    },
    {
      id: 'maps/Vehicles.md',
      title: 'Vehicles',
      type: 'map',
      maps: [],
      status: null,
      size_words: 30,
      degree: 2,
      summary_short: '',
      updated: '2026-11-20',
    },
    {
      id: '03-diary/2026/11/2026-11-21.md',
      title: '2026-11-21',
      type: 'diary',
      maps: [],
      status: 'complete',
      size_words: 120,
      degree: 1,
      summary_short: 'Fair day.',
      updated: '2026-11-21',
    },
  ],
  edges: [
    {
      source: 'knowledge/Kei Truck.md',
      target: 'knowledge/Old Hatchback.md',
      kind: 'relation:supersedes',
      weight: 1,
    },
    { source: 'knowledge/Kei Truck.md', target: 'maps/Vehicles.md', kind: 'category', weight: 1 },
    {
      source: 'knowledge/Alice Example.md',
      target: 'knowledge/Kei Truck.md',
      kind: 'inline',
      weight: 2,
    },
    {
      source: '03-diary/2026/11/2026-11-21.md',
      target: 'knowledge/Alice Example.md',
      kind: 'inline',
      weight: 1,
    },
    {
      source: 'knowledge/Kei Truck.md',
      target: 'knowledge/Kei Truck.md',
      kind: 'inline',
      weight: 1,
    }, // self link
    { source: 'knowledge/Kei Truck.md', target: 'knowledge/Missing.md', kind: 'inline', weight: 1 }, // dangling
  ],
}

describe('buildGraph', () => {
  it('maps nodes with type colours, log-scaled radii and stable ids', () => {
    const g = buildGraph(sample)
    expect(g.nodes.map((n) => n.id)).toEqual(sample.nodes.map((n) => n.id))
    const truck = g.byId.get('knowledge/Kei Truck.md')
    expect(truck.color).toBe(NOTE_TYPE_COLORS.thing)
    expect(g.byId.get('knowledge/Alice Example.md').color).toBe(NOTE_TYPE_COLORS.person)
    const alice = g.byId.get('knowledge/Alice Example.md')
    const hatch = g.byId.get('knowledge/Old Hatchback.md')
    expect(alice.r).toBeCloseTo(MAX_RADIUS, 5) // the largest note gets the max radius
    expect(hatch.r).toBeGreaterThan(MIN_RADIUS)
    expect(hatch.r).toBeLessThan(truck.r)
    expect(truck.r).toBeLessThan(alice.r)
  })

  it('keeps diary nodes small and grey and maps a little larger', () => {
    const g = buildGraph(sample)
    const diary = g.byId.get('03-diary/2026/11/2026-11-21.md')
    expect(diary.isDiary).toBe(true)
    expect(diary.color).toBe('#6b7280')
    expect(diary.r).toBeLessThan(MIN_RADIUS)
    const map = g.byId.get('maps/Vehicles.md')
    expect(map.r).toBeGreaterThan(logRadius(30, g.maxima.words))
  })

  it('drops self links and edges to unknown nodes and builds adjacency', () => {
    const g = buildGraph(sample)
    expect(g.links).toHaveLength(4)
    expect(g.links.map((l) => l.family)).toEqual(['relation', 'category', 'inline', 'inline'])
    expect([...neighbourhood(g, 'knowledge/Kei Truck.md')].sort()).toEqual([
      'knowledge/Alice Example.md',
      'knowledge/Kei Truck.md',
      'knowledge/Old Hatchback.md',
      'maps/Vehicles.md',
    ])
  })

  it('switches size mode in place without replacing node objects', () => {
    const g = buildGraph(sample)
    const truck = g.byId.get('knowledge/Kei Truck.md')
    const byWords = truck.r
    applySizeMode(g, 'degree')
    expect(g.byId.get('knowledge/Kei Truck.md')).toBe(truck)
    expect(truck.r).not.toBe(byWords)
    expect(g.byId.get('knowledge/Alice Example.md').r).toBeCloseTo(MAX_RADIUS, 5)
    applySizeMode(g, 'bogus')
    expect(g.sizeMode).toBe('words')
  })

  it('collects facets for the filter UI', () => {
    const g = buildGraph(sample)
    expect(g.facets.types.map((t) => t.value)).toEqual(['thing', 'diary', 'map', 'person'])
    expect(g.facets.maps).toEqual([
      { value: 'Vehicles', count: 2 },
      { value: 'Family', count: 1 },
      { value: 'People', count: 1 },
    ])
    expect(g.facets.statuses.find((s) => s.value === 'active').count).toBe(2)
  })
})

describe('edge styles', () => {
  it('groups kinds into three families with their own colour', () => {
    expect(edgeFamily('inline')).toBe('inline')
    expect(edgeFamily('relation:lives_in')).toBe('relation')
    expect(edgeFamily('category')).toBe('category')
    expect(edgeFamily('weird')).toBe('inline')
    expect(edgeStyle('category').strength).toBeGreaterThan(edgeStyle('inline').strength)
    expect(edgeStyle('category').distance).toBeLessThan(edgeStyle('relation:x').distance)
  })
})

describe('applyFilters', () => {
  it('hides diary nodes unless asked and drops links with a hidden end', () => {
    const g = buildGraph(sample)
    const off = applyFilters(g, {})
    expect(off.nodes.some((n) => n.isDiary)).toBe(false)
    expect(off.links).toHaveLength(3)
    const on = applyFilters(g, { includeDiary: true })
    expect(on.nodes).toHaveLength(5)
    expect(on.links).toHaveLength(4)
  })

  it('filters by type, map and status while keeping node objects', () => {
    const g = buildGraph(sample)
    const things = applyFilters(g, { types: new Set(['thing']) })
    expect(things.nodes.map((n) => n.title)).toEqual(['Kei Truck', 'Old Hatchback'])
    expect(things.nodes[0]).toBe(g.byId.get('knowledge/Kei Truck.md'))
    const vehicles = applyFilters(g, { map: 'Vehicles' })
    expect(vehicles.nodes.map((n) => n.title).sort()).toEqual([
      'Kei Truck',
      'Old Hatchback',
      'Vehicles',
    ])
    const superseded = applyFilters(g, { status: 'superseded' })
    expect(superseded.nodes.map((n) => n.title).sort()).toEqual(['Old Hatchback', 'Vehicles'])
  })

  it('reads link ends whether they are ids or node objects', () => {
    const g = buildGraph(sample)
    g.links[0].source = g.byId.get('knowledge/Kei Truck.md')
    expect(idOf(g.links[0].source)).toBe('knowledge/Kei Truck.md')
    expect(applyFilters(g, {}).links).toHaveLength(3)
  })
})

describe('searchNodes and interestingNodes', () => {
  it('ranks title prefixes above substrings and summaries', () => {
    const g = buildGraph(sample)
    expect(searchNodes(g.nodes, 'kei').map((n) => n.title)).toEqual(['Kei Truck'])
    expect(searchNodes(g.nodes, 'example')[0].title).toBe('Alice Example')
    expect(searchNodes(g.nodes, 'sister').map((n) => n.title)).toEqual(['Alice Example'])
    expect(searchNodes(g.nodes, '')).toEqual([])
  })

  it('picks hubs and recent notes, never diary days', () => {
    const g = buildGraph(sample)
    const picks = interestingNodes(g.nodes, 3, () => 0.5)
    expect(picks).toHaveLength(3)
    expect(picks.some((n) => n.isDiary)).toBe(false)
    expect(picks[0].title).toBe('Alice Example')
  })
})

describe('performance on the generated fixture', () => {
  it('maps 700 nodes / 3,000 edges and 3,000 nodes with diary quickly', () => {
    const small = syntheticGraph({ nodes: 700, edges: 3000 })
    expect(small.edges).toHaveLength(3000)
    let t0 = performance.now()
    const g = buildGraph(small)
    const mapMs = performance.now() - t0
    expect(g.nodes).toHaveLength(712)
    expect(g.links).toHaveLength(3000)
    expect(mapMs).toBeLessThan(250)

    const big = syntheticGraph({ nodes: 700, edges: 3000, diaryDays: 2300 })
    t0 = performance.now()
    const gb = buildGraph(big)
    const filtered = applyFilters(gb, { includeDiary: true, types: new Set(['person', 'place']) })
    const bigMs = performance.now() - t0
    expect(gb.nodes.length).toBe(3012)
    expect(gb.links.length).toBeGreaterThan(3000)
    expect(filtered.nodes.every((n) => n.isDiary || ['person', 'place'].includes(n.type))).toBe(
      true
    )
    expect(bigMs).toBeLessThan(600)
  })
})
