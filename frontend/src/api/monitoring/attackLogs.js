// 文件路径: frontend/src/api/attackLogs.js
import apiClient from '../index'

export function getAttackLogs(params) {
  return apiClient.get('/logs/attacks', { params })
}

export function getAttackLogDetail(id) {
  return apiClient.get(`/logs/attacks/${id}`)
}

export function markFalsePositive(id, isFalsePositive) {
  return apiClient.put(`/logs/attacks/${id}/false-positive`, null, { params: { is_false_positive: isFalsePositive } })
}

export function exportAttackLogs(format = 'csv', filters = {}) {
  return apiClient.post(`/logs/attacks/export?format=${format}`, filters, { responseType: 'blob' })
}

export function batchDeleteAttackLogs(ids) {
  return apiClient.delete('/logs/attacks/batch', { data: { ids } })
}
