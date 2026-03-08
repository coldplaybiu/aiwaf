// 文件路径: frontend/src/api/accessLogs.js
import apiClient from '../index'

export function getAccessLogs(params) {
  return apiClient.get('/logs/access', { params })
}

export function getAccessLogDetail(id) {
  return apiClient.get(`/logs/access/${id}`)
}

export function exportAccessLogs(format = 'csv', filters = {}) {
  return apiClient.post(`/logs/access/export?format=${format}`, filters, { responseType: 'blob' })
}

export function batchDeleteAccessLogs(ids) {
  return apiClient.delete('/logs/access/batch', { data: { ids } })
}
