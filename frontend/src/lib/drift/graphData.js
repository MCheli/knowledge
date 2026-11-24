/**
 * Pure data mapping for Drift: turns a GET /api/graph response into the node and link objects
 * the 3D (and 2D) renderers consume, and applies filters and sizing without touching WebGL.
 * Node objects are kept stable across filter changes so the force engine keeps their positions.
 */
import { typeColor } from '@/lib/noteTypes'

export const SIZE_MODES = ['words', 'degree']
export const SCOPES = ['default', 'knowledge', 'all']

export const DIARY_COLOR = '#6b7280'
export const MIN_RADIUS = 1.1
export const MAX_RADIUS = 4.6

/** Visual treatment per edge kind: faint by default, each kind its own hue. */
export const EDGE_STYLES = {
  inline: { color: '#7fa7ff', brightness: 0.16, distance: 58, strength: 0.25 },
  relation: { color: '#5eead4', brightness: 0.3, distance: 42, strength: 0.5 },
  category: { color: '#f5d90a', brightness: 0.13, distance: 22, strength: 0.9 },
  // Diary mentions are the bulk of the edges with diary on; they stay a whisper.
  diary: { color: '#9aa3b8', brightness: 0.05, distance: 48, strength: 0.12 },
}

export function edgeFamily(kind) {
  if (!kind) return 'inline'
  if (kind.startsWith('relation:')) return 'relation'
  return EDGE_STYLES[kind] ? kind : 'inline'
}

export function edgeStyle(kind) {
  return EDGE_STYLES[edgeFamily(kind)]
}

/** Log-scaled radius from a value in [0, max]; small values stay visible, hubs do not explode. */
export function logRadius(value, max, { min = MIN_RADIUS, span = MAX_RADIUS - MIN_RADIUS } = {}) {
  const v = Math.max(0, Number(value) || 0)
  const m = Math.max(1, Number(max) || 1)
  return min + span * (Math.log1p(v) / Math.log1p(m))
}

export function nodeRadius(node, sizeMode, maxima) {
  if (node.type === 'diary') return 0.7
  const value = sizeMode === 'degree' ? node.degree : node.size_words
  const max = sizeMode === 'degree' ? maxima.degree : maxima.words
  const r = logRadius(value, max)
  return node.type === 'map' ? r * 1.25 : r
}

export function nodeColor(node) {
  if (node.type === 'diary' || node.type === 'summary') return DIARY_COLOR
  return typeColor(node.type)
}

/**
 * Build the renderable graph. Returns stable node objects (id, title, type, maps, status,
 * summary_short, size_words, degree, updated, color, r, isDiary), links with source/target ids
 * and a style, plus the facet values for the filter UI and an adjacency map.
 */
export function buildGraph(api, { sizeMode = 'words' } = {}) {
  const rawNodes = api?.nodes || []
  const rawEdges = api?.edges || []
  const maxima = {
    words: Math.max(1, ...rawNodes.map((n) => n.size_words || 0)),
    degree: Math.max(1, ...rawNodes.map((n) => n.degree || 0)),
  }
  const nodes = rawNodes.map((n) => ({
    id: n.id,
    title: n.title || n.id,
    type: n.type || 'note',
    maps: n.maps || [],
    status: n.status || null,
    summary_short: n.summary_short || '',
    size_words: n.size_words || 0,
    degree: n.degree || 0,
    updated: n.updated || null,
    isDiary: n.type === 'diary',
    color: nodeColor(n),
    r: 1,
  }))
  const byId = new Map(nodes.map((n) => [n.id, n]))
  const links = []
  const adjacency = new Map(nodes.map((n) => [n.id, new Set()]))
  for (const e of rawEdges) {
    if (!byId.has(e.source) || !byId.has(e.target) || e.source === e.target) continue
    const diaryEnd = byId.get(e.source).isDiary || byId.get(e.target).isDiary
    const family = diaryEnd ? 'diary' : edgeFamily(e.kind)
    links.push({
      source: e.source,
      target: e.target,
      kind: e.kind,
      family,
      weight: e.weight || 1,
      color: EDGE_STYLES[family].color,
    })
    adjacency.get(e.source).add(e.target)
    adjacency.get(e.target).add(e.source)
  }
  const graph = { nodes, links, byId, adjacency, maxima, facets: facetsOf(nodes) }
  applySizeMode(graph, sizeMode)
  return graph
}

