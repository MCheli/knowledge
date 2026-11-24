import { describe, expect, it } from 'vitest'
import {
  angleBetween,
  createCloudTracker,
  createFlight,
  createFlightRig,
  DEFAULT_MODE,
  isMode,
  loadMode,
  measureCloud,
  MODE_IDS,
  MODE_KEY,
  modeInfo,
  MODES,
  MOVING_MODE_IDS,
  normalizeMode,
  rayExit,
  resolveAmbientMode,
  saveMode,
  slerpDir,
  smootherstep,
  staticCtx,
  STILL,
  topHubs,
  travelSpeed,
} from '@/lib/drift/flight'
import { buildGraph } from '@/lib/drift/graphData'
import { syntheticGraph } from './helpers/syntheticGraph'

function seeded(seed) {
  let s = seed >>> 0
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0
    return s / 2 ** 32
  }
}

function memoryStorage(initial = {}) {
  const data = { ...initial }
  return {
    getItem: (k) => (k in data ? data[k] : null),
    setItem: (k, v) => {
      data[k] = String(v)
    },
    data,
  }
}

const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z)
const dirOf = (p) => {
  const d = {
    x: p.lookAt.x - p.position.x,
    y: p.lookAt.y - p.position.y,
    z: p.lookAt.z - p.position.z,
  }
  const l = Math.hypot(d.x, d.y, d.z) || 1
  return { x: d.x / l, y: d.y / l, z: d.z / l }
}

/** A graph of `n` notes scattered in a ball of `radius` around `centre`, with links. */
function cloud({
  n = 160,
  edges = 480,
  radius = 200,
  centre = { x: 40, y: -20, z: 10 },
  seed = 3,
} = {}) {
  const g = buildGraph(syntheticGraph({ nodes: n, edges, maps: 6, seed }))
  const rand = seeded(seed + 11)
  for (const node of g.nodes) {
    let p
    do {
      p = { x: rand() * 2 - 1, y: rand() * 2 - 1, z: rand() * 2 - 1 }
    } while (Math.hypot(p.x, p.y, p.z) > 1)
    node.x = centre.x + p.x * radius
    node.y = centre.y + p.y * radius
    node.z = centre.z + p.z * radius
  }
  return g
}

function ctxFor(g, { seed = 1, radius = 200, centre = { x: 40, y: -20, z: 10 }, speed = 5 } = {}) {
  return staticCtx({
    centre,
    radius,
    speed,
    nodes: g.nodes,
    links: g.links,
    random: seeded(seed),
  })
}

/** Run a generator (or rig) for `seconds` at 60 fps and collect poses. */
function fly(stepper, seconds, dt = 1 / 60) {
  const poses = []
  for (let i = 0; i < Math.round(seconds / dt); i++) poses.push(stepper.step(dt))
  return poses
}

function finite(p) {
  return [p.position, p.lookAt].every((v) => [v.x, v.y, v.z].every(Number.isFinite))
}

