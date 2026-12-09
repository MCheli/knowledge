import { onBeforeUnmount, onMounted, ref } from 'vue'

/**
 * A Home Screen web app resumes where it left off instead of reloading, so a deploy can go
 * unseen for days. When the app comes back to the foreground (and every few minutes while it is
 * open), fetch / and compare its hashed entry script with the one this page loaded. On a new
 * build, reload at once if nothing is in progress; otherwise show a banner and reload at the next
 * safe moment. No service worker: the server sends the HTML with Cache-Control: no-cache.
 */

export const MIN_GAP_MS = 30_000
export const POLL_MS = 5 * 60_000
export const RELOAD_GUARD_MS = 60_000
const GUARD_KEY = 'knowledge-update-reload'

/** The build marker: the src of the hashed entry script, or null. */
export function entryScript(doc) {
  const el = doc.querySelector('script[type="module"][src*="/assets/"]')
  return el ? el.getAttribute('src') : null
}

/** The live build's entry script, or null when the answer can't be trusted. */
export async function fetchLiveBuild(fetchImpl = fetch) {
  try {
    const res = await fetchImpl('/', { cache: 'no-store', credentials: 'same-origin' })
    if (res.status !== 200 || res.redirected) return null
    if (!(res.headers.get('content-type') || '').includes('text/html')) return null
    return entryScript(new DOMParser().parseFromString(await res.text(), 'text/html'))
  } catch {
    return null // offline or mid-deploy: try again next time
  }
}

// Fields someone types into. Filters, dates, checkboxes and search boxes are cheap to redo.
const TEXT_TYPES = new Set(['text', 'email', 'url', 'tel', 'number', 'password'])
// Open sheets, dialogs, the palette, the note preview and the editor (CodeMirror).
const BUSY = '[data-sheet], [role="dialog"], [aria-modal="true"], dialog[open], .cm-editor'

export function hasUnsavedInput(doc) {
  for (const el of doc.querySelectorAll('input, textarea')) {
    if (el.tagName === 'INPUT' && !TEXT_TYPES.has(el.type)) continue
    if (el.value && el.value !== el.defaultValue) return true
  }
  return false
}

export function isSafeToReload(doc, { printing = false } = {}) {
  if (printing) return false
  const active = doc.activeElement
  if (active && (active.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(active.tagName))) {
    return false
  }
  return !doc.querySelector(BUSY) && !hasUnsavedInput(doc)
}

/**
 * Record a reload for this build, unless one was made in the last minute (the reloaded page still
 * ran the old build, e.g. a cache in between). No storage, no reload: a loop is worse than a banner.
 */
export function claimReload(build, storage, now = Date.now()) {
  try {
    const last = JSON.parse(storage.getItem(GUARD_KEY) || 'null')
    if (last && last.build === build && now - last.at < RELOAD_GUARD_MS) return false
    storage.setItem(GUARD_KEY, JSON.stringify({ build, at: now }))
    return true
  } catch {
    return false
  }
}

export function useUpdateCheck({ win = window, doc = document, fetchImpl } = {}) {
  const updateReady = ref(false)
  const loaded = entryScript(doc)
  let live = null
  let last = 0
  let timer = null
  let printing = false

  function storage() {
    try {
      return win.sessionStorage
    } catch {
      return null
    }
  }

  function reloadIfSafe() {
    if (!live || !isSafeToReload(doc, { printing }) || !claimReload(live, storage())) return false
    win.location.reload()
    return true
  }

  async function check() {
    if (!loaded || doc.visibilityState !== 'visible') return
    if (updateReady.value && reloadIfSafe()) return
    const now = Date.now()
    if (now - last < MIN_GAP_MS) return
    last = now
    const build = await fetchLiveBuild(fetchImpl)
    if (!build || build === loaded) return
    live = build
    if (!reloadIfSafe()) updateReady.value = true
  }

  const onPrint = () => (printing = true)
  const onPrinted = () => (printing = false)
  const events = [
    [doc, 'visibilitychange', check],
    [win, 'pageshow', check],
    [win, 'focus', check],
    [win, 'beforeprint', onPrint],
    [win, 'afterprint', onPrinted],
  ]
  onMounted(() => {
    for (const [target, name, fn] of events) target.addEventListener(name, fn)
    timer = win.setInterval(check, POLL_MS)
  })
  onBeforeUnmount(() => {
    for (const [target, name, fn] of events) target.removeEventListener(name, fn)
    win.clearInterval(timer)
  })
  return { updateReady, check, reload: () => win.location.reload() }
}
