import { describe, expect, it } from 'vitest'
import { resolveDark } from '@/stores/theme'

describe('theme preference', () => {
  it('follows the system unless overridden', () => {
    expect(resolveDark('system', true)).toBe(true)
    expect(resolveDark('system', false)).toBe(false)
    expect(resolveDark('dark', false)).toBe(true)
    expect(resolveDark('light', true)).toBe(false)
  })
})
