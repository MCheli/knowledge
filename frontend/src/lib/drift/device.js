/**
 * Render tiers. `full` is the desktop look (bloom, many labels, flow particles); `lite` is 3D
 * without bloom at a lower pixel ratio for tablets and low-power machines; `flat` is the 2D
 * force graph for phones and devices without WebGL.
 */
export const TIERS = ['full', 'lite', 'flat']

export const QUALITY = {
  full: {
    bloom: true,
    maxDpr: 1.5,
    labels: 64,
    alwaysLabelled: 14,
    particles: true,
    particlesPerLink: 1,
    maxParticleLinks: 8000,
    stars: 2600,
    nebulae: 6,
    antialias: true,
    nodeResolution: 10,
  },
  lite: {
    bloom: false,
    maxDpr: 1,
    labels: 24,
    alwaysLabelled: 8,
    particles: true,
    particlesPerLink: 1,
    maxParticleLinks: 2500,
    stars: 1200,
    nebulae: 3,
    antialias: false,
    nodeResolution: 7,
  },
  flat: {
    bloom: false,
    maxDpr: 2,
    labels: 40,
    alwaysLabelled: 10,
    particles: false,
    stars: 0,
    nebulae: 0,
    antialias: false,
    nodeResolution: 0,
  },
}

/**
 * Pick a tier from a plain environment description (so it is testable without a browser):
 * { width, height, dpr, touch, memory, cores, reducedMotion, saveData, webgl }.
 */
export function detectTier(env = {}) {
  const width = env.width ?? 1280
  const height = env.height ?? 800
  const shortSide = Math.min(width, height)
  if (env.webgl === false) return 'flat'
  if (shortSide < 640 && env.touch !== false) return 'flat'
  if (env.saveData) return 'lite'
  if (env.memory != null && env.memory <= 4) return 'lite'
  if (env.cores != null && env.cores <= 2) return 'lite'
  if (env.touch && shortSide < 900) return 'lite'
  if (env.reducedMotion) return 'lite'
  return 'full'
}

export function qualityFor(tier) {
  return QUALITY[TIERS.includes(tier) ? tier : 'full']
}

/** Read the live environment from the browser (never called in unit tests). */
export function readEnvironment(win = globalThis.window) {
  if (!win) return {}
  const nav = win.navigator || {}
  const matches = (q) => {
    try {
      return !!win.matchMedia?.(q)?.matches
    } catch {
      return false
    }
  }
  return {
    width: win.innerWidth,
    height: win.innerHeight,
    dpr: win.devicePixelRatio || 1,
    touch: matches('(pointer: coarse)') || (nav.maxTouchPoints || 0) > 1,
    memory: nav.deviceMemory ?? null,
    cores: nav.hardwareConcurrency ?? null,
    reducedMotion: matches('(prefers-reduced-motion: reduce)'),
    saveData: !!nav.connection?.saveData,
    webgl: hasWebGL(win),
  }
}

export function hasWebGL(win = globalThis.window) {
  try {
    const canvas = win.document.createElement('canvas')
    return !!(canvas.getContext('webgl2') || canvas.getContext('webgl'))
  } catch {
    return false
  }
}
