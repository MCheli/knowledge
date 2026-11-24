import { describe, expect, it } from 'vitest'
import { defineComponent, h } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { installGuards, routes } from '@/router'
import { useAuthStore } from '@/stores/auth'
import { googleLoginUrl, safeNext } from '@/lib/login'
import LoginView from '@/views/LoginView.vue'

const Stub = defineComponent({ render: () => h('div') })

/** The real routes and guards with every view stubbed, plus a signed-out auth store. */
function setup() {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.initialized = true
  auth.user = null
  const router = createRouter({
    history: createMemoryHistory(),
    routes: routes.map((r) => (r.redirect || r.name === 'login' ? r : { ...r, component: Stub })),
  })
  installGuards(router)
  return { pinia, auth, router }
}

describe('the login return path', () => {
  it('sends a signed-out visit to /drift to the login page with next=/drift', async () => {
    const { router } = setup()
    await router.push('/drift')
    expect(router.currentRoute.value.name).toBe('login')
    expect(router.currentRoute.value.query.next).toBe('/drift')
  })

  it('lets a signed-in person straight into /drift, on any device', async () => {
    const { auth, router } = setup()
    auth.user = { email: 'viewer@example.com', role: 'viewer' }
    await router.push('/drift')
    expect(router.currentRoute.value.name).toBe('drift')
    expect(router.currentRoute.value.meta.bare).toBe(true) // full screen, no app shell
  })

  it('returns to the requested page after the dev login', async () => {
    const { pinia, auth, router } = setup()
    auth.loadConfig = async () => {
      auth.config = { google_configured: true, dev_login: true }
      return auth.config
    }
    auth.devLogin = async (email) => {
      auth.user = { email, role: 'owner' }
    }
    await router.push('/drift') // bounced to /login?next=/drift
    await router.isReady()
    const wrapper = mount(LoginView, { global: { plugins: [pinia, router] } })
    await flushPromises()
    await wrapper.find('input[type=email]').setValue('owner@example.com')
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/drift')
  })

  it('carries the requested page through the Google round trip', () => {
    expect(googleLoginUrl('/drift')).toBe('/api/auth/google/login?next=%2Fdrift')
    expect(googleLoginUrl('/notes/knowledge/Alice%20Example.md')).toBe(
      '/api/auth/google/login?next=%2Fnotes%2Fknowledge%2FAlice%2520Example.md'
    )
    expect(googleLoginUrl(undefined)).toBe('/api/auth/google/login')
    expect(googleLoginUrl('/')).toBe('/api/auth/google/login')
  })

  it('never returns anywhere but this site', () => {
    expect(safeNext('/drift')).toBe('/drift')
    expect(safeNext('/diary/2026-11-24?x=1')).toBe('/diary/2026-11-24?x=1')
    expect(safeNext(undefined)).toBe('/')
    expect(safeNext('')).toBe('/')
    expect(safeNext('drift')).toBe('/')
    expect(safeNext('https://evil.example/')).toBe('/')
    expect(safeNext('//evil.example')).toBe('/')
    expect(safeNext('/\\evil.example')).toBe('/')
    expect(safeNext('/login')).toBe('/')
    expect(safeNext('/login?next=/drift')).toBe('/')
    expect(googleLoginUrl('https://evil.example/')).toBe('/api/auth/google/login')
  })
})