describe('mode registry', () => {
  it('has five to seven moving modes plus Still, each with a name and a one-line description', () => {
    expect(MOVING_MODE_IDS.length).toBeGreaterThanOrEqual(5)
    expect(MOVING_MODE_IDS.length).toBeLessThanOrEqual(7)
    expect(MODE_IDS).toContain(STILL)
    expect(new Set(MODE_IDS).size).toBe(MODE_IDS.length)
    for (const m of MODES) {
      expect(m.name.length).toBeGreaterThan(2)
      expect(m.name.length).toBeLessThanOrEqual(12)
      expect(m.description).toMatch(/\.$/)
      expect(m.description).not.toMatch(/\n/)
      expect(m.description.length).toBeLessThanOrEqual(90)
    }
    for (const id of ['flythrough', 'wander', 'orbit', 'hubhop', 'spiral']) {
      expect(isMode(id)).toBe(true)
    }
    expect(isMode(DEFAULT_MODE)).toBe(true)
    expect(modeInfo('orbit').name).toBe('Orbit')
    expect(modeInfo('nope')).toBeNull()
  })

  it('normalises ids and display names, rejecting anything else', () => {
    expect(normalizeMode('wander')).toBe('wander')
    expect(normalizeMode(' Hub hop ')).toBe('hubhop')
    expect(normalizeMode('hub-hop')).toBe('hubhop')
    expect(normalizeMode('LINK_WALK')).toBe('linkwalk')
    expect(normalizeMode('Fly-through')).toBe('flythrough')
    expect(normalizeMode('STILL')).toBe(STILL)
    expect(normalizeMode('warp')).toBeNull()
    expect(normalizeMode('', 'orbit')).toBe('orbit')
    expect(normalizeMode(null, 'orbit')).toBe('orbit')
  })

  it('every moving mode has a generator of its own', () => {
    const g = cloud()
    const start = { position: { x: 40, y: 0, z: 600 }, lookAt: { x: 40, y: -20, z: 10 } }
    for (const id of MOVING_MODE_IDS) expect(createFlight(id, ctxFor(g), start).mode).toBe(id)
  })
})

describe('mode persistence', () => {
  it('defaults to Wander, or Still for reduced motion', () => {
    expect(loadMode(memoryStorage())).toBe(DEFAULT_MODE)
    expect(DEFAULT_MODE).toBe('wander')
    expect(loadMode(memoryStorage(), { reducedMotion: true })).toBe(STILL)
    expect(loadMode(null)).toBe(DEFAULT_MODE)
  })

  it('round-trips the picker choice through storage', () => {
    const storage = memoryStorage()
    expect(saveMode(storage, 'Orbit')).toBe(true)
    expect(storage.data[MODE_KEY]).toBe('orbit')
    expect(loadMode(storage)).toBe('orbit')
    // A saved choice wins over the reduced-motion default, Still included.
    expect(loadMode(storage, { reducedMotion: true })).toBe('orbit')
    saveMode(storage, STILL)
    expect(loadMode(storage)).toBe(STILL)
  })

  it('ignores unknown or broken stored values and unavailable storage', () => {
    expect(saveMode(memoryStorage(), 'warp')).toBe(false)
    expect(loadMode(memoryStorage({ [MODE_KEY]: 'warp' }))).toBe(DEFAULT_MODE)
    const broken = {
      getItem() {
        throw new Error('denied')
      },
      setItem() {
        throw new Error('denied')
      },
    }
    expect(loadMode(broken)).toBe(DEFAULT_MODE)
    expect(saveMode(broken, 'orbit')).toBe(false)
  })
})

describe('ambient mode resolution', () => {
  it('prefers the fragment, then the server default, then Wander', () => {
    expect(resolveAmbientMode('orbit', 'spiral')).toBe('orbit')
    expect(resolveAmbientMode(null, 'spiral')).toBe('spiral')
    expect(resolveAmbientMode('warp', 'Hub hop')).toBe('hubhop')
    expect(resolveAmbientMode(null, null)).toBe('wander')
    expect(resolveAmbientMode('', 'nonsense')).toBe('wander')
    expect(resolveAmbientMode('still', 'orbit')).toBe(STILL)
  })
})

