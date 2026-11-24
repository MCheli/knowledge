/**
 * Camera fly-through modes for Drift and Ambient. Pure maths, no three.js: each mode is a small
 * stateful generator that advances by `dt` seconds and returns a camera pose
 * { position, lookAt }. The scene (3D) or the flat view (2D pan and zoom) feeds it the cloud's
 * centre, radius and nodes through a live `ctx` and applies the pose.
 *
 * Every generator moves continuously and eases in and out of its turns and stops; the rig in
 * `createFlightRig` crossfades between generators (hand-over from the user, mode switches) and
 * smooths the view direction, so nothing ever jumps.
 */
import { add, catmullRom, distance, length, lerp, normalize, scale, sub, vec } from './path'

export const STILL = 'still'
export const DEFAULT_MODE = 'wander'
export const MODE_KEY = 'knowledge-drift-flight'

/** The picker's list, in display order. `still` turns motion off. */
export const MODES = [
  {
    id: 'flythrough',
    name: 'Fly-through',
    description: 'Fly straight through the cloud, ease to a stop, turn around and go again.',
  },
  {
    id: 'wander',
    name: 'Wander',
    description: 'Drift aimlessly in and around the cloud, gently looking about.',
  },
  {
    id: 'orbit',
    name: 'Orbit',
    description: 'Circle the whole cloud slowly while the height and distance breathe.',
  },
  {
    id: 'hubhop',
    name: 'Hub hop',
    description: 'Glide from one well-linked note to another and pause to take in each one.',
  },
  {
    id: 'spiral',
    name: 'Spiral',
    description: 'Spiral slowly in toward the core, then back out, and repeat.',
  },
  {
    id: 'comet',
    name: 'Comet',
    description: 'Swing far out on a long ellipse, then sweep fast through the middle.',
  },
  {
    id: 'linkwalk',
    name: 'Link walk',
    description: 'Follow links from note to note, wandering wherever they lead.',
  },
  { id: STILL, name: 'Still', description: 'No motion: the camera stays where you leave it.' },
]

export const MODE_IDS = MODES.map((m) => m.id)
export const MOVING_MODE_IDS = MODE_IDS.filter((id) => id !== STILL)

export function isMode(id) {
  return MODE_IDS.includes(id)
}

export function modeInfo(id) {
  return MODES.find((m) => m.id === id) || null
}

/** Accepts ids and display names in any case ("Hub hop", "hub-hop", "HUBHOP"). */
export function normalizeMode(raw, fallback = null) {
  if (raw == null) return fallback
  const key = String(raw)
    .trim()
    .toLowerCase()
    .replace(/[\s_-]+/g, '')
  if (!key) return fallback
  const hit = MODES.find((m) => m.id === key || m.name.toLowerCase().replace(/[\s-]+/g, '') === key)
  return hit ? hit.id : fallback
}

/** The saved picker choice; reduced-motion visitors start Still until they pick something. */
export function loadMode(storage, { reducedMotion = false } = {}) {
  try {
    const saved = normalizeMode(storage?.getItem(MODE_KEY))
    if (saved) return saved
  } catch {
    /* storage unavailable */
  }
  return reducedMotion ? STILL : DEFAULT_MODE
}

export function saveMode(storage, id) {
  const mode = normalizeMode(id)
  if (!mode) return false
  try {
    storage?.setItem(MODE_KEY, mode)
    return true
  } catch {
    return false
  }
}

/**
 * The ambient page's mode: the URL fragment wins, then the server default
 * (KNOWLEDGE_AMBIENT_MODE via /api/me), then Wander.
 */
export function resolveAmbientMode(fragmentMode, serverMode) {
  return normalizeMode(fragmentMode) || normalizeMode(serverMode) || DEFAULT_MODE
}

// --- small maths ---------------------------------------------------------------------------------

/** Zero velocity and acceleration at both ends. */
export function smootherstep(u) {
  const t = Math.min(1, Math.max(0, u))
  return t * t * t * (t * (t * 6 - 15) + 10)
}

function dot(a, b) {
  return a.x * b.x + a.y * b.y + a.z * b.z
}
function cross(a, b) {
  return { x: a.y * b.z - a.z * b.y, y: a.z * b.x - a.x * b.z, z: a.x * b.y - a.y * b.x }
}
const UP = vec(0, 1, 0)

