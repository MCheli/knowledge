<script setup>
import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { getGraph, getLayout, putLayout } from '@/api/graph'
import { useDriftGraph } from '@/composables/useDriftGraph'
import { detectTier, qualityFor, readEnvironment, TIERS } from '@/lib/drift/device'
import { unpinAll } from '@/lib/drift/layout'
import { typeColor, typeLabel } from '@/lib/noteTypes'
import NodeCard from '@/components/drift/NodeCard.vue'
import PreviewCards from '@/components/drift/PreviewCards.vue'
import SearchFly from '@/components/drift/SearchFly.vue'
import FilterPanel from '@/components/drift/FilterPanel.vue'
import '@/assets/drift.css'

const TIER_KEY = 'knowledge-drift-tier'
const TIER_LABELS = { full: '3D', lite: '3D lite', flat: '2D' }

const auth = useAuthStore()
const data = useDriftGraph({ fetchGraph: getGraph, fetchLayout: getLayout })

const container = ref(null)
const searchBox = ref(null)
const scene = shallowRef(null)
const tier = ref(readTier())
const quality = computed(() => qualityFor(tier.value))
const showFilters = ref(false)
const showLegend = ref(false)
const drifting = ref(false)
const previews = shallowRef([])
const toast = ref('')
const layoutDirty = ref(false)
const sceneError = ref('')
const narrow = ref(typeof window !== 'undefined' && window.innerWidth < 640)

function readTier() {
  try {
    const saved = localStorage.getItem(TIER_KEY)
    if (TIERS.includes(saved)) return saved
  } catch {
    /* storage unavailable */
  }
  return detectTier(readEnvironment())
}

function flash(text) {
  toast.value = text
  setTimeout(() => (toast.value = ''), 2800)
}

// --- scene lifecycle ---------------------------------------------------------------------------
let previewTimer = 0
let resizeObserver = null

async function mountScene() {
  if (!container.value) return
  scene.value?.dispose()
  scene.value = null
  sceneError.value = ''
  const handlers = {
    quality: quality.value,
    interactive: true,
    onNodeClick: (node) => selectNode(node),
    onNodeHover: (node) => {
      data.hover(node)
      if (!data.selected.value) scene.value?.setHighlight(node ? node.id : null)
    },
    onBackgroundClick: () => selectNode(null),
    onEngineStop: () => {
      layoutDirty.value = true
    },
  }
  try {
    if (tier.value === 'flat') {
      const { createFlatScene } = await import('@/lib/drift/flat')
      scene.value = createFlatScene(container.value, handlers)
    } else {
      const { createScene } = await import('@/lib/drift/scene')
      scene.value = createScene(container.value, handlers)
    }
  } catch (e) {
    if (tier.value !== 'flat') {
      sceneError.value = 'WebGL is not available here; showing the 2D view.'
      tier.value = 'flat'
      return mountScene()
    }
    sceneError.value = e?.message || 'The graph could not start.'
    return
  }
  scene.value.resize(container.value.clientWidth, container.value.clientHeight)
  if (import.meta.env.DEV) window.__driftScene = scene.value // scripts/perf-probe.mjs
  if (data.graph.value) pushData({ simulate: !hasLayout.value })
}

const hasLayout = computed(() => Object.keys(data.layout.value.positions || {}).length > 0)

function pushData({ simulate }) {
  if (!scene.value || !data.graph.value) return
  scene.value.setData(data.visible.value, { simulate, adjacency: data.graph.value.adjacency })
}

async function loadGraph() {
  if (drifting.value) stopDrift()
  let result
  try {
    result = await data.load()
  } catch {
    return
  }
  if (!scene.value) return
  pushData({ simulate: !result.hasLayout })
  if (result.hasLayout && result.missing) scene.value.settle(220)
  if (!result.hasLayout) layoutDirty.value = false
}

function selectNode(node) {
  data.select(node)
  scene.value?.select(node ? node.id : null)
  scene.value?.setHighlight(node ? node.id : null)
  if (node && narrow.value) showFilters.value = false
}

function flyTo(node) {
  if (!node) return
  stopDrift()
  selectNode(node)
  scene.value?.flyTo(node)
}

