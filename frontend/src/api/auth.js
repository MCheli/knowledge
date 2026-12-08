import { api } from './client'

export const me = () => api.get('/me')
export const logout = () => api.post('/auth/logout')
export const config = () => api.get('/auth/config')
export const devLogin = (email) => api.post('/auth/dev-login', { email })
export const demoLogin = () => api.post('/auth/demo')
export const requestEditAccess = (message) => api.post('/access-requests', { message })
