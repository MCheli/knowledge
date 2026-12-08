import { useAuthStore } from '@/stores/auth'

export const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { public: true, bare: true },
  },
  { path: '/', name: 'home', component: () => import('@/views/HomeView.vue') },
  { path: '/search', name: 'search', component: () => import('@/views/SearchView.vue') },
  { path: '/maps', name: 'maps', component: () => import('@/views/MapsView.vue') },
  {
    path: '/maps/:name',
    name: 'map',
    component: () => import('@/views/MapView.vue'),
    props: true,
  },
  { path: '/diary', name: 'diary', component: () => import('@/views/DiaryView.vue') },
  {
    path: '/diary/:date(\\d{4}-\\d{2}-\\d{2})',
    name: 'diary-day',
    component: () => import('@/views/DiaryDayView.vue'),
    props: true,
  },
  { path: '/explore', name: 'explore', component: () => import('@/views/ExploreView.vue') },
  {
    path: '/notes/:path(.*)',
    name: 'note',
    component: () => import('@/views/NoteView.vue'),
    props: true,
  },
  // The editor: full screen (no shell), CodeMirror loads lazily with this chunk only.
  {
    path: '/edit/:path(.*)',
    name: 'note-edit',
    component: () => import('@/views/NoteEditView.vue'),
    props: true,
    meta: { bare: true, editor: true },
  },
  {
    path: '/new',
    name: 'note-new',
    component: () => import('@/views/NewNoteView.vue'),
    meta: { editor: true },
  },
  {
    path: '/request-access',
    name: 'request-access',
    component: () => import('@/views/RequestAccessView.vue'),
  },
  {
    path: '/users',
    name: 'users',
    component: () => import('@/views/UsersView.vue'),
    meta: { owner: true },
  },
  // Raw files: owner only, and only when the server has the raw folder mounted.
  {
    path: '/raw',
    name: 'raw',
    component: () => import('@/views/RawView.vue'),
    meta: { owner: true, raw: true },
  },
  // Files open at /raw?path=<file> too; older /raw/file links land there.
  { path: '/raw/file', redirect: (to) => ({ name: 'raw', query: to.query }) },
  {
    path: '/raw/transcripts',
    name: 'raw-transcripts',
    component: () => import('@/views/RawTranscriptsView.vue'),
    meta: { owner: true, raw: true },
  },
  {
    path: '/raw/transcripts/:date(\\d{4}-\\d{2}-\\d{2})',
    name: 'raw-transcript-day',
    component: () => import('@/views/RawTranscriptDayView.vue'),
    props: true,
    meta: { owner: true, raw: true },
  },
  // Drift: the 3D graph (signed in) and the ambient kiosk slide (API key in the URL fragment).
  // Both load the 3D code lazily so the reader pages stay light.
  {
    path: '/drift',
    name: 'drift',
    component: () => import('@/views/DriftView.vue'),
    meta: { bare: true },
  },
  {
    path: '/ambient',
    name: 'ambient',
    component: () => import('@/views/AmbientView.vue'),
    meta: { public: true, bare: true, kiosk: true },
  },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

// Where the router is heading while a navigation is still resolving (guards, lazy page chunks),
// or null. A page that rewrites its own URL checks it, so it doesn't cancel the user's tap.
let pendingTo = null
export function navigatingTo() {
  return pendingTo
}

export function installGuards(router) {
  router.beforeEach((to) => {
    pendingTo = to
  })
  router.afterEach(() => {
    pendingTo = null
  })
  router.onError(() => {
    pendingTo = null
  })
  router.beforeEach(async (to) => {
    // The kiosk has no session cookie; probing /api/me would only fail.
    if (to.meta.kiosk) return true
    const auth = useAuthStore()
    if (!auth.initialized) await auth.init()
    if (to.meta.public) return true
    if (!auth.user) return { name: 'login', query: { next: to.fullPath } }
    if (to.meta.owner && (!auth.isOwner || auth.isDemo)) return { name: 'home' }
    if (to.meta.editor && !auth.canEdit) return { name: 'home' }
    if (to.meta.raw && !auth.canSeeRaw) return { name: 'home' }
    return true
  })
}
