<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useThemeStore } from '@/stores/theme'
import { navSectionFor } from '@/lib/routes'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const theme = useThemeStore()

// The phone's More sheet: every section that isn't a bottom tab, plus theme and account.
// It closes on a new page, not on a query change (the diary calendar sets ?year= itself).
const moreOpen = ref(false)
watch(
  () => route.path,
  () => (moreOpen.value = false)
)
function onKey(e) {
  if (e.key === 'Escape') moreOpen.value = false
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))

const items = computed(() => {
  const base = [
    { name: 'home', label: 'Home', icon: 'home', tab: true },
    { name: 'drift', label: 'Drift', icon: 'graph', tab: true },
    { name: 'search', label: 'Search', icon: 'search', tab: true },
    { name: 'maps', label: 'Maps', icon: 'map' },
    { name: 'diary', label: 'Diary', icon: 'calendar', tab: true },
    { name: 'explore', label: 'Explore', icon: 'compass' },
  ]
  if (auth.isOwner) base.push({ name: 'users', label: 'Users', icon: 'users' })
  return base
})
// Phone: four tabs, the rest of the sections at the top of the More sheet.
const tabs = computed(() => items.value.filter((i) => i.tab))
const moreItems = computed(() => {
  const rest = items.value.filter((i) => !i.tab)
  if (auth.canSeeRaw) rest.push({ name: 'raw', label: 'Raw files', icon: 'file', raw: true })
  return rest
})

function isActive(name) {
  return navSectionFor(route.name) === name
}
const moreActive = computed(
  () =>
    moreOpen.value ||
    moreItems.value.some((i) => isActive(i.name)) ||
    String(route.name || '').startsWith('raw')
)

