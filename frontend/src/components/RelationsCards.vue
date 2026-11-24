<script setup>
import NoteChip from '@/components/NoteChip.vue'

defineProps({
  relations: { type: Array, default: () => [] },
})
</script>

<template>
  <section v-if="relations.length">
    <h2 class="section-title">Relations</h2>
    <div class="grid gap-3 sm:grid-cols-2">
      <div v-for="group in relations" :key="group.relation" class="card">
        <div class="mb-2 text-xs font-semibold uppercase tracking-wide muted">
          {{ group.relation.replace(/_/g, ' ') }}
        </div>
        <div class="flex flex-wrap gap-1.5">
          <NoteChip
            v-for="(t, i) in group.targets"
            :key="i"
            :path="t.path"
            :title="t.alias || t.title"
            :type="t.type"
            :muted="!t.path"
          />
        </div>
      </div>
    </div>
  </section>
</template>
