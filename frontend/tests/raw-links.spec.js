import { describe, expect, it, vi, beforeEach } from 'vitest'
import { defineComponent, h } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { rawLink, rawShareUrl } from '@/lib/raw'
import { googleLoginUrl, safeNext } from '@/lib/login'
import { routes, installGuards } from '@/router'
import { useAuthStore } from '@/stores/auth'
import * as rawApi from '@/api/raw'

// Made-up folder and file names only; the real raw files are never read by tests.
const FOLDER = 'one-off'
const NAME = '2026-11-24 tea & toast #2+jam.md'
const FILE = `${FOLDER}/${NAME}`
// vue-router writes a space as + and a literal + as %2B, and reads + and %20 alike.
const ENCODED = '/raw?path=one-off/2026-11-24+tea+%26+toast+%232%2Bjam.md'

vi.mock('@/api/auth', () => ({ me: vi.fn(), config: vi.fn(), devLogin: vi.fn(), logout: vi.fn() }))
vi.mock(import('@/api/raw'), async (importOriginal) => ({
  ...(await importOriginal()),
  list: vi.fn(),
  file: vi.fn(),
  search: vi.fn(),
}))

const crumbs = (path) => [
  { name: 'Raw', path: '' },
  ...path.split('/').map((name, i, parts) => ({ name, path: parts.slice(0, i + 1).join('/') })),
]

function fakeList(path) {
  if (path === FILE) {
    return {
      kind: 'file',
      path: FILE,
      name: NAME,
      breadcrumbs: crumbs(FILE),
      size: 42,
      modified: '2026-11-24T12:00:00+00:00',
      text: true,
      too_large: false,
      content: 'The teapot wore a walrus cosy.',
    }
  }
  if (path === FOLDER || path === '') {
    const entries =
      path === FOLDER
        ? [
            {
              name: NAME,
              path: FILE,
              kind: 'file',
              size: 42,
              modified: '2026-11-24T12:00:00+00:00',
            },
          ]
        : [
            {
              name: FOLDER,
              path: FOLDER,
              kind: 'dir',
              size: null,
              modified: '2026-11-24T12:00:00+00:00',
            },
          ]
    return {
      kind: 'dir',
      path,
      breadcrumbs: crumbs(path || 'x').slice(0, path ? undefined : 1),
      entries,
      has_transcripts: false,
    }
  }
  throw Object.assign(new Error('nf'), { response: { status: 404 } })
}

const App = defineComponent({ render: () => h(RouterView) })
const owner = { role: 'owner', email: 'o@example.com', raw_enabled: true }

async function routerAt(url, user = owner) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.user = user
  auth.initialized = true
  const router = createRouter({ history: createMemoryHistory(), routes })
  installGuards(router)
  await router.push(url)
  await router.isReady()
  return { pinia, router }
}

async function appAt(url, user = owner) {
  const { pinia, router } = await routerAt(url, user)
  const wrapper = mount(App, { global: { plugins: [pinia, router] } })
  await flushPromises()
  return { wrapper, router }
}

beforeEach(() => {
  vi.clearAllMocks()
  rawApi.list.mockImplementation(async (path = '') => ({ data: fakeList(path) }))
})

