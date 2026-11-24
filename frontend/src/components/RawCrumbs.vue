<script setup>
defineProps({
  crumbs: { type: Array, default: () => [] },
  // The last crumb is a file: shown as text, not a folder link.
  file: { type: Boolean, default: false },
})
</script>

<template>
  <nav class="flex min-w-0 flex-wrap items-center gap-1 text-sm" aria-label="Breadcrumbs">
    <template v-for="(c, i) in crumbs" :key="c.path">
      <span v-if="i" class="muted">/</span>
      <span
        v-if="i === crumbs.length - 1 && (file || i > 0)"
        class="break-all font-medium"
        aria-current="page"
        >{{ c.name }}</span
      >
      <RouterLink
        v-else
        :to="{ name: 'raw', query: c.path ? { path: c.path } : {} }"
        class="break-all text-accent-700 hover:underline dark:text-accent-400"
        >{{ c.name }}</RouterLink
      >
    </template>
  </nav>
</template>
