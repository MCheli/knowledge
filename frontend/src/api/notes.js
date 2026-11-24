import { api } from './client'

/** Encode a vault path for a URL segment while keeping the slashes. */
export function encodePath(path) {
  return String(path)
    .split('/')
    .map((s) => encodeURIComponent(s))
    .join('/')
}

export const getNote = (path) => api.get(`/notes/${encodePath(path)}`)
export const getBacklinks = (path) => api.get(`/notes/${encodePath(path)}/backlinks`)
export const search = (q, params = {}) => api.get('/search', { params: { q, ...params } })
export const facets = () => api.get('/facets')
export const explore = (params) => api.get('/explore', { params })
export const coMentions = (ids) =>
  api.get('/explore/co-mentions', {
    params: { ids },
    paramsSerializer: { indexes: null },
  })
export const listMaps = () => api.get('/maps')
export const getMap = (name) => api.get(`/maps/${encodeURIComponent(name)}`)
export const diaryCalendar = (year) => api.get('/diary/calendar', { params: year ? { year } : {} })
export const diaryDay = (date) => api.get(`/diary/${date}`)
export const onThisDay = (date) => api.get('/diary/on-this-day', { params: { date } })
export const recent = (params = {}) => api.get('/recent', { params })
export const graph = (params = {}) => api.get('/graph', { params })
export const health = () => api.get('/health')