describe('raw links', () => {
  it('encodes files and folders as /raw?path= and decodes them back', () => {
    const router = createRouter({ history: createMemoryHistory(), routes })
    expect(router.resolve(rawLink(FILE)).fullPath).toBe(ENCODED)
    expect(router.resolve(ENCODED).query.path).toBe(FILE)
    expect(router.resolve(rawLink(FOLDER)).fullPath).toBe('/raw?path=one-off')
    expect(router.resolve(rawLink('')).fullPath).toBe('/raw')
    expect(rawShareUrl(router, FILE, 'https://knowledge.example')).toBe(
      `https://knowledge.example${ENCODED}`
    )
    // A hand-typed link with plain %20 spaces works too.
    expect(router.resolve('/raw?path=one-off/a%20b.md').query.path).toBe('one-off/a b.md')
  })

  it('updates the URL to the file when a file is opened from its folder', async () => {
    const { wrapper, router } = await appAt('/raw?path=one-off')
    expect(wrapper.find('[data-test="raw-entries"]').text()).toContain(NAME)
    await wrapper.find('[data-test="raw-entries"] button').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe(ENCODED)
    expect(rawApi.list).toHaveBeenLastCalledWith(FILE)
    expect(wrapper.find('[data-test="raw-content"]').text()).toContain('walrus')
  })

  it('opens a file link on a cold load, with its folder in the breadcrumbs', async () => {
    const { wrapper } = await appAt(ENCODED)
    expect(rawApi.list).toHaveBeenCalledWith(FILE)
    expect(wrapper.find('[data-test="raw-content"]').text()).toContain('walrus')
    expect(wrapper.find('[data-test="raw-entries"]').exists()).toBe(false)
    const folder = wrapper.find('nav[aria-label="Breadcrumbs"] a[href="/raw?path=one-off"]')
    expect(folder.exists()).toBe(true)
    expect(wrapper.find('span[aria-current="page"]').text()).toBe(NAME)
  })

  it('opens a hand-made %20 link to a file (the case that used to show not found)', async () => {
    const { wrapper } = await appAt(
      '/raw?path=one-off/2026-11-24%20tea%20%26%20toast%20%232%2Bjam.md'
    )
    expect(wrapper.text()).not.toContain('Not found')
    expect(wrapper.find('[data-test="raw-content"]').exists()).toBe(true)
  })

  it('follows back and forward between the folder and the file', async () => {
    const { wrapper, router } = await appAt('/raw?path=one-off')
    await router.push(rawLink(FILE))
    await flushPromises()
    expect(wrapper.find('[data-test="raw-content"]').exists()).toBe(true)
    router.back()
    await new Promise((r) => setTimeout(r, 0))
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/raw?path=one-off')
    expect(wrapper.find('[data-test="raw-entries"]').exists()).toBe(true)
    router.forward()
    await new Promise((r) => setTimeout(r, 0))
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe(ENCODED)
    expect(wrapper.find('[data-test="raw-content"]').text()).toContain('walrus')
  })

  it('sends old /raw/file links to the same view', async () => {
    const { wrapper, router } = await appAt(
      '/raw/file?path=one-off/2026-11-24%20tea%20%26%20toast%20%232%2Bjam.md'
    )
    expect(router.currentRoute.value.fullPath).toBe(ENCODED)
    expect(wrapper.find('[data-test="raw-content"]').exists()).toBe(true)
  })

  it('copies the shareable link of the open file', async () => {
    const writeText = vi.fn().mockResolvedValue()
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
    const { wrapper } = await appAt(ENCODED)
    await wrapper.find('[data-action="copy-link"]').trigger('click')
    await flushPromises()
    expect(writeText).toHaveBeenCalledWith(`${window.location.origin}${ENCODED}`)
    expect(wrapper.find('[data-action="copy-link"]').text()).toBe('Link copied')
  })

  it('keeps the file link through the login redirect', async () => {
    const { router } = await routerAt(ENCODED, null)
    expect(router.currentRoute.value.name).toBe('login')
    const next = router.currentRoute.value.query.next
    expect(next).toBe(ENCODED)
    // The Google round trip carries it encoded and the backend redirects back to it.
    const carried = new URL(googleLoginUrl(next), 'https://knowledge.example').searchParams
    expect(safeNext(carried.get('next'))).toBe(ENCODED)
    expect(router.resolve(carried.get('next')).query.path).toBe(FILE)
    expect(rawApi.list).not.toHaveBeenCalled()
  })

  it('sends a non-owner away from a file link without asking for it', async () => {
    const { router } = await routerAt(ENCODED, { role: 'viewer', raw_enabled: false })
    expect(router.currentRoute.value.name).toBe('home')
    expect(rawApi.list).not.toHaveBeenCalled()
  })
})
