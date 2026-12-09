import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { mount } from '@vue/test-utils'
import {
  MIN_GAP_MS,
  RELOAD_GUARD_MS,
  claimReload,
  entryScript,
  fetchLiveBuild,
  hasUnsavedInput,
  isSafeToReload,
  useUpdateCheck,
} from '@/lib/updateCheck'

// A deploy reaches the installed web app: compare the live entry script with the loaded one,
// reload when nothing is in progress, else show the banner. Never loop, never guess.
const html = (src) =>
  `<!doctype html><html><head><script src="/theme-init.js?v=1"></script>` +
  `<script type="module" crossorigin src="${src}"></script></head><body></body></html>`

function response(
  body,
  { status = 200, type = 'text/html; charset=utf-8', redirected = false } = {}
) {
  return {
    status,
    redirected,
    headers: { get: (k) => (k.toLowerCase() === 'content-type' ? type : null) },
    text: async () => body,
  }
}

function memoryStorage() {
  const data = new Map()
  return { getItem: (k) => data.get(k) ?? null, setItem: (k, v) => data.set(k, String(v)) }
}

describe('entryScript', () => {
  it('reads the hashed module script, not the theme script', () => {
    const doc = new DOMParser().parseFromString(html('/assets/index-NEW.js'), 'text/html')
    expect(entryScript(doc)).toBe('/assets/index-NEW.js')
  })

  it('is null for a page without a build marker (e.g. a sign-in page or an error)', () => {
    const doc = new DOMParser().parseFromString('<html><body>Sign in</body></html>', 'text/html')
    expect(entryScript(doc)).toBeNull()
  })
})

describe('fetchLiveBuild', () => {
  it('returns the live entry script', async () => {
    const fetchImpl = vi.fn(async () => response(html('/assets/index-NEW.js')))
    expect(await fetchLiveBuild(fetchImpl)).toBe('/assets/index-NEW.js')
    expect(fetchImpl).toHaveBeenCalledWith('/', expect.objectContaining({ cache: 'no-store' }))
  })

  it.each([
    ['a network error', async () => Promise.reject(new TypeError('offline'))],
    ['a 502', async () => response(html('/assets/index-NEW.js'), { status: 502 })],
    ['a redirect to sign-in', async () => response(html('/assets/x.js'), { redirected: true })],
    ['JSON', async () => response('{}', { type: 'application/json' })],
    ['HTML without a marker', async () => response('<html><body>hi</body></html>')],
  ])('returns null for %s', async (_name, fetchImpl) => {
    expect(await fetchLiveBuild(fetchImpl)).toBeNull()
  })
})

describe('isSafeToReload', () => {
  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('is safe on a plain page', () => {
    document.body.innerHTML = '<main><p>Note</p></main>'
    expect(isSafeToReload(document)).toBe(true)
  })

  it('is not safe while a text field has focus', () => {
    document.body.innerHTML = '<input type="search" />'
    document.querySelector('input').focus()
    expect(isSafeToReload(document)).toBe(false)
  })

  it('is not safe with typed text that is not saved', () => {
    document.body.innerHTML = '<textarea></textarea>'
    document.querySelector('textarea').value = 'half a sentence'
    expect(hasUnsavedInput(document)).toBe(true)
    expect(isSafeToReload(document)).toBe(false)
  })

  it('ignores filters, checkboxes and search boxes that are not focused', () => {
    document.body.innerHTML =
      '<input type="search" /><input type="checkbox" /><input type="date" /><input value="x" />'
    document.querySelector('[type=search]').value = 'alice'
    document.querySelector('[type=checkbox]').checked = true
    document.querySelector('[type=date]').value = '2026-12-01'
    expect(isSafeToReload(document)).toBe(true)
  })

  it.each([
    ['a sheet', '<div data-sheet="more"></div>'],
    ['a dialog', '<div role="dialog"></div>'],
    ['a modal', '<div aria-modal="true"></div>'],
    ['the editor', '<div class="cm-editor"></div>'],
  ])('is not safe with %s open', (_name, markup) => {
    document.body.innerHTML = markup
    expect(isSafeToReload(document)).toBe(false)
  })

  it('is not safe while printing', () => {
    expect(isSafeToReload(document, { printing: true })).toBe(false)
  })
})

