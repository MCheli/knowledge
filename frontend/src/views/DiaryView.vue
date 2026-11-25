<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import * as notesApi from '@/api/notes'
import { navigatingTo } from '@/router'
import { useNoteLinks } from '@/composables/useNoteLinks'
import PageHeader from '@/components/PageHeader.vue'
import HeatMap from '@/components/HeatMap.vue'
import NoteListItem from '@/components/NoteListItem.vue'

const route = useRoute()
const router = useRouter()
const { handlers } = useNoteLinks()
const year = ref(null)
const years = ref([])
const days = ref([])
const loading = ref(false)

async function load(y) {
  loading.value = true
  try {
    const { data } = await notesApi.diaryCalendar(y)
    year.value = data.year
    years.value = data.years
    days.value = data.days
  } finally {
    loading.value = false
  }
}

// Once the user is leaving (a tab tapped before the calendar loaded, even before this page had
// mounted), don't put ?year= in the URL: that replace would cancel their navigation and pull
// them back here.
let leaving = false
onBeforeRouteLeave(() => {
  leaving = true
})
function navigatingAway() {
  const to = navigatingTo()
  return leaving || (!!to && to.name !== 'diary')
}

onMounted(() => load(route.query.year ? Number(route.query.year) : undefined))
watch(year, (y) => {
  if (navigatingAway()) return
  if (y && String(route.query.year || '') !== String(y)) {
    router.replace({ name: 'diary', query: { year: y } })
  }
})

const recentDays = computed(() => [...days.value].reverse().slice(0, 14))
const totalWords = computed(() => days.value.reduce((s, d) => s + (d.word_count || 0), 0))

function pick(y) {
  load(y)
}
function open(date) {
  router.push({ name: 'diary-day', params: { date } })
}
</script>

<template>
  <div class="page" v-on="handlers">
    <PageHeader
      title="Diary"
      :subtitle="
        year ? `${days.length} days · ${totalWords.toLocaleString()} words in ${year}` : ''
      "
    >
      <select
        v-if="years.length"
        class="input w-auto py-1"
        :value="year"
        @change="pick(Number($event.target.value))"
      >
        <option v-for="y in years" :key="y" :value="y">{{ y }}</option>
      </select>
    </PageHeader>

    <p v-if="loading && !days.length" class="text-sm muted">Loading…</p>
    <p v-else-if="!years.length" class="text-sm muted">No diary days in your scope.</p>
    <template v-else>
      <div class="card">
        <HeatMap :year="year" :days="days" @select="open" />
        <div class="mt-2 flex flex-wrap gap-2">
          <button
            v-for="y in years"
            :key="y"
            type="button"
            class="chip"
            :class="y === year ? 'border-accent-500 text-accent-700 dark:text-accent-400' : ''"
            @click="pick(y)"
          >
            {{ y }}
          </button>
        </div>
      </div>

      <section>
        <h2 class="section-title">Latest days</h2>
        <ul class="card divide-y divide-paper-200 p-2 dark:divide-ink-700">
          <li v-for="d in recentDays" :key="d.path">
            <NoteListItem :note="{ ...d, title: d.date, is_diary_day: true, type: 'diary' }" />
          </li>
        </ul>
      </section>
    </template>
  </div>
</template>
