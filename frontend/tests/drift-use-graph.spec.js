import { describe, expect, it } from 'vitest'
import { isProxy } from 'vue'
import { useDriftGraph } from '@/composables/useDriftGraph'
import { syntheticGraph } from './helpers/syntheticGraph'

function api(payload, layout = { positions: {}, updated_at: null, node_count: 0 }) {
  const calls = []
  return {
    calls,
    fetchGraph: async (params) => {
      calls.push(['graph', params])
      return { data: payload }
    },
    fetchLayout: async (scope) => {
      calls.push(['layout', scope])
      return { data: layout }
    },
  }
}

describe('useDriftGraph', () => {
  it('loads the graph for the scope and keeps node objects out of Vue reactivity', async () => {
    const payload = syntheticGraph({ nodes: 20, edges: 60, maps: 3 })
    const d = useDriftGraph(api(payload))
    const result = await d.load()
    expect(result).toEqual({ changed: true, missing: 23, hasLayout: false })
    expect(d.counts.value).toEqual({ nodes: 23, links: 60, total: 23 })
    expect(isProxy(d.graph.value)).toBe(false) // markRaw + shallowRef: three.js may decorate nodes
    expect(isProxy(d.graph.value.nodes[0])).toBe(false)
    expect(isProxy(d.visible.value.nodes)).toBe(false)
    expect(d.visible.value.nodes[0]).toBe(d.graph.value.nodes[0])
  })

  it('sends scope and include_diary to the API and filters client side', async () => {
    const payload = syntheticGraph({ nodes: 20, edges: 60, maps: 3, diaryDays: 4 })
    const a = api(payload)
    const d = useDriftGraph(a)
    d.scope.value = 'all'
    d.filters.includeDiary = true
    await d.load()
    expect(a.calls[0]).toEqual(['graph', { scope: 'all', include_diary: true }])
    expect(a.calls[1]).toEqual(['layout', 'all'])
    expect(d.visible.value.nodes.some((n) => n.isDiary)).toBe(true)
    d.filters.includeDiary = false
    d.recomputeVisible()
    expect(d.visible.value.nodes.some((n) => n.isDiary)).toBe(false)
    d.toggleType('person')
    expect(d.hasFilters.value).toBe(true)
    expect(d.visible.value.nodes.some((n) => n.type === 'person')).toBe(false)
    d.clearFilters()
    expect(d.hasFilters.value).toBe(false)
    expect(d.search('person 1', 3).length).toBeGreaterThan(0)
  })

  it('pins saved positions and seeds the rest next to neighbours', async () => {
    const payload = syntheticGraph({ nodes: 10, edges: 30, maps: 2 })
    const ids = payload.nodes.map((n) => n.id)
    const positions = Object.fromEntries(ids.slice(0, 8).map((id, i) => [id, [i * 10, 0, 0]]))
    const d = useDriftGraph(api(payload, { positions, updated_at: 'now', node_count: 8 }))
    const result = await d.load()
    expect(result.hasLayout).toBe(true)
    expect(result.missing).toBe(4)
    const pinned = d.nodeById(ids[1])
    expect(pinned).toMatchObject({ x: 10, fx: 10, y: 0, fy: 0, z: 0, fz: 0 })
    for (const id of ids.slice(8)) {
      const n = d.nodeById(id)
      expect(Number.isFinite(n.x)).toBe(true)
      expect(n.fx).toBeUndefined()
    }
  })

  it('carries positions over a reload so a refresh never moves the graph', async () => {
    const payload = syntheticGraph({ nodes: 10, edges: 30, maps: 2 })
    const d = useDriftGraph(api(payload))
    await d.load()
    const first = d.graph.value.nodes[3]
    first.x = 1
    first.y = 2
    first.z = 3
    d.select(first)
    const result = await d.load()
    expect(result.changed).toBe(true) // the other nodes had no position yet
    const again = d.nodeById(first.id)
    expect(again).not.toBe(first)
    expect(again).toMatchObject({ x: 1, y: 2, z: 3 })
    expect(d.selected.value).toBe(again)
    for (const n of d.graph.value.nodes) {
      n.x = n.y = n.z = 5
    }
    expect((await d.load()).changed).toBe(false)
  })

  it('reports API errors without throwing away the last graph', async () => {
    const payload = syntheticGraph({ nodes: 5, edges: 10, maps: 1 })
    let fail = false
    const d = useDriftGraph({
      fetchGraph: async () => {
        if (fail)
          throw Object.assign(new Error('boom'), { response: { data: { detail: 'offline' } } })
        return { data: payload }
      },
      fetchLayout: async () => ({ data: { positions: {} } }),
    })
    await d.load()
    fail = true
    await expect(d.load()).rejects.toThrow('boom')
    expect(d.error.value).toBe('offline')
    expect(d.graph.value.nodes).toHaveLength(6)
    expect(d.loading.value).toBe(false)
  })
})
