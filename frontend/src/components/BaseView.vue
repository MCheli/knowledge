<script setup>
import { computed, ref } from 'vue'
import { noteRoute } from '@/lib/routes'
import { titleCase } from '@/lib/format'
import DiaryTimeline from '@/components/DiaryTimeline.vue'
import TypeDot from '@/components/TypeDot.vue'

const props = defineProps({
  base: { type: Object, required: true },
})

const filter = ref('')
const sortKey = ref(null)
const sortDir = ref(1)

const columns = computed(() => props.base.columns || [])

function label(col) {
  if (col === 'file.name') return 'Name'
  return titleCase(col.replace('file.', ''))
}

function cell(row, col) {
  const v = row.cells?.[col]
  if (v === null || v === undefined) return ''
  return Array.isArray(v) ? v.join(', ') : String(v)
}

const rows = computed(() => {
  let out = props.base.rows || []
  const f = filter.value.trim().toLowerCase()
  if (f) {
    out = out.filter((r) => columns.value.some((c) => cell(r, c).toLowerCase().includes(f)))
  }
  if (sortKey.value) {
    const k = sortKey.value
    out = [...out].sort((a, b) => {
      const av = cell(a, k).toLowerCase()
      const bv = cell(b, k).toLowerCase()
      if (av === bv) return 0
      if (av === '') return 1
      if (bv === '') return -1
      return av < bv ? -sortDir.value : sortDir.value
    })
  }
  return out
})

function sortBy(col) {
  if (sortKey.value === col) sortDir.value = -sortDir.value
  else {
    sortKey.value = col
    sortDir.value = 1
  }
}
</script>

<template>
  <DiaryTimeline
    v-if="base.kind === 'diary_backlinks'"
    :days="base.days"
    :title="base.name || 'Diary'"
  />

  <section v-else-if="base.kind === 'map_table'" class="my-4">
    <div class="mb-2 flex items-center justify-between gap-3">
      <h3 class="font-sans text-sm font-semibold uppercase tracking-wide muted">
        {{ base.name || base.map_name }} · {{ rows.length }}
      </h3>
      <input v-model="filter" class="input max-w-[12rem] py-1 text-sm" placeholder="Filter…" />
    </div>
    <div class="overflow-x-auto rounded-lg border border-paper-200 dark:border-ink-700">
      <table class="w-full font-sans text-sm">
        <thead class="bg-paper-100 text-left dark:bg-ink-700">
          <tr>
            <th
              v-for="c in columns"
              :key="c"
              class="cursor-pointer select-none whitespace-nowrap px-3 py-2 font-semibold"
              @click="sortBy(c)"
            >
              {{ label(c) }}
              <span v-if="sortKey === c" class="muted">{{ sortDir > 0 ? '↑' : '↓' }}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="r in rows"
            :key="r.path"
            class="border-t border-paper-200 hover:bg-paper-100/60 dark:border-ink-700 dark:hover:bg-ink-700/40"
          >
            <td v-for="c in columns" :key="c" class="px-3 py-1.5 align-top">
              <RouterLink
                v-if="c === 'file.name'"
                :to="noteRoute(r.path)"
                :data-note="r.path"
                class="flex items-center gap-2 font-medium text-accent-700 hover:underline dark:text-accent-400"
              >
                <TypeDot :type="r.type" />
                {{ r.title }}
              </RouterLink>
              <template v-else>{{ cell(r, c) }}</template>
            </td>
          </tr>
          <tr v-if="!rows.length">
            <td :colspan="columns.length" class="px-3 py-3 text-center muted">No notes.</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>

  <section
    v-else
    class="my-4 rounded-lg border border-dashed border-paper-300 p-3 dark:border-ink-600"
  >
    <p class="text-sm muted">This Bases view is not supported here.</p>
    <pre class="mt-2 overflow-x-auto text-xs">{{ base.raw }}</pre>
  </section>
</template>
