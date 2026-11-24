/**
 * Saved layouts: apply owner-saved positions to nodes (pinning them), place nodes the layout
 * does not know about next to their neighbours, and collect positions to save.
 */
import { idOf } from './graphData'

export function hasPosition(p) {
  return Array.isArray(p) && p.length === 3 && p.every((v) => Number.isFinite(v))
}

/** Pin every node with a saved position. Returns the ids that still need a place. */
export function applySavedPositions(nodes, positions) {
  const missing = []
  for (const n of nodes) {
    const p = positions?.[n.id]
    if (hasPosition(p)) {
      n.x = n.fx = p[0]
      n.y = n.fy = p[1]
      n.z = n.fz = p[2]
    } else {
      delete n.fx
      delete n.fy
      delete n.fz
      missing.push(n.id)
    }
  }
  return missing
}

/**
 * Give unplaced nodes a starting point: the mean of their placed neighbours plus a little
 * jitter, or a random spot on a shell around the placed cloud. They stay free so the engine
 * can settle them while pinned nodes hold still.
 */
export function placeMissing(nodes, links, missingIds, random = Math.random) {
  const missing = new Set(missingIds)
  if (!missing.size) return 0
  const byId = new Map(nodes.map((n) => [n.id, n]))
  const placed = nodes.filter((n) => !missing.has(n.id) && n.x != null)
  const centre = { x: 0, y: 0, z: 0 }
  let radius = 60
  if (placed.length) {
    for (const n of placed) {
      centre.x += n.x
      centre.y += n.y
      centre.z += n.z
    }
    centre.x /= placed.length
    centre.y /= placed.length
    centre.z /= placed.length
    radius = Math.max(
      30,
      ...placed.map((n) => Math.hypot(n.x - centre.x, n.y - centre.y, n.z - centre.z))
    )
  }
  const neighbours = new Map()
  for (const l of links) {
    const s = idOf(l.source)
    const t = idOf(l.target)
    if (missing.has(s) && !missing.has(t))
      (neighbours.get(s) || neighbours.set(s, []).get(s)).push(t)
    if (missing.has(t) && !missing.has(s))
      (neighbours.get(t) || neighbours.set(t, []).get(t)).push(s)
  }
  let count = 0
  for (const id of missing) {
    const n = byId.get(id)
    if (!n) continue
    const near = (neighbours.get(id) || [])
      .map((nid) => byId.get(nid))
      .filter((m) => m && m.x != null)
    const jitter = () => (random() - 0.5) * 12
    if (near.length) {
      n.x = near.reduce((a, m) => a + m.x, 0) / near.length + jitter()
      n.y = near.reduce((a, m) => a + m.y, 0) / near.length + jitter()
      n.z = near.reduce((a, m) => a + m.z, 0) / near.length + jitter()
    } else {
      const u = random() * 2 - 1
      const phi = random() * Math.PI * 2
      const s = Math.sqrt(1 - u * u)
      const r = radius * (0.9 + random() * 0.3)
      n.x = centre.x + r * s * Math.cos(phi)
      n.y = centre.y + r * s * Math.sin(phi)
      n.z = centre.z + r * u
    }
    count++
  }
  return count
}

/** { id: [x, y, z] } rounded to two decimals, only for nodes that have a position. */
export function collectPositions(nodes) {
  const out = {}
  const round = (v) => Math.round(v * 100) / 100
  for (const n of nodes) {
    if (n.x == null || n.y == null || n.z == null) continue
    if (![n.x, n.y, n.z].every(Number.isFinite)) continue
    out[n.id] = [round(n.x), round(n.y), round(n.z)]
  }
  return out
}

/** Release every pin so the simulation can lay the graph out again. */
export function unpinAll(nodes) {
  for (const n of nodes) {
    delete n.fx
    delete n.fy
    delete n.fz
  }
}

/**
 * The bounding box of the placed nodes (from their positions, so it is known before the
 * renderer has built any objects), padded by each node's radius: { min, max, centre, diag },
 * or null when nothing is placed yet.
 */
export function boundsOf(nodes) {
  let found = false
  const min = { x: Infinity, y: Infinity, z: Infinity }
  const max = { x: -Infinity, y: -Infinity, z: -Infinity }
  for (const n of nodes || []) {
    if (n.x == null || n.y == null || n.z == null) continue
    if (![n.x, n.y, n.z].every(Number.isFinite)) continue
    const r = Number.isFinite(n.r) ? n.r : 0
    found = true
    for (const c of ['x', 'y', 'z']) {
      if (n[c] - r < min[c]) min[c] = n[c] - r
      if (n[c] + r > max[c]) max[c] = n[c] + r
    }
  }
  if (!found) return null
  const centre = { x: (min.x + max.x) / 2, y: (min.y + max.y) / 2, z: (min.z + max.z) / 2 }
  const diag = Math.hypot(max.x - min.x, max.y - min.y, max.z - min.z)
  return { min, max, centre, diag }
}

/**
 * Where a perspective camera must sit, looking at the bounds' centre along -z, to see the whole
 * box: the same corner test three-render-objects uses for zoomToFit, computed from positions
 * so the first frame of a saved layout is already framed. `fov` is vertical, in degrees;
 * `padding` is the fraction of the view kept clear around the box.
 */
export function fitCamera(bounds, { fov = 75, aspect = 16 / 9, padding = 0.08 } = {}) {
  if (!bounds) return null
  const vHalf = (Math.max(1, fov * (1 - padding * 2)) / 2) * (Math.PI / 180)
  const hHalf = Math.atan(Math.tan(vHalf) * Math.max(0.1, aspect))
  const { min, max, centre } = bounds
  let distance = 0
  for (const x of [min.x, max.x]) {
    for (const y of [min.y, max.y]) {
      for (const z of [min.z, max.z]) {
        const lx = x - centre.x
        const ly = y - centre.y
        const lz = z - centre.z
        const d = Math.max(Math.abs(ly) / Math.tan(vHalf), Math.abs(lx) / Math.tan(hHalf)) + lz
        if (d > distance) distance = d
      }
    }
  }
  distance = Math.max(distance, 10)
  return {
    position: { x: centre.x, y: centre.y, z: centre.z + distance },
    lookAt: { ...centre },
    distance,
  }
}
