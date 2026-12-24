<script setup>
/**
 * The ambient kiosk slide: /ambient#key=kn_…[&privacy=1][&mode=wander]
 *
 * Full screen, no chrome, no cursor. The API key comes from the URL fragment (never the path or
 * query), is kept in sessionStorage and sent as X-API-Key. The camera flies forever in one mode:
 * the fragment's `mode`, else the server's KNOWLEDGE_AMBIENT_MODE (from /api/me), else Wander;
 * preview cards appear for notes near the camera unless privacy mode is on, which the fragment or a
 * window.postMessage({ type: 'privacy', value: true|false }) controls. A page that keeps this one in
 * a hidden frame can stop the drawing with { type: 'visible', value: false } and start it again with
 * true. Data refreshes every 30 minutes and the page keeps the last good graph through network trouble.
 */
import { onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { ambientClient } from '@/api/graph'
import { useDriftGraph } from '@/composables/useDriftGraph'
import {
  createPrivacySwitch,
  parseFragment,
  resolveAmbientSession,
  visibleFromMessage,
} from '@/lib/drift/ambientKey'
import { detectTier, qualityFor, readEnvironment } from '@/lib/drift/device'
import { DEFAULT_MODE, resolveAmbientMode, STILL } from '@/lib/drift/flight'
import PreviewCards from '@/components/drift/PreviewCards.vue'
import '@/assets/drift.css'

const REFRESH_MS = 30 * 60 * 1000
const AMBIENT_SPEED = 4.2 // a touch calmer than /drift
const RETRY_STEPS_MS = [5000, 10000, 30000, 60000, 120000]

const container = ref(null)
const scene = shallowRef(null)
const previews = shallowRef([])
const privacy = ref(false)
const status = ref('') // '', 'no-key', 'offline'
const started = ref(false)

let client = null
let data = null
let tier = 'full'
let mode = DEFAULT_MODE
let previewTimer = 0
let refreshTimer = 0
let retryTimer = 0
let retries = 0
let resizeObserver = null
let shown = true // what the embedding page last said; true until it says otherwise
const privacySwitch = createPrivacySwitch(false)

function hasAllPositions() {
  if (!data?.graph.value) return false
  return data.graph.value.nodes.every((n) => n.x != null)
}

function beginDrift() {
  if (!scene.value || started.value) return
  if (mode === STILL) {
    started.value = true // nothing moves; the first zoom-to-fit view stays
    return
  }
  if (scene.value.startFlight(mode, { baseSpeed: AMBIENT_SPEED })) started.value = true
}

/** Switch modes live (a hash change); the camera crossfades onto the new path. */
function setMode(next) {
  if (!next || next === mode) return
  mode = next
  if (!scene.value || !started.value) return
  if (mode === STILL) scene.value.stopFlight()
  else scene.value.startFlight(mode, { baseSpeed: AMBIENT_SPEED })
}

/** The server's default (KNOWLEDGE_AMBIENT_MODE), read from /api/me; best effort. */
async function serverMode() {
  try {
    const { data: me } = await client.me()
    return me?.ambient_mode || null
  } catch {
    return null
  }
}

function pushData({ simulate }) {
  if (!scene.value || !data.graph.value) return
  scene.value.setData(data.visible.value, { simulate, adjacency: data.graph.value.adjacency })
}

async function load() {
  clearTimeout(retryTimer)
  try {
    const result = await data.load()
    retries = 0
    status.value = ''
    if (!scene.value) return
    if (!started.value) {
      pushData({ simulate: !result.hasLayout })
      if (result.hasLayout && result.missing) scene.value.settle(200)
      if (result.hasLayout || hasAllPositions()) beginDrift()
    } else if (result.changed) {
      // A refresh with new notes: keep everything in place, settle only the newcomers.
      pushData({ simulate: false })
      if (result.missing) scene.value.settle(160)
    }
  } catch {
    status.value = 'offline'
    const delay = RETRY_STEPS_MS[Math.min(retries++, RETRY_STEPS_MS.length - 1)]
    retryTimer = setTimeout(load, delay)
  }
}

async function mountScene() {
  const handlers = {
    quality: qualityFor(tier),
    interactive: false,
    onEngineStop: () => beginDrift(),
  }
  try {
    const { createScene } = await import('@/lib/drift/scene')
    scene.value = createScene(container.value, handlers)
  } catch {
    const { createFlatScene } = await import('@/lib/drift/flat')
    scene.value = createFlatScene(container.value, handlers)
  }
  scene.value.resize(container.value.clientWidth, container.value.clientHeight)
  if (import.meta.env.DEV) window.__driftScene = scene.value // scripts/perf-probe.mjs
}

function onMessage(event) {
  privacySwitch.handleMessage(event)
  const v = visibleFromMessage(event.data)
  if (v === null || v === shown) return
  shown = v
  onVisibility()
}
function onHashChange() {
  const parsed = parseFragment(window.location.hash)
  if (parsed.hasPrivacyParam) privacySwitch.set(parsed.privacy)
  if (parsed.mode) setMode(parsed.mode)
}
function onVisibility() {
  if (!scene.value) return
  document.hidden || !shown ? scene.value.pause() : scene.value.resume()
}

onMounted(async () => {
  document.title = 'Knowledge · Ambient'
  const session = resolveAmbientSession(window.location.hash, window.sessionStorage)
  if (session.cleanedHash !== null) {
    history.replaceState(
      null,
      '',
      window.location.pathname + window.location.search + session.cleanedHash
    )
  }
  privacySwitch.set(session.privacy)
  privacy.value = privacySwitch.value
  privacySwitch.subscribe((v) => {
    privacy.value = v
    if (v) previews.value = []
  })
  window.addEventListener('message', onMessage)
  window.addEventListener('hashchange', onHashChange)
  document.addEventListener('visibilitychange', onVisibility)

  if (!session.key) {
    status.value = 'no-key'
    return
  }
  client = ambientClient(session.key)
  mode = resolveAmbientMode(session.mode, session.mode ? null : await serverMode())
  data = useDriftGraph({
    fetchGraph: (params) => client.graph(params),
    fetchLayout: (scope) => client.layout(scope),
  })
  const env = readEnvironment()
  tier = detectTier(env) === 'flat' && env.webgl !== false ? 'lite' : detectTier(env)

  resizeObserver = new ResizeObserver(([entry]) => {
    scene.value?.resize(entry.contentRect.width, entry.contentRect.height)
  })
  resizeObserver.observe(container.value)
  await mountScene()
  if (!shown) onVisibility() // told while the scene was still loading
  await load()
  refreshTimer = setInterval(load, REFRESH_MS)
  previewTimer = setInterval(() => {
    if (privacy.value || !scene.value?.isDrifting()) {
      if (previews.value.length) previews.value = []
      return
    }
    previews.value = scene.value.nearby({ limit: 3 })
  }, 700)
})

onBeforeUnmount(() => {
  window.removeEventListener('message', onMessage)
  window.removeEventListener('hashchange', onHashChange)
  document.removeEventListener('visibilitychange', onVisibility)
  clearInterval(previewTimer)
  clearInterval(refreshTimer)
  clearTimeout(retryTimer)
  resizeObserver?.disconnect()
  scene.value?.dispose()
  scene.value = null
})
</script>

<template>
  <div class="drift-root drift-kiosk fixed inset-0 select-none overflow-hidden">
    <div ref="container" class="absolute inset-0" />
    <div class="pointer-events-none absolute bottom-10 left-10 z-10">
      <PreviewCards :nodes="previews" :titles-only="privacy" large />
    </div>
    <Transition name="drift-fade">
      <p
        v-if="status === 'offline'"
        class="pointer-events-none absolute bottom-6 right-8 text-sm tracking-wide text-white/35"
      >
        reconnecting…
      </p>
    </Transition>
    <div v-if="status === 'no-key'" class="absolute inset-0 flex items-center justify-center p-8">
      <div class="drift-panel max-w-md rounded-2xl p-6 text-center text-sm text-white/75">
        <p class="text-base font-semibold text-white">Ambient display</p>
        <p class="mt-2">
          Open this page with an ambient API key in the URL fragment:
          <code class="text-[#5eead4]">/ambient#key=kn_…</code> (add
          <code class="text-[#5eead4]">&amp;privacy=1</code> to hide preview text,
          <code class="text-[#5eead4]">&amp;mode=orbit</code> to pick the flight).
        </p>
      </div>
    </div>
  </div>
</template>
