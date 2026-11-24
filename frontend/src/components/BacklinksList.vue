<script setup>
import { computed } from 'vue'
import { kindLabel, shortDate } from '@/lib/format'
import { effectiveType } from '@/lib/noteTypes'
import { noteRoute } from '@/lib/routes'
import TypeDot from '@/components/TypeDot.vue'

const props = defineProps({
  backlinks: { type: Array, default: () => [] },
})
const items = computed(() =>
  props.backlinks.map((b) => ({
    ...b,
    route: noteRoute(b.path),
    type: effectiveType(b),
    label: b.is_diary_day ? b.heading || b.title : b.title,
    kinds: b.kinds.map(kindLabel).filter((k) => k !== 'mention'),
  }))
)
</script>

<template>
  <section>
    <h2 class="section-title">Linked from</h2>
    <p v-if="!items.length" class="text-sm muted">Nothing links here yet.</p>
    <ul v-else class="divide-y divide-paper-200 dark:divide-ink-700">
      <li v-for="b in items" :key="b.path" class="py-2">
        <div class="flex items-center gap-2">
          <TypeDot :type="b.type" />
          <RouterLink
            :to="b.route"
            :data-note="b.path"
            class="font-medium text-accent-700 hover:underline dark:text-accent-400"
          >
            {{ b.label }}
          </RouterLink>
          <span v-if="b.date && !b.is_diary_day" class="text-xs muted">{{
            shortDate(b.date)
          }}</span>
          <span v-for="k in b.kinds" :key="k" class="chip">{{ k }}</span>
        </div>
        <p v-for="(c, i) in b.contexts.slice(0, 2)" :key="i" class="ml-5 text-sm muted">
          {{ c }}
        </p>
      </li>
    </ul>
  </section>
</template>
