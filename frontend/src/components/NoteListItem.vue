<script setup>
import { computed } from 'vue'
import { noteRoute } from '@/lib/routes'
import { shortDate } from '@/lib/format'
import { effectiveType } from '@/lib/noteTypes'
import TypeDot from '@/components/TypeDot.vue'

const props = defineProps({
  note: { type: Object, required: true },
  showSnippet: { type: Boolean, default: true },
})
const route = computed(() => noteRoute(props.note.path))
const type = computed(() => effectiveType(props.note))
const title = computed(() =>
  props.note.is_diary_day ? props.note.heading || props.note.title : props.note.title
)
const when = computed(() => props.note.date || props.note.updated)
</script>

<template>
  <RouterLink
    :to="route"
    :data-note="note.path"
    class="flex items-start gap-3 rounded-lg px-2 py-2 hover:bg-paper-100 dark:hover:bg-ink-800"
  >
    <TypeDot :type="type" class="mt-2" />
    <div class="min-w-0 flex-1">
      <div class="flex items-baseline justify-between gap-2">
        <span class="truncate font-medium">{{ title }}</span>
        <span v-if="when" class="shrink-0 text-xs muted">{{ shortDate(when) }}</span>
      </div>
      <p
        v-if="showSnippet && (note.snippet || note.summary_short)"
        class="line-clamp-2 text-sm muted"
      >
        <span v-if="note.snippet" class="snippet" v-html="note.snippet" />
        <template v-else>{{ note.summary_short }}</template>
      </p>
      <div v-if="note.maps?.length" class="mt-1 flex flex-wrap gap-1">
        <span v-for="m in note.maps" :key="m" class="text-[11px] muted">#{{ m }}</span>
      </div>
    </div>
  </RouterLink>
</template>

<style scoped>
@reference '../assets/main.css';

.snippet :deep(mark) {
  @apply rounded-sm bg-amber-200/70 px-0.5 text-inherit dark:bg-amber-500/30;
}
</style>
