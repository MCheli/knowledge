import { api } from './client'

export const listUsers = () => api.get('/users')
export const setRole = (id, role) => api.patch(`/users/${id}`, { role })
export const deleteUser = (id) => api.delete(`/users/${id}`)
export const getAllowlist = () => api.get('/users/allowlist')
export const addAllowlist = (email) => api.post('/users/allowlist', { email })
export const removeAllowlist = (id) => api.delete(`/users/allowlist/${id}`)
export const addGrant = (userId, kind, value) =>
  api.post(`/users/${userId}/grants`, { kind, value })
export const removeGrant = (userId, grantId) => api.delete(`/users/${userId}/grants/${grantId}`)
export const listApiKeys = () => api.get('/api-keys')
export const createApiKey = (name, scope = 'ambient') => api.post('/api-keys', { name, scope })
export const revokeApiKey = (id) => api.delete(`/api-keys/${id}`)
export const getAmbientScope = () => api.get('/settings/ambient-scope')
export const putAmbientScope = (scope) => api.put('/settings/ambient-scope', scope)
export const listAccessRequests = () => api.get('/access-requests')
export const resolveAccessRequest = (id) => api.post(`/access-requests/${id}/resolve`)
export const approveAccessRequest = (id, kind, value) =>
  api.post(`/access-requests/${id}/approve`, { kind, value })
export const dismissAccessRequest = (id) => api.post(`/access-requests/${id}/dismiss`)
export const rebuildIndex = () => api.post('/admin/rebuild')
export const indexStatus = () => api.get('/admin/index')
