<script setup>
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import * as rawApi from '@/api/raw'
import { useAsync } from '@/composables/useAsync'
import { useSwipe } from '@/composables/useSwipe'
import { filterLines, roomColours } from '@/lib/raw'
import { longDate } from '@/lib/format'

const props = defineProps({ date: { type: String, required: true } })
const router = useRouter()
const { data, loading, error, load } = useAsync(async (d) => (await rawApi.transcriptDay(d)).data)
const rooms = ref(new Set())
const text = ref('')
const page = ref(null)

watch(
  () => props.date,
  (d) => {
    rooms.value = new Set()
    text.value = ''
    load(d)
  },
  { immediate: true }
)

const shown = computed(() =>
  data.value ? filterLines(data.value.lines, { rooms: rooms.value, text: text.value }) : []
)

const colours = computed(() => roomColours((data.value?.rooms || []).map((r) => r.name)))

function toggleRoom(name) {
  const next = new Set(rooms.value)
  if (next.has(name)) next.delete(name)
  else next.add(name)
  rooms.value = next
}
function go(date) {
  if (date) router.push({ name: 'raw-transcript-day', params: { date } })
}
useSwipe(page, { onLeft: () => go(data.value?.next), onRight: () => go(data.value?.previous) })
</script>

<template>
  <div ref="page" class="page">
    <nav class="mb-4 flex items-center justify-between gap-2 text-sm">
      <button
        type="button"
        class="btn-ghost"
        :disabled="!data?.previous"
        :class="!data?.previous ? 'opacity-40' : ''"
        @click="go(data?.previous)"
      >
        ← {{ data?.previous || 'Earlier' }}
      </button>
      <RouterLink
        :to="{ name: 'raw-transcripts', query: { month: date.slice(0, 7) } }"
        class="btn-ghost"
      >
        Calendar
      </RouterLink>
      <button
        type="button"
        class="btn-ghost"
        :disabled="!data?.next"
        :class="!data?.next ? 'opacity-40' : ''"
        @click="go(data?.next)"
      >
        {{ data?.next || 'Later' }} →
      </button>
    </nav>

    <p v-if="loading && !data" class="text-sm muted">Loading…</p>
    <p v-else-if="error" class="text-sm text-red-600">{{ error }}</p>
    <article v-else-if="data">
      <div class="flex flex-wrap items-end justify-between gap-2">
        <h1 class="text-2xl font-semibold tracking-tight sm:text-3xl">{{ longDate(date) }}</h1>
        <div class="flex items-center gap-1 text-sm">
          <RouterLink
            :to="{ name: 'raw-file', query: { path: data.path } }"
            class="btn-ghost px-2 py-1"
            >Raw text</RouterLink
          >
          <a
            :href="rawApi.downloadUrl(data.path)"
            class="btn-ghost px-2 py-1"
            :download="`${date}.md`"
            >Download</a
          >
        </div>
      </div>
      <p class="mt-1 text-sm muted">
        {{ data.lines.length }} lines across {{ data.rooms.length }} rooms
        <span v-if="data.unparsed">
          · {{ data.unparsed }} unrecognised lines (see the raw text)
        </span>
      </p>

      <div class="mt-4 flex flex-wrap gap-1.5" role="group" aria-label="Filter by room">
        <button
          type="button"
          class="chip"
          :class="!rooms.size ? 'border-accent-500 text-accent-700 dark:text-accent-400' : ''"
          @click="rooms = new Set()"
        >
          All rooms
        </button>
        <button
          v-for="r in data.rooms"
          :key="r.name"
          type="button"
          class="chip"
          :class="rooms.has(r.name) ? 'border-accent-500 ring-1 ring-accent-500' : 'opacity-80'"
          :aria-pressed="rooms.has(r.name)"
          :data-room="r.name"
          @click="toggleRoom(r.name)"
        >
          <span class="h-2 w-2 rounded-full" :class="colours.get(r.name)?.dot" aria-hidden="true" />
          {{ r.name }} <span class="muted">{{ r.count }}</span>
        </button>
      </div>
      <input
        v-model="text"
        type="search"
        class="input mt-3"
        placeholder="Filter this day"
        aria-label="Filter this day"
      />
      <p v-if="rooms.size || text.trim()" class="mt-2 text-xs muted">
        {{ shown.length }} of {{ data.lines.length }} lines
      </p>

      <ol
        class="card mt-3 divide-y divide-paper-200 p-0 dark:divide-ink-700"
        data-test="transcript"
      >
        <li v-if="!shown.length" class="px-3 py-3 text-sm muted">No lines match.</li>
        <li
          v-for="l in shown"
          :key="l.line"
          class="grid grid-cols-[4.25rem_1fr] gap-x-3 gap-y-1 px-3 py-2 sm:grid-cols-[4.5rem_8rem_1fr]"
        >
          <time class="font-mono text-xs leading-6 muted">{{ l.time }}</time>
          <span class="self-start">
            <span
              class="inline-block max-w-full truncate rounded-full px-2 py-0.5 text-xs font-medium"
              :class="colours.get(l.room)?.chip"
              >{{ l.room }}</span
            >
          </span>
          <span
            class="col-span-2 block whitespace-pre-wrap break-words text-sm leading-6 sm:col-span-1"
            >{{ l.text }}</span
          >
        </li>
      </ol>
    </article>
  </div>
</template>