// --- drift mode ----------------------------------------------------------------------------------
function startDrift() {
  if (!scene.value) return
  if (!scene.value.startDrift({ speed: 5, offset: 36 })) {
    flash('Nothing to drift through yet.')
    return
  }
  drifting.value = true
  selectNode(null)
  clearInterval(previewTimer)
  previewTimer = setInterval(() => {
    if (!scene.value?.isDrifting()) return
    previews.value = scene.value.nearby({ limit: 3 })
  }, 600)
}
function stopDrift() {
  if (!drifting.value) return
  scene.value?.stopDrift()
  drifting.value = false
  previews.value = []
  clearInterval(previewTimer)
}
function onUserInteract() {
  if (drifting.value) stopDrift()
}

// --- controls -----------------------------------------------------------------------------------
function toggleSize() {
  data.setSizeMode(data.sizeMode.value === 'words' ? 'degree' : 'words')
  scene.value?.refreshSizes()
}
function setTier(next) {
  if (next === tier.value) return
  stopDrift()
  tier.value = next
  try {
    localStorage.setItem(TIER_KEY, next)
  } catch {
    /* storage unavailable */
  }
  mountScene()
}
async function setScope(s) {
  if (s === data.scope.value) return
  data.scope.value = s
  selectNode(null)
  await loadGraph()
}
async function setDiary(on) {
  data.filters.includeDiary = on
  await loadGraph()
}
function relayout() {
  if (!data.graph.value) return
  stopDrift()
  unpinAll(data.graph.value.nodes)
  for (const n of data.graph.value.nodes) {
    delete n.x
    delete n.y
    delete n.z
  }
  pushData({ simulate: true })
  layoutDirty.value = false
}
async function saveLayout() {
  if (!scene.value) return
  try {
    const positions = scene.value.positions()
    const { data: res } = await putLayout(data.scope.value, positions)
    data.layout.value = { ...data.layout.value, positions, updated_at: res.updated_at }
    data.applyLayout(positions)
    layoutDirty.value = false
    flash(`Layout saved (${res.node_count} notes).`)
  } catch (e) {
    flash(e?.response?.data?.detail || 'Could not save the layout.')
  }
}

/** Client-side filters never reheat the layout: nodes keep their places. */
function refilter(fn) {
  return (...args) => {
    fn(...args)
    pushData({ simulate: false })
  }
}
const onToggleType = refilter(data.toggleType)
const onMap = refilter(data.setMap)
const onStatus = refilter(data.setStatus)
const onClear = refilter(data.clearFilters)

function onKey(e) {
  if (e.target?.tagName === 'INPUT' || e.target?.tagName === 'SELECT') return
  if (e.key === '/') {
    e.preventDefault()
    searchBox.value?.focus()
  } else if (e.key === 'Escape') {
    if (data.selected.value) selectNode(null)
    else if (showFilters.value) showFilters.value = false
    else if (drifting.value) stopDrift()
  } else if (e.key === 'd' || e.key === 'D') {
    drifting.value ? stopDrift() : startDrift()
  }
}
function onVisibility() {
  if (!scene.value) return
  document.hidden ? scene.value.pause() : scene.value.resume()
}

onMounted(async () => {
  document.addEventListener('keydown', onKey)
  document.addEventListener('visibilitychange', onVisibility)
  resizeObserver = new ResizeObserver(([entry]) => {
    const { width, height } = entry.contentRect
    narrow.value = width < 640
    scene.value?.resize(width, height)
  })
  resizeObserver.observe(container.value)
  await mountScene()
  await loadGraph()
})

onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKey)
  document.removeEventListener('visibilitychange', onVisibility)
  resizeObserver?.disconnect()
  clearInterval(previewTimer)
  scene.value?.dispose()
  scene.value = null
})

const facets = computed(() => data.graph.value?.facets || { types: [], maps: [], statuses: [] })
const legend = computed(() => facets.value.types.filter((t) => t.value !== 'diary').slice(0, 10))
</script>

