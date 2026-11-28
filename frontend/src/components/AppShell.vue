<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useThemeStore } from '@/stores/theme'
import { navSectionFor } from '@/lib/routes'
import { icons, navItems } from '@/lib/nav'
import DemoBanner from '@/components/DemoBanner.vue'

// The desktop sidebar and the phone top bar. The phone's bottom tabs are PhoneTabBar, rendered
// once by App.vue so they look the same on every page.
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const theme = useThemeStore()

const items = computed(() => navItems(auth))

function isActive(name) {
  return navSectionFor(route.name) === name
}

function signOut() {
  auth.logout().then(() => router.push('/login'))
}
</script>

<template>
  <div class="min-h-dvh md:flex">
    <!-- Desktop sidebar -->
    <aside
      class="hidden md:sticky md:top-0 md:flex md:h-dvh md:w-56 md:shrink-0 md:flex-col md:overflow-y-auto md:border-r md:border-paper-200 md:bg-paper-100/60 md:px-3 md:py-4 dark:md:border-ink-700 dark:md:bg-ink-800/60"
    >
      <RouterLink to="/" class="mb-6 flex items-center gap-2 px-2">
        <img src="/favicon.svg" alt="" class="h-7 w-7 rounded-lg" />
        <span class="text-lg font-semibold tracking-tight">Knowledge</span>
      </RouterLink>
      <nav class="flex flex-col gap-1">
        <RouterLink
          v-for="item in items"
          :key="item.name"
          :to="{ name: item.name }"
          class="flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium"
          :class="
            isActive(item.name)
              ? 'bg-accent-600/10 text-accent-700 dark:text-accent-400'
              : 'text-ink-600 hover:bg-paper-200 dark:text-ink-300 dark:hover:bg-ink-700'
          "
        >
          <svg
            viewBox="0 0 24 24"
            class="h-5 w-5"
            fill="none"
            stroke="currentColor"
            stroke-width="1.8"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <path :d="icons[item.icon]" />
          </svg>
          {{ item.label }}
        </RouterLink>
      </nav>
      <RouterLink
        v-if="auth.canEdit"
        :to="{ name: 'note-new' }"
        class="mt-3 flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-accent-700 hover:bg-paper-200 dark:text-accent-400 dark:hover:bg-ink-700"
        data-action="new-note"
      >
        <svg
          viewBox="0 0 24 24"
          class="h-5 w-5"
          fill="none"
          stroke="currentColor"
          stroke-width="1.8"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path :d="icons.plus" />
        </svg>
        New note
      </RouterLink>
      <div class="mt-auto flex flex-col gap-1 px-1 pt-4 text-xs">
        <RouterLink
          v-if="!auth.isOwner && !auth.canEdit"
          to="/request-access"
          class="btn-ghost justify-start px-2 text-xs"
        >
          Request edit access
        </RouterLink>
        <RouterLink
          v-if="auth.canSeeRaw"
          :to="{ name: 'raw' }"
          class="btn-ghost justify-start px-2 text-xs muted"
          data-action="raw-files"
        >
          Raw files
        </RouterLink>
        <button class="btn-ghost justify-start px-2 text-xs" type="button" @click="theme.toggle()">
          {{ theme.isDark ? 'Light theme' : 'Dark theme' }}
        </button>
        <div class="truncate px-2 muted" :title="auth.user?.email">{{ auth.user?.email }}</div>
        <button class="btn-ghost justify-start px-2 text-xs" type="button" @click="signOut">
          Sign out
        </button>
      </div>
    </aside>

    <!-- overflow-x: clip keeps a stray wide element from widening the whole page. -->
    <main class="min-w-0 flex-1 overflow-x-clip">
      <DemoBanner v-if="auth.isDemo" />
      <!-- Phone top bar -->
      <div
        class="safe-x-4 sticky top-0 z-20 flex items-center justify-between gap-2 border-b border-paper-200 bg-paper-50/95 py-2 backdrop-blur-sm safe-top md:hidden dark:border-ink-700 dark:bg-ink-900/95"
        data-bar="top"
      >
        <RouterLink to="/" class="flex min-w-0 items-center gap-2 font-semibold">
          <img src="/favicon.svg" alt="" class="h-6 w-6 shrink-0 rounded-md" />
          <span class="truncate">Knowledge</span>
        </RouterLink>
        <RouterLink
          v-if="auth.canEdit"
          :to="{ name: 'note-new' }"
          class="btn-ghost -mr-2 shrink-0 p-2 text-accent-700 dark:text-accent-400"
          aria-label="New note"
          title="New note"
          data-action="new-note"
        >
          <svg
            viewBox="0 0 24 24"
            class="h-5 w-5"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <path :d="icons.plus" />
          </svg>
        </RouterLink>
      </div>
      <slot />
    </main>
  </div>
</template>
