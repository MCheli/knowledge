<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useThemeStore } from '@/stores/theme'
import { navSectionFor } from '@/lib/routes'

const route = useRoute()
const auth = useAuthStore()
const theme = useThemeStore()
// The phone top bar's ••• menu: Users, Sign out and (owner only) a quiet Raw files link.
const menuOpen = ref(false)
watch(
  () => route.fullPath,
  () => (menuOpen.value = false)
)

const items = computed(() => {
  const base = [
    { name: 'home', label: 'Home', icon: 'home' },
    { name: 'drift', label: 'Drift', icon: 'graph' },
    { name: 'search', label: 'Search', icon: 'search' },
    { name: 'maps', label: 'Maps', icon: 'map' },
    { name: 'diary', label: 'Diary', icon: 'calendar' },
    { name: 'explore', label: 'Explore', icon: 'compass' },
  ]
  if (auth.isOwner) base.push({ name: 'users', label: 'Users', icon: 'users', desktopOnly: true })
  return base
})

function isActive(name) {
  return navSectionFor(route.name) === name
}

const icons = {
  home: 'M3 11.5 12 4l9 7.5M5 10v10h14V10',
  // Three linked notes, like the app icon: the graph view.
  graph:
    'M12 7a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Zm-6.5 13a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Zm13 0a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5ZM10.8 6.9 6.7 13m6.5-6.1 4.1 6.1M8 17.5h8',
  search: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14Zm9 16-4-4',
  map: 'M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2V6Zm6-2v14m6-12v14',
  calendar: 'M4 6h16v14H4V6Zm0 4h16M8 3v5m8-5v5',
  compass: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm3.5-0.5L14 14l-4.5 1.5L11 10l4.5-1.5Z',
  users:
    'M16 19v-1a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v1m14-13a4 4 0 1 1 0 8m6 5v-1a4 4 0 0 0-3-3.9M9 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8Z',
}
</script>

<template>
  <div class="min-h-dvh md:flex">
    <!-- Desktop sidebar -->
    <aside
      class="hidden md:sticky md:top-0 md:flex md:h-dvh md:w-56 md:shrink-0 md:flex-col md:border-r md:border-paper-200 md:bg-paper-100/60 md:px-3 md:py-4 dark:md:border-ink-700 dark:md:bg-ink-800/60"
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
          <path d="M12 5v14M5 12h14" />
        </svg>
        New note
      </RouterLink>
      <div class="mt-auto flex flex-col gap-1 px-1 text-xs">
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
        <button
          class="btn-ghost justify-start px-2 text-xs"
          type="button"
          @click="auth.logout().then(() => $router.push('/login'))"
        >
          Sign out
        </button>
      </div>
    </aside>

    <main class="min-w-0 flex-1">
      <!-- Phone top bar -->
      <div
        class="sticky top-0 z-20 flex items-center justify-between border-b border-paper-200 bg-paper-50/95 px-4 py-2 backdrop-blur safe-top md:hidden dark:border-ink-700 dark:bg-ink-900/95"
      >
        <RouterLink to="/" class="flex items-center gap-2 font-semibold">
          <img src="/favicon.svg" alt="" class="h-6 w-6 rounded-md" />
          Knowledge
        </RouterLink>
        <div class="flex items-center gap-1">
          <button class="btn-ghost px-2 py-1 text-xs" type="button" @click="theme.toggle()">
            {{ theme.isDark ? 'Light' : 'Dark' }}
          </button>
          <RouterLink
            v-if="auth.canEdit"
            :to="{ name: 'note-new' }"
            class="btn-ghost px-2 py-1 text-xs text-accent-700 dark:text-accent-400"
            data-action="new-note"
            >+ New</RouterLink
          >
          <RouterLink
            v-if="!auth.isOwner && !auth.canEdit"
            to="/request-access"
            class="btn-ghost px-2 py-1 text-xs"
            >Access</RouterLink
          >
          <div class="relative">
            <button
              class="btn-ghost px-2 py-1 text-xs"
              type="button"
              aria-label="More"
              aria-haspopup="menu"
              :aria-expanded="menuOpen"
              data-action="phone-menu"
              @click="menuOpen = !menuOpen"
            >
              •••
            </button>
            <template v-if="menuOpen">
              <div class="fixed inset-0 z-30" aria-hidden="true" @click="menuOpen = false" />
              <div
                role="menu"
                class="absolute right-0 z-40 mt-1 flex w-44 flex-col rounded-lg border border-paper-200 bg-white p-1 text-sm shadow-lg dark:border-ink-700 dark:bg-ink-800"
              >
                <div class="truncate px-3 py-1.5 text-xs muted">{{ auth.user?.email }}</div>
                <RouterLink
                  v-if="auth.isOwner"
                  to="/users"
                  role="menuitem"
                  class="btn-ghost justify-start px-3 py-1.5 text-sm"
                  >Users</RouterLink
                >
                <button
                  type="button"
                  role="menuitem"
                  class="btn-ghost justify-start px-3 py-1.5 text-sm"
                  @click="auth.logout().then(() => $router.push('/login'))"
                >
                  Sign out
                </button>
                <RouterLink
                  v-if="auth.canSeeRaw"
                  :to="{ name: 'raw' }"
                  role="menuitem"
                  class="btn-ghost mt-1 justify-start border-t border-paper-200 px-3 py-1.5 text-xs muted dark:border-ink-700"
                  data-action="raw-files"
                  >Raw files</RouterLink
                >
              </div>
            </template>
          </div>
        </div>
      </div>
      <slot />
    </main>

    <!-- Phone bottom nav -->
    <nav
      class="fixed inset-x-0 bottom-0 z-30 flex border-t border-paper-200 bg-paper-50/95 backdrop-blur safe-bottom md:hidden dark:border-ink-700 dark:bg-ink-900/95"
    >
      <RouterLink
        v-for="item in items.filter((i) => !i.desktopOnly)"
        :key="item.name"
        :to="{ name: item.name }"
        class="flex flex-1 flex-col items-center gap-0.5 py-2 text-[11px] font-medium"
        :class="isActive(item.name) ? 'text-accent-700 dark:text-accent-400' : 'text-ink-400'"
      >
        <svg
          viewBox="0 0 24 24"
          class="h-6 w-6"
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
  </div>
</template>
