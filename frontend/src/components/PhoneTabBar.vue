<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useThemeStore } from '@/stores/theme'
import { navSectionFor } from '@/lib/routes'
import { icons, navItems } from '@/lib/nav'

/**
 * The phone's bottom navigation: four tabs and More, floating clear of the screen edges. App.vue
 * renders it once for every signed-in page (Drift and the editor included), outside the page
 * transition, so it has the same size and place everywhere. Pages leave room for it with
 * var(--tabbar-space) (main.css).
 */
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const theme = useThemeStore()

// The More sheet: every section that isn't a tab, plus theme and account. It closes on a new
// page, not on a query change (the diary calendar sets ?year= itself).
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

const items = computed(() => navItems(auth))
const tabs = computed(() => items.value.filter((i) => i.tab))
const moreItems = computed(() => {
  const rest = items.value.filter((i) => !i.tab)
  if (auth.canSeeRaw) rest.push({ name: 'raw', label: 'Raw files', icon: 'file', raw: true })
  return rest
})

const inRaw = computed(() => String(route.name || '').startsWith('raw'))
function isActive(item) {
  return item.raw ? inRaw.value : navSectionFor(route.name) === item.name
}
const moreActive = computed(() => moreOpen.value || moreItems.value.some(isActive))

function signOut() {
  auth.logout().then(() => router.push('/login'))
}
</script>

<template>
  <div v-if="moreOpen" class="tabbar-backdrop" aria-hidden="true" @click="moreOpen = false" />

  <div v-if="moreOpen" role="dialog" aria-label="More" class="more-sheet" data-sheet="more">
    <nav class="grid grid-cols-2 gap-2 sm:grid-cols-3" aria-label="More sections">
      <RouterLink
        v-for="item in moreItems"
        :key="item.name"
        :to="{ name: item.name }"
        class="sheet-link"
        :class="
          isActive(item)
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
        class="sheet-link border-paper-200 bg-white text-accent-700 dark:border-ink-700 dark:bg-ink-800 dark:text-accent-400"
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
        class="sheet-link border-paper-200 bg-white text-ink-700 dark:border-ink-700 dark:bg-ink-800 dark:text-paper-200"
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
        class="flex min-h-11 items-center gap-3 px-3 py-3 text-left font-medium"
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
      <div class="flex min-w-0 items-center gap-3 px-3 py-2">
        <span class="min-w-0 flex-1 truncate muted" :title="auth.user?.email">
          {{ auth.user?.email }}
        </span>
        <button
          type="button"
          class="btn-ghost min-h-11 shrink-0 px-3"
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

  <nav
    class="tabbar"
    :class="{ 'tabbar-drift': route.name === 'drift' }"
    aria-label="Main"
    data-bar="bottom"
  >
    <RouterLink
      v-for="item in tabs"
      :key="item.name"
      :to="{ name: item.name }"
      class="tab"
      :class="{ 'is-active': isActive(item) }"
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
      :class="{ 'is-active': moreActive }"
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
</template>

<style scoped>
@reference '../assets/main.css';

/* A floating bar: clear of the sides and the bottom (on top of the safe areas), one height for
   every page. --tabbar-* live in main.css so pages can leave room for it. */
.tabbar,
.more-sheet {
  position: fixed;
  left: calc(env(safe-area-inset-left) + var(--tabbar-inset-x));
  right: calc(env(safe-area-inset-right) + var(--tabbar-inset-x));
  max-width: 34rem;
  margin-inline: auto;
}
/* Nearly opaque (95% of the page colour) so text scrolling underneath never shows through the
   labels; the blur only softens what little does. */
.tabbar {
  @apply z-30 flex gap-1 rounded-2xl border border-paper-200 bg-paper-50/95 p-1 dark:border-ink-700 dark:bg-ink-900/95;
  bottom: calc(env(safe-area-inset-bottom) + var(--tabbar-inset-b));
  height: var(--tabbar-h);
  box-shadow:
    0 8px 24px -6px rgb(21 23 28 / 0.18),
    0 2px 6px -2px rgb(21 23 28 / 0.1);
  -webkit-backdrop-filter: blur(16px) saturate(1.4);
  backdrop-filter: blur(16px) saturate(1.4);
}
:global(.dark) .tabbar {
  box-shadow:
    0 8px 24px -6px rgb(0 0 0 / 0.55),
    0 2px 6px -2px rgb(0 0 0 / 0.4);
}
/* One tab: at least 44x44, upright on a portrait phone, icon beside the label sideways. */
.tab {
  @apply flex min-h-11 min-w-0 flex-1 flex-col items-center justify-center gap-0.5 rounded-xl px-1 text-[11px] font-medium text-ink-600 transition-colors dark:text-paper-200;
}
.tab.is-active {
  @apply bg-accent-600/10 text-accent-700 dark:text-accent-400;
}
/* Over Drift's dark canvas: the same bar in Drift's glass, dense enough that node labels behind
   it don't compete with the tab labels. */
.tabbar-drift {
  border-color: rgba(255, 255, 255, 0.1);
  background: rgba(10, 13, 28, 0.86);
}
.tabbar-drift .tab {
  color: rgba(255, 255, 255, 0.72);
}
.tabbar-drift .tab.is-active {
  background: rgba(94, 234, 212, 0.12);
  color: #5eead4;
}
@media (max-height: 539px) {
  .tab {
    @apply flex-row gap-2 text-xs;
  }
}
.more-sheet {
  @apply z-30 overflow-y-auto rounded-2xl border border-paper-200 bg-paper-50 p-3 shadow-2xl dark:border-ink-700 dark:bg-ink-900;
  bottom: calc(var(--tabbar-top) + 0.5rem);
  max-height: calc(100dvh - var(--tabbar-top) - env(safe-area-inset-top) - 1.5rem);
}
.sheet-link {
  @apply flex min-h-11 min-w-0 items-center gap-3 rounded-xl border px-3 py-3 text-sm font-medium;
}
.tabbar-backdrop {
  @apply fixed inset-0 z-20 bg-ink-900/30;
}
/* The desktop layout has the sidebar instead. */
@variant md {
  .tabbar,
  .more-sheet,
  .tabbar-backdrop {
    display: none;
  }
}
</style>