/** Rotate `v` around unit `axis` by `angle` (Rodrigues). */
function rotate(v, axis, angle) {
  const c = Math.cos(angle)
  const s = Math.sin(angle)
  const k = cross(axis, v)
  const d = dot(axis, v) * (1 - c)
  return {
    x: v.x * c + k.x * s + axis.x * d,
    y: v.y * c + k.y * s + axis.y * d,
    z: v.z * c + k.z * s + axis.z * d,
  }
}

export function angleBetween(a, b) {
  const d = dot(normalize(a), normalize(b))
  return Math.acos(Math.min(1, Math.max(-1, d)))
}

/**
 * Turn unit `a` toward unit `b` by fraction `t`, as a camera operator would: heading the short
 * way round and pitch in a straight line, so even a turn-around stays level and never swings
 * over the top.
 */
export function slerpDir(a, b, t) {
  const na = normalize(a)
  const nb = normalize(b)
  const yawA = Math.atan2(na.x, na.z)
  const yawB = Math.atan2(nb.x, nb.z)
  let dyaw = yawB - yawA
  dyaw -= Math.round(dyaw / (2 * Math.PI)) * 2 * Math.PI
  const pitchA = Math.asin(Math.max(-1, Math.min(1, na.y)))
  const pitchB = Math.asin(Math.max(-1, Math.min(1, nb.y)))
  const yaw = yawA + dyaw * t
  const pitch = pitchA + (pitchB - pitchA) * t
  const c = Math.cos(pitch)
  return { x: Math.sin(yaw) * c, y: Math.sin(pitch), z: Math.cos(yaw) * c }
}

/** Ease a view direction toward a target with time constant `tau` seconds. */
function follow(dir, want, dt, tau) {
  return slerpDir(dir, want, 1 - Math.exp(-dt / tau))
}

/** Keep a view direction away from straight up or down, where the camera's up vector flips. */
function levelDir(d, maxY = 0.55) {
  const n = normalize(d)
  if (Math.abs(n.y) <= maxY) return n
  const h = Math.hypot(n.x, n.z)
  if (h < 1e-6) return normalize(vec(1, Math.sign(n.y) * maxY, 0))
  const k = Math.sqrt(1 - maxY * maxY) / h
  return { x: n.x * k, y: Math.sign(n.y) * maxY, z: n.z * k }
}

function randomInBall(random, r) {
  for (let i = 0; i < 20; i++) {
    const p = vec(random() * 2 - 1, random() * 2 - 1, random() * 2 - 1)
    if (length(p) <= 1) return scale(p, r)
  }
  return vec()
}

/** Far intersection of the ray p + t·d (unit d) with a sphere, or null when it misses. */
export function rayExit(p, d, centre, radius) {
  const m = sub(p, centre)
  const b = dot(m, d)
  const c = dot(m, m) - radius * radius
  const disc = b * b - c
  if (disc < 0) return null
  const t = -b + Math.sqrt(disc)
  return t > 0 ? t : null
}

function pose(position, lookAt) {
  return { position, lookAt }
}

function viewDir(p) {
  return normalize(sub(p.lookAt, p.position))
}

// --- the cloud ---------------------------------------------------------------------------------

/**
 * `ctx` is what a generator knows about the graph, read live every step:
 *   centre {x,y,z}, radius (the cloud's), speed (world units per second),
 *   nodes() → placed nodes, hubs() → well-linked nodes, neighbours(node) → nodes,
 *   pos(node) → {x,y,z}, random() → [0, 1).
 * `staticCtx` builds one from plain arrays (tests, the 2D view).
 */
export function staticCtx({
  centre = vec(),
  radius = 200,
  speed = 5,
  nodes = [],
  links = [],
  random = Math.random,
  flat = false,
} = {}) {
  const byId = new Map(nodes.map((n) => [n.id, n]))
  const adj = new Map(nodes.map((n) => [n.id, []]))
  for (const l of links) {
    const s = typeof l.source === 'object' ? l.source.id : l.source
    const t = typeof l.target === 'object' ? l.target.id : l.target
    if (!adj.has(s) || !adj.has(t)) continue
    adj.get(s).push(byId.get(t))
    adj.get(t).push(byId.get(s))
  }
  return {
    centre,
    radius,
    speed,
    random,
    nodes: () => nodes.filter((n) => n.x != null),
    hubs: () => topHubs(nodes),
    neighbours: (n) => adj.get(n.id) || [],
    pos: flat ? (n) => vec(n.x, n.y, 0) : (n) => vec(n.x, n.y, n.z ?? 0),
  }
}

