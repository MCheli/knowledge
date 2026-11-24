<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import * as rawApi from '@/api/raw'
import { useAsync } from '@/composables/useAsync'
import { addMonths, buildMonthGrid, formatBytes, monthOf } from '@/lib/raw'
import { monthName, todayIso } from '@/lib/format'
import PageHeader from '@/components/PageHeader.vue'

const route = useRoute()
const router = useRouter()
const { data, loading, error, load } = useAsync(
  async () => (await rawApi.transcriptCalendar()).data
)
const view = ref(null) // {year, month}

onMounted(async () => {
  const cal = await load()
  const asked = /^\d{4}-\d{2}$/.test(String(route.query.month || ''))
    ? `${route.query.month}-01`
    : null
  const latest = cal?.days.length ? cal.days[cal.days.length - 1].date : todayIso()
  view.value = monthOf(asked || latest)
})

const days = computed(() => data.value?.days || [])
const weeks = computed(() =>
  view.value ? buildMonthGrid(view.value.year, view.value.month, days.value) : []
)
const key = (v) => `${v.year}-${String(v.month + 1).padStart(2, '0')}`
// Months that have at least one transcript, newest first, for the jump list.
const months = computed(() => {
  const counts = new Map()
  for (const d of days.value)
    counts.set(d.date.slice(0, 7), (counts.get(d.date.slice(0, 7)) || 0) + 1)
  return [...counts.entries()].sort((a, b) => (a[0] < b[0] ? 1 : -1))
})
const inMonth = computed(() =>
  view.value ? days.value.filter((d) => d.date.startsWith(key(view.value))) : []
)
const first = computed(() => days.value[0]?.date.slice(0, 7))
const last = computed(() => days.value[days.value.length - 1]?.date.slice(0, 7))

function step(delta) {
  view.value = addMonths(view.value, delta)
  router.replace({ query: { month: key(view.value) } })
}
function jump(value) {
  view.value = monthOf(`${value}-01`)
  router.replace({ query: { month: value } })
}
function open(date) {
  router.push({ name: 'raw-transcript-day', params: { date } })
}

const levelClass = [
  'text-ink-400',
  'bg-accent-400/20 font-medium',
  'bg-accent-400/40 font-medium',
  'bg-accent-500/60 font-semibold text-white',
  'bg-accent-700 font-semibold text-white',
]
const WEEKDAYS = ['S', 'M', 'T', 'W', 'T', 'F', 'S']
</script>

<template>
  <div class="page">
    <PageHeader
      title="House transcripts"
      :subtitle="data ? `${days.length} days with a transcript` : ''"
    >
      <RouterLink :to="{ name: 'raw', query: { path: 'house-transcripts' } }" class="btn-ghost">
        Files
      </RouterLink>
    </PageHeader>

    <p v-if="loading && !data" class="text-sm muted">Loading…</p>
    <p v-else-if="error" class="text-sm text-red-600">{{ error }}</p>
    <p v-else-if="data && !days.length" class="text-sm muted">No transcripts yet.</p>
    <div v-else-if="data && view" class="mx-auto max-w-md">
      <div class="card">
        <div class="mb-3 flex items-center justify-between gap-2">
          <button
            type="button"
            class="btn-ghost px-2 py-1"
            :disabled="key(view) <= first"
            :class="key(view) <= first ? 'opacity-40' : ''"
            aria-label="Previous month"
            @click="step(-1)"
          >
            ←
          </button>
          <select
            class="input w-auto py-1 text-center font-medium"
            :value="key(view)"
            aria-label="Month"
            @change="jump($event.target.value)"
          >
            <option v-if="!months.some(([m]) => m === key(view))" :value="key(view)">
              {{ monthName(view.month) }} {{ view.year }}
            </option>
            <option v-for="[m, n] in months" :key="m" :value="m">
              {{ monthName(Number(m.slice(5)) - 1) }} {{ m.slice(0, 4) }} · {{ n }}
            </option>
          </select>
          <button
            type="button"
            class="btn-ghost px-2 py-1"
            :disabled="key(view) >= last"
            :class="key(view) >= last ? 'opacity-40' : ''"
            aria-label="Next month"
            @click="step(1)"
          >
            →
          </button>
        </div>
        <div class="grid grid-cols-7 gap-1 text-center text-xs muted">
          <span v-for="(w, i) in WEEKDAYS" :key="i">{{ w }}</span>
        </div>
        <div class="mt-1 grid grid-cols-7 gap-1" data-test="raw-calendar">
          <template v-for="(week, wi) in weeks" :key="wi">
            <template v-for="(cell, di) in week" :key="`${wi}-${di}`">
              <span v-if="!cell" />
              <button
                v-else-if="cell.has"
                type="button"
                class="aspect-square rounded-lg text-sm hover:ring-2 hover:ring-accent-500"
                :class="levelClass[cell.level]"
                :title="`${cell.date} · ${formatBytes(cell.size)}`"
                :data-date="cell.date"
                @click="open(cell.date)"
              >
                {{ cell.day }}
              </button>
              <span
                v-else
                class="flex aspect-square items-center justify-center rounded-lg text-sm"
                :class="levelClass[0]"
                >{{ cell.day }}</span
              >
            </template>
          </template>
        </div>
        <p class="mt-3 text-xs muted">
          {{ inMonth.length }} day{{ inMonth.length === 1 ? '' : 's' }} this month. Darker days have
          longer transcripts.
        </p>
      </div>
    </div>
  </div>
</template>
