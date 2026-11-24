import { describe, expect, it } from 'vitest'
import { detectTier, qualityFor } from '@/lib/drift/device'
import { catmullRom, DriftPath, flyTarget, nearbyNodes, orderTour } from '@/lib/drift/path'
import { applySavedPositions, collectPositions, placeMissing, unpinAll } from '@/lib/drift/layout'

describe('render tier detection', () => {
  it('sends phones to the 2D view and desktops to the full 3D view', () => {
    expect(detectTier({ width: 390, height: 844, touch: true })).toBe('flat')
    expect(detectTier({ width: 844, height: 390, touch: true })).toBe('flat') // landscape phone
    expect(detectTier({ width: 1440, height: 900, touch: false, memory: 8, cores: 8 })).toBe('full')
    expect(detectTier({})).toBe('full')
  })

  it('degrades to 3D-lite for low power, save-data, reduced motion and tablets', () => {
    expect(detectTier({ width: 1024, height: 1366, touch: true, memory: 4 })).toBe('lite')
    expect(detectTier({ width: 1440, height: 900, memory: 4 })).toBe('lite')
    expect(detectTier({ width: 1440, height: 900, cores: 2 })).toBe('lite')
    expect(detectTier({ width: 1440, height: 900, saveData: true })).toBe('lite')
    expect(detectTier({ width: 1440, height: 900, reducedMotion: true })).toBe('lite')
    expect(detectTier({ width: 1440, height: 900, webgl: false })).toBe('flat')
  })

  it('maps tiers to quality settings', () => {
    expect(qualityFor('full').bloom).toBe(true)
    expect(qualityFor('lite').bloom).toBe(false)
    expect(qualityFor('lite').maxDpr).toBe(1)
    expect(qualityFor('lite').labels).toBeLessThan(qualityFor('full').labels)
    expect(qualityFor('nope')).toBe(qualityFor('full'))
  })
})

describe('drift path', () => {
  const square = [
    { x: 0, y: 0, z: 0 },
    { x: 100, y: 0, z: 0 },
    { x: 100, y: 0, z: 100 },
    { x: 0, y: 0, z: 100 },
  ]

  it('passes through its control points on a closed loop', () => {
    expect(catmullRom(square, 0)).toEqual(square[0])
    expect(catmullRom(square, 1)).toEqual(square[1])
    expect(catmullRom(square, 4)).toEqual(square[0]) // wraps
    const mid = catmullRom(square, 0.5)
    expect(mid.x).toBeGreaterThan(0)
    expect(mid.x).toBeLessThan(100)
  })

  it('orders waypoints as a nearest-neighbour tour', () => {
    const scrambled = [square[0], square[2], square[1], square[3]]
    expect(orderTour(scrambled)).toEqual([0, 2, 1, 3])
  })

  it('moves the camera at a constant speed and keeps it off the nodes', () => {
    const path = new DriftPath(square, { offset: 30, speed: 10, random: () => 0.5 })
    expect(path.duration).toBeGreaterThan(30)
    const a = path.at(0)
    const b = path.at(1)
    const c = path.at(2)
    const step = (p, q) => Math.hypot(p.x - q.x, p.y - q.y, p.z - q.z)
    expect(step(a.position, b.position)).toBeCloseTo(10, 0)
    expect(step(b.position, c.position)).toBeCloseTo(10, 0)
    for (const t of [0, 5, 11, 23]) {
      const { position } = path.at(t)
      const nearest = Math.min(...square.map((p) => step(position, p)))
      expect(nearest).toBeGreaterThan(8)
    }
    expect(path.at(path.duration).progress).toBeCloseTo(0, 5)
  })

  it('parks the camera a fixed distance from a node, approaching from its side', () => {
    const target = flyTarget({ x: 0, y: 0, z: 0 }, { x: 0, y: 0, z: 100 }, 40)
    expect(target).toEqual({ x: 0, y: 0, z: 40 })
    const same = flyTarget({ x: 1, y: 1, z: 1 }, { x: 1, y: 1, z: 1 }, 10)
    expect(Math.hypot(same.x - 1, same.y - 1, same.z - 1)).toBeCloseTo(10, 5)
  })

  it('finds nodes near and in front of the camera, nearest first', () => {
    const nodes = [
      { id: 'a', x: 0, y: 0, z: -10 },
      { id: 'b', x: 0, y: 0, z: -30 },
      { id: 'c', x: 0, y: 0, z: 30 }, // behind
      { id: 'd', x: 0, y: 0, z: -200 }, // too far
      { id: 'e' }, // unplaced
    ]
    const near = nearbyNodes(nodes, { x: 0, y: 0, z: 0 }, { x: 0, y: 0, z: -1 }, { radius: 50 })
    expect(near.map((n) => n.id)).toEqual(['a', 'b'])
  })
})

describe('saved layouts', () => {
  it('pins saved nodes, reports the rest and places them next to neighbours', () => {
    const nodes = [{ id: 'a' }, { id: 'b' }, { id: 'c' }, { id: 'd' }]
    const links = [
      { source: 'a', target: 'c' },
      { source: 'b', target: 'c' },
    ]
    const missing = applySavedPositions(nodes, { a: [0, 0, 0], b: [10, 0, 0], x: [1, 2, 3] })
    expect(missing).toEqual(['c', 'd'])
    expect(nodes[0]).toMatchObject({ x: 0, fx: 0, y: 0, fy: 0, z: 0, fz: 0 })
    expect(placeMissing(nodes, links, missing, () => 0.5)).toBe(2)
    expect(nodes[2].x).toBeCloseTo(5, 5) // between a and b, zero jitter at random()=0.5
    expect(nodes[2].fx).toBeUndefined()
    expect(Number.isFinite(nodes[3].x)).toBe(true) // alone: on the shell
    expect(Math.hypot(nodes[3].x - 5, nodes[3].y, nodes[3].z)).toBeGreaterThan(20)
  })

  it('collects rounded positions and can unpin everything', () => {
    const nodes = [
      { id: 'a', x: 1.004, y: -2.555, z: 3 },
      { id: 'b' },
      { id: 'c', x: NaN, y: 1, z: 1 },
    ]
    expect(collectPositions(nodes)).toEqual({ a: [1, -2.56, 3] })
    applySavedPositions(nodes, { a: [1, 2, 3] })
    unpinAll(nodes)
    expect(nodes[0].fx).toBeUndefined()
    expect(nodes[0].x).toBe(1)
  })
})
