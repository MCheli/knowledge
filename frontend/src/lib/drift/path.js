/**
 * Vector helpers and camera geometry for Drift: a Catmull-Rom spline (the link walk rides one),
 * where to park the camera to look at a node, and which nodes are in front of it. Pure maths;
 * the fly-through modes live in flight.js.
 */

export function vec(x = 0, y = 0, z = 0) {
  return { x, y, z }
}
export function add(a, b) {
  return { x: a.x + b.x, y: a.y + b.y, z: a.z + b.z }
}
export function sub(a, b) {
  return { x: a.x - b.x, y: a.y - b.y, z: a.z - b.z }
}
export function scale(a, s) {
  return { x: a.x * s, y: a.y * s, z: a.z * s }
}
export function length(a) {
  return Math.hypot(a.x, a.y, a.z)
}
export function distance(a, b) {
  return length(sub(a, b))
}
export function normalize(a) {
  const l = length(a) || 1
  return scale(a, 1 / l)
}
export function lerp(a, b, t) {
  return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t, z: a.z + (b.z - a.z) * t }
}
export function centroid(points) {
  if (!points.length) return vec()
  return scale(
    points.reduce((acc, p) => add(acc, p), vec()),
    1 / points.length
  )
}

/** Catmull-Rom on a closed loop of points; t in [0, points.length). */
export function catmullRom(points, t) {
  const n = points.length
  if (n === 0) return vec()
  if (n === 1) return { ...points[0] }
  const i1 = Math.floor(((t % n) + n) % n)
  const u = (((t % n) + n) % n) - i1
  const p0 = points[(i1 - 1 + n) % n]
  const p1 = points[i1]
  const p2 = points[(i1 + 1) % n]
  const p3 = points[(i1 + 2) % n]
  const u2 = u * u
  const u3 = u2 * u
  const f = (a, b, c, d) =>
    0.5 * (2 * b + (-a + c) * u + (2 * a - 5 * b + 4 * c - d) * u2 + (-a + 3 * b - 3 * c + d) * u3)
  return {
    x: f(p0.x, p1.x, p2.x, p3.x),
    y: f(p0.y, p1.y, p2.y, p3.y),
    z: f(p0.z, p1.z, p2.z, p3.z),
  }
}

/** Where to park the camera to look at a node: `dist` away, approaching from where it is now. */
export function flyTarget(nodePos, cameraPos, dist = 40) {
  const dir = sub(cameraPos, nodePos)
  const unit = normalize(length(dir) < 1e-6 ? vec(0, 0.2, 1) : dir)
  return add(nodePos, scale(unit, dist))
}

/** Nodes close to the camera and roughly in front of it, nearest first. */
export function nearbyNodes(
  nodes,
  cameraPos,
  forward,
  { radius = 48, minDot = 0.25, limit = 3 } = {}
) {
  const f = normalize(forward)
  const out = []
  for (const n of nodes) {
    if (n.x == null) continue
    const d = sub(n, cameraPos)
    const dist = length(d)
    if (dist > radius || dist < 1e-3) continue
    const dot = (d.x * f.x + d.y * f.y + d.z * f.z) / dist
    if (dot < minDot) continue
    out.push({ node: n, dist })
  }
  out.sort((a, b) => a.dist - b.dist)
  return out.slice(0, limit).map((o) => o.node)
}
