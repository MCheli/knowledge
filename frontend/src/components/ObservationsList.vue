<script setup>
defineProps({
  observations: { type: Array, default: () => [] },
})
</script>

<template>
  <section v-if="observations.length">
    <h2 class="section-title">Observations</h2>
    <div class="card space-y-3">
      <div v-for="group in observations" :key="group.category">
        <div class="mb-1 text-xs font-semibold uppercase tracking-wide muted">
          {{ group.category }}
        </div>
        <ul class="space-y-1 text-[0.95rem] leading-6">
          <li v-for="(item, i) in group.items" :key="i" class="flex gap-2">
            <span class="mt-2.5 h-1.5 w-1.5 shrink-0 rounded-full bg-accent-500" />
            <span>{{ item }}</span>
          </li>
        </ul>
      </div>
    </div>
  </section>
</template>
