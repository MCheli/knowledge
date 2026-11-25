import { describe, expect, it, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import {
  addMonths,
  buildMonthGrid,
  filterLines,
  formatBytes,
  monthOf,
  roomColours,
} from '@/lib/raw'
import { routes, installGuards } from '@/router'
import { useAuthStore } from '@/stores/auth'
import AppShell from '@/components/AppShell.vue'

// Made-up transcript lines; the real ones are never read by tests.
const LINES = [
  { time: '06:58:03', room: 'Bedroom', text: 'Alarm snoozed again.', line: 4 },
  { time: '07:02:11', room: 'Kitchen', text: 'Good morning, the kettle is on.', line: 2 },
  { time: '07:05:40', room: 'Kitchen', text: 'Who wants toast?', line: 3 },
  { time: '12:30:00', room: 'Office', text: 'Lunch in ten minutes.', line: 5 },
]

describe('raw helpers', () => {
  it('formats sizes', () => {
    expect(formatBytes(null)).toBe('')
    expect(formatBytes(512)).toBe('512 B')
    expect(formatBytes(1536)).toBe('1.5 KB')
    expect(formatBytes(50 * 1024 * 1024)).toBe('50 MB')
  })

  it('builds a Sunday-first month grid with shaded transcript days', () => {
    const days = [
      { date: '2026-11-20', size: 100 },
      { date: '2026-11-21', size: 4000 },
      { date: '2026-10-01', size: 10 },
    ]
    const weeks = buildMonthGrid(2026, 10, days) // November 2026 starts on a Sunday
    expect(weeks.every((w) => w.length === 7)).toBe(true)
    expect(weeks[0][0].date).toBe('2026-11-01')
    const cells = weeks.flat().filter(Boolean)
    expect(cells).toHaveLength(30)
    const byDate = Object.fromEntries(cells.map((c) => [c.date, c]))
    expect(byDate['2026-11-20'].has).toBe(true)
    expect(byDate['2026-11-21'].level).toBeGreaterThan(byDate['2026-11-20'].level)
    expect(byDate['2026-11-02'].has).toBe(false)
    expect(byDate['2026-11-02'].level).toBe(0)
    // February 2026 starts on a Sunday too and has 28 days: four full weeks.
    expect(buildMonthGrid(2026, 1)).toHaveLength(4)
  })

  it('steps months across years', () => {
    expect(monthOf('2026-01-15')).toEqual({ year: 2026, month: 0 })
    expect(addMonths({ year: 2026, month: 0 }, -1)).toEqual({ year: 2025, month: 11 })
    expect(addMonths({ year: 2025, month: 11 }, 1)).toEqual({ year: 2026, month: 0 })
  })

  it('filters a day by room and by text', () => {
    expect(filterLines(LINES)).toHaveLength(4)
    expect(filterLines(LINES, { rooms: new Set(['Kitchen']) }).map((l) => l.line)).toEqual([2, 3])
    expect(filterLines(LINES, { text: 'KETTLE' }).map((l) => l.line)).toEqual([2])
    expect(filterLines(LINES, { rooms: new Set(['Office']), text: 'kettle' })).toEqual([])
    expect(filterLines(LINES, { text: 'office' }).map((l) => l.line)).toEqual([5])
  })

  it('gives each room of a day its own colour, the same whatever the order', () => {
    const rooms = ['Kitchen', 'Office', 'Bedroom', 'Living Room', 'Kitchen']
    const colours = roomColours(rooms)
    expect(colours.size).toBe(4)
    expect(new Set([...colours.values()].map((c) => c.chip)).size).toBe(4)
    expect(roomColours([...rooms].reverse()).get('Office')).toEqual(colours.get('Office'))
    expect(colours.get('Kitchen').dot).toMatch(/^bg-.*-500$/)
  })
})

vi.mock('@/api/auth', () => ({
  me: vi.fn(),
  config: vi.fn(),
  devLogin: vi.fn(),
  logout: vi.fn(),
}))

async function shellFor(user) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.user = user
  auth.initialized = true
  const router = createRouter({ history: createMemoryHistory(), routes })
  installGuards(router)
  await router.push('/')
  await router.isReady()
  const wrapper = mount(AppShell, {
    global: { plugins: [pinia, router] },
    slots: { default: '<p>page</p>' },
  })
  return { wrapper, router }
}

describe('the Raw files link', () => {
  beforeEach(() => vi.clearAllMocks())

  const owner = { role: 'owner', email: 'o@example.com', raw_enabled: true }

  it('sits at the bottom of the sidebar and in the phone More sheet for the owner', async () => {
    const { wrapper } = await shellFor(owner)
    expect(wrapper.findAll('aside [data-action="raw-files"]')).toHaveLength(1)
    // Not in the main nav or the bottom tab bar.
    expect(wrapper.find('aside nav').text()).not.toContain('Raw')
    expect(wrapper.find('[data-bar="bottom"]').text()).not.toContain('Raw')
    expect(wrapper.find('[data-sheet="more"]').exists()).toBe(false)
    await wrapper.find('[data-action="more-tab"]').trigger('click')
    expect(wrapper.find('[data-sheet="more"] [data-action="raw-files"]').exists()).toBe(true)
  })

  it.each([
    ['an editor', { role: 'editor', email: 'e@example.com', raw_enabled: false }],
    ['a viewer', { role: 'viewer', email: 'v@example.com', raw_enabled: false }],
    ['a viewer the server wrongly flags', { role: 'viewer', raw_enabled: true }],
    ['the owner without the raw mount', { role: 'owner', raw_enabled: false }],
  ])('is hidden from %s, and /raw redirects home', async (_label, user) => {
    const { wrapper, router } = await shellFor(user)
    await wrapper.find('[data-action="more-tab"]').trigger('click')
    expect(wrapper.find('[data-action="raw-files"]').exists()).toBe(false)
    for (const path of ['/raw', '/raw/file?path=notes/readme.txt', '/raw/transcripts/2026-11-20']) {
      await router.push(path)
      await flushPromises()
      expect(router.currentRoute.value.name).toBe('home')
    }
  })

  it('lets the owner open every raw route', async () => {
    const { router } = await shellFor(owner)
    for (const [path, name] of [
      ['/raw', 'raw'],
      ['/raw?path=notes/readme.txt', 'raw'],
      ['/raw/file?path=notes/readme.txt', 'raw'], // older links redirect
      ['/raw/transcripts', 'raw-transcripts'],
      ['/raw/transcripts/2026-11-20', 'raw-transcript-day'],
    ]) {
      await router.push(path)
      expect(router.currentRoute.value.name).toBe(name)
    }
  })
})
