/**
 * The 3D scene: 3d-force-graph (three.js) with a starfield and nebulae, exponential fog, bloom,
 * one LineSegments object for every edge, one Points object for the flowing direction particles,
 * a pool of camera-facing labels for the nearest and largest nodes, hover/selection highlighting
 * and the auto-drift camera. Everything heavy lives here so the rest of the app never loads it.
 */
import ForceGraph3D from '3d-force-graph'
import * as THREE from 'three'
import SpriteText from 'three-spritetext'
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js'
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js'

import { EDGE_STYLES, idOf, interestingNodes, neighbourhood } from './graphData'
import { DriftPath, flyTarget, nearbyNodes } from './path'
import { boundsOf, collectPositions, fitCamera, placeMissing } from './layout'

export const BACKGROUND = '#05070f'
const FOG_COLOR = 0x070a16
const LABEL_COLOR = '#e6ebff'
const DIM = 0.22

function softDiscTexture(size = 64, inner = 1, outer = 0) {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = size
  const ctx = canvas.getContext('2d')
  const g = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2)
  g.addColorStop(0, `rgba(255,255,255,${inner})`)
  g.addColorStop(0.45, `rgba(255,255,255,${inner * 0.55})`)
  g.addColorStop(1, `rgba(255,255,255,${outer})`)
  ctx.fillStyle = g
  ctx.fillRect(0, 0, size, size)
  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

function nebulaTexture(hex, size = 256) {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = size
  const ctx = canvas.getContext('2d')
  const c = new THREE.Color(hex)
  const rgb = `${Math.round(c.r * 255)},${Math.round(c.g * 255)},${Math.round(c.b * 255)}`
  const g = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2)
  g.addColorStop(0, `rgba(${rgb},0.55)`)
  g.addColorStop(0.35, `rgba(${rgb},0.22)`)
  g.addColorStop(0.7, `rgba(${rgb},0.06)`)
  g.addColorStop(1, `rgba(${rgb},0)`)
  ctx.fillStyle = g
  ctx.fillRect(0, 0, size, size)
  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

function seeded(seed) {
  let s = seed >>> 0
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0
    return s / 2 ** 32
  }
}

/** Starfield and nebulae, far outside the graph and never fogged. */
function buildBackdrop(quality) {
  const group = new THREE.Group()
  const rand = seeded(42)
  const disc = softDiscTexture(32, 1, 0)
  const makeStars = (count, size, opacity, rMin, rMax) => {
    const pos = new Float32Array(count * 3)
    for (let i = 0; i < count; i++) {
      const u = rand() * 2 - 1
      const phi = rand() * Math.PI * 2
      const s = Math.sqrt(1 - u * u)
      const r = rMin + rand() * (rMax - rMin)
      pos[i * 3] = r * s * Math.cos(phi)
      pos[i * 3 + 1] = r * u
      pos[i * 3 + 2] = r * s * Math.sin(phi)
    }
    const geo = new THREE.BufferGeometry()
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3))
    const mat = new THREE.PointsMaterial({
      size,
      sizeAttenuation: false,
      map: disc,
      transparent: true,
      opacity,
      depthWrite: false,
      fog: false,
      color: 0xdfe6ff,
      toneMapped: false,
    })
    const pts = new THREE.Points(geo, mat)
    pts.frustumCulled = false
    return pts
  }
  if (quality.stars) {
    group.add(makeStars(Math.round(quality.stars * 0.8), 1.6, 0.55, 1600, 2600))
    group.add(makeStars(Math.round(quality.stars * 0.2), 3.2, 0.85, 1500, 2200))
  }
  const palette = ['#2b2a6b', '#4a1d6b', '#0f4c5c', '#5b1a3a', '#1d3a6b', '#3b1f5e']
  for (let i = 0; i < quality.nebulae; i++) {
    const tex = nebulaTexture(palette[i % palette.length])
    const mat = new THREE.SpriteMaterial({
      map: tex,
      transparent: true,
      opacity: 0.3,
      depthWrite: false,
      fog: false,
      toneMapped: false,
    })
    const sprite = new THREE.Sprite(mat)
    const u = rand() * 2 - 1
    const phi = rand() * Math.PI * 2
    const s = Math.sqrt(1 - u * u)
    const r = 1300 + rand() * 500
    sprite.position.set(r * s * Math.cos(phi), r * u * 0.6, r * s * Math.sin(phi))
    const scale = 900 + rand() * 700
    sprite.scale.set(scale, scale * (0.6 + rand() * 0.5), 1)
    group.add(sprite)
  }
  return group
}

