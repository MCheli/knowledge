import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { HIDE_GRACE_MS, usePreviewStore } from '@/stores/preview'

describe('preview store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.useFakeTimers()
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it('shows and hides a note', () => {
    const p = usePreviewStore()
    p.show('knowledge/Alice Example.md', { x: 10, y: 20 })
    expect(p.path).toBe('knowledge/Alice Example.md')
    expect([p.x, p.y, p.sheet]).toEqual([10, 20, false])
    p.hide()
    expect(p.path).toBeNull()
  })

  it('hides after the grace delay once the pointer has left the link', () => {
    const p = usePreviewStore()
    p.show('a.md')
    p.scheduleHide()
    vi.advanceTimersByTime(HIDE_GRACE_MS - 1)
    expect(p.path).toBe('a.md') // still there: the pointer may be on its way to the card
    vi.advanceTimersByTime(1)
    expect(p.path).toBeNull()
    expect(p.hideTimer).toBeNull()
  })

  it('keeps the card when the pointer reaches it in time', () => {
    const p = usePreviewStore()
    p.show('a.md')
    p.scheduleHide()
    vi.advanceTimersByTime(HIDE_GRACE_MS / 2)
    p.cancelHide() // mouseenter on the card
    vi.advanceTimersByTime(HIDE_GRACE_MS * 2)
    expect(p.path).toBe('a.md')
  })

  it('a new show or an explicit hide cancels a pending hide', () => {
    const p = usePreviewStore()
    p.show('a.md')
    p.scheduleHide()
    p.show('b.md')
    vi.advanceTimersByTime(HIDE_GRACE_MS * 2)
    expect(p.path).toBe('b.md')
    p.scheduleHide()
    p.hide()
    expect(p.hideTimer).toBeNull()
    expect(p.path).toBeNull()
  })
})
