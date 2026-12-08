/** The app's sections, shared by the desktop sidebar (AppShell) and the phone tab bar. */

/** Every section the user may open, in sidebar order. `tab` marks the phone's four tabs. */
export function navItems(auth) {
  const items = [
    { name: 'home', label: 'Home', icon: 'home', tab: true },
    { name: 'drift', label: 'Drift', icon: 'graph', tab: true },
    { name: 'search', label: 'Search', icon: 'search', tab: true },
    { name: 'maps', label: 'Maps', icon: 'map' },
    { name: 'diary', label: 'Diary', icon: 'calendar', tab: true },
    { name: 'explore', label: 'Explore', icon: 'compass' },
  ]
  if (auth.isOwner && !auth.isDemo) items.push({ name: 'users', label: 'Users', icon: 'users' })
  return items
}

export const icons = {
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

/** The phone layout's media query: the negation of Tailwind's `md` (see src/assets/main.css). */
export const PHONE_QUERY = 'not all and (min-width: 768px) and (min-height: 540px)'
