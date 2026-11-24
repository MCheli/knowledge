<script setup>
import { computed } from 'vue'
import { noteRoute } from '@/lib/routes'
import { typeColor, typeLabel } from '@/lib/noteTypes'
import { plural, shortDate } from '@/lib/format'

const props = defineProps({
  node: { type: Object, required: true },
})
const emit = defineEmits(['close', 'fly'])

const color = computed(() => typeColor(props.node.type))
const route = computed(() => noteRoute(props.node.id))
</script>

<template>
  <aside
    class="drift-panel pointer-events-auto flex max-h-[min(60dvh,34rem)] w-full flex-col gap-3 overflow-y-auto rounded-2xl p-4 text-sm sm:w-80"
    :style="{ '--node-color': color }"
  >
    <header class="flex items-start justify-between gap-3">
      <div class="min-w-0">
        <div
          class="mb-1 flex items-center gap-2 text-[11px] uppercase tracking-wider text-white/60"
        >
          <span class="inline-block h-2.5 w-2.5 rounded-full" :style="{ backgroundColor: color }" />
          {{ typeLabel(node.type) }}
          <span v-if="node.status" class="text-white/40">· {{ node.status }}</span>
        </div>
        <h2 class="text-lg font-semibold leading-tight text-white">{{ node.title }}</h2>
      </div>
      <button
        type="button"
        class="drift-icon-btn -mr-1 -mt-1"
        aria-label="Close"
        @click="emit('close')"
      >
        <svg viewBox="0 0 24 24" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M6 6l12 12M18 6 6 18" />
        </svg>
      </button>
    </header>
    <p v-if="node.summary_short" class="leading-relaxed text-white/85">{{ node.summary_short }}</p>
    <p v-else class="italic text-white/40">No summary.</p>
    <div v-if="node.maps.length" class="flex flex-wrap gap-1.5">
      <span v-for="m in node.maps" :key="m" class="drift-chip">{{ m }}</span>
    </div>
    <dl class="grid grid-cols-3 gap-2 text-xs text-white/60">
      <div>
        <dt class="text-white/40">Words</dt>
        <dd class="text-white/85">{{ node.size_words }}</dd>
      </div>
      <div>
        <dt class="text-white/40">Links</dt>
        <dd class="text-white/85">{{ plural(node.degree, 'edge') }}</dd>
      </div>
      <div v-if="node.updated">
        <dt class="text-white/40">Updated</dt>
        <dd class="text-white/85">{{ shortDate(node.updated) }}</dd>
      </div>
    </dl>
    <div class="mt-1 flex flex-wrap gap-2">
      <RouterLink :to="route" class="drift-btn drift-btn-primary">Open note</RouterLink>
      <button type="button" class="drift-btn" @click="emit('fly')">Fly here</button>
    </div>
  </aside>
</template>