function signOut() {
  auth.logout().then(() => router.push('/login'))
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
  file: 'M14 3H6v18h12V7l-4-4Zm0 0v4h4M9 12h6m-6 4h6',
  more: 'M5 12h.01M12 12h.01M19 12h.01',
  plus: 'M12 5v14M5 12h14',
  key: 'M15 7a4 4 0 1 1-3.9 4.9L4 19v-3h2v-2h2l1.1-1.1A4 4 0 0 1 15 7Zm1 3h.01',
  sun: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm0-5v2m0 14v2M3 12h2m14 0h2M5.6 5.6 7 7m10 10 1.4 1.4M5.6 18.4 7 17M17 7l1.4-1.4',
  moon: 'M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z',
  signout: 'M15 4h4v16h-4M10 8l-4 4 4 4m-4-4h11',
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
    <main class="min-w-0 flex-1 [overflow-x:clip]">
      <!-- Phone top bar -->
      <div
        class="safe-x-4 sticky top-0 z-20 flex items-center justify-between gap-2 border-b border-paper-200 bg-paper-50/95 py-2 backdrop-blur safe-top md:hidden dark:border-ink-700 dark:bg-ink-900/95"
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

    <div
      v-if="moreOpen"
      class="fixed inset-0 z-20 bg-ink-900/30 md:hidden"
      aria-hidden="true"
      data-sheet-backdrop
      @click="moreOpen = false"
    />
    <!-- Phone bottom: four tabs and More, with the More sheet (when open) stacked just above
         them, so More stays in reach to close it. -->
    <div class="fixed inset-x-0 bottom-0 z-30 flex flex-col-reverse md:hidden">
      <nav
        class="safe-x flex border-t border-paper-200 bg-paper-50/95 backdrop-blur safe-bottom dark:border-ink-700 dark:bg-ink-900/95"
        data-bar="bottom"
      >
        <RouterLink
          v-for="item in tabs"
          :key="item.name"
          :to="{ name: item.name }"
          class="tab"
          :class="isActive(item.name) ? 'text-accent-700 dark:text-accent-400' : 'text-ink-400'"
        >
          <svg
            viewBox="0 0 24 24"
            class="h-6 w-6 shrink-0"
            fill="none"
            stroke="currentColor"
            stroke-width="1.8"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <path :d="icons[item.icon]" />
          </svg>
          <span class="max-w-full truncate">{{ item.label }}</span>
        </RouterLink>
        <button
          type="button"
          class="tab"
          :class="moreActive ? 'text-accent-700 dark:text-accent-400' : 'text-ink-400'"
          aria-haspopup="dialog"
          :aria-expanded="moreOpen"
          data-action="more-tab"
          @click="moreOpen = !moreOpen"
        >
          <svg
            viewBox="0 0 24 24"
            class="h-6 w-6 shrink-0"
            fill="none"
            stroke="currentColor"
            stroke-width="3"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <path :d="icons.more" />
          </svg>
          <span class="max-w-full truncate">More</span>
        </button>
      </nav>

      <div
        v-if="moreOpen"
        role="dialog"
        aria-label="More"
        class="more-sheet safe-x overflow-y-auto rounded-t-2xl border-t border-paper-200 bg-paper-50 shadow-2xl dark:border-ink-700 dark:bg-ink-900"
        data-sheet="more"
      >
        <div class="mx-auto max-w-xl px-4 pb-3 pt-3">
          <div class="mx-auto mb-3 h-1 w-10 rounded-full bg-paper-300 dark:bg-ink-600" />
          <nav class="grid grid-cols-2 gap-2 sm:grid-cols-3" aria-label="More sections">
            <RouterLink
              v-for="item in moreItems"
              :key="item.name"
              :to="{ name: item.name }"
              class="flex min-w-0 items-center gap-3 rounded-xl border px-3 py-3 text-sm font-medium"
              :class="
                isActive(item.name) || (item.raw && String(route.name).startsWith('raw'))
                  ? 'border-accent-500/40 bg-accent-600/10 text-accent-700 dark:text-accent-400'
                  : 'border-paper-200 bg-white text-ink-700 dark:border-ink-700 dark:bg-ink-800 dark:text-paper-200'
              "
              :data-action="item.raw ? 'raw-files' : `more-${item.name}`"
            >
              <svg
                viewBox="0 0 24 24"
                class="h-5 w-5 shrink-0"
                fill="none"
                stroke="currentColor"
                stroke-width="1.8"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <path :d="icons[item.icon]" />
              </svg>
              <span class="truncate">{{ item.label }}</span>
            </RouterLink>
            <RouterLink
              v-if="auth.canEdit"
              :to="{ name: 'note-new' }"
              class="flex min-w-0 items-center gap-3 rounded-xl border border-paper-200 bg-white px-3 py-3 text-sm font-medium text-accent-700 dark:border-ink-700 dark:bg-ink-800 dark:text-accent-400"
              data-action="more-new-note"
            >
              <svg
                viewBox="0 0 24 24"
                class="h-5 w-5 shrink-0"
                fill="none"
                stroke="currentColor"
                stroke-width="1.8"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <path :d="icons.plus" />
              </svg>
              <span class="truncate">New note</span>
            </RouterLink>
            <RouterLink
              v-if="!auth.isOwner && !auth.canEdit"
              to="/request-access"
              class="flex min-w-0 items-center gap-3 rounded-xl border border-paper-200 bg-white px-3 py-3 text-sm font-medium text-ink-700 dark:border-ink-700 dark:bg-ink-800 dark:text-paper-200"
              data-action="more-request-access"
            >
              <svg
                viewBox="0 0 24 24"
                class="h-5 w-5 shrink-0"
                fill="none"
                stroke="currentColor"
                stroke-width="1.8"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <path :d="icons.key" />
              </svg>
              <span class="truncate">Request edit access</span>
            </RouterLink>
          </nav>

          <div
            class="mt-3 flex flex-col divide-y divide-paper-200 rounded-xl border border-paper-200 bg-white text-sm dark:divide-ink-700 dark:border-ink-700 dark:bg-ink-800"
          >
            <button
              type="button"
              class="flex items-center gap-3 px-3 py-3 text-left font-medium"
              data-action="theme-toggle"
              @click="theme.toggle()"
            >
              <svg
                viewBox="0 0 24 24"
                class="h-5 w-5 shrink-0"
                fill="none"
                stroke="currentColor"
                stroke-width="1.8"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <path :d="theme.isDark ? icons.sun : icons.moon" />
              </svg>
              {{ theme.isDark ? 'Light theme' : 'Dark theme' }}
            </button>
            <div class="flex min-w-0 items-center gap-3 px-3 py-3">
              <span class="min-w-0 flex-1 truncate muted" :title="auth.user?.email">
                {{ auth.user?.email }}
              </span>
              <button
                type="button"
                class="btn-ghost -my-1 shrink-0 px-2 py-1"
                data-action="sign-out"
                @click="signOut"
              >
                <svg
                  viewBox="0 0 24 24"
                  class="h-4 w-4"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.8"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                >
                  <path :d="icons.signout" />
                </svg>
                Sign out
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* One bottom tab. Upright on a portrait phone; icon beside the label on a phone held
   sideways, where height is short and width is plenty. */
.tab {
  @apply flex min-w-0 flex-1 flex-col items-center justify-center gap-0.5 px-1 py-2 text-[11px] font-medium;
}
@media (max-height: 539px) {
  .tab {
    @apply flex-row gap-2 py-1.5 text-xs;
  }
}
/* Never taller than the screen above the tab bar; it scrolls instead (a phone held sideways). */
.more-sheet {
  max-height: calc(100dvh - 5rem - env(safe-area-inset-bottom) - env(safe-area-inset-top));
}
@media (max-height: 539px) {
  .more-sheet {
    max-height: calc(100dvh - 3.5rem - env(safe-area-inset-bottom));
  }
}
</style>
