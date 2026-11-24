import { defineStore } from 'pinia'

/** How long the pointer may be between a link and its card before the card goes away. */
export const HIDE_GRACE_MS = 220

/** The one floating note preview (hover on desktop, tap-hold on phone). */
export const usePreviewStore = defineStore('preview', {
  state: () => ({
    path: null,
    x: 0,
    y: 0,
    sheet: false, // phone bottom sheet instead of a floating card
    hideTimer: null,
  }),
  actions: {
    show(path, { x = 0, y = 0, sheet = false } = {}) {
      this.cancelHide()
      this.path = path
      this.x = x
      this.y = y
      this.sheet = sheet
    },
    hide() {
      this.cancelHide()
      this.path = null
    },
    /**
     * Hide after a short grace delay, so the pointer can leave the link and move into the card;
     * the card cancels it on mouseenter. A hide already pending is restarted.
     */
    scheduleHide(delay = HIDE_GRACE_MS) {
      this.cancelHide()
      this.hideTimer = setTimeout(() => {
        this.hideTimer = null
        this.path = null
      }, delay)
    },
    cancelHide() {
      if (this.hideTimer !== null) {
        clearTimeout(this.hideTimer)
        this.hideTimer = null
      }
    },
  },
})
