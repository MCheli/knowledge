/**
 * The ambient kiosk authenticates with an API key carried in the URL fragment:
 *
 *   /ambient#key=kn_...&privacy=1&mode=orbit
 *
 * The fragment never leaves the browser, so the key stays out of server logs. The page reads it
 * once, keeps it in sessionStorage (survives a reload of the kiosk tab) and strips it from the
 * address bar. Privacy mode hides the text preview cards; it can be set in the fragment and
 * switched live with window.postMessage({ type: 'privacy', value: true|false }). `mode` picks
 * the fly-through mode (see flight.js); unknown names are ignored.
 */
import { normalizeMode } from './flight'

export const STORAGE_KEY = 'knowledge-ambient-key'
const KEY_RE = /^kn_[A-Za-z0-9_-]{8,}$/

export function parseFragment(hash) {
  const raw = String(hash || '').replace(/^#/, '')
  const params = new URLSearchParams(raw)
  const key = params.get('key')
  const privacyRaw = params.get('privacy')
  return {
    key: key && KEY_RE.test(key) ? key : null,
    privacy: privacyRaw != null && ['1', 'true', 'yes', 'on'].includes(privacyRaw.toLowerCase()),
    hasPrivacyParam: privacyRaw != null,
    mode: normalizeMode(params.get('mode')),
  }
}

/** The fragment with the key removed and everything else kept. */
export function stripKey(hash) {
  const raw = String(hash || '').replace(/^#/, '')
  const params = new URLSearchParams(raw)
  params.delete('key')
  const rest = params.toString()
  return rest ? `#${rest}` : ''
}

/**
 * Resolve the session: a key in the fragment wins and is stored; otherwise the stored key is
 * reused. Returns { key, privacy, mode, cleanedHash } where cleanedHash is what the address bar should
 * show (null when nothing needs changing).
 */
export function resolveAmbientSession(hash, storage) {
  const parsed = parseFragment(hash)
  let key = parsed.key
  if (key) {
    try {
      storage?.setItem(STORAGE_KEY, key)
    } catch {
      /* storage unavailable: the key still works for this page load */
    }
  } else {
    try {
      const stored = storage?.getItem(STORAGE_KEY)
      key = stored && KEY_RE.test(stored) ? stored : null
    } catch {
      key = null
    }
  }
  return {
    key,
    privacy: parsed.privacy,
    mode: parsed.mode,
    cleanedHash: parsed.key ? stripKey(hash) : null,
  }
}

/** Interpret a postMessage payload; null when it is not a privacy switch. */
export const privacyFromMessage = (data) => flagFromMessage(data, 'privacy')

/** The embedding page saying whether the frame is on screen; null when it is not that message. */
export const visibleFromMessage = (data) => flagFromMessage(data, 'visible')

function flagFromMessage(data, type) {
  if (!data || typeof data !== 'object' || data.type !== type) return null
  const v = data.value
  if (typeof v === 'boolean') return v
  if (typeof v === 'string') return ['1', 'true', 'yes', 'on'].includes(v.toLowerCase())
  if (typeof v === 'number') return v !== 0
  return null
}

/** Small observable for the privacy flag; `handleMessage` is bound to window 'message'. */
export function createPrivacySwitch(initial = false) {
  let value = !!initial
  const listeners = new Set()
  const set = (next) => {
    const v = !!next
    if (v === value) return
    value = v
    for (const fn of listeners) fn(v)
  }
  return {
    get value() {
      return value
    },
    set,
    subscribe(fn) {
      listeners.add(fn)
      return () => listeners.delete(fn)
    },
    handleMessage(event) {
      const v = privacyFromMessage(event?.data)
      if (v !== null) set(v)
      return v
    },
  }
}
