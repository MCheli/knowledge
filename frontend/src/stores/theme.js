import { defineStore } from 'pinia'

const KEY = 'knowledge-theme'

function readSaved() {
  try {
    return localStorage.getItem(KEY) || 'system'
  } catch {
    return 'system'
  }
}

export function resolveDark(preference, systemDark) {
  if (preference === 'dark') return true
  if (preference === 'light') return false
  return systemDark
}

export const useThemeStore = defineStore('theme', {
  state: () => ({ preference: readSaved() }),
  getters: {
    isDark: (s) =>
      resolveDark(
        s.preference,
        typeof window !== 'undefined' && window.matchMedia?.('(prefers-color-scheme: dark)').matches
      ),
  },
  actions: {
    apply() {
      if (typeof document === 'undefined') return
      document.documentElement.classList.toggle('dark', this.isDark)
    },
    set(preference) {
      this.preference = preference
      try {
        localStorage.setItem(KEY, preference)
      } catch {
        /* storage unavailable */
      }
      this.apply()
    },
    toggle() {
      this.set(this.isDark ? 'light' : 'dark')
    },
  },
})
