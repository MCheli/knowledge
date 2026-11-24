import axios from 'axios'
import { api } from './client'

/** Signed-in calls (session cookie). */
export const getGraph = (params = {}) => api.get('/graph', { params })
export const getLayout = (scope = 'default') => api.get('/graph/layout', { params: { scope } })
export const putLayout = (scope, positions) =>
  api.put('/graph/layout', { positions }, { params: { scope } })

/**
 * The ambient kiosk client: the key travels only in the X-API-Key header, never in the URL, and
 * a 401 must not bounce the kiosk to the login page, so this is a separate axios instance.
 */
export function ambientClient(key) {
  const client = axios.create({
    baseURL: '/api',
    withCredentials: false,
    headers: { 'X-API-Key': key, 'Content-Type': 'application/json' },
    timeout: 20000,
  })
  return {
    me: () => client.get('/me'),
    graph: (params = {}) => client.get('/graph', { params }),
    layout: (scope = 'default') => client.get('/graph/layout', { params: { scope } }),
    health: () => client.get('/health'),
  }
}
