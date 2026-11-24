/**
 * Where to land after signing in. The router guard and the 401 interceptor put the requested
 * path in `?next=`; it must survive both the dev login (a fetch) and the Google round trip
 * (a full-page redirect through the backend), and it must never send the browser off-site.
 */
export const GOOGLE_LOGIN_PATH = '/api/auth/google/login'

/** A same-origin path to return to, or '/' for anything else (absolute URLs, '//host', /login). */
export function safeNext(next) {
  if (typeof next !== 'string' || !next.startsWith('/')) return '/'
  if (next.startsWith('//') || next.startsWith('/\\')) return '/'
  if (next === '/login' || next.startsWith('/login?') || next.startsWith('/login/')) return '/'
  return next
}

/** The backend login URL, carrying the return path so the OAuth callback can honour it. */
export function googleLoginUrl(next) {
  const path = safeNext(next)
  if (path === '/') return GOOGLE_LOGIN_PATH
  return `${GOOGLE_LOGIN_PATH}?next=${encodeURIComponent(path)}`
}
