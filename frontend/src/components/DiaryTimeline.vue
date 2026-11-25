<script setup>
import { longDate } from '@/lib/format'

defineProps({
  days: { type: Array, default: () => [] },
  title: { type: String, default: 'Diary' },
  empty: { type: String, default: 'No diary days mention this note.' },
})
</script>

<template>
  <section>
    <h2 class="section-title">{{ title }}</h2>
    <p v-if="!days.length" class="text-sm muted">{{ empty }}</p>
    <ol v-else class="relative ml-2 border-l border-paper-300 pl-5 dark:border-ink-600">
      <li v-for="d in days" :key="d.path" class="relative mb-5">
        <span
          class="absolute left-[-1.6rem] top-1.5 h-3 w-3 rounded-full border-2 border-paper-50 bg-accent-500 dark:border-ink-900"
        />
        <RouterLink
          :to="{ name: 'diary-day', params: { date: d.date } }"
          :data-note="d.path"
          class="font-medium text-accent-700 hover:underline dark:text-accent-400"
        >
          {{ d.heading || longDate(d.date) }}
        </RouterLink>
        <ul class="mt-1 space-y-1 text-[0.95rem] leading-6 text-ink-700 dark:text-paper-200">
          <li v-for="(m, i) in d.mentions" :key="i">{{ m }}</li>
        </ul>
      </li>
    </ol>
  </section>
</template>
