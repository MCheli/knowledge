/**
 * Camera paths for auto-drift: a closed Catmull-Rom spline through a few waypoint nodes,
 * reparameterised by arc length so the camera moves at a constant, slow speed. Pure maths; the
 * scene module feeds it node positions and reads camera positions back.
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

/** Greedy farthest-point ordering so successive waypoints are spread, then a nearest-neighbour tour. */
export function orderTour(points, start = 0) {
  if (points.length < 3) return points.map((_, i) => i)
  const left = new Set(points.map((_, i) => i))
  const order = [start]
  left.delete(start)
  while (left.size) {
    const last = points[order[order.length - 1]]
    let best = null
    let bestD = Infinity
    for (const i of left) {
      const d = distance(points[i], last)
      if (d < bestD) {
        bestD = d
        best = i
      }
    }
    order.push(best)
    left.delete(best)
  }
  return order
}

/**
 * A drift path. `waypoints` are node positions; the camera rides an offset spline (each waypoint
 * pushed `offset` units away from the graph centre with a gentle vertical wobble) and looks a
 * little ahead along the spline of the nodes themselves.
 */
export class DriftPath {
  /**
   * Options: `offset` pushes each camera point that far beyond its waypoint, away from
   * `centre` (default: the waypoints' centroid); `minRadius`/`maxRadius` clamp the camera's
   * distance from the centre so it skims the outside of a dense cloud instead of crossing
   * the core; `speed` is world units per second.
   */
  constructor(
    waypoints,
    {
      offset = 34,
      speed = 6,
      samplesPerSegment = 40,
      random = Math.random,
      centre = null,
      minRadius = 0,
      maxRadius = Infinity,
    } = {}
  ) {
    const c = centre || centroid(waypoints)
    const order = orderTour(waypoints)
    this.targets = order.map((i) => waypoints[i])
    this.points = this.targets.map((p, i) => {
      const fromCentre = sub(p, c)
      const away = normalize(fromCentre)
      const wobble = vec(
        (random() - 0.5) * 0.6,
        Math.sin(i * 1.7) * 0.35 + (random() - 0.5) * 0.3,
        (random() - 0.5) * 0.6
      )
      const dir = normalize(add(length(fromCentre) ? away : vec(0, 0, 1), wobble))
      const r = Math.min(maxRadius, Math.max(minRadius, length(fromCentre) + offset))
      return add(c, scale(dir, r))
    })
    this.speed = speed // world units per second
    this._table = this._arcLengthTable(samplesPerSegment)
    this.total = this._table[this._table.length - 1].s
  }

  _arcLengthTable(samples) {
    const n = this.points.length
    const table = [{ t: 0, s: 0 }]
    let prev = catmullRom(this.points, 0)
    let s = 0
    const steps = Math.max(1, n * samples)
    for (let k = 1; k <= steps; k++) {
      const t = (k / steps) * n
      const p = catmullRom(this.points, t)
      s += distance(prev, p)
      table.push({ t, s })
      prev = p
    }
    return table
  }

  /** Spline parameter for an arc length (binary search in the table). */
  paramAt(s) {
    const table = this._table
    const total = this.total || 1
    const target = ((s % total) + total) % total
    let lo = 0
    let hi = table.length - 1
    while (lo < hi - 1) {
      const mid = (lo + hi) >> 1
      if (table[mid].s <= target) lo = mid
      else hi = mid
    }
    const a = table[lo]
    const b = table[hi]
    const f = b.s === a.s ? 0 : (target - a.s) / (b.s - a.s)
    return a.t + (b.t - a.t) * f
  }

  /** Camera position and look target after `elapsed` seconds. */
  at(elapsed) {
    const n = this.points.length
    if (!n) return { position: vec(), lookAt: vec(), progress: 0 }
    const s = elapsed * this.speed
    const t = this.paramAt(s)
    const position = catmullRom(this.points, t)
    const ahead = catmullRom(this.targets, t + 0.35)
    const near = catmullRom(this.targets, t)
    return { position, lookAt: lerp(near, ahead, 0.5), progress: (s % this.total) / this.total }
  }

  /** Seconds for one full loop. */
  get duration() {
    return this.total / this.speed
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
