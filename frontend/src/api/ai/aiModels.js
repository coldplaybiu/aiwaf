import apiClient from '../index'

export function getAIModels() {
  return apiClient.get('/ai/models')
}

export function getAIModelDetail(id) {
  return apiClient.get(`/ai/models/${id}`)
}

export function createAIModel(payload) {
  return apiClient.post('/ai/models', payload)
}

export function updateAIModel(id, payload) {
  return apiClient.put(`/ai/models/${id}`, payload)
}

export function deleteAIModel(id) {
  return apiClient.delete(`/ai/models/${id}`)
}

export function updateAIModelStatus(id, enabled) {
  return apiClient.put(`/ai/models/${id}/status`, null, { params: { enabled } })
}

export function testAIModel(id) {
  return apiClient.post(`/ai/models/${id}/test`)
}

export function getAIModelStats(id) {
  return apiClient.get(`/ai/models/${id}/stats`)
}
