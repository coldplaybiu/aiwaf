// 文件路径: frontend/src/api/users.js
import apiClient from '../index'

export function listUsers() {
  return apiClient.get('/users')
}

export function createUser(payload) {
  return apiClient.post('/users', payload)
}

export function updateUser(userId, payload) {
  return apiClient.put(`/users/${userId}`, payload)
}

export function deleteUser(userId) {
  return apiClient.delete(`/users/${userId}`)
}

export function listAuditLogs(params) {
  return apiClient.get('/users/audit-logs', { params })
}
