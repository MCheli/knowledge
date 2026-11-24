/**
 * The 2D fallback for phones and machines without WebGL: force-graph on a canvas with the same
 * data objects, glowing discs, labels for the bigger nodes (and everything once zoomed in),
 * faint edges coloured by kind, and touch gestures (tap a node, pinch to zoom, drag to pan).
 */
import ForceGraph from 'force-graph'

import { EDGE_STYLES, idOf, neighbourhood } from './graphData'
import { createCloudTracker, createFlightRig, isMode, STILL } from './flight'
import { collectPositions } from './layout'

export const FLAT_BACKGROUND = 'rgba(0,0,0,0)'

/** True once the force engine has given the node finite coordinates. */
export function isPlaced(node) {
  return Number.isFinite(node?.x) && Number.isFinite(node?.y)
}

function hexToRgba(hex, alpha) {
  const c = hex.replace('#', '')
  const r = parseInt(c.slice(0, 2), 16)
  const g = parseInt(c.slice(2, 4), 16)
  const b = parseInt(c.slice(4, 6), 16)
  return `rgba(${r},${g},${b},${alpha})`
}

export function createFlatScene(el, options = {}) {
  const {
    quality,
    interactive = true,
    onNodeClick = () => {},
    onNodeHover = () => {},
    onBackgroundClick = () => {},
    onEngineStop = () => {},
  } = options

  const state = {
    nodes: [],
    links: [],
    adjacency: new Map(),
    highlight: null,
    selected: null,
    hovered: null,
    settled: false,
    firstFit: true,
  }

  const graph = ForceGraph()(el)
    .backgroundColor(FLAT_BACKGROUND)
    .nodeRelSize(1)
    .nodeVal((n) => n.r * n.r)
    .nodeLabel(() => '')
    .enableNodeDrag(false)
    .enableZoomInteraction(interactive)
    .enablePanInteraction(interactive)
    .enablePointerInteraction(interactive)
    .minZoom(0.15)
    .maxZoom(12)
    .autoPauseRedraw(false)
    .d3AlphaDecay(0.03)
    .d3VelocityDecay(0.35)
    .cooldownTime(10000)
    .linkColor((l) => {
      const style = EDGE_STYLES[l.family] || EDGE_STYLES.inline
      const hl = state.highlight
      if (hl) {
        const lit = hl.has(idOf(l.source)) && hl.has(idOf(l.target))
        return hexToRgba(style.color, lit ? 0.85 : 0.05)
      }
      return hexToRgba(style.color, style.brightness * 0.5)
    })
    .linkWidth((l) =>
      state.highlight && state.highlight.has(idOf(l.source)) && state.highlight.has(idOf(l.target))
        ? 1.4
        : 0.6
    )
    .linkDirectionalParticles((l) => {
      if (!state.highlight) return 0
      return state.highlight.has(idOf(l.source)) && state.highlight.has(idOf(l.target)) ? 2 : 0
    })
    .linkDirectionalParticleWidth(2.2)
    .linkDirectionalParticleSpeed(0.006)
    .linkDirectionalArrowLength((l) => (l.family === 'category' ? 0 : 2.5))
    .linkDirectionalArrowRelPos(0.85)
    .linkDirectionalArrowColor((l) =>
      hexToRgba((EDGE_STYLES[l.family] || EDGE_STYLES.inline).color, 0.35)
    )
    .nodeCanvasObjectMode(() => 'replace')
    .nodeCanvasObject((node, ctx, scale) => {
      const hl = state.highlight
      const dim = hl && !hl.has(node.id)
      const active = node.id === state.selected || node.id === state.hovered
      const r = node.r * (active ? 1.3 : 1)
      // force-graph can paint a frame before the engine has placed the nodes. Gradients reject
      // non-finite coordinates (Safari throws), and an exception here ends the render loop for
      // good: the canvas stays blank. Skip the node until it has a position.
      if (!isPlaced(node) || !Number.isFinite(r)) return
      ctx.globalAlpha = dim ? 0.18 : 1
      // soft glow
      const glow = ctx.createRadialGradient(node.x, node.y, r * 0.4, node.x, node.y, r * 2.6)
      glow.addColorStop(0, hexToRgba(node.color, 0.55))
      glow.addColorStop(1, hexToRgba(node.color, 0))
      ctx.fillStyle = glow
      ctx.beginPath()
      ctx.arc(node.x, node.y, r * 2.6, 0, Math.PI * 2)
      ctx.fill()
      ctx.fillStyle = node.color
      ctx.beginPath()
      ctx.arc(node.x, node.y, r, 0, Math.PI * 2)
      ctx.fill()
      const showLabel = !node.isDiary && (active || node.r >= state.labelThreshold || scale > 2.2)
      if (showLabel) {
        const size = Math.max(9 / scale, Math.min(3.2, 11 / scale))
        ctx.font = `500 ${size}px system-ui, -apple-system, sans-serif`
        ctx.textAlign = 'center'
        ctx.textBaseline = 'top'
        ctx.lineWidth = size * 0.25
        ctx.strokeStyle = 'rgba(5,7,15,0.9)'
        ctx.strokeText(node.title, node.x, node.y + r + 1.2)
        ctx.fillStyle = active ? '#ffffff' : 'rgba(230,235,255,0.92)'
        ctx.fillText(node.title, node.x, node.y + r + 1.2)
      }
      ctx.globalAlpha = 1
    })
    .nodePointerAreaPaint((node, color, ctx) => {
      if (!isPlaced(node)) return
      ctx.fillStyle = color
      ctx.beginPath()
      ctx.arc(node.x, node.y, Math.max(node.r * 1.6, 4), 0, Math.PI * 2)
      ctx.fill()
    })
    .onNodeClick((node, ev) => onNodeClick(node, ev))
    .onNodeHover((node) => {
      state.hovered = node ? node.id : null
      onNodeHover(node)
    })
    .onBackgroundClick((ev) => onBackgroundClick(ev))
    .onEngineStop(() => {
      if (!state.settled) {
        state.settled = true
        if (state.firstFit) {
          state.firstFit = false
          graph.zoomToFit(900, 30)
        }
      }
      onEngineStop()
    })

  const linkForce = graph.d3Force('link')
  if (linkForce) {
    linkForce
      .distance((l) => (EDGE_STYLES[l.family]?.distance ?? 50) * 0.7)
      .strength((l) => EDGE_STYLES[l.family]?.strength ?? 0.3)
  }
  const charge = graph.d3Force('charge')
  if (charge) charge.strength(-40).distanceMax(300)

  function labelThreshold(nodes) {
    const sorted = nodes.map((n) => n.r).sort((a, b) => b - a)
    return sorted[Math.min(sorted.length - 1, quality.labels)] ?? 0
  }

  // --- flight: the same modes as 3D, shown as a pan to where the camera looks and a zoom from
  // how close it is. Runs on its own animation frame only while a mode is flying.
  const byId = () => new Map(state.nodes.map((n) => [n.id, n]))
  let idIndex = new Map()
  const tracker = createCloudTracker(
    () => ({ nodes: state.nodes, adjacency: state.adjacency, byId: idIndex }),
    { flat: true }
  )
  const rig = createFlightRig(tracker.ctx)
  const view = { w: el.clientWidth || 800, h: el.clientHeight || 600, zoom: null }
  let raf = 0
  let lastFrame = 0

  function flatPose() {
    const c = graph.centerAt() || { x: 0, y: 0 }
    const k = graph.zoom() || 1
    // A notional camera "above" the view: the closer it is, the more zoomed in.
    const fit = Math.min(view.w, view.h) / (2 * tracker.ctx.radius * 1.15)
    const dist = (tracker.ctx.radius * 1.3 * fit) / k
    return { position: { x: c.x, y: c.y, z: dist }, lookAt: { x: c.x, y: c.y, z: 0 } }
  }

  function frame(now) {
    raf = 0
    if (!rig.active) return
    const dt = Math.min(0.1, (now - (lastFrame || now)) / 1000)
    lastFrame = now
    tracker.update(dt)
    const p = rig.step(dt)
    if (p) {
      const r = tracker.ctx.radius
      const fit = Math.min(view.w, view.h) / (2 * r * 1.15)
      const near = Math.hypot(
        p.position.x - p.lookAt.x,
        p.position.y - p.lookAt.y,
        p.position.z - p.lookAt.z
      )
      const want = fit * Math.min(5, Math.max(0.6, (r * 1.3) / Math.max(1, near)))
      // Zoom eases in log space so zooming in and out feel the same.
      view.zoom = view.zoom ?? graph.zoom()
      view.zoom = Math.exp(
        Math.log(view.zoom) + (Math.log(want) - Math.log(view.zoom)) * (1 - Math.exp(-dt / 1.2))
      )
      graph.centerAt(p.lookAt.x, p.lookAt.y)
      graph.zoom(view.zoom)
    }
    raf = requestAnimationFrame(frame)
  }

  function startFlight(mode, { baseSpeed } = {}) {
    if (!isMode(mode) || mode === STILL) {
      stopFlight()
      return false
    }
    if (state.nodes.filter((n) => n.x != null).length < 2) return false
    idIndex = byId()
    if (baseSpeed) tracker.setBaseSpeed(baseSpeed)
    if (!rig.active) {
      tracker.reset()
      view.zoom = null
    }
    const started = rig.begin(mode, flatPose())
    lastFrame = 0
    if (!raf) raf = requestAnimationFrame(frame)
    return started
  }

  function stopFlight() {
    rig.stop()
    if (raf) cancelAnimationFrame(raf)
    raf = 0
  }

  return {
    graph,
    setData({ nodes, links }, { simulate = true, adjacency } = {}) {
      state.nodes = nodes
      state.links = links
      if (adjacency) state.adjacency = adjacency
      state.labelThreshold = labelThreshold(nodes)
      // Saved 3D positions: use x/y and let the engine relax the z-less projection a little.
      for (const n of nodes) {
        if (n.fx != null && n.fz != null) {
          delete n.fx
          delete n.fy
          delete n.fz
        }
      }
      graph.cooldownTicks(simulate ? Infinity : 80)
      state.settled = false
      graph.graphData({ nodes, links })
    },
    settle(ticks = 150) {
      graph.cooldownTicks(ticks)
      graph.d3ReheatSimulation()
    },
    refreshSizes() {
      state.labelThreshold = labelThreshold(state.nodes)
    },
    setHighlight(nodeId) {
      state.highlight = nodeId ? neighbourhood({ adjacency: state.adjacency }, nodeId) : null
    },
    select(nodeId) {
      state.selected = nodeId || null
    },
    flyTo(node, ms = 900) {
      if (!node || node.x == null) return
      stopFlight()
      graph.centerAt(node.x, node.y, ms)
      graph.zoom(Math.max(graph.zoom(), 3), ms)
    },
    startFlight,
    stopFlight,
    isDrifting: () => rig.active,
    flightMode: () => rig.mode,
    isSimulating: () => !state.settled,
    nearby: () => [],
    positions: () => collectPositions(state.nodes),
    zoomToFit: (ms = 800) => graph.zoomToFit(ms, 30),
    resize(w, h) {
      view.w = w
      view.h = h
      graph.width(w).height(h)
    },
    pause: () => graph.pauseAnimation(),
    resume: () => graph.resumeAnimation(),
    frameStats: () => ({}),
    dispose() {
      stopFlight()
      graph._destructor()
    },
  }
}
