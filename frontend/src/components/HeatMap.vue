<script setup>
import { computed } from 'vue'
import { buildYearGrid, monthStarts } from '@/lib/calendar'
import { monthName } from '@/lib/format'

const props = defineProps({
  year: { type: Number, required: true },
  days: { type: Array, default: () => [] },
  selected: { type: String, default: null },
})
const emit = defineEmits(['select'])

const weeks = computed(() => buildYearGrid(props.year, props.days))
const months = computed(() => monthStarts(weeks.value))
const CELL = 12
const GAP = 3
const width = computed(() => weeks.value.length * (CELL + GAP) + 30)
const height = 7 * (CELL + GAP) + 20

const levelClass = [
  'fill-paper-200 dark:fill-ink-700',
  'fill-accent-400/40',
  'fill-accent-400/70',
  'fill-accent-500',
  'fill-accent-700',
]
</script>

<template>
  <div class="overflow-x-auto">
    <svg :viewBox="`0 0 ${width} ${height}`" :width="width" :height="height" class="block">
      <text
        v-for="m in months"
        :key="m.month"
        :x="30 + m.column * (CELL + GAP)"
        y="10"
        class="fill-ink-400 text-[10px]"
      >
        {{ monthName(m.month).slice(0, 3) }}
      </text>
      <text x="0" :y="20 + 1 * (CELL + GAP) + 10" class="fill-ink-400 text-[9px]">Mon</text>
      <text x="0" :y="20 + 3 * (CELL + GAP) + 10" class="fill-ink-400 text-[9px]">Wed</text>
      <text x="0" :y="20 + 5 * (CELL + GAP) + 10" class="fill-ink-400 text-[9px]">Fri</text>
      <g v-for="(week, wi) in weeks" :key="wi">
        <template v-for="(cell, di) in week" :key="di">
          <rect
            v-if="cell"
            :x="30 + wi * (CELL + GAP)"
            :y="20 + di * (CELL + GAP)"
            :width="CELL"
            :height="CELL"
            rx="2"
            :class="[
              levelClass[cell.level],
              cell.has ? 'cursor-pointer hover:stroke-accent-700' : '',
              cell.date === selected ? 'stroke-ink-900 dark:stroke-paper-50' : '',
            ]"
            stroke-width="1.5"
            @click="cell.has && emit('select', cell.date)"
          >
            <title>{{ cell.date }}{{ cell.has ? ` · ${cell.words} words` : '' }}</title>
          </rect>
        </template>
      </g>
    </svg>
  </div>
</template>