/** Centre (mean) and radius (90th-percentile distance, so stray notes don't inflate it). */
export function measureCloud(points) {
  if (!points.length) return null
  let x = 0
  let y = 0
  let z = 0
  for (const p of points) {
    x += p.x
    y += p.y
    z += p.z
  }
  const centre = vec(x / points.length, y / points.length, z / points.length)
  const d = points.map((p) => distance(p, centre)).sort((a, b) => a - b)
  return { centre, radius: Math.max(30, d[Math.floor((d.length - 1) * 0.9)] * 1.1) }
}

/** Calm travel speed for a cloud: the base speed, scaled with the cloud's size. */
export function travelSpeed(base, radius) {
  return base * Math.min(2.5, Math.max(0.6, radius / 250))
}

/**
 * A live ctx for the renderers. `source()` returns { nodes, adjacency (id → Set of ids) };
 * the cloud is re-measured twice a second and the centre and radius follow it smoothly while the
 * layout is still moving, so paths that depend on them never jump.
 */
export function createCloudTracker(source, { baseSpeed = 5, flat = false, random } = {}) {
  const pos = flat ? (n) => vec(n.x, n.y, 0) : (n) => vec(n.x, n.y, n.z ?? 0)
  const ctx = {
    centre: vec(),
    radius: 200,
    speed: baseSpeed,
    random: random || Math.random,
    pos,
    nodes: () => source().nodes.filter((n) => n.x != null),
    hubs: () => hubs,
    neighbours(n) {
      const { adjacency, byId } = source()
      const ids = adjacency?.get(n.id)
      if (!ids || !byId) return []
      const out = []
      for (const id of ids) {
        const m = byId.get(id)
        if (m && m.x != null) out.push(m)
      }
      return out
    },
  }
  let hubs = []
  let target = null
  let since = Infinity
  let seeded = false

  function measure() {
    const nodes = ctx.nodes()
    const m = measureCloud(nodes.map(pos))
    hubs = topHubs(nodes)
    if (!m) return
    target = m
    if (!seeded) {
      ctx.centre = { ...m.centre }
      ctx.radius = m.radius
      ctx.speed = travelSpeed(baseSpeed, m.radius)
      seeded = true
    }
  }

  return {
    ctx,
    /** Measure now and snap to it (call before a flight starts). */
    reset() {
      seeded = false
      since = 0
      measure()
    },
    update(dt) {
      since += dt
      if (since >= 0.5) {
        since = 0
        measure()
      }
      if (!target) return
      const k = 1 - Math.exp(-dt / 2.5)
      ctx.centre = lerp(ctx.centre, target.centre, k)
      ctx.radius += (target.radius - ctx.radius) * k
      ctx.speed = travelSpeed(baseSpeed, ctx.radius)
    },
    setBaseSpeed(s) {
      baseSpeed = s
      ctx.speed = travelSpeed(baseSpeed, ctx.radius)
    },
  }
}

/** The best-linked notes (diary days excluded), at most `count`. */
export function topHubs(nodes, count = 14) {
  return nodes
    .filter((n) => n.x != null && !n.isDiary)
    .sort((a, b) => (b.degree || 0) - (a.degree || 0))
    .slice(0, count)
}

function R(ctx) {
  return Math.max(30, ctx.radius || 0)
}

// --- the generators ------------------------------------------------------------------------------

