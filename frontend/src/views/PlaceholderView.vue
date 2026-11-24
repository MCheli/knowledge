<script setup>
defineProps({
  title: { type: String, required: true },
  body: { type: String, default: '' },
})
</script>

<template>
  <div class="flex min-h-dvh flex-col items-center justify-center gap-3 px-6 text-center">
    <h1 class="text-2xl font-semibold tracking-tight">{{ title }}</h1>
    <p class="max-w-md text-sm muted">{{ body }}</p>
    <RouterLink to="/" class="btn-ghost text-sm">Back to Knowledge</RouterLink>
  </div>
</template>