<template>
  <div
    class="drift-root fixed inset-0 overflow-hidden"
    :class="{ 'drift-flat-bg': tier === 'flat' }"
  >
    <div
      ref="container"
      class="absolute inset-0"
      @pointerdown="onUserInteract"
      @wheel.passive="onUserInteract"
    />

    <!-- Top bar -->
    <div
      class="pointer-events-none absolute inset-x-0 top-0 flex items-start gap-3 p-3 safe-top sm:p-4"
    >
      <!-- The way out: Drift has no app shell, so this is the only navigation on a phone. -->
      <RouterLink
        to="/"
        class="drift-panel pointer-events-auto flex shrink-0 items-center gap-1.5 rounded-full py-1.5 pl-2 pr-3 text-sm text-white/85 hover:text-white"
        title="Back to Home"
        aria-label="Back to Home"
        data-action="drift-back"
      >
        <svg viewBox="0 0 24 24" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M15 18l-6-6 6-6" />
        </svg>
        <span class="font-semibold tracking-tight">Home</span>
      </RouterLink>
      <div
        class="drift-panel pointer-events-auto hidden shrink-0 items-center gap-2 rounded-full px-3 py-1.5 text-sm text-white/85 sm:flex"
      >
        <span class="font-semibold tracking-tight">Drift</span>
        <span v-if="data.counts.value.total" class="text-xs text-white/45">
          {{ data.counts.value.nodes }} notes · {{ data.counts.value.links }} links
        </span>
      </div>
      <div class="mx-auto w-full max-w-md">
        <SearchFly ref="searchBox" :search="(q) => data.search(q)" @pick="flyTo" />
      </div>
      <div class="pointer-events-auto hidden items-center gap-1.5 sm:flex">
        <button
          type="button"
          class="drift-btn"
          :class="{ 'is-on': drifting }"
          @click="drifting ? stopDrift() : startDrift()"
        >
          <span
            class="inline-block h-1.5 w-1.5 rounded-full"
            :class="drifting ? 'bg-[#5eead4] animate-pulse' : 'bg-white/40'"
          />
          Auto-drift
        </button>
        <button
          type="button"
          class="drift-btn"
          :class="{ 'is-on': showFilters }"
          @click="showFilters = !showFilters"
        >
          Filters<span v-if="data.hasFilters.value" class="ml-0.5 text-[#5eead4]">•</span>
        </button>
      </div>
    </div>

    <!-- Right column: filters -->
    <Transition name="drift-fade">
      <div
        v-if="showFilters && data.graph.value"
        class="pointer-events-none absolute z-10"
        :class="narrow ? 'inset-x-3 bottom-20' : 'right-4 top-16'"
      >
        <FilterPanel
          :facets="facets"
          :filters="data.filters"
          :scope="data.scope.value"
          :include-diary="data.filters.includeDiary"
          :has-filters="data.hasFilters.value"
          :loading="data.loading.value"
          @close="showFilters = false"
          @scope="setScope"
          @diary="setDiary"
          @toggle-type="onToggleType"
          @map="onMap"
          @status="onStatus"
          @clear="onClear"
        />
      </div>
    </Transition>

    <!-- Selected node card -->
    <Transition name="drift-fade">
      <div
        v-if="data.selected.value"
        class="pointer-events-none absolute z-10"
        :class="narrow ? 'inset-x-3 bottom-20' : 'bottom-16 right-4'"
      >
        <NodeCard
          :node="data.selected.value"
          @close="selectNode(null)"
          @fly="flyTo(data.selected.value)"
        />
      </div>
    </Transition>

    <!-- Drift previews -->
    <div v-if="drifting" class="pointer-events-none absolute bottom-16 left-4 z-10 hidden sm:block">
      <PreviewCards :nodes="previews" />
    </div>

    <!-- Bottom bar -->
    <div
      class="pointer-events-none absolute inset-x-0 bottom-0 flex flex-wrap items-end justify-between gap-2 p-3 safe-bottom sm:p-4"
    >
      <div class="pointer-events-auto flex flex-wrap items-center gap-1.5">
        <button
          type="button"
          class="drift-btn sm:hidden"
          :class="{ 'is-on': drifting }"
          @click="drifting ? stopDrift() : startDrift()"
        >
          Auto-drift
        </button>
        <button
          type="button"
          class="drift-btn sm:hidden"
          :class="{ 'is-on': showFilters }"
          @click="showFilters = !showFilters"
        >
          Filters
        </button>
        <button
          type="button"
          class="drift-btn"
          :title="'Node size by ' + data.sizeMode.value"
          @click="toggleSize"
        >
          Size: {{ data.sizeMode.value === 'words' ? 'length' : 'links' }}
        </button>
        <div class="drift-btn gap-0 p-0.5">
          <button
            v-for="t in TIERS"
            :key="t"
            type="button"
            class="rounded-full px-2 py-1 text-xs"
            :class="tier === t ? 'bg-white/15 text-white' : 'text-white/50'"
            @click="setTier(t)"
          >
            {{ TIER_LABELS[t] }}
          </button>
        </div>
        <button type="button" class="drift-btn hidden sm:inline-flex" @click="scene?.zoomToFit()">
          Fit
        </button>
        <button
          v-if="hasLayout || auth.isOwner"
          type="button"
          class="drift-btn hidden sm:inline-flex"
          @click="relayout"
        >
          Re-layout
        </button>
        <button
          v-if="auth.isOwner && tier !== 'flat'"
          type="button"
          class="drift-btn"
          :class="{ 'is-on': layoutDirty && !hasLayout }"
          :disabled="!data.graph.value || scene?.isSimulating?.()"
          @click="saveLayout"
        >
          Save this layout
        </button>
      </div>
      <div class="pointer-events-auto hidden sm:block">
        <button type="button" class="drift-btn" @click="showLegend = !showLegend">Legend</button>
        <Transition name="drift-fade">
          <ul
            v-if="showLegend"
            class="drift-panel mt-2 grid grid-cols-2 gap-x-4 gap-y-1 rounded-2xl p-3 text-xs text-white/80"
          >
            <li v-for="t in legend" :key="t.value" class="flex items-center gap-2">
              <span
                class="inline-block h-2 w-2 rounded-full"
                :style="{ backgroundColor: typeColor(t.value) }"
              />
              {{ typeLabel(t.value) }} <span class="text-white/40">{{ t.count }}</span>
            </li>
            <li class="col-span-2 mt-1 border-t border-white/10 pt-1 text-white/50">
              <span class="text-[#7fa7ff]">mentions</span> ·
              <span class="text-[#5eead4]">relations</span> ·
              <span class="text-[#f5d90a]">maps</span>
            </li>
          </ul>
        </Transition>
      </div>
    </div>

    <!-- Status -->
    <Transition name="drift-fade">
      <div
        v-if="toast"
        class="drift-panel pointer-events-none absolute left-1/2 top-16 -translate-x-1/2 rounded-full px-4 py-1.5 text-sm text-white/90"
      >
        {{ toast }}
      </div>
    </Transition>
    <Transition name="drift-fade">
      <div
        v-if="data.loading.value && !data.graph.value"
        class="pointer-events-none absolute inset-0 flex items-center justify-center"
      >
        <p class="text-sm tracking-wide text-white/60">Gathering notes…</p>
      </div>
    </Transition>
    <div v-if="data.error.value" class="absolute inset-0 flex items-center justify-center p-6">
      <div class="drift-panel max-w-sm rounded-2xl p-5 text-center text-sm">
        <p class="text-white/85">{{ data.error.value }}</p>
        <button type="button" class="drift-btn mt-3" @click="loadGraph">Try again</button>
      </div>
    </div>
    <p
      v-if="sceneError"
      class="pointer-events-none absolute bottom-20 left-1/2 -translate-x-1/2 text-xs text-white/50"
    >
      {{ sceneError }}
    </p>
    <p
      v-if="data.graph.value && !drifting && !data.selected.value && !narrow"
      class="pointer-events-none absolute bottom-16 left-1/2 -translate-x-1/2 text-xs text-white/35"
    >
      drag to orbit · scroll to zoom · click a note · <kbd>/</kbd> search · <kbd>d</kbd> drift
    </p>
  </div>
</template>
