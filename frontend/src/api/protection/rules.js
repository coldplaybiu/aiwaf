// 文件路径: frontend/src/api/rules.js
import apiClient from '../index'

export function getRules(params) {
  return apiClient.get('/rules', { params })
}

export function createRule(payload) {
  return apiClient.post('/rules', payload)
}

export function getRuleDetail(ruleId) {
  return apiClient.get(`/rules/${ruleId}`)
}

export function updateRule(ruleId, payload) {
  return apiClient.put(`/rules/${ruleId}`, payload)
}

export function deleteRule(ruleId) {
  return apiClient.delete(`/rules/${ruleId}`)
}

export function updateRuleStatus(ruleId, enabled) {
  return apiClient.put(`/rules/${ruleId}/status`, null, { params: { enabled } })
}

export function testRules(payload) {
  return apiClient.post('/rules/test', payload)
}

export function sortRules(payload) {
  return apiClient.put('/rules/sort', payload)
}

export function importRules(payload) {
  return apiClient.post('/rules/import', payload)
}

export function exportRules() {
  return apiClient.get('/rules/export', { responseType: 'blob' })
}