/** 1. Through the cloud and out the far side, stop, turn to a new heading, go again. */
function flythrough(ctx, start) {
  let position = { ...start.position }
  let dir = levelDir(viewDir(start))
  let leg = null

  function plan() {
    const r = R(ctx)
    const aim = add(ctx.centre, randomInBall(ctx.random, r * 0.35))
    let to = levelDir(sub(aim, position))
    let t = rayExit(position, to, ctx.centre, r * 1.3)
    if (t == null) {
      to = normalize(sub(aim, position))
      t = rayExit(position, to, ctx.centre, r * 1.3) ?? distance(position, aim) * 2
    }
    const turn = angleBetween(dir, to)
    leg = {
      phase: 'turn',
      t: 0,
      turnDur: 3 + 6 * (turn / Math.PI),
      from: { ...position },
      fromDir: dir,
      toDir: to,
      to: add(position, scale(to, t)),
      cruiseDur: Math.max(4, t / ctx.speed),
    }
  }

  return {
    step(dt) {
      if (!leg) plan()
      leg.t += dt
      if (leg.phase === 'turn') {
        dir = slerpDir(leg.fromDir, leg.toDir, smootherstep(leg.t / leg.turnDur))
        if (leg.t >= leg.turnDur) {
          leg.phase = 'cruise'
          leg.t = 0
          dir = leg.toDir
        }
      } else {
        position = lerp(leg.from, leg.to, smootherstep(leg.t / leg.cruiseDur))
        if (leg.t >= leg.cruiseDur) {
          position = { ...leg.to }
          leg = null
        }
      }
      return pose({ ...position }, add(position, scale(dir, R(ctx) * 0.5)))
    },
  }
}

/** Sum of incommensurate sines: smooth, never repeating in practice, bounded by the amplitudes. */
function noise3(phases) {
  const amps = [0.55, 0.3, 0.15]
  const freqs = [1, 2.13, 3.71]
  const axis = (k, t) =>
    amps.reduce((s, a, i) => s + a * Math.sin(freqs[i] * t * (1 + k * 0.17) + phases[k * 3 + i]), 0)
  return (t) => vec(axis(0, t), axis(1, t) * 0.6, axis(2, t))
}

/** 2. Aimless, organic drift along a noise path inside and around the cloud. */
function wander(ctx, start) {
  const phases = Array.from({ length: 9 }, () => ctx.random() * Math.PI * 2)
  const n = noise3(phases)
  const reach = 1.05
  let tau = 0
  let lastDir = viewDir(start)
  let time = 0
  return {
    step(dt) {
      const r = R(ctx)
      // About `speed` units per second along the path, whatever the cloud's size.
      tau += (dt * ctx.speed) / (r * reach * 1.3)
      time += dt
      const at = (t) => add(ctx.centre, scale(n(t), r * reach))
      const position = at(tau)
      const ahead = sub(at(tau + 0.02), position)
      const inward = scale(sub(ctx.centre, position), 0.15 / Math.max(1, r))
      const want = add(normalize(ahead), inward)
      // The gaze lags the path a little, so tight bends of the noise never whip the view.
      if (length(want) > 1e-6) lastDir = follow(lastDir, levelDir(want), dt, 2.5)
      const look = vec(
        Math.sin(time * 0.11) * 0.25,
        Math.sin(time * 0.07) * 0.12,
        Math.cos(time * 0.09) * 0.25
      )
      const dir = levelDir(add(lastDir, look))
      return pose(position, add(position, scale(dir, r * 0.4)))
    },
  }
}

/** 3. Slow orbit around the centre; radius and height breathe. */
function orbit(ctx, start) {
  const rel = sub(start.position, ctx.centre)
  let theta = Math.atan2(rel.z, rel.x)
  let time = ctx.random() * 100
  return {
    step(dt) {
      const r0 = R(ctx)
      time += dt
      const radius = r0 * (1.4 + 0.25 * Math.sin(time * 0.045))
      theta += (dt * ctx.speed) / radius
      const y = r0 * 0.38 * Math.sin(time * 0.031)
      const position = add(ctx.centre, vec(radius * Math.cos(theta), y, radius * Math.sin(theta)))
      const sway = vec(Math.sin(time * 0.05) * r0 * 0.08, 0, Math.cos(time * 0.043) * r0 * 0.08)
      return pose(position, add(ctx.centre, sway))
    },
  }
}

