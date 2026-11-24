import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import FlightPicker from '@/components/drift/FlightPicker.vue'
import { MODES } from '@/lib/drift/flight'

describe('FlightPicker', () => {
  it('labels the button with the current mode and lists every mode with its description', async () => {
    const w = mount(FlightPicker, { props: { mode: 'wander' }, attachTo: document.body })
    const button = w.get('[data-test="flight-picker"]')
    expect(button.text()).toBe('Flight: Wander')
    expect(w.find('[role="listbox"]').exists()).toBe(false)
    await button.trigger('click')
    const options = w.findAll('[role="option"]')
    expect(options).toHaveLength(MODES.length)
    expect(options.map((o) => o.attributes('data-mode'))).toContain('still')
    expect(w.get('[data-mode="orbit"]').text()).toContain('Circle the whole cloud')
    expect(w.get('[data-mode="wander"]').attributes('aria-selected')).toBe('true')
    w.unmount()
  })

  it('emits the picked mode and closes', async () => {
    const w = mount(FlightPicker, { props: { mode: 'wander' }, attachTo: document.body })
    await w.get('[data-test="flight-picker"]').trigger('click')
    await w.get('[data-mode="hubhop"]').trigger('click')
    expect(w.emitted('pick')).toEqual([['hubhop']])
    expect(w.find('[role="listbox"]').exists()).toBe(false)
    await w.setProps({ mode: 'still' })
    expect(w.get('[data-test="flight-picker"]').text()).toBe('Flight: Still')
    w.unmount()
  })

  it('shows flying, paused and off states', async () => {
    const w = mount(FlightPicker, { props: { mode: 'orbit', flying: true } })
    expect(w.get('[data-test="flight-picker"]').classes()).toContain('is-on')
    await w.setProps({ flying: false, paused: true })
    expect(w.get('[data-test="flight-picker"]').attributes('title')).toMatch(/paused/)
    expect(w.get('[data-test="flight-picker"]').classes()).not.toContain('is-on')
  })
})
