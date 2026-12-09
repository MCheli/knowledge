<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import AppShell from '@/components/AppShell.vue'
import NotePreview from '@/components/NotePreview.vue'
import CommandPalette from '@/components/CommandPalette.vue'
import PhoneTabBar from '@/components/PhoneTabBar.vue'
import { useUpdateCheck } from '@/lib/updateCheck'

const route = useRoute()
const auth = useAuthStore()
const { updateReady, reload } = useUpdateCheck()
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
  <!-- Shown when a new build is live but something is in progress; it reloads by itself the next
       time the app is opened with nothing in progress. -->
  <div
    v-if="updateReady"
    class="update-banner fixed inset-x-0 z-60 flex justify-center px-3 print:hidden"
    role="status"
    data-testid="update-banner"
  >
    <div
      class="flex items-center gap-3 rounded-full bg-ink-900 py-1.5 pl-4 pr-1.5 text-sm text-paper-50 shadow-lg dark:bg-paper-100 dark:text-ink-900"
    >
      New version available
      <button
        type="button"
        class="rounded-full bg-paper-50 px-3 py-1 font-medium text-ink-900 dark:bg-ink-900 dark:text-paper-50"
        @click="reload"
      >
        Refresh
      </button>
    </div>
  </div>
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
.update-banner {
  top: calc(env(safe-area-inset-top) + 0.5rem);
}
</style>
