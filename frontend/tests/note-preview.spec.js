import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { defineComponent, h, nextTick } from 'vue'
import NotePreview from '@/components/NotePreview.vue'
import { usePreviewStore } from '@/stores/preview'
import { useNotesStore } from '@/stores/notes'
import { useNoteLinks } from '@/composables/useNoteLinks'

const NOTE = {
  path: 'knowledge/Alice Example.md',
  title: 'Alice Example',
  heading: 'Alice Example',
  type: 'person',
  summary_short: 'The narrator’s sister.',
  maps: ['People'],
}

/** A page with one note link, wired like the real views (v-on="handlers"), plus the card. */
const Page = defineComponent({
  setup() {
    const { handlers } = useNoteLinks()
    return () =>
      h('div', [
        h('main', { 'data-page': '' }, [
          h('p', { ...listeners(handlers) }, [
            h(
              'a',
              { href: '/notes/knowledge/Alice%20Example.md', 'data-note': NOTE.path },
              'Alice'
            ),
          ]),
        ]),
        h(NotePreview),
      ])
  },
})

function listeners(handlers) {
  const out = {}
  for (const [name, fn] of Object.entries(handlers)) {
    out['on' + name[0].toUpperCase() + name.slice(1)] = fn
  }
  return out
}

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'home', component: { template: '<div />' } },
      { path: '/maps/:name', name: 'map', component: { template: '<div />' } },
      { path: '/notes/:path(.*)', name: 'note', component: { template: '<div />' } },
    ],
  })
}

describe('NotePreview', () => {
  let router
  let wrapper
  let preview

  beforeEach(async () => {
    vi.useFakeTimers()
    setActivePinia(createPinia())
    useNotesStore().fetch = vi.fn(async () => NOTE)
    window.matchMedia = vi.fn(() => ({ matches: false })) // a pointer device: hover previews on
    router = makeRouter()
    router.push('/')
    await router.isReady()
    wrapper = mount(Page, { global: { plugins: [router] }, attachTo: document.body })
    preview = usePreviewStore()
  })
  afterEach(() => {
    wrapper.unmount()
    vi.useRealTimers()
  })

  async function hoverLink() {
    await wrapper.find('a[data-note]').trigger('mouseover')
    vi.advanceTimersByTime(400) // past the hover delay
    await flushPromises()
    expect(preview.path).toBe(NOTE.path)
    expect(document.querySelector('[data-preview-card]')).not.toBeNull()
  }

  it('hides the card once the pointer leaves the link and does not reach the card', async () => {
    await hoverLink()
    await wrapper.find('a[data-note]').trigger('mouseout', { relatedTarget: document.body })
    expect(preview.path).toBe(NOTE.path) // grace period
    vi.advanceTimersByTime(1000)
    await nextTick()
    expect(preview.path).toBeNull()
    expect(document.querySelector('[data-preview-card]')).toBeNull()
  })

  it('keeps the card while the pointer is on it and hides it when the pointer leaves', async () => {
    await hoverLink()
    await wrapper.find('a[data-note]').trigger('mouseout', { relatedTarget: document.body })
    const card = document.querySelector('[data-preview-card]')
    card.dispatchEvent(new MouseEvent('mouseenter'))
    vi.advanceTimersByTime(1000)
    expect(preview.path).toBe(NOTE.path)
    card.dispatchEvent(new MouseEvent('mouseleave'))
    expect(preview.path).toBeNull()
  })

  it('hides the card when the page scrolls', async () => {
    await hoverLink()
    document.querySelector('[data-page]').dispatchEvent(new Event('scroll', { bubbles: false }))
    expect(preview.path).toBeNull()
  })

  it('hides the card when the route changes', async () => {
    await hoverLink()
    await router.push({ name: 'note', params: { path: 'knowledge/Bob Example.md' } })
    await nextTick()
    expect(preview.path).toBeNull()
  })
})
