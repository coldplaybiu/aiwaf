// 文件路径: frontend/src/api/auth.js
import apiClient from './index'

export function login(payload) {
  return apiClient.post('/auth/login', payload)
}

export function logout() {
  return apiClient.post('/auth/logout')
}

export function refreshToken(refreshTokenValue) {
  return apiClient.post('/auth/refresh', { refresh_token: refreshTokenValue })
}

export function profile() {
  return apiClient.get('/auth/profile')
}

export function changePassword(payload) {
  return apiClient.put('/auth/password', payload)
}
