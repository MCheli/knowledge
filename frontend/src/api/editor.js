import { api } from './client'
import { encodePath } from './notes'

export const editorConfig = () => api.get('/editor/config')
export const getRaw = (path) => api.get(`/notes/${encodePath(path)}/raw`)
/** payload: { front_matter?, body?, text?, base_hash } */
export const saveNote = (path, payload) => api.put(`/notes/${encodePath(path)}`, payload)
/** payload: { folder, title, type?, maps?, front_matter?, body? } */
export const createNote = (payload) => api.post('/notes', payload)
/** payload: { content, section?, base_hash? } */
export const appendToNote = (path, payload) =>
  api.post(`/notes/${encodePath(path)}/append`, payload)

/** The 409 conflict detail, or null for any other error. */
export function conflictOf(error) {
  const detail = error?.response?.status === 409 ? error.response.data?.detail : null
  return detail && detail.code === 'conflict' ? detail : null
}

/** A readable message for an editor error response. */
export function errorMessage(error, fallback = 'Something went wrong') {
  const detail = error?.response?.data?.detail
  if (!detail) return error?.message || fallback
  if (typeof detail === 'string') return detail
  if (detail.message) return detail.source ? `${detail.message} (${detail.source})` : detail.message
  return fallback
}