describe('claimReload', () => {
  it('allows one reload per build per minute', () => {
    const storage = memoryStorage()
    expect(claimReload('/assets/a.js', storage, 1000)).toBe(true)
    expect(claimReload('/assets/a.js', storage, 1000 + RELOAD_GUARD_MS - 1)).toBe(false)
    expect(claimReload('/assets/b.js', storage, 2000)).toBe(true)
    expect(claimReload('/assets/b.js', storage, 2000 + RELOAD_GUARD_MS)).toBe(true)
  })

  it('refuses without working storage, so it can never loop', () => {
    expect(claimReload('/assets/a.js', null)).toBe(false)
    const full = {
      getItem: () => null,
      setItem: () => {
        throw new Error('quota')
      },
    }
    expect(claimReload('/assets/a.js', full)).toBe(false)
  })
})

describe('useUpdateCheck', () => {
  let reload
  let win
  let liveSrc

  function setup(fetchImpl = async () => response(html(liveSrc))) {
    let api
    const Comp = defineComponent({
      setup() {
        api = useUpdateCheck({ win, doc: document, fetchImpl })
        return () => h('div')
      },
    })
    const wrapper = mount(Comp, { attachTo: document.body })
    return { api, wrapper }
  }

  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
    document.head.innerHTML = '<script type="module" src="/assets/index-OLD.js"></script>'
    document.body.innerHTML = ''
    reload = vi.fn()
    const target = new EventTarget()
    win = {
      location: { reload },
      sessionStorage: memoryStorage(),
      addEventListener: target.addEventListener.bind(target),
      removeEventListener: target.removeEventListener.bind(target),
      dispatchEvent: target.dispatchEvent.bind(target),
      setInterval,
      clearInterval,
    }
    liveSrc = '/assets/index-OLD.js'
  })

  afterEach(() => {
    vi.useRealTimers()
    document.head.innerHTML = ''
  })

  it('does nothing while the live build is the loaded one', async () => {
    const { api, wrapper } = setup()
    await api.check()
    expect(reload).not.toHaveBeenCalled()
    expect(api.updateReady.value).toBe(false)
    wrapper.unmount()
  })

  it('reloads at once on a new build when nothing is in progress', async () => {
    liveSrc = '/assets/index-NEW.js'
    const { api, wrapper } = setup()
    await api.check()
    expect(reload).toHaveBeenCalledTimes(1)
    wrapper.unmount()
  })

  it('shows the banner while something is in progress, then reloads when it is safe', async () => {
    liveSrc = '/assets/index-NEW.js'
    const { api, wrapper } = setup()
    const field = document.createElement('textarea')
    document.body.append(field)
    field.value = 'unsaved'
    await api.check()
    expect(reload).not.toHaveBeenCalled()
    expect(api.updateReady.value).toBe(true)

    field.remove() // saved and closed
    await api.check() // the next time the app is opened
    expect(reload).toHaveBeenCalledTimes(1)
    wrapper.unmount()
  })

  it('checks at most once per 30 s', async () => {
    const fetchImpl = vi.fn(async () => response(html('/assets/index-OLD.js')))
    const { api, wrapper } = setup(fetchImpl)
    await api.check()
    await api.check()
    expect(fetchImpl).toHaveBeenCalledTimes(1)
    vi.advanceTimersByTime(MIN_GAP_MS)
    await api.check()
    expect(fetchImpl).toHaveBeenCalledTimes(2)
    wrapper.unmount()
  })

  it.each([
    ['becomes visible', () => document.dispatchEvent(new Event('visibilitychange'))],
    ['is shown from the back-forward cache', () => win.dispatchEvent(new Event('pageshow'))],
    ['gets focus', () => win.dispatchEvent(new Event('focus'))],
  ])('checks when the app %s', async (_name, fire) => {
    liveSrc = '/assets/index-NEW.js'
    const { wrapper } = setup()
    fire()
    await vi.waitFor(() => expect(reload).toHaveBeenCalledTimes(1))
    wrapper.unmount()
  })

  it('stops listening when unmounted', async () => {
    liveSrc = '/assets/index-NEW.js'
    const fetchImpl = vi.fn(async () => response(html(liveSrc)))
    setup(fetchImpl).wrapper.unmount()
    document.dispatchEvent(new Event('visibilitychange'))
    win.dispatchEvent(new Event('focus'))
    expect(fetchImpl).not.toHaveBeenCalled()
  })

  it('does not reload twice for the same build within a minute', async () => {
    liveSrc = '/assets/index-NEW.js'
    win.sessionStorage.setItem(
      'knowledge-update-reload',
      JSON.stringify({ build: liveSrc, at: Date.now() })
    )
    const { api, wrapper } = setup()
    await api.check()
    expect(reload).not.toHaveBeenCalled()
    expect(api.updateReady.value).toBe(true)
    wrapper.unmount()
  })
})
