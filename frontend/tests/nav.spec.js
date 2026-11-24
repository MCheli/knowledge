import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { routes } from '@/router'
import { useAuthStore } from '@/stores/auth'
import AppShell from '@/components/AppShell.vue'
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
  const wrapper = mount(AppShell, {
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

  it('lists Drift second in the phone bottom bar too, with the same label and icon', async () => {
    const { wrapper } = await mountShell()
    const bottom = wrapper.findAll('nav.fixed a')
    expect(labels(bottom)).toEqual(['Home', 'Drift', 'Search', 'Maps', 'Diary', 'Explore'])
    expect(bottom[1].attributes('href')).toBe('/drift')
    const sidebarIcon = wrapper.findAll('aside nav a')[1].find('svg path').attributes('d')
    expect(bottom[1].find('svg path').attributes('d')).toBe(sidebarIcon)
  })

  it('keeps Users desktop-only for the owner, after the shared items', async () => {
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
    expect(labels(wrapper.findAll('nav.fixed a'))).not.toContain('Users')
  })

  it('offers an Open Drift card near the top of the Home page', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const router = testRouter()
    await router.push('/')
    await router.isReady()
    const wrapper = mount(HomeView, { global: { plugins: [pinia, router] } })
    await flushPromises()
    const card = wrapper.find('[data-action="open-drift"]')
    expect(card.exists()).toBe(true)
    expect(card.attributes('href')).toBe('/drift')
    expect(card.text()).toContain('Open Drift')
    // It sits right under the search box, above the On this day / Maps sections.
    const order = wrapper.findAll('form, [data-action="open-drift"], section')
    expect(order[0].element.tagName).toBe('FORM')
    expect(order[1].attributes('data-action')).toBe('open-drift')
  })
})
