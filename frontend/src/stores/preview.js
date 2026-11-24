import { defineStore } from 'pinia'

/** The one floating note preview (hover on desktop, tap-hold on phone). */
export const usePreviewStore = defineStore('preview', {
  state: () => ({
    path: null,
    x: 0,
    y: 0,
    sheet: false, // phone bottom sheet instead of a floating card
  }),
  actions: {
    show(path, { x = 0, y = 0, sheet = false } = {}) {
      this.path = path
      this.x = x
      this.y = y
      this.sheet = sheet
    },
    hide() {
      this.path = null
    },
  },
})
