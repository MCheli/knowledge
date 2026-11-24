import { api } from './client'

// The Raw area (owner only): the raw dumps folder, read-only, never indexed.
export const list = (path = '') => api.get('/raw/list', { params: { path } })
export const file = (path) => api.get('/raw/file', { params: { path } })
export const transcriptCalendar = () => api.get('/raw/transcripts/calendar')
export const transcriptDay = (date) => api.get(`/raw/transcripts/${date}`)
export const search = (q, path = '') => api.get('/raw/search', { params: { q, path } })

/** A plain link (the session cookie goes along); the server sends it as an attachment. */
export const downloadUrl = (path) => `/api/raw/download?path=${encodeURIComponent(path)}`