describe('maths helpers', () => {
  it('eases with zero slope at both ends', () => {
    expect(smootherstep(0)).toBe(0)
    expect(smootherstep(1)).toBe(1)
    expect(smootherstep(0.5)).toBeCloseTo(0.5, 10)
    expect(smootherstep(0.001)).toBeLessThan(1e-7)
    expect(smootherstep(-1)).toBe(0)
    expect(smootherstep(2)).toBe(1)
  })

  it('turns directions smoothly, opposite ones included', () => {
    const a = { x: 1, y: 0, z: 0 }
    const b = { x: -1, y: 0, z: 0 }
    const half = slerpDir(a, b, 0.5)
    expect(Math.hypot(half.x, half.y, half.z)).toBeCloseTo(1, 6)
    expect(angleBetween(a, half)).toBeCloseTo(Math.PI / 2, 5)
    expect(angleBetween(slerpDir(a, { x: 0, y: 0, z: 1 }, 0.25), a)).toBeCloseTo(Math.PI / 8, 5)
  })

  it('finds where a ray leaves a sphere', () => {
    const c = { x: 0, y: 0, z: 0 }
    expect(rayExit({ x: -50, y: 0, z: 0 }, { x: 1, y: 0, z: 0 }, c, 10)).toBeCloseTo(60, 6)
    expect(rayExit({ x: 0, y: 0, z: 0 }, { x: 0, y: 1, z: 0 }, c, 10)).toBeCloseTo(10, 6)
    expect(rayExit({ x: -50, y: 30, z: 0 }, { x: 1, y: 0, z: 0 }, c, 10)).toBeNull()
  })

  it('measures the cloud robustly and scales the speed with it', () => {
    const pts = Array.from({ length: 99 }, (_, i) => ({
      x: Math.cos(i) * 100,
      y: 0,
      z: Math.sin(i) * 100,
    }))
    pts.push({ x: 5000, y: 0, z: 0 }) // a stray note far away
    const m = measureCloud(pts)
    expect(m.radius).toBeLessThan(200)
    expect(measureCloud([])).toBeNull()
    expect(travelSpeed(5, 250)).toBe(5)
    expect(travelSpeed(5, 10)).toBe(3)
    expect(travelSpeed(5, 99999)).toBe(12.5)
  })

  it('picks the best-linked notes as hubs, never diary days', () => {
    const nodes = [
      { id: 'a', x: 0, degree: 3 },
      { id: 'b', x: 0, degree: 9 },
      { id: 'c', x: 0, degree: 50, isDiary: true },
      { id: 'd', degree: 99 }, // unplaced
    ]
    expect(topHubs(nodes).map((n) => n.id)).toEqual(['b', 'a'])
  })
})

