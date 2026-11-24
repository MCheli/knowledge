import { useRouter } from 'vue-router'
import { routeForHref } from '@/lib/routes'
import { usePreviewStore } from '@/stores/preview'

const HOVER_DELAY = 350
const HOLD_DELAY = 450

/**
 * Event handlers for a container holding links to notes (rendered HTML or chips):
 * click navigates in-app, hover shows a preview on desktop, tap-and-hold on phones.
 */
export function useNoteLinks() {
  const router = useRouter()
  const preview = usePreviewStore()
  let hoverTimer = null
  let holdTimer = null
  let touchMoved = false

  function linkTarget(event) {
    const a = event.target?.closest?.('a[data-note], [data-note]')
    return a || null
  }

  function onClick(event) {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.button === 1) return
    const a = event.target?.closest?.('a[href]')
    if (!a) return
    const href = a.getAttribute('href')
    const route = routeForHref(href)
    if (!route) return // external link: let the browser handle it
    event.preventDefault()
    preview.hide()
    router.push(route)
  }

  function onMouseOver(event) {
    if (window.matchMedia?.('(hover: none)').matches) return
    const a = linkTarget(event)
    if (!a) return
    clearTimeout(hoverTimer)
    const rect = a.getBoundingClientRect()
    hoverTimer = setTimeout(() => {
      preview.show(a.dataset.note, { x: rect.left, y: rect.bottom + 6, sheet: false })
    }, HOVER_DELAY)
  }

  function onMouseOut(event) {
    const a = linkTarget(event)
    if (!a) return
    // Moving between the link's own children is not leaving it.
    if (event.relatedTarget && a.contains(event.relatedTarget)) return
    clearTimeout(hoverTimer)
    // The card (NotePreview) cancels this when the pointer reaches it in time.
    if (preview.path && !preview.sheet) preview.scheduleHide()
  }

  function onTouchStart(event) {
    const a = linkTarget(event)
    if (!a) return
    touchMoved = false
    clearTimeout(holdTimer)
    holdTimer = setTimeout(() => {
      if (touchMoved) return
      preview.show(a.dataset.note, { sheet: true })
    }, HOLD_DELAY)
  }

  function onTouchMove() {
    touchMoved = true
    clearTimeout(holdTimer)
  }

  function onTouchEnd() {
    clearTimeout(holdTimer)
  }

  return {
    handlers: {
      click: onClick,
      mouseover: onMouseOver,
      mouseout: onMouseOut,
      touchstart: onTouchStart,
      touchmove: onTouchMove,
      touchend: onTouchEnd,
      touchcancel: onTouchEnd,
    },
  }
}