export function applySizeMode(graph, sizeMode) {
  const mode = SIZE_MODES.includes(sizeMode) ? sizeMode : 'words'
  for (const n of graph.nodes) n.r = nodeRadius(n, mode, graph.maxima)
  graph.sizeMode = mode
  return graph
}

export function facetsOf(nodes) {
  const count = (values) => {
    const m = new Map()
    for (const v of values) if (v) m.set(v, (m.get(v) || 0) + 1)
    return [...m.entries()]
      .sort((a, b) => b[1] - a[1] || String(a[0]).localeCompare(String(b[0])))
      .map(([value, n]) => ({ value, count: n }))
  }
  return {
    types: count(nodes.map((n) => n.type)),
    maps: count(nodes.flatMap((n) => n.maps)),
    statuses: count(nodes.map((n) => n.status)),
  }
}

export const DEFAULT_FILTERS = Object.freeze({
  types: null, // Set of allowed types, or null for all
  map: null,
  status: null,
  includeDiary: false,
})

/** The visible subset: nodes passing every filter, links with both ends visible. */
export function applyFilters(graph, filters = DEFAULT_FILTERS) {
  const f = { ...DEFAULT_FILTERS, ...filters }
  const types = f.types instanceof Set ? f.types : f.types ? new Set(f.types) : null
  const nodes = graph.nodes.filter((n) => {
    if (n.isDiary && !f.includeDiary) return false
    if (types && types.size && !types.has(n.type) && !(n.isDiary && f.includeDiary)) return false
    if (f.map && !n.maps.includes(f.map) && !(n.type === 'map' && n.title === f.map)) return false
    if (f.status && n.status !== f.status && !n.isDiary && n.type !== 'map') return false
    return true
  })
  const visible = new Set(nodes.map((n) => n.id))
  const links = graph.links.filter(
    (l) => visible.has(idOf(l.source)) && visible.has(idOf(l.target))
  )
  return { nodes, links, visible }
}

/** Force engines replace link.source/target ids with node objects; read the id either way. */
export function idOf(end) {
  return typeof end === 'object' && end !== null ? end.id : end
}

export function neighbourhood(graph, nodeId) {
  const ids = new Set([nodeId])
  for (const n of graph.adjacency.get(nodeId) || []) ids.add(n)
  return ids
}

/** Rank nodes for the search box: title prefix first, then title substring, then summary. */
export function searchNodes(nodes, query, limit = 8) {
  const q = String(query || '')
    .trim()
    .toLowerCase()
  if (!q) return []
  const scored = []
  for (const n of nodes) {
    const title = n.title.toLowerCase()
    let score = 0
    if (title === q) score = 4
    else if (title.startsWith(q)) score = 3
    else if (title.split(/\s+/).some((w) => w.startsWith(q))) score = 2.5
    else if (title.includes(q)) score = 2
    else if ((n.summary_short || '').toLowerCase().includes(q)) score = 1
    if (score) scored.push({ node: n, score })
  }
  scored.sort((a, b) => b.score - a.score || b.node.degree - a.node.degree)
  return scored.slice(0, limit).map((s) => s.node)
}

/** Nodes worth flying past: hubs, recently changed notes and a few surprises. */
export function interestingNodes(nodes, count = 12, random = Math.random) {
  const pool = nodes.filter((n) => !n.isDiary)
  if (pool.length <= count) return [...pool]
  const byDegree = [...pool].sort((a, b) => b.degree - a.degree)
  const byRecent = [...pool].sort((a, b) => String(b.updated || '').localeCompare(a.updated || ''))
  const picked = new Set()
  const take = (list, n) => {
    for (const node of list) {
      if (picked.size >= count) break
      if (!picked.has(node)) {
        picked.add(node)
        if (--n <= 0) break
      }
    }
  }
  take(byDegree, Math.ceil(count * 0.45))
  take(byRecent, Math.ceil(count * 0.3))
  while (picked.size < count) picked.add(pool[Math.floor(random() * pool.length)])
  return [...picked]
}
