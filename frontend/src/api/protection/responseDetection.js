import apiClient from '../index'

export function getResponseDetectionRules() {
  return apiClient.get('/response-detection/rules')
}

export function createResponseDetectionRule(payload) {
  return apiClient.post('/response-detection/rules', payload)
}

export function updateResponseDetectionRule(id, payload) {
  return apiClient.put(`/response-detection/rules/${id}`, payload)
}

export function deleteResponseDetectionRule(id) {
  return apiClient.delete(`/response-detection/rules/${id}`)
}

export function updateResponseDetectionRuleStatus(id, enabled) {
  return apiClient.put(`/response-detection/rules/${id}/status`, null, { params: { enabled } })
}
