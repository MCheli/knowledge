import { describe, expect, it } from 'vitest'
import {
  createPrivacySwitch,
  parseFragment,
  privacyFromMessage,
  visibleFromMessage,
  resolveAmbientSession,
  STORAGE_KEY,
  stripKey,
} from '@/lib/drift/ambientKey'

const KEY = 'kn_abcdefghijklmnop1234'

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

describe('fragment parsing', () => {
  it('reads the key and privacy flag from the fragment', () => {
    expect(parseFragment(`#key=${KEY}&privacy=1`)).toEqual({
      key: KEY,
      privacy: true,
      hasPrivacyParam: true,
      mode: null,
    })
    expect(parseFragment(`key=${KEY}`)).toEqual({
      key: KEY,
      privacy: false,
      hasPrivacyParam: false,
      mode: null,
    })
    expect(parseFragment(`#privacy=true`)).toEqual({
      key: null,
      privacy: true,
      hasPrivacyParam: true,
      mode: null,
    })
    expect(parseFragment('')).toEqual({
      key: null,
      privacy: false,
      hasPrivacyParam: false,
      mode: null,
    })
  })

  it('reads the flight mode next to the key and privacy params', () => {
    expect(parseFragment(`#key=${KEY}&privacy=1&mode=wander`)).toMatchObject({
      key: KEY,
      privacy: true,
      mode: 'wander',
    })
    expect(parseFragment('#mode=Hub-Hop').mode).toBe('hubhop')
    expect(parseFragment('#mode=still').mode).toBe('still')
    expect(parseFragment('#mode=warp-speed').mode).toBeNull()
    expect(parseFragment('#mode=').mode).toBeNull()
    // The mode survives the key being stripped from the address bar.
    expect(stripKey(`#key=${KEY}&mode=orbit`)).toBe('#mode=orbit')
  })

  it('rejects things that are not kn_ keys', () => {
    expect(parseFragment('#key=tsk_other').key).toBeNull()
    expect(parseFragment('#key=kn_short').key).toBeNull()
    expect(parseFragment('#key=<script>').key).toBeNull()
  })

  it('strips the key but keeps the other parameters', () => {
    expect(stripKey(`#key=${KEY}&privacy=1`)).toBe('#privacy=1')
    expect(stripKey(`#key=${KEY}`)).toBe('')
    expect(stripKey('#privacy=0')).toBe('#privacy=0')
  })
})

describe('resolveAmbientSession', () => {
  it('stores a fragment key and asks for the address bar to be cleaned', () => {
    const storage = memoryStorage()
    const s = resolveAmbientSession(`#key=${KEY}&privacy=1`, storage)
    expect(s).toEqual({ key: KEY, privacy: true, mode: null, cleanedHash: '#privacy=1' })
    expect(resolveAmbientSession(`#key=${KEY}&mode=comet`, storage)).toMatchObject({
      mode: 'comet',
      cleanedHash: '#mode=comet',
    })
    expect(storage.data[STORAGE_KEY]).toBe(KEY)
  })

  it('falls back to the stored key after a reload without a fragment', () => {
    const storage = memoryStorage({ [STORAGE_KEY]: KEY })
    expect(resolveAmbientSession('', storage)).toEqual({
      key: KEY,
      privacy: false,
      mode: null,
      cleanedHash: null,
    })
    expect(resolveAmbientSession('#privacy=1', storage).privacy).toBe(true)
  })

  it('survives a missing or throwing storage', () => {
    expect(resolveAmbientSession(`#key=${KEY}`, null).key).toBe(KEY)
    const broken = {
      getItem: () => {
        throw new Error('nope')
      },
      setItem: () => {
        throw new Error('nope')
      },
    }
    expect(resolveAmbientSession(`#key=${KEY}`, broken).key).toBe(KEY)
    expect(resolveAmbientSession('', broken).key).toBeNull()
  })
})

describe('privacy switch', () => {
  it('interprets postMessage payloads', () => {
    expect(privacyFromMessage({ type: 'privacy', value: true })).toBe(true)
    expect(privacyFromMessage({ type: 'privacy', value: 'false' })).toBe(false)
    expect(privacyFromMessage({ type: 'privacy', value: 1 })).toBe(true)
    expect(privacyFromMessage({ type: 'other', value: true })).toBeNull()
    expect(privacyFromMessage('privacy')).toBeNull()
    expect(privacyFromMessage(null)).toBeNull()
    expect(visibleFromMessage({ type: 'visible', value: false })).toBe(false)
    expect(visibleFromMessage({ type: 'visible', value: true })).toBe(true)
    expect(visibleFromMessage({ type: 'privacy', value: true })).toBeNull()
  })

  it('switches live and notifies subscribers once per change', () => {
    const sw = createPrivacySwitch(false)
    const seen = []
    sw.subscribe((v) => seen.push(v))
    expect(sw.handleMessage({ data: { type: 'privacy', value: true } })).toBe(true)
    expect(sw.handleMessage({ data: { type: 'privacy', value: true } })).toBe(true)
    expect(sw.handleMessage({ data: { type: 'tick' } })).toBeNull()
    expect(sw.handleMessage({ data: { type: 'privacy', value: false } })).toBe(false)
    expect(sw.value).toBe(false)
    expect(seen).toEqual([true, false])
  })
})
