import apiClient from '../index'

export function getAutoBanPolicies() {
  return apiClient.get('/auto-ban/policies')
}

export function createAutoBanPolicy(payload) {
  return apiClient.post('/auto-ban/policies', payload)
}

export function updateAutoBanPolicy(id, payload) {
  return apiClient.put(`/auto-ban/policies/${id}`, payload)
}

export function deleteAutoBanPolicy(id) {
  return apiClient.delete(`/auto-ban/policies/${id}`)
}

export function updateAutoBanPolicyStatus(id, enabled) {
  return apiClient.put(`/auto-ban/policies/${id}/status`, null, { params: { enabled } })
}