describe('path generators', () => {
  const R = 200
  const centre = { x: 40, y: -20, z: 10 }
  const start = { position: { x: 40, y: 40, z: 560 }, lookAt: centre }
  const minutes = 8
  // Peak speed relative to the travel speed: eases and the comet's perihelion run faster.
  const maxSpeedFactor = {
    comet: 2.6,
    hubhop: 3,
    flythrough: 2.2,
    wander: 3,
    orbit: 1.3,
    spiral: 1.3,
    linkwalk: 1.6,
  }
  const bound = { comet: 3.5 * R }

  for (const mode of MOVING_MODE_IDS) {
    it(`${mode}: continuous, calm and in bounds over ${minutes} minutes`, () => {
      for (const seed of [1, 2]) {
        const g = cloud({ seed: seed + 2 })
        const ctx = ctxFor(g, { seed })
        const gen = createFlight(mode, ctx, start)
        gen.step(0) // the first pose may differ from the start; the rig fades across that gap
        const poses = fly(gen, minutes * 60)
        const limit = bound[mode] ?? Math.max(2.7 * R, dist(start.position, centre) + 1)
        let maxStep = 0
        let maxTurn = 0
        let travelled = 0
        for (let i = 1; i < poses.length; i++) {
          const p = poses[i]
          expect(finite(p)).toBe(true)
          const step = dist(p.position, poses[i - 1].position)
          maxStep = Math.max(maxStep, step)
          travelled += step
          maxTurn = Math.max(maxTurn, angleBetween(dirOf(p), dirOf(poses[i - 1])))
          expect(dist(p.position, centre)).toBeLessThanOrEqual(limit)
        }
        // No jumps: never faster than the mode's peak speed (units per second → per frame).
        expect(maxStep * 60).toBeLessThanOrEqual(ctx.speed * maxSpeedFactor[mode])
        // And it really moves: at least a third of the travel speed on average.
        expect(travelled / (minutes * 60)).toBeGreaterThan(ctx.speed / 3)
        // Turns are eased: never more than about 1.5 rad/s, even before the rig smooths them.
        expect(maxTurn * 60).toBeLessThan(1.6)
        // The view stays off the poles, where the camera's up vector would flip.
        for (const p of poses) expect(Math.abs(dirOf(p).y)).toBeLessThan(0.97)
      }
    })
  }

  it('fly-through crosses the core, stops, turns around and goes again', () => {
    const g = cloud()
    const ctx = ctxFor(g)
    const poses = fly(createFlight('flythrough', ctx, start), 10 * 60)
    expect(Math.min(...poses.map((p) => dist(p.position, centre)))).toBeLessThan(0.5 * R)
    // Stops (a run of frames without motion) followed by a big change of heading.
    let stops = 0
    for (let i = 60; i < poses.length - 600; i += 30) {
      const still = dist(poses[i].position, poses[i - 30].position) < 1e-6
      const before = dirOf(poses[i - 30])
      const after = dirOf(poses[i + 600])
      if (still && angleBetween(before, after) > Math.PI / 2) stops++
    }
    expect(stops).toBeGreaterThan(0)
  })

  it('orbit circles at a breathing distance, looking at the middle', () => {
    const ctx = ctxFor(cloud())
    const poses = fly(createFlight('orbit', ctx, start), 5 * 60).slice(1)
    const flat = poses.map((p) => Math.hypot(p.position.x - centre.x, p.position.z - centre.z))
    expect(Math.min(...flat)).toBeGreaterThan(1.1 * R)
    expect(Math.max(...flat)).toBeLessThan(1.7 * R)
    for (const p of poses) expect(dist(p.lookAt, centre)).toBeLessThan(0.2 * R)
  })

  it('spiral reaches the core and comes back out', () => {
    const ctx = ctxFor(cloud())
    const poses = fly(createFlight('spiral', ctx, start), 15 * 60, 1 / 30)
    const r = poses.map((p) => Math.hypot(p.position.x - centre.x, p.position.z - centre.z))
    const inner = r.findIndex((v) => v < 0.3 * R)
    expect(inner).toBeGreaterThan(0)
    expect(Math.max(...r.slice(inner))).toBeGreaterThan(1.4 * R)
  })

  it('hub hop pauses near several different hubs', () => {
    const g = cloud()
    const ctx = ctxFor(g)
    const hubs = topHubs(g.nodes)
    const poses = fly(createFlight('hubhop', ctx, start), 4 * 60)
    const visited = new Set()
    for (let i = 60; i < poses.length; i += 30) {
      if (dist(poses[i].position, poses[i - 30].position) > 0.5) continue // gliding
      const near = hubs.find((h) => dist(h, poses[i].lookAt) < 1)
      if (near) visited.add(near.id)
    }
    expect(visited.size).toBeGreaterThanOrEqual(3)
  })

  it('link walk passes close by a chain of notes', () => {
    const g = cloud()
    const ctx = ctxFor(g)
    const poses = fly(createFlight('linkwalk', ctx, start), 4 * 60, 1 / 30)
    const passed = new Set()
    for (const p of poses) {
      for (const n of g.nodes) if (dist(n, p.position) < 12) passed.add(n.id)
    }
    expect(passed.size).toBeGreaterThanOrEqual(5)
  })

  it('falls back to Wander when there are no hubs to visit', () => {
    const ctx = staticCtx({ radius: 100, nodes: [] })
    expect(createFlight('hubhop', ctx, start).mode).toBe('wander')
    expect(createFlight('linkwalk', ctx, start).mode).toBe('wander')
    expect(createFlight('nonsense', ctx, start).mode).toBe('wander')
  })

  it('the 2D context flattens node positions', () => {
    const ctx = staticCtx({ nodes: [{ id: 'a', x: 1, y: 2, z: 3 }], flat: true })
    expect(ctx.pos(ctx.nodes()[0])).toEqual({ x: 1, y: 2, z: 0 })
  })
})