/** 4. Glide from hub to hub; pause by each so its neighbourhood fills the view. */
function hubhop(ctx, start) {
  let position = { ...start.position }
  let look = { ...start.lookAt }
  let leg = null
  const recent = []

  function viewOffset(hub, from) {
    const hp = ctx.pos(hub)
    const ns = ctx.neighbours(hub).slice(0, 40)
    const spread = ns.length
      ? ns.map((m) => distance(ctx.pos(m), hp)).sort((a, b) => a - b)[Math.floor(ns.length * 0.7)]
      : R(ctx) * 0.2
    const dist = Math.min(R(ctx) * 0.6, Math.max(R(ctx) * 0.15, spread * 1.6))
    let away = sub(from, hp)
    if (length(away) < 1e-6) away = vec(0, 0.3, 1)
    return scale(levelDir(away, 0.45), dist)
  }

  function plan() {
    const hubs = ctx.hubs()
    if (!hubs.length) return false
    const fresh = hubs.filter((h) => !recent.includes(h.id))
    const pool = fresh.length ? fresh : hubs
    const hub = pool[Math.floor(ctx.random() * pool.length)]
    recent.push(hub.id)
    if (recent.length > Math.min(4, hubs.length - 1)) recent.shift()
    const offset = viewOffset(hub, position)
    const to = add(ctx.pos(hub), offset)
    leg = {
      hub,
      offset,
      phase: 'glide',
      t: 0,
      from: { ...position },
      fromDir: normalize(sub(look, position)),
      lift: scale(UP, Math.min(R(ctx) * 0.25, distance(position, to) * 0.2)),
      dur: Math.max(6, distance(position, to) / ctx.speed),
      dwell: 7,
      spin: (ctx.random() < 0.5 ? -1 : 1) * 0.35,
    }
    return true
  }

  return {
    step(dt) {
      if (!leg && !plan()) return pose({ ...position }, { ...look })
      leg.t += dt
      const hp = ctx.pos(leg.hub)
      if (leg.phase === 'glide') {
        const u = smootherstep(leg.t / leg.dur)
        const to = add(hp, leg.offset)
        // A gentle arc instead of a straight line: lifted in the middle, flat at both ends.
        const arc = scale(leg.lift, Math.sin(Math.PI * u))
        position = add(lerp(leg.from, to, u), arc)
        // Turn toward the new hub by direction, so the view never swings through the camera.
        const toHub = sub(hp, position)
        const k = smootherstep(leg.t / (leg.dur * 0.6))
        look = add(position, scale(slerpDir(leg.fromDir, normalize(toHub), k), length(toHub)))
        if (leg.t >= leg.dur) {
          leg.phase = 'dwell'
          leg.t = 0
        }
      } else {
        // Drift a little around the hub while pausing; starts and ends at rest.
        const a = leg.spin * smootherstep(leg.t / leg.dwell)
        position = add(hp, rotate(leg.offset, UP, a))
        look = { ...hp }
        if (leg.t >= leg.dwell) {
          leg.offset = rotate(leg.offset, UP, leg.spin)
          leg = null
        }
      }
      return pose({ ...position }, { ...look })
    },
  }
}

/** 5. Spiral in toward the core and back out again. */
function spiral(ctx, start) {
  const rel = sub(start.position, ctx.centre)
  let theta = Math.atan2(rel.z, rel.x)
  const span = () => ({ max: R(ctx) * 1.5, min: R(ctx) * 0.22 })
  const s0 = span()
  const p0 = Math.min(1, Math.max(0, (s0.max - Math.hypot(rel.x, rel.z)) / (s0.max - s0.min)))
  let phase = Math.acos(1 - 2 * p0) // 0 = outside, π = at the core
  return {
    step(dt) {
      const { max, min } = span()
      // In and out at about a quarter of the travel speed.
      const period = (2 * (max - min)) / (ctx.speed * 0.25)
      phase += (dt * 2 * Math.PI) / period
      const p = 0.5 - 0.5 * Math.cos(phase)
      const radius = max - (max - min) * p
      theta += (dt * ctx.speed) / Math.max(radius, R(ctx) * 0.35)
      const y = radius * 0.35 * Math.sin(theta * 0.37)
      const position = add(ctx.centre, vec(radius * Math.cos(theta), y, radius * Math.sin(theta)))
      // Near the core look along the way round rather than at the middle.
      const tangent = vec(-Math.sin(theta), 0, Math.cos(theta))
      const toCentre = normalize(sub(ctx.centre, position))
      const dir = normalize(add(scale(toCentre, 1 - p * 0.6), scale(tangent, p * 0.8)))
      return pose(position, add(position, scale(dir, Math.max(radius * 0.8, R(ctx) * 0.4))))
    },
  }
}

