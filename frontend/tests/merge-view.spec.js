import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import MergeView from '@/components/editor/MergeView.vue'

const THEIRS = '# Alice\n\nAlice is my sister.\n\n- [fact] Lives in town\n'
const MINE =
  "# Alice\n\nAlice is the narrator's sister.\n\n- [fact] Lives in town\n- [fact] Likes rain\n"

function mountView(extra = {}) {
  return mount(MergeView, { props: { theirs: THEIRS, mine: MINE, ...extra } })
}

describe('MergeView', () => {
  it('shows theirs-only lines as deletions and mine-only lines as additions', () => {
    const w = mountView()
    const dels = w.findAll('[data-op="del"]').map((s) => s.text())
    const adds = w.findAll('[data-op="add"]').map((s) => s.text())
    expect(dels).toEqual(['- Alice is my sister.'])
    expect(adds).toEqual(["+ Alice is the narrator's sister.", '+ - [fact] Likes rain'])
    expect(w.find('[data-merge-stats]').text()).toContain('2 lines only in yours, 1 only in theirs')
  })

  it('keep mine / use theirs resolve with that body', async () => {
    const w = mountView()
    await w.find('[data-action="keep-mine"]').trigger('click')
    expect(w.emitted('resolve')[0][0].body).toBe(MINE)
    await w.find('[data-action="use-theirs"]').trigger('click')
    expect(w.emitted('resolve')[1][0].body).toBe(THEIRS)
  })

  it('merge by hand starts from mine and saves the edited text', async () => {
    const w = mountView()
    await w.find('[data-action="merge"]').trigger('click')
    expect(w.find('[data-merge-theirs]').element.value).toBe(THEIRS)
    const merged = w.find('[data-merge-merged]')
    expect(merged.element.value).toBe(MINE)
    await merged.setValue('# Alice\n\nmerged by hand\n')
    await w.find('[data-action="save-merged"]').trigger('click')
    expect(w.emitted('resolve')[0][0].body).toBe('# Alice\n\nmerged by hand\n')
  })

  it('lets the user pick whose properties win when they differ', async () => {
    const w = mountView({
      theirsFrontMatter: { title: 'Alice', status: 'past' },
      mineFrontMatter: { title: 'Alice', status: 'active' },
    })
    expect(w.text()).toContain('Properties differ too')
    await w.find('input[value="theirs"]').setValue()
    await w.find('[data-action="merge"]').trigger('click')
    await w.find('[data-action="save-merged"]').trigger('click')
    expect(w.emitted('resolve')[0][0].frontMatter).toEqual({ title: 'Alice', status: 'past' })
    await w.find('[data-action="cancel"]').trigger('click')
    expect(w.emitted('cancel')).toHaveLength(1)
  })
})
