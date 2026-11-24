import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import PropertiesPanel from '@/components/editor/PropertiesPanel.vue'

const FM = {
  title: 'Alice Example',
  type: 'person',
  categories: ['[[People]]', '[[Family]]'],
  tags: ['person'],
  aliases: ['Ali'],
  status: 'active',
  updated: '2026-11-22',
  source: 'ai-compiled',
  permalink: 'knowledge/alice-example',
  relationship: 'sister',
  birthday: '1990-05-04',
}

function mountPanel(fm = FM) {
  return mount(PropertiesPanel, {
    props: { modelValue: fm, maps: ['People', 'Vehicles'], types: ['thing'] },
  })
}

describe('PropertiesPanel', () => {
  it('shows maps, tags and aliases as chips and the other fields as key/value', () => {
    const w = mountPanel()
    const chips = w.findAll('[data-chip]').map((c) => c.text().replace(/×$/, '').trim())
    expect(chips).toEqual(['map People', 'map Family', '#person', 'aka Ali'])
    expect(w.find('[data-field="type"]').element.value).toBe('person')
    expect(w.find('[data-field="status"]').element.value).toBe('active')
    const extras = w.findAll('code').map((c) => c.text())
    expect(extras).toEqual(['source', 'relationship', 'birthday'])
    expect(w.text()).not.toContain('permalink')
  })

  it('adding a map writes it back as a [[wikilink]] category, keeping key order', async () => {
    const w = mountPanel()
    const mapsInput = w.find('[data-field="maps"] input')
    await mapsInput.setValue('Vehicles')
    await mapsInput.trigger('keydown', { key: 'Enter' })
    const emitted = w.emitted('update:modelValue')
    expect(emitted).toHaveLength(1)
    const next = emitted[0][0]
    expect(next.categories).toEqual(['[[People]]', '[[Family]]', '[[Vehicles]]'])
    expect(Object.keys(next)).toEqual(Object.keys(FM))
  })

  it('removing a chip and editing type/status emit new objects', async () => {
    const w = mountPanel()
    await w.find('[aria-label="Remove Ali"]').trigger('click')
    expect(w.emitted('update:modelValue')[0][0].aliases).toEqual([])
    // setValue fires input and change; the panel listens to change.
    await w.find('[data-field="type"]').setValue('thing')
    expect(w.emitted('update:modelValue')[1][0].type).toBe('thing')
    await w.find('[data-field="status"]').setValue('past')
    expect(w.emitted('update:modelValue')[2][0].status).toBe('past')
  })

  it('edits, removes and adds other properties', async () => {
    const w = mountPanel()
    const rel = w.find('[data-field="extra:relationship"]')
    await rel.setValue('brother')
    expect(w.emitted('update:modelValue')[0][0].relationship).toBe('brother')
    await w.find('[aria-label="Remove birthday"]').trigger('click')
    expect('birthday' in w.emitted('update:modelValue')[1][0]).toBe(false)
    await w.find('[data-field="new-key"]').setValue('circle')
    await w.find('[data-field="new-value"]').setValue('family')
    await w.find('form').trigger('submit')
    expect(w.emitted('update:modelValue')[2][0].circle).toBe('family')
  })

  it('does not emit for an existing key added again', async () => {
    const w = mountPanel()
    await w.find('[data-field="new-key"]').setValue('source')
    await w.find('[data-field="new-value"]').setValue('x')
    await w.find('form').trigger('submit')
    expect(w.emitted('update:modelValue')).toBeUndefined()
  })
})