export function createScene(el, options = {}) {
  const {
    quality,
    interactive = true,
    onNodeClick = () => {},
    onNodeHover = () => {},
    onBackgroundClick = () => {},
    onEngineStop = () => {},
    onDriftLoop = () => {},
  } = options

  const state = {
    nodes: [],
    links: [],
    byId: new Map(),
    adjacency: new Map(),
    highlight: null, // Set of node ids or null
    selected: null,
    hovered: null,
    disposed: false,
    settled: false,
    firstFit: true,
    simulating: false,
    drift: null,
    labelTimer: 0,
    time: 0,
  }

  // --- graph -----------------------------------------------------------------------------------
  const sphere = new THREE.SphereGeometry(1, quality.nodeResolution, quality.nodeResolution)
  const materials = new Map()
  const materialFor = (color, dim) => {
    const key = `${color}|${dim ? 1 : 0}`
    let m = materials.get(key)
    if (!m) {
      const c = new THREE.Color(color)
      if (dim) c.multiplyScalar(DIM)
      m = new THREE.MeshBasicMaterial({ color: c, toneMapped: false, fog: true })
      materials.set(key, m)
    }
    return m
  }

  const graph = ForceGraph3D({
    controlType: 'orbit',
    rendererConfig: {
      antialias: quality.antialias,
      alpha: false,
      powerPreference: 'high-performance',
    },
  })(el)
    .backgroundColor(BACKGROUND)
    .showNavInfo(false)
    .enableNodeDrag(false)
    .enablePointerInteraction(interactive)
    .enableNavigationControls(interactive)
    .nodeThreeObject((node) => {
      const mesh = new THREE.Mesh(sphere, materialFor(node.color, false))
      mesh.scale.setScalar(node.r)
      return mesh
    })
    .linkVisibility(false) // edges are drawn by the LineSegments below
    .d3AlphaDecay(0.028)
    .d3VelocityDecay(0.32)
    .d3AlphaMin(0.012)
    .cooldownTime(14000)
    .onNodeClick((node, ev) => onNodeClick(node, ev))
    .onNodeHover((node) => {
      state.hovered = node ? node.id : null
      onNodeHover(node)
    })
    .onBackgroundClick((ev) => onBackgroundClick(ev))
    .onEngineStop(() => {
      state.simulating = false
      if (!state.settled) {
        state.settled = true
        fitFog()
        if (state.firstFit && !state.drift) {
          state.firstFit = false
          graph.zoomToFit(1800, 60)
        }
      }
      // A drift started while the layout was still moving: re-plan on the settled positions.
      if (state.drift) retargetDrift(4000)
      onEngineStop()
    })
    .onEngineTick(() => {
      state.simulating = true
    })

  const renderer = graph.renderer()
  const scene = graph.scene()
  const camera = graph.camera()
  const controls = graph.controls()
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, quality.maxDpr))
  camera.near = 0.5
  camera.far = 7000
  camera.updateProjectionMatrix()
  scene.fog = new THREE.FogExp2(FOG_COLOR, 0.0032)
  // The background must be a scene colour, not the renderer clear colour: the bloom pass restores
  // the clear colour while the screen is bound, so three caches it sRGB-encoded and the next
  // RenderPass clears the linear render target with it (a washed-out grey instead of deep space).
  scene.background = new THREE.Color(BACKGROUND)
  if (controls) {
    controls.enableDamping = true
    controls.dampingFactor = 0.08
    controls.rotateSpeed = 0.6
    controls.zoomSpeed = 0.8
    controls.minDistance = 4
    controls.maxDistance = 1800
  }

  // Link forces: category edges are short and strong, so maps act as gravity wells.
  const linkForce = graph.d3Force('link')
  if (linkForce) {
    linkForce
      .distance((l) => EDGE_STYLES[l.family]?.distance ?? 50)
      .strength((l) => EDGE_STYLES[l.family]?.strength ?? 0.3)
  }
  const charge = graph.d3Force('charge')
  if (charge) charge.strength(-55).distanceMax(420)

  // --- post-processing ------------------------------------------------------------------------
  let bloom = null
  if (quality.bloom) {
    const composer = graph.postProcessingComposer()
    bloom = new UnrealBloomPass(
      new THREE.Vector2(el.clientWidth || 800, el.clientHeight || 600),
      0.45, // strength: a soft halo, never a white-out of dense clusters
      0.55, // radius
      0.42 // threshold: node cores and particles glow, faint edges do not
    )
    composer.addPass(bloom)
    composer.addPass(new OutputPass())
  }

  // --- backdrop ------------------------------------------------------------------------------
  const backdrop = buildBackdrop(quality)
  scene.add(backdrop)

  // --- edges: one LineSegments ---------------------------------------------------------------
  const lineGeo = new THREE.BufferGeometry()
  const lineMat = new THREE.LineBasicMaterial({
    vertexColors: true,
    transparent: true,
    opacity: 0.9,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    fog: true,
    toneMapped: false,
  })
  const lines = new THREE.LineSegments(lineGeo, lineMat)
  lines.frustumCulled = false
  lines.renderOrder = 1
  scene.add(lines)
  let linePos = new Float32Array(0)
  let lineCol = new Float32Array(0)

  // --- flow particles: one Points ------------------------------------------------------------
  const flowGeo = new THREE.BufferGeometry()
  const flowMat = new THREE.PointsMaterial({
    size: 1.9,
    sizeAttenuation: true,
    map: softDiscTexture(32, 1, 0),
    vertexColors: true,
    transparent: true,
    opacity: 0.85,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    fog: true,
    toneMapped: false,
  })
  const flow = new THREE.Points(flowGeo, flowMat)
  flow.frustumCulled = false
  flow.renderOrder = 2
  flow.visible = !!quality.particles
  scene.add(flow)
  let flowLinks = [] // links that carry a particle
  let flowPhase = new Float32Array(0)
  let flowPos = new Float32Array(0)

  // --- selection halo ------------------------------------------------------------------------
  const halo = new THREE.Sprite(
    new THREE.SpriteMaterial({
      map: softDiscTexture(64, 0.9, 0),
      transparent: true,
      opacity: 0.55,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      fog: false,
      toneMapped: false,
    })
  )
  halo.visible = false
  halo.renderOrder = 3
  scene.add(halo)

  // --- labels ----------------------------------------------------------------------------------
  const labelPool = []
  for (let i = 0; i < quality.labels; i++) {
    const sprite = new SpriteText('', 2.3, LABEL_COLOR)
    sprite.fontFace = 'system-ui, -apple-system, Segoe UI, Roboto, sans-serif'
    sprite.fontWeight = '500'
    sprite.strokeWidth = 0.6
    sprite.strokeColor = BACKGROUND
    sprite.material.depthWrite = false
    sprite.material.transparent = true
    sprite.material.toneMapped = false
    sprite.renderOrder = 4
    sprite.visible = false
    sprite.userData.nodeId = null
    scene.add(sprite)
    labelPool.push(sprite)
  }

  // --- helpers --------------------------------------------------------------------------------
  const tmpColor = new THREE.Color()
  const tmpV = new THREE.Vector3()

  /**
   * Fog from the node positions themselves, so it is right before the renderer has built any
   * object (3d-force-graph creates them on a debounced update); the rendered bbox is the
   * fallback while the simulation is still placing nodes.
   */
  function fitFog() {
    if (!state.nodes.length) return
    let diag = boundsOf(state.nodes)?.diag
    if (!diag) {
      const bbox = graph.getGraphBbox()
      if (!bbox) return
      diag = Math.hypot(bbox.x[1] - bbox.x[0], bbox.y[1] - bbox.y[0], bbox.z[1] - bbox.z[0])
    }
    diag = Math.max(60, diag)
    state.diag = diag
    // FogExp2 factor is exp(-(density·d)²): about 60% visible at the fitted camera distance,
    // fading to deep space well behind the far side of the cloud.
    scene.fog.density = 0.55 / diag
  }

  /**
   * Frame the placed nodes right now, from their positions. graph.zoomToFit() needs the node
   * objects, which do not exist until the next update, so a saved layout would otherwise show
   * its first frames from the engine's default camera distance, deep in the fog.
   */
  function frameNow(bounds) {
    const fit = fitCamera(bounds, { fov: camera.fov, aspect: camera.aspect || 1 })
    if (!fit) return false
    graph.cameraPosition(fit.position, fit.lookAt, 0)
    return true
  }

  function endPos(end) {
    if (end && typeof end === 'object') return end
    return state.byId.get(end)
  }

  function rebuildLinkBuffers() {
    const n = state.links.length
    linePos = new Float32Array(n * 6)
    lineCol = new Float32Array(n * 6)
    lineGeo.setAttribute(
      'position',
      new THREE.BufferAttribute(linePos, 3).setUsage(THREE.DynamicDrawUsage)
    )
    lineGeo.setAttribute('color', new THREE.BufferAttribute(lineCol, 3))
    lineGeo.setDrawRange(0, n * 2)
    paintLinks()

    // Direction particles ride the non-category edges, capped for very dense graphs.
    const candidates = state.links.filter((l) => l.family !== 'category' && l.family !== 'diary')
    const step = Math.max(1, Math.ceil(candidates.length / (quality.maxParticleLinks || 1)))
    flowLinks = candidates.filter((_, i) => i % step === 0)
    const m = flowLinks.length
    flowPhase = new Float32Array(m)
    flowPos = new Float32Array(m * 3)
    const flowCol = new Float32Array(m * 3)
    const rand = seeded(7)
    for (let i = 0; i < m; i++) {
      flowPhase[i] = rand()
      tmpColor.set(flowLinks[i].color)
      flowCol[i * 3] = tmpColor.r
      flowCol[i * 3 + 1] = tmpColor.g
      flowCol[i * 3 + 2] = tmpColor.b
    }
    flowGeo.setAttribute(
      'position',
      new THREE.BufferAttribute(flowPos, 3).setUsage(THREE.DynamicDrawUsage)
    )
    flowGeo.setAttribute('color', new THREE.BufferAttribute(flowCol, 3))
    flowGeo.setDrawRange(0, m)
  }

  /** Vertex colours encode faintness: dim everything, brighten the highlighted neighbourhood. */
  function paintLinks() {
    const hl = state.highlight
    // Additive lines pile up in dense graphs: dim everything as the edge count grows.
    const density = Math.min(1, Math.max(0.3, 3500 / Math.max(1, state.links.length)))
    for (let i = 0; i < state.links.length; i++) {
      const l = state.links[i]
      const style = EDGE_STYLES[l.family] || EDGE_STYLES.inline
      let k = style.brightness * density
      if (hl) {
        const lit = hl.has(idOf(l.source)) && hl.has(idOf(l.target))
        k = lit ? 1 : k * 0.3
      }
      tmpColor.set(style.color).multiplyScalar(k)
      for (let v = 0; v < 2; v++) {
        lineCol[i * 6 + v * 3] = tmpColor.r
        lineCol[i * 6 + v * 3 + 1] = tmpColor.g
        lineCol[i * 6 + v * 3 + 2] = tmpColor.b
      }
    }
    const attr = lineGeo.getAttribute('color')
    if (attr) attr.needsUpdate = true
  }

  function paintNodes() {
    const hl = state.highlight
    for (const n of state.nodes) {
      const obj = n.__threeObj
      if (!obj) continue
      const dim = hl ? !hl.has(n.id) : false
      obj.material = materialFor(n.color, dim)
      const boost = n.id === state.selected || n.id === state.hovered ? 1.35 : 1
      obj.scale.setScalar(n.r * boost)
    }
  }

  function updateLinkPositions() {
    const links = state.links
    for (let i = 0; i < links.length; i++) {
      const s = endPos(links[i].source)
      const t = endPos(links[i].target)
      if (!s || !t || s.x == null || t.x == null) continue
      const o = i * 6
      linePos[o] = s.x
      linePos[o + 1] = s.y
      linePos[o + 2] = s.z
      linePos[o + 3] = t.x
      linePos[o + 4] = t.y
      linePos[o + 5] = t.z
    }
    const attr = lineGeo.getAttribute('position')
    if (attr) attr.needsUpdate = true
  }

  function updateFlow(dt) {
    if (!flow.visible || !flowLinks.length) return
    const speed = 0.11 // link lengths per second
    for (let i = 0; i < flowLinks.length; i++) {
      const l = flowLinks[i]
      const s = endPos(l.source)
      const t = endPos(l.target)
      if (!s || !t || s.x == null || t.x == null) continue
      flowPhase[i] = (flowPhase[i] + dt * speed * (l.family === 'relation' ? 1.3 : 1)) % 1
      const f = flowPhase[i]
      flowPos[i * 3] = s.x + (t.x - s.x) * f
      flowPos[i * 3 + 1] = s.y + (t.y - s.y) * f
      flowPos[i * 3 + 2] = s.z + (t.z - s.z) * f
    }
    flowGeo.getAttribute('position').needsUpdate = true
  }

  /** Nodes the camera is about to pass through shrink away instead of filling the screen. */
  function updateNearFade() {
    const cam = camera.position
    const fade = Math.max(12, (state.diag || 300) * 0.05)
    for (const n of state.nodes) {
      const obj = n.__threeObj
      if (!obj || n.x == null) continue
      const d = Math.hypot(n.x - cam.x, n.y - cam.y, n.z - cam.z)
      const boost = n.id === state.selected || n.id === state.hovered ? 1.35 : 1
      let k = 1
      if (d < fade) {
        const t = Math.max(0, d / fade)
        k = t * t * (3 - 2 * t)
      }
      const target = n.r * boost * k
      if (Math.abs(obj.scale.x - target) > 1e-3) obj.scale.setScalar(target)
    }
  }

  function updateHalo() {
    const id = state.selected || state.hovered
    const n = id ? state.byId.get(id) : null
    if (!n || n.x == null || !state.visibleIds?.has(n.id)) {
      halo.visible = false
      return
    }
    halo.visible = true
    halo.position.set(n.x, n.y, n.z)
    const s = n.r * 7
    halo.scale.set(s, s, 1)
    halo.material.color.set(n.color)
  }

  /** Re-assign the label pool to the nearest nodes plus the biggest ones; called a few times a second. */
  function assignLabels() {
    const nodes = state.nodes
    if (!labelPool.length) return
    const cam = camera.position
    const scored = []
    for (const n of nodes) {
      if (n.x == null) continue
      const d = Math.hypot(n.x - cam.x, n.y - cam.y, n.z - cam.z)
      scored.push({ n, d })
    }
    scored.sort((a, b) => a.d - b.d)
    const chosen = new Set()
    const always = [...nodes].sort((a, b) => b.r - a.r).slice(0, quality.alwaysLabelled)
    for (const n of always) if (n.x != null && !n.isDiary) chosen.add(n)
    if (state.selected && state.byId.has(state.selected)) chosen.add(state.byId.get(state.selected))
    if (state.hovered && state.byId.has(state.hovered)) chosen.add(state.byId.get(state.hovered))
    // Nearby notes get labels; from far away only the hubs are named, so a zoomed-out view
    // stays calm instead of piling titles onto the nearest edge of the cloud.
    const reach = (state.diag || 300) * 0.45
    for (const { n, d } of scored) {
      if (chosen.size >= labelPool.length || d > reach) break
      if (!n.isDiary || state.highlight?.has(n.id)) chosen.add(n)
    }
    // Keep sprites already showing a chosen node; hand the rest out to newcomers.
    const keep = new Map()
    const free = []
    for (const sprite of labelPool) {
      const id = sprite.userData.nodeId
      const node = id ? state.byId.get(id) : null
      if (node && chosen.has(node)) keep.set(node, sprite)
      else free.push(sprite)
    }
    for (const node of chosen) {
      if (keep.has(node)) continue
      const sprite = free.pop()
      if (!sprite) break
      sprite.text = node.title // regenerates the canvas texture, so only on reassignment
      sprite.userData.base = sprite.scale.clone()
      sprite.userData.nodeId = node.id
      sprite.visible = true
      keep.set(node, sprite)
    }
    for (const sprite of free) {
      sprite.visible = false
      sprite.userData.nodeId = null
    }
  }

  function updateLabels() {
    const cam = camera.position
    const diag = state.diag || 300
    const near = Math.max(20, diag * 0.12)
    const far = Math.max(near + 40, diag * 0.95)
    for (const sprite of labelPool) {
      if (!sprite.visible) continue
      const n = state.byId.get(sprite.userData.nodeId)
      if (!n || n.x == null) {
        sprite.visible = false
        continue
      }
      sprite.position.set(n.x, n.y + n.r + 1.2 + sprite.scale.y * 0.55, n.z)
      const d = Math.hypot(n.x - cam.x, n.y - cam.y, n.z - cam.z)
      let a = d <= near ? 1 : Math.max(0, 1 - (d - near) / (far - near))
      if (n.id === state.selected || n.id === state.hovered) a = 1
      else if (state.highlight && !state.highlight.has(n.id)) a *= 0.25
      sprite.material.opacity = a
      // Roughly constant on screen: scale with distance, clamped so near labels stay modest.
      const base = sprite.userData.base
      if (base) {
        const h = Math.min(16, Math.max(1.4, d * 0.019))
        const f = h / base.y
        sprite.scale.set(base.x * f, h, 1)
      }
      // Fade with the node when the camera is about to pass through it.
      const fade = Math.max(12, diag * 0.05)
      if (d < fade) sprite.material.opacity *= Math.max(0, d / fade)
    }
  }

  // --- drift -----------------------------------------------------------------------------------
  function buildDriftPath(fromCamera) {
    const placed = state.nodes.filter((n) => n.x != null)
    if (placed.length < 2) return null
    const picks = interestingNodes(placed, Math.min(10, placed.length))
    // Start with the waypoint nearest to the camera so the hand-over is short.
    picks.sort(
      (a, b) =>
        fromCamera.distanceTo(tmpV.set(a.x, a.y, a.z)) -
        fromCamera.distanceTo(tmpV.set(b.x, b.y, b.z))
    )
    const points = picks.map((n) => ({ x: n.x, y: n.y, z: n.z }))
    const diag = state.diag || 300
    const bbox = graph.getGraphBbox()
    const centre = bbox
      ? {
          x: (bbox.x[0] + bbox.x[1]) / 2,
          y: (bbox.y[0] + bbox.y[1]) / 2,
          z: (bbox.z[0] + bbox.z[1]) / 2,
        }
      : null
    return new DriftPath(points, {
      offset: state.driftOffset,
      speed: state.driftSpeed,
      centre,
      minRadius: diag * 0.42,
      maxRadius: diag * 0.68,
    })
  }

  function startDrift({ speed = 5, offset } = {}) {
    // Float past the clusters rather than through them: the offset grows with the graph.
    const diag = state.diag || 300
    state.driftSpeed = speed
    state.driftOffset = offset ?? Math.min(120, Math.max(40, diag * 0.12))
    const path = buildDriftPath(camera.position)
    if (!path) return false
    state.drift = {
      path,
      t0: state.time,
      from: camera.position.clone(),
      fromLook: controls ? controls.target.clone() : new THREE.Vector3(),
      blendMs: 3500,
      lastProgress: 0,
    }
    if (controls) controls.enabled = false
    return true
  }

  /** Replace the current path with a fresh one and glide onto it. */
  function retargetDrift(blendMs = 4000) {
    const next = buildDriftPath(camera.position)
    if (!next) return false
    state.drift = {
      path: next,
      t0: state.time,
      from: camera.position.clone(),
      fromLook: controls ? controls.target.clone() : new THREE.Vector3(),
      blendMs,
      lastProgress: 0,
    }
    return true
  }

  function stopDrift() {
    if (!state.drift) return
    state.drift = null
    if (controls && interactive) {
      controls.enabled = true
      controls.update()
    }
  }

  function updateDrift() {
    const d = state.drift
    if (!d) return
    const elapsed = (state.time - d.t0) / 1000
    const { position, lookAt, progress } = d.path.at(elapsed)
    if (progress < d.lastProgress - 0.5) {
      // Loop finished: pick a fresh set of waypoints and glide onto the new path.
      if (retargetDrift(4000)) {
        onDriftLoop()
        return updateDrift()
      }
    }
    d.lastProgress = progress
    const k = Math.min(1, (state.time - d.t0) / d.blendMs)
    const ease = k * k * (3 - 2 * k)
    const pos = tmpV.set(position.x, position.y, position.z)
    camera.position.copy(d.from).lerp(pos, ease)
    const look = new THREE.Vector3(lookAt.x, lookAt.y, lookAt.z)
    const target = d.fromLook.clone().lerp(look, ease)
    if (controls) controls.target.copy(target)
    camera.lookAt(target)
    camera.updateMatrixWorld()
  }

  // --- per-frame -----------------------------------------------------------------------------
  let lastFrame = performance.now()
  renderer.info.autoReset = false // the composer renders several passes per frame; count them all
  scene.onBeforeRender = () => {
    if (state.disposed) return
    renderer.info.reset()
    const now = performance.now()
    const dt = Math.min(0.1, (now - lastFrame) / 1000)
    lastFrame = now
    state.time = now
    updateDrift()
    updateLinkPositions()
    updateFlow(dt)
    updateNearFade()
    updateHalo()
    if (now - state.labelTimer > 180) {
      state.labelTimer = now
      assignLabels()
    }
    updateLabels()
    backdrop.rotation.y += dt * 0.0025
  }

  // --- public API ----------------------------------------------------------------------------
  const api = {
    graph,
    camera,
    controls,
    scene,
    bloom,
    backdrop,
    lineMat,
    flowMat,

    /**
     * Show a (filtered) subset. Node objects must be the same across calls so positions stick.
     * `simulate` runs the force engine; otherwise the engine is parked and nodes stay put.
     */
    setData({ nodes, links }, { simulate = true, adjacency } = {}) {
      state.nodes = nodes
      state.links = links
      state.byId = new Map(nodes.map((n) => [n.id, n]))
      state.visibleIds = new Set(nodes.map((n) => n.id))
      if (adjacency) state.adjacency = adjacency
      const unplaced = nodes.filter((n) => n.x == null).map((n) => n.id)
      if (!simulate && unplaced.length) placeMissing(nodes, links, unplaced)
      graph.cooldownTicks(simulate ? Infinity : 0)
      graph.warmupTicks(0)
      state.settled = !simulate
      state.simulating = simulate
      graph.graphData({ nodes, links })
      rebuildLinkBuffers()
      paintNodes()
      fitFog()
      if (!simulate) {
        state.simulating = false
        if (state.firstFit && !state.drift) {
          // Every node already has a position (saved layout): camera and fog are right from
          // the first frame instead of after the next engine stop.
          const framed = frameNow(boundsOf(nodes))
          state.firstFit = !framed
          if (!framed) graph.zoomToFit(0, 60)
        }
      }
    },

    /** Partially pinned data (saved layout + new nodes): settle only the free nodes. */
    settle(ticks = 220) {
      state.simulating = true
      state.settled = false
      graph.cooldownTicks(ticks)
      graph.d3ReheatSimulation()
    },

    refreshSizes() {
      paintNodes()
    },

    setHighlight(nodeId) {
      state.highlight = nodeId ? neighbourhood({ adjacency: state.adjacency }, nodeId) : null
      paintLinks()
      paintNodes()
    },

    select(nodeId) {
      state.selected = nodeId || null
      paintNodes()
    },

    flyTo(node, ms = 1700, dist) {
      if (!node || node.x == null) return
      const d = dist ?? Math.max(18, 14 + node.r * 6)
      const target = flyTarget(node, camera.position, d)
      stopDrift()
      graph.cameraPosition(target, { x: node.x, y: node.y, z: node.z }, ms)
    },

    startDrift,
    stopDrift,
    isDrifting: () => !!state.drift,
    isSimulating: () => state.simulating,

    nearby(opts = {}) {
      const forward = camera.getWorldDirection(new THREE.Vector3())
      const radius = opts.radius ?? Math.max(50, (state.diag || 300) * 0.3)
      return nearbyNodes(state.nodes, camera.position, forward, { ...opts, radius })
    },

    positions: () => collectPositions(state.nodes),

    zoomToFit(ms = 1200) {
      graph.zoomToFit(ms, 60)
    },

    resize(w, h) {
      graph.width(w).height(h)
      if (bloom) bloom.setSize(w, h)
    },

    pause: () => graph.pauseAnimation(),
    resume: () => graph.resumeAnimation(),

    frameStats() {
      const info = renderer.info
      return {
        drawCalls: info.render.calls,
        triangles: info.render.triangles,
        points: info.render.points,
        lines: info.render.lines,
      }
    },

    dispose() {
      state.disposed = true
      scene.onBeforeRender = () => {}
      for (const sprite of labelPool) sprite.material.map?.dispose()
      lineGeo.dispose()
      flowGeo.dispose()
      sphere.dispose()
      for (const m of materials.values()) m.dispose()
      graph._destructor()
    },
  }
  return api
}
