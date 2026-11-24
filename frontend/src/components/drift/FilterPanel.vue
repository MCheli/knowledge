<script setup>
import { typeColor, typeLabel } from '@/lib/noteTypes'
import { SCOPES } from '@/lib/drift/graphData'

defineProps({
  facets: { type: Object, required: true },
  filters: { type: Object, required: true },
  scope: { type: String, required: true },
  includeDiary: { type: Boolean, required: true },
  hasFilters: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
})
const emit = defineEmits(['close', 'scope', 'diary', 'toggle-type', 'map', 'status', 'clear'])

const scopeLabels = { default: 'Knowledge + maps', knowledge: 'Knowledge only', all: 'Everything' }

function typeOn(filters, type) {
  return !filters.types || filters.types.has(type)
}
</script>

<template>
  <aside
    class="drift-panel pointer-events-auto flex max-h-[70dvh] w-full flex-col gap-4 overflow-y-auto rounded-2xl p-4 text-sm sm:w-72"
  >
    <header class="flex items-center justify-between">
      <h2 class="text-xs font-semibold uppercase tracking-wider text-white/60">Filters</h2>
      <div class="flex items-center gap-1">
        <button
          v-if="hasFilters"
          type="button"
          class="drift-btn px-2 py-1 text-xs"
          @click="emit('clear')"
        >
          Clear
        </button>
        <button type="button" class="drift-icon-btn" aria-label="Close" @click="emit('close')">
          <svg
            viewBox="0 0 24 24"
            class="h-4 w-4"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
          >
            <path d="M6 6l12 12M18 6 6 18" />
          </svg>
        </button>
      </div>
    </header>

    <section>
      <h3 class="drift-label">Scope</h3>
      <div class="flex flex-wrap gap-1.5">
        <button
          v-for="s in SCOPES"
          :key="s"
          type="button"
          class="drift-chip-btn"
          :class="{ 'is-on': scope === s }"
          :disabled="loading"
          @click="emit('scope', s)"
        >
          {{ scopeLabels[s] }}
        </button>
      </div>
      <label class="mt-3 flex items-center gap-2 text-white/80">
        <input
          type="checkbox"
          class="h-4 w-4 accent-[#5eead4]"
          :checked="includeDiary"
          :disabled="loading"
          @change="emit('diary', $event.target.checked)"
        />
        Include diary days
      </label>
    </section>

    <section v-if="facets.types.length">
      <h3 class="drift-label">Types</h3>
      <div class="flex flex-wrap gap-1.5">
        <button
          v-for="t in facets.types"
          :key="t.value"
          type="button"
          class="drift-chip-btn"
          :class="{ 'is-on': typeOn(filters, t.value) }"
          @click="emit('toggle-type', t.value)"
        >
          <span
            class="inline-block h-2 w-2 rounded-full"
            :style="{ backgroundColor: typeColor(t.value) }"
          />
          {{ typeLabel(t.value) }}
          <span class="text-white/40">{{ t.count }}</span>
        </button>
      </div>
    </section>

    <section v-if="facets.maps.length">
      <h3 class="drift-label">Map</h3>
      <select
        class="drift-select"
        :value="filters.map || ''"
        @change="emit('map', $event.target.value || null)"
      >
        <option value="">All maps</option>
        <option v-for="m in facets.maps" :key="m.value" :value="m.value">
          {{ m.value }} ({{ m.count }})
        </option>
      </select>
    </section>

    <section v-if="facets.statuses.length">
      <h3 class="drift-label">Status</h3>
      <select
        class="drift-select"
        :value="filters.status || ''"
        @change="emit('status', $event.target.value || null)"
      >
        <option value="">Any status</option>
        <option v-for="s in facets.statuses" :key="s.value" :value="s.value">
          {{ s.value }} ({{ s.count }})
        </option>
      </select>
    </section>
  </aside>
</template>