describe('flight rig', () => {
  const centre = { x: 40, y: -20, z: 10 }
  // About where zoom-to-fit leaves the camera: 2.8 cloud radii out, looking roughly inward.
  const start = { position: { x: 400, y: 150, z: -350 }, lookAt: { x: 0, y: 0, z: 0 } }

  it('takes over from the camera without a jump and eases onto the path', () => {
    for (const mode of MOVING_MODE_IDS) {
      const ctx = ctxFor(cloud())
      const rig = createFlightRig(ctx)
      rig.begin(mode, start)
      const poses = fly(rig, 40)
      expect(dist(poses[0].position, start.position)).toBeLessThan(0.5)
      expect(angleBetween(dirOf(poses[0]), dirOf(start))).toBeLessThan(0.05)
      for (let i = 1; i < poses.length; i++) {
        const v = dist(poses[i].position, poses[i - 1].position) * 60
        expect(v, `${mode} at frame ${i}`).toBeLessThan(ctx.speed * 6)
        expect(angleBetween(dirOf(poses[i]), dirOf(poses[i - 1])) * 60).toBeLessThan(2)
      }
    }
  })

  it('crossfades between modes mid-flight', () => {
    const ctx = ctxFor(cloud())
    const rig = createFlightRig(ctx)
    rig.begin('orbit', start)
    let last = fly(rig, 30).pop()
    for (const next of ['comet', 'flythrough', 'linkwalk', 'wander']) {
      expect(rig.begin(next, start)).toBe(next) // `start` is ignored while flying
      expect(rig.mode).toBe(next)
      expect(rig.fading).toBe(true)
      for (const p of fly(rig, 25)) {
        expect(dist(p.position, last.position) * 60).toBeLessThan(ctx.speed * 6)
        expect(angleBetween(dirOf(p), dirOf(last)) * 60).toBeLessThan(2)
        last = p
      }
    }
  })

  it('stops cleanly and starts again from a new pose', () => {
    const rig = createFlightRig(ctxFor(cloud()))
    expect(rig.step(1 / 60)).toBeNull()
    rig.begin('wander', start)
    expect(rig.active).toBe(true)
    fly(rig, 5)
    rig.stop()
    expect(rig.active).toBe(false)
    expect(rig.mode).toBeNull()
    const elsewhere = { position: { x: -400, y: 0, z: 0 }, lookAt: centre }
    rig.begin('orbit', elsewhere)
    expect(dist(rig.step(1 / 60).position, elsewhere.position)).toBeLessThan(0.5)
  })
})

describe('cloud tracker', () => {
  it('follows a growing layout smoothly instead of jumping', () => {
    const g = cloud({ radius: 50, centre: { x: 0, y: 0, z: 0 } })
    const byId = new Map(g.nodes.map((n) => [n.id, n]))
    const tracker = createCloudTracker(() => ({ nodes: g.nodes, adjacency: g.adjacency, byId }))
    tracker.reset()
    const r0 = tracker.ctx.radius
    expect(tracker.ctx.hubs().length).toBeGreaterThan(0)
    expect(tracker.ctx.neighbours(g.nodes[0]).length).toBeGreaterThan(0)
    for (const n of g.nodes) {
      n.x *= 4
      n.y *= 4
      n.z *= 4
    }
    let prev = r0
    let maxJump = 0
    for (let i = 0; i < 60 * 30; i++) {
      tracker.update(1 / 60)
      maxJump = Math.max(maxJump, Math.abs(tracker.ctx.radius - prev))
      prev = tracker.ctx.radius
    }
    expect(tracker.ctx.radius).toBeGreaterThan(r0 * 3.5)
    expect(maxJump).toBeLessThan(r0 * 0.05)
    expect(tracker.ctx.speed).toBe(travelSpeed(5, tracker.ctx.radius))
  })
})
