// 文件路径: frontend/src/api/urlWhitelist.js
import apiClient from '../index'

export function listURLWhitelist() {
  return apiClient.get('/url/whitelist')
}

export function addURLWhitelist(payload) {
  return apiClient.post('/url/whitelist', payload)
}

export function updateURLWhitelist(id, payload) {
  return apiClient.put(`/url/whitelist/${id}`, payload)
}

export function deleteURLWhitelist(id) {
  return apiClient.delete(`/url/whitelist/${id}`)
}
