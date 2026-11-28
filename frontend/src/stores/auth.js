import { defineStore } from 'pinia'
import * as authApi from '@/api/auth'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    user: null,
    initialized: false,
    config: null,
  }),
  getters: {
    isOwner: (s) => s.user?.role === 'owner',
    role: (s) => s.user?.role || null,
    /** May open the editor at all: an owner or editor, on a deployment with basic-memory. */
    canEdit: (s) => !!s.user?.can_edit && !!s.user?.editor_enabled,
    /** The Raw area: the owner, on a deployment with the raw folder mounted. */
    canSeeRaw: (s) => s.user?.role === 'owner' && !!s.user?.raw_enabled,
    /** The public demo: made-up notes, everyone signs in as the persona, no user admin. */
    isDemo: (s) => !!s.user?.demo_mode || !!s.config?.demo_mode,
  },
  actions: {
    async init() {
      try {
        const { data } = await authApi.me()
        this.user = data
      } catch {
        this.user = null
      } finally {
        this.initialized = true
      }
    },
    async loadConfig() {
      if (this.config) return this.config
      try {
        const { data } = await authApi.config()
        this.config = data
      } catch {
        this.config = { google_configured: false, dev_login: false }
      }
      return this.config
    },
    async devLogin(email) {
      const { data } = await authApi.devLogin(email)
      this.user = data
    },
    /** Public demo only: sign in as the made-up persona. */
    async demoLogin() {
      await authApi.demoLogin()
      await this.init() // /me carries the demo and editor flags the login answer lacks
    },
    async logout() {
      try {
        await authApi.logout()
      } finally {
        this.user = null
      }
    },
  },
})