/** 6. A long ellipse with the cloud at one focus: slow far out, quick through the middle. */
function comet(ctx, start) {
  const e = 0.78
  const aOf = () => R(ctx) * 1.9
  let s = normalize(sub(start.position, ctx.centre))
  if (length(sub(start.position, ctx.centre)) < 1e-6) s = vec(1, 0, 0)
  s = levelDir(s, 0.45)
  // Orbit plane: near horizontal, tilted at random, containing the start direction.
  let nrm = normalize(sub(UP, scale(s, dot(s, UP))))
  nrm = normalize(rotate(nrm, s, (ctx.random() - 0.5) * 0.8))
  const w = cross(nrm, s)
  // Start inbound at the camera's current distance from the centre.
  const a0 = aOf()
  const d0 = Math.min(a0 * (1 + e), Math.max(a0 * (1 - e), distance(start.position, ctx.centre)))
  let E = 2 * Math.PI - Math.acos(Math.min(1, Math.max(-1, (1 - d0 / a0) / e)))
  const local = (E, a) => {
    const b = a * Math.sqrt(1 - e * e)
    return { x: a * (Math.cos(E) - e), y: b * Math.sin(E) }
  }
  const l0 = local(E, a0)
  const phi0 = Math.atan2(l0.y, l0.x)
  let u = sub(scale(s, Math.cos(phi0)), scale(w, Math.sin(phi0)))
  let v = add(scale(s, Math.sin(phi0)), scale(w, Math.cos(phi0)))
  const at = (E) => {
    const l = local(E, aOf())
    return add(ctx.centre, add(scale(u, l.x), scale(v, l.y)))
  }
  return {
    step(dt) {
      const a = aOf()
      // Mean motion so the perihelion pass runs at about 2.2× the travel speed.
      const n = (2.2 * ctx.speed) / (a * Math.sqrt((1 + e) / (1 - e)))
      E += (dt * n) / (1 - e * Math.cos(E))
      // The ellipse precesses slowly about the vertical, so passes differ.
      u = rotate(u, UP, dt * 0.0025)
      v = rotate(v, UP, dt * 0.0025)
      const position = at(E)
      const vel = normalize(sub(at(E + 0.01), position))
      const toCentre = normalize(sub(ctx.centre, position))
      const far = smootherstep((distance(position, ctx.centre) - R(ctx) * 1.2) / (R(ctx) * 1.6))
      const dir = levelDir(slerpDir(vel, toCentre, far * 0.85))
      return pose(position, add(position, scale(dir, R(ctx) * 0.6)))
    },
  }
}

/** 7. A random walk along links, on a smooth spline through the visited notes. */
function linkwalk(ctx, start) {
  const lift = () => Math.min(25, Math.max(6, R(ctx) * 0.05))
  const queue = []
  let u = 0
  let lastDir = viewDir(start)

  function nearestTo(p) {
    let best = null
    let bestD = Infinity
    for (const n of ctx.nodes()) {
      if (n.isDiary) continue
      const d = distance(ctx.pos(n), p)
      if (d < bestD) {
        bestD = d
        best = n
      }
    }
    return best
  }
  function nextAfter(node, prev) {
    const options = ctx.neighbours(node).filter((m) => m && m.x != null && m !== prev && !m.isDiary)
    if (options.length) return options[Math.floor(ctx.random() * options.length)]
    const hubs = ctx.hubs().filter((h) => h !== node)
    return hubs.length ? hubs[Math.floor(ctx.random() * hubs.length)] : null
  }
  function fill() {
    if (!queue.length) {
      const first = nearestTo(start.lookAt) || ctx.hubs()[0]
      if (!first) return false
      queue.push(first)
    }
    while (queue.length < 5) {
      const n = nextAfter(queue[queue.length - 1], queue[queue.length - 2])
      if (!n) return false
      queue.push(n)
    }
    return true
  }
  // Spline control points: [p0 p1 p2 p3 p4], riding segment p1 → p2.
  const points = () => queue.map((n) => add(ctx.pos(n), scale(UP, lift())))
  const spline = (pts, t) => catmullRom(pts, t)

  // On four points [p0 p1 p2 p3], catmullRom at 1 + u (u in [0, 1)) is the open segment p1 → p2.
  const onSegment = (pts, k, uu) => spline(pts.slice(k, k + 4), 1 + uu)
  const h = 0.005

  return {
    step(dt) {
      if (!fill()) return pose({ ...start.position }, { ...start.lookAt })
      let pts = points()
      // Constant world speed: advance the parameter by speed / |d position / du|.
      const u0 = Math.min(u, 1 - 2 * h)
      const rate = Math.max(1e-3, distance(onSegment(pts, 0, u0), onSegment(pts, 0, u0 + h)) / h)
      u += (dt * ctx.speed) / rate
      while (u >= 1) {
        u -= 1
        queue.shift()
        if (!fill()) {
          u = Math.min(u, 1 - h)
          break
        }
        pts = points()
      }
      const position = onSegment(pts, 0, u)
      const ahead = u + 0.5 < 1 ? onSegment(pts, 0, u + 0.5) : onSegment(pts, 1, u - 0.5)
      const want = sub(ahead, position)
      if (length(want) > 1e-6) lastDir = follow(lastDir, levelDir(want), dt, 2.5)
      return pose(position, add(position, scale(lastDir, Math.max(R(ctx) * 0.25, 20))))
    },
  }
}

