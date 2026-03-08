import apiClient from '../index'

export function getAILogs(params) {
  return apiClient.get('/ai/logs', { params })
}

export function getAILogDetail(id) {
  return apiClient.get(`/ai/logs/${id}`)
}
