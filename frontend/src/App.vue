<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import AppShell from '@/components/AppShell.vue'
import NotePreview from '@/components/NotePreview.vue'
import CommandPalette from '@/components/CommandPalette.vue'
import PhoneTabBar from '@/components/PhoneTabBar.vue'

const route = useRoute()
const auth = useAuthStore()
// Login and the full-screen placeholders render without the navigation shell.
const bare = computed(() => route.meta.bare || !auth.user)
// The phone tab bar sits outside the pages, so every signed-in page (Drift and the editor too)
// gets the same one. Not on the login page or the ambient kiosk.
const tabBar = computed(() => !!auth.user && !route.meta.public)
</script>

<template>
  <RouterView v-if="bare" />
  <AppShell v-else>
    <RouterView v-slot="{ Component }">
      <Transition name="fade" mode="out-in">
        <component :is="Component" />
      </Transition>
    </RouterView>
  </AppShell>
  <PhoneTabBar v-if="tabBar" />
  <template v-if="auth.user">
    <NotePreview />
    <CommandPalette />
  </template>
</template>

<style>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 120ms ease-out;
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