const GENERATORS = { flythrough, wander, orbit, hubhop, spiral, comet, linkwalk }

/**
 * A generator for `mode`, starting from the camera's current pose. Modes that need nodes fall
 * back to Wander when the graph has none worth visiting.
 */
export function createFlight(mode, ctx, start) {
  let id = GENERATORS[mode] ? mode : DEFAULT_MODE
  if ((id === 'hubhop' || id === 'linkwalk') && !ctx.hubs().length) id = DEFAULT_MODE
  const gen = GENERATORS[id](ctx, start)
  gen.mode = id
  return gen
}

/**
 * The rig: runs a generator, crossfades from whatever came before, and turns the view direction
 * smoothly. When the user had control the fade starts from the camera at rest; on a mode switch
 * it starts from the old motion coasting to a stop, so the speed never changes abruptly. The
 * fade time grows with the gap so the hand-over never rushes.
 */
export const COAST_SECONDS = 2

export function createFlightRig(ctx) {
  let gen = null
  let prev = null // { position, velocity, lookAt, t }: the pose the fade starts from
  let fade = 0
  let fadeDur = 1
  let dir = null
  let current = null
  let velocity = vec()

  function begin(mode, startPose) {
    const from = current || startPose
    const next = createFlight(mode, ctx, from)
    prev = {
      position: { ...from.position },
      lookAt: { ...from.lookAt },
      velocity: current ? { ...velocity } : vec(),
      t: 0,
    }
    gen = next
    fade = 0
    // A zero-length step plans the first leg and says where the new path wants to be.
    const gap = distance(next.step(0).position, from.position)
    fadeDur = Math.min(40, Math.max(current ? 6 : 3, gap / (ctx.speed * 1.5)))
    if (!dir) dir = viewDir(from)
    return next.mode
  }

  /** Where the old motion has coasted to after `t` seconds (velocity decays to zero). */
  function coast(p) {
    const s = COAST_SECONDS * (1 - Math.exp(-p.t / COAST_SECONDS))
    const position = add(p.position, scale(p.velocity, s))
    return { position, lookAt: add(p.lookAt, scale(p.velocity, s)) }
  }

  function step(dt) {
    if (!gen) return null
    const target = gen.step(dt)
    let position = target.position
    let lookDist = distance(target.position, target.lookAt)
    let want = viewDir(target)
    if (prev) {
      fade += dt
      prev.t += dt
      const k = smootherstep(fade / fadeDur)
      const from = coast(prev)
      position = lerp(from.position, target.position, k)
      want = slerpDir(viewDir(from), want, k)
      lookDist = distance(from.position, from.lookAt) * (1 - k) + lookDist * k
      if (fade >= fadeDur) prev = null
    }
    // Exponential follow on the view direction: every turn is eased, even at a kink.
    dir = follow(dir || want, want, dt, 0.6)
    if (current && dt > 0) velocity = scale(sub(position, current.position), 1 / dt)
    current = pose(position, add(position, scale(dir, Math.max(1, lookDist))))
    return current
  }

  return {
    begin,
    step,
    stop() {
      gen = null
      prev = null
      current = null
      dir = null
      velocity = vec()
    },
    get mode() {
      return gen?.mode || null
    },
    get active() {
      return !!gen
    },
    get fading() {
      return !!prev
    },
  }
}
