const DIARY_DAY = /^03-diary\/(\d{4})\/(\d{2})\/(\d{4}-\d{2}-\d{2})\.md$/

/** The in-app route for a vault path: diary days get /diary/<date>, everything else /notes/. */
export function noteRoute(path) {
  const m = DIARY_DAY.exec(path || '')
  if (m) return { name: 'diary-day', params: { date: m[3] } }
  return { name: 'note', params: { path } }
}

/** Turn an href the server rendered (/notes/... or /diary/...) into a route, or null. */
export function routeForHref(href) {
  if (!href || !href.startsWith('/')) return null
  if (href.startsWith('/diary/')) return { name: 'diary-day', params: { date: href.slice(7) } }
  if (href.startsWith('/notes/')) {
    return { name: 'note', params: { path: decodeURIComponent(href.slice(7)) } }
  }
  return { path: href }
}

export function diaryDateFromPath(path) {
  const m = DIARY_DAY.exec(path || '')
  return m ? m[3] : null
}

/**
 * Which navigation item a route belongs to, or null for pages that are not a section (a note
 * page is reached from anywhere, so no item lights up; Home is only Home).
 */
export function navSectionFor(routeName) {
  switch (routeName) {
    case 'home':
    case 'drift':
    case 'search':
    case 'explore':
    case 'users':
      return routeName
    case 'maps':
    case 'map':
      return 'maps'
    case 'diary':
    case 'diary-day':
      return 'diary'
    default:
      return null
  }
}
