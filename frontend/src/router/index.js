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
  // Placeholders: another session builds the 3D graph and the ambient display here.
  {
    path: '/drift',
    name: 'drift',
    component: () => import('@/views/PlaceholderView.vue'),
    props: { title: 'Drift', body: 'The 3D graph view lands here.' },
    meta: { bare: true },
  },
  {
    path: '/ambient',
    name: 'ambient',
    component: () => import('@/views/PlaceholderView.vue'),
    props: { title: 'Ambient', body: 'The ambient display slide lands here.' },
    meta: { bare: true },
  },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

export function installGuards(router) {
  router.beforeEach(async (to) => {
    const auth = useAuthStore()
    if (!auth.initialized) await auth.init()
    if (to.meta.public) return true
    if (!auth.user) return { name: 'login', query: { next: to.fullPath } }
    if (to.meta.owner && !auth.isOwner) return { name: 'home' }
    return true
  })
}
