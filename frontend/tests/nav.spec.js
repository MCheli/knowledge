import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { routes } from '@/router'
import { useAuthStore } from '@/stores/auth'
import { Shell } from './helpers/shell'
import HomeView from '@/views/HomeView.vue'

vi.mock('@/api/notes', () => ({
  onThisDay: async () => ({ data: { days: [] } }),
  recent: async () => ({ data: { items: [] } }),
  listMaps: async () => ({ data: { maps: [] } }),
  search: async () => ({ data: { results: [] } }),
}))

// The real routes (paths, names, meta) with the views stubbed out: navigation without the pages.
const Stub = defineComponent({ render: () => h('div') })
function testRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: routes.map((r) => (r.redirect ? r : { ...r, component: Stub })),
  })
}

async function mountShell({ role = 'viewer' } = {}) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.initialized = true
  auth.user = { email: 'someone@example.com', role }
  const router = testRouter()
  await router.push('/')
  await router.isReady()
  const wrapper = mount(Shell, {
    global: { plugins: [pinia, router] },
    slots: { default: '<p>page</p>' },
  })
  return { wrapper, router }
}

const labels = (links) => links.map((a) => a.text().trim())

describe('main navigation', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('lists Drift second, right after Home, in the desktop sidebar', async () => {
    const { wrapper } = await mountShell()
    const links = wrapper.findAll('aside nav a')
    expect(labels(links)).toEqual(['Home', 'Drift', 'Search', 'Maps', 'Diary', 'Explore'])
    expect(links[1].attributes('href')).toBe('/drift')
    expect(links[1].find('svg path').exists()).toBe(true) // it has an icon like the others
  })

  it('keeps four tabs and More in the phone bottom bar, Drift second with the same icon', async () => {
    const { wrapper } = await mountShell()
    const bottom = wrapper.findAll('[data-bar="bottom"] a')
    expect(labels(bottom)).toEqual(['Home', 'Drift', 'Search', 'Diary'])
    expect(wrapper.find('[data-bar="bottom"] [data-action="more-tab"]').text()).toBe('More')
    expect(bottom[1].attributes('href')).toBe('/drift')
    const sidebarIcon = wrapper.findAll('aside nav a')[1].find('svg path').attributes('d')
    expect(bottom[1].find('svg path').attributes('d')).toBe(sidebarIcon)
  })

  it('puts the other sections, theme and account in the More sheet for a viewer', async () => {
    const { wrapper, router } = await mountShell()
    expect(wrapper.find('[data-sheet="more"]').exists()).toBe(false)
    await wrapper.find('[data-action="more-tab"]').trigger('click')
    const sheet = wrapper.find('[data-sheet="more"]')
    expect(labels(sheet.findAll('nav a'))).toEqual(['Maps', 'Explore', 'Request edit access'])
    expect(sheet.find('[data-action="theme-toggle"]').exists()).toBe(true)
    expect(sheet.text()).toContain('someone@example.com')
    expect(sheet.find('[data-action="sign-out"]').exists()).toBe(true)
    // Owner-only places stay hidden.
    expect(sheet.text()).not.toContain('Users')
    expect(sheet.find('[data-action="raw-files"]').exists()).toBe(false)
    // Following a link closes the sheet.
    await router.push('/explore')
    await flushPromises()
    expect(wrapper.find('[data-sheet="more"]').exists()).toBe(false)
  })

  it('keeps Users after the shared items for the owner: sidebar, and More on a phone', async () => {
    const { wrapper } = await mountShell({ role: 'owner' })
    expect(labels(wrapper.findAll('aside nav a'))).toEqual([
      'Home',
      'Drift',
      'Search',
      'Maps',
      'Diary',
      'Explore',
      'Users',
    ])
    expect(labels(wrapper.findAll('[data-bar="bottom"] a'))).not.toContain('Users')
    await wrapper.find('[data-action="more-tab"]').trigger('click')
    expect(labels(wrapper.findAll('[data-sheet="more"] nav a'))).toEqual([
      'Maps',
      'Explore',
      'Users',
    ])
  })

  it('shows the demo banner and no Users section in the public demo', async () => {
    const { wrapper } = await mountShell({ role: 'owner' })
    expect(wrapper.find('[data-testid="demo-banner"]').exists()).toBe(false)
    useAuthStore().user = { email: 'claudius@knowledge.dev', role: 'owner', demo_mode: true }
    await flushPromises()
    expect(wrapper.find('[data-testid="demo-banner"]').exists()).toBe(true)
    expect(labels(wrapper.findAll('aside nav a'))).not.toContain('Users')
  })

  it('shows New note as an icon in the phone top bar and in More for an editor', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const auth = useAuthStore()
    auth.initialized = true
    auth.user = { email: 'e@example.com', role: 'editor', can_edit: true, editor_enabled: true }
    const router = testRouter()
    await router.push('/')
    await router.isReady()
    const wrapper = mount(Shell, {
      global: { plugins: [pinia, router] },
      slots: { default: '<p>page</p>' },
    })
    const top = wrapper.find('[data-bar="top"] [data-action="new-note"]')
    expect(top.attributes('aria-label')).toBe('New note')
    expect(top.text()).toBe('')
    expect(wrapper.find('[data-bar="top"]').text()).not.toMatch(/Light|Dark/)
    await wrapper.find('[data-action="more-tab"]').trigger('click')
    expect(wrapper.find('[data-sheet="more"] [data-action="more-new-note"]').exists()).toBe(true)
    expect(wrapper.find('[data-sheet="more"]').text()).not.toContain('Request edit access')
  })

  it('puts Recently changed first on the Home page, with no Open Drift card', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const router = testRouter()
    await router.push('/')
    await router.isReady()
    const wrapper = mount(HomeView, { global: { plugins: [pinia, router] } })
    await flushPromises()
    // Drift lives in the navigation now, not on the Home page.
    expect(wrapper.find('[data-action="open-drift"]').exists()).toBe(false)
    expect(wrapper.find('a[href="/drift"]').exists()).toBe(false)
    // Right under the search box, above the Maps section.
    const order = wrapper.findAll('form, section')
    expect(order[0].element.tagName).toBe('FORM')
    expect(labels(wrapper.findAll('section h2'))).toEqual(['Recently changed', 'Maps'])
  })
})
