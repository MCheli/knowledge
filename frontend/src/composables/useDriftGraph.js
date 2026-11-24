import { computed, markRaw, reactive, ref, shallowRef } from 'vue'

import {
  applyFilters,
  applySizeMode,
  buildGraph,
  DEFAULT_FILTERS,
  searchNodes,
} from '@/lib/drift/graphData'
import { applySavedPositions, placeMissing } from '@/lib/drift/layout'

/**
 * Graph data for Drift and Ambient: loads the API payload, keeps the renderable graph outside
 * Vue's reactivity (three.js stores objects on the nodes), applies filters and saved layouts.
 * `fetchGraph(params)` and `fetchLayout(scope)` return axios responses.
 */
export function useDriftGraph({ fetchGraph, fetchLayout }) {
  const graph = shallowRef(null) // buildGraph() result, markRaw
  const visible = shallowRef({ nodes: [], links: [], visible: new Set() })
  const layout = shallowRef({ positions: {}, updated_at: null, node_count: 0 })
  const filters = reactive({ ...DEFAULT_FILTERS, types: null })
  const scope = ref('default')
  const sizeMode = ref('words')
  const loading = ref(false)
  const error = ref('')
  const selected = shallowRef(null)
  const hovered = shallowRef(null)
  const version = ref(0) // bumps whenever `visible` should be re-sent to the scene

  const counts = computed(() => ({
    nodes: visible.value.nodes.length,
    links: visible.value.links.length,
    total: graph.value?.nodes.length || 0,
  }))

  function recomputeVisible() {
    if (!graph.value) return
    visible.value = markRaw(applyFilters(graph.value, filters))
    version.value++
  }

  /** Pin saved positions and seed the rest; returns how many nodes had no saved position. */
  function applyLayout(positions) {
    if (!graph.value) return 0
    const missing = applySavedPositions(graph.value.nodes, positions || {})
    if (missing.length && missing.length < graph.value.nodes.length) {
      placeMissing(graph.value.nodes, graph.value.links, missing)
    }
    return missing.length
  }

  /**
   * Load (or reload) the graph for the current scope. Node objects are reused across reloads
   * so a refresh never moves what is already on screen. Returns { changed, missing }.
   */
  async function load({ includeLayout = true } = {}) {
    loading.value = true
    error.value = ''
    try {
      const params = { scope: scope.value, include_diary: filters.includeDiary }
      const [g, l] = await Promise.all([
        fetchGraph(params),
        includeLayout && fetchLayout ? fetchLayout(scope.value).catch(() => null) : null,
      ])
      const previous = graph.value
      const next = buildGraph(g.data, { sizeMode: sizeMode.value })
      let changed = !previous
      if (previous) {
        // Carry positions (and pins) over to the new node objects.
        for (const n of next.nodes) {
          const old = previous.byId.get(n.id)
          if (old && old.x != null) {
            n.x = old.x
            n.y = old.y
            n.z = old.z
            if (old.fx != null) {
              n.fx = old.fx
              n.fy = old.fy
              n.fz = old.fz
            }
            n.vx = n.vy = n.vz = 0
          } else changed = true
        }
        if (
          previous.nodes.length !== next.nodes.length ||
          previous.links.length !== next.links.length
        )
          changed = true
      }
      graph.value = markRaw(next)
      if (l?.data) layout.value = markRaw(l.data)
      const positions = l?.data?.positions || layout.value.positions || {}
      const missing = Object.keys(positions).length ? applyLayout(positions) : next.nodes.length
      if (selected.value) selected.value = next.byId.get(selected.value.id) || null
      recomputeVisible()
      return { changed, missing, hasLayout: Object.keys(positions).length > 0 }
    } catch (e) {
      error.value = e?.response?.data?.detail || e?.message || 'Could not load the graph.'
      throw e
    } finally {
      loading.value = false
    }
  }

  function setSizeMode(mode) {
    sizeMode.value = mode
    if (graph.value) applySizeMode(graph.value, mode)
  }

  function setTypes(types) {
    filters.types = types && types.size ? new Set(types) : null
    recomputeVisible()
  }
  function toggleType(type) {
    const all = new Set((graph.value?.facets.types || []).map((t) => t.value))
    const current = filters.types ? new Set(filters.types) : new Set(all)
    if (current.has(type)) current.delete(type)
    else current.add(type)
    setTypes(current.size === all.size ? null : current)
  }
  function setMap(map) {
    filters.map = map || null
    recomputeVisible()
  }
  function setStatus(status) {
    filters.status = status || null
    recomputeVisible()
  }
  function clearFilters() {
    filters.types = null
    filters.map = null
    filters.status = null
    recomputeVisible()
  }
  const hasFilters = computed(() => !!(filters.types || filters.map || filters.status))

  function select(node) {
    selected.value = node || null
  }
  function hover(node) {
    hovered.value = node || null
  }
  function search(q, limit = 8) {
    return graph.value ? searchNodes(visible.value.nodes, q, limit) : []
  }
  function nodeById(id) {
    return graph.value?.byId.get(id) || null
  }

  return {
    graph,
    visible,
    layout,
    filters,
    scope,
    sizeMode,
    loading,
    error,
    selected,
    hovered,
    version,
    counts,
    hasFilters,
    load,
    applyLayout,
    recomputeVisible,
    setSizeMode,
    setTypes,
    toggleType,
    setMap,
    setStatus,
    clearFilters,
    select,
    hover,
    search,
    nodeById,
  }
}
