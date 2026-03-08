import apiClient from '../index'

export function getRateLimitRules() {
  return apiClient.get('/rate-limit/rules')
}

export function createRateLimitRule(payload) {
  return apiClient.post('/rate-limit/rules', payload)
}

export function updateRateLimitRule(id, payload) {
  return apiClient.put(`/rate-limit/rules/${id}`, payload)
}

export function deleteRateLimitRule(id) {
  return apiClient.delete(`/rate-limit/rules/${id}`)
}

export function updateRateLimitRuleStatus(id, enabled) {
  return apiClient.put(`/rate-limit/rules/${id}/status`, null, { params: { enabled } })
}
