import axios from 'axios'

export const api = axios.create({
  baseURL: '/api',
  withCredentials: true,
  headers: { 'Content-Type': 'application/json' },
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error.response?.status
    const path = window.location.pathname
    // The ambient kiosk has no session; it must never be bounced to the login page. The /me
    // probe is the auth store finding out whether there is a session: the router guard then
    // sends the person to /login?next=... itself, so a hard reload here would only race it.
    const probe = error.config?.url === '/me'
    if (status === 401 && !probe && !path.startsWith('/login') && !path.startsWith('/ambient')) {
      const next = encodeURIComponent(window.location.pathname + window.location.search)
      window.location.href = `/login?next=${next}`
    }
    return Promise.reject(error)
  }
)
