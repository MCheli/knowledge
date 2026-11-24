import { describe, expect, it } from 'vitest'
import {
  DEFAULT_TYPE_COLOR,
  NOTE_TYPE_COLORS,
  effectiveType,
  onTypeColor,
  typeColor,
} from '@/lib/noteTypes'

describe('note type colours', () => {
  it('assigns the agreed colours per type', () => {
    expect(typeColor('person')).toBe(NOTE_TYPE_COLORS.person)
    expect(typeColor('PERSON')).toBe(NOTE_TYPE_COLORS.person)
    expect(typeColor('map')).toBe('#f5d90a')
    expect(typeColor('diary')).toBe(NOTE_TYPE_COLORS.diary)
  })

  it('falls back for unknown or missing types', () => {
    expect(typeColor('gadget')).toBe(DEFAULT_TYPE_COLOR)
    expect(typeColor(null)).toBe(DEFAULT_TYPE_COLOR)
  })

  it('derives a type from the folder when front matter has none', () => {
    expect(effectiveType({ path: '03-diary/2026/11/2026-11-20.md' })).toBe('diary')
    expect(effectiveType({ path: '01-about-me/people.md' })).toBe('about')
    expect(effectiveType({ path: '02-systems/Home Assistant.md' })).toBe('system')
    expect(effectiveType({ path: 'knowledge/X.md', type: 'place' })).toBe('place')
    expect(effectiveType({ path: 'knowledge/X.md' })).toBe('note')
  })

  it('picks readable text on light and dark backgrounds', () => {
    expect(onTypeColor('#f5d90a')).toBe('#15171c')
    expect(onTypeColor('#8e4ec6')).toBe('#ffffff')
  })
})
