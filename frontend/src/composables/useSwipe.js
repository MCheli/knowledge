import { onBeforeUnmount, onMounted } from 'vue'

/** Horizontal swipe detection on an element ref: calls onLeft / onRight. */
export function useSwipe(elRef, { onLeft, onRight, threshold = 60 } = {}) {
  let startX = 0
  let startY = 0
  let tracking = false

  function start(e) {
    const t = e.touches?.[0]
    if (!t) return
    startX = t.clientX
    startY = t.clientY
    tracking = true
  }

  function end(e) {
    if (!tracking) return
    tracking = false
    const t = e.changedTouches?.[0]
    if (!t) return
    const dx = t.clientX - startX
    const dy = t.clientY - startY
    if (Math.abs(dx) < threshold || Math.abs(dy) > Math.abs(dx)) return
    if (dx < 0) onLeft?.()
    else onRight?.()
  }

  onMounted(() => {
    const el = elRef.value
    if (!el) return
    el.addEventListener('touchstart', start, { passive: true })
    el.addEventListener('touchend', end, { passive: true })
  })
  onBeforeUnmount(() => {
    const el = elRef.value
    if (!el) return
    el.removeEventListener('touchstart', start)
    el.removeEventListener('touchend', end)
  })
}
