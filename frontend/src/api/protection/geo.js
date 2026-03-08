import apiClient from '../index'

export function getGeoRules() {
  return apiClient.get('/geo/rules')
}

export function createGeoRule(payload) {
  return apiClient.post('/geo/rules', payload)
}

export function updateGeoRule(id, payload) {
  return apiClient.put(`/geo/rules/${id}`, payload)
}

export function deleteGeoRule(id) {
  return apiClient.delete(`/geo/rules/${id}`)
}

export function getGeoCountries() {
  return apiClient.get('/geo/countries')
}

// 一键禁止海外访问
export function getBlockOverseasStatus() {
  return apiClient.get('/geo/block-overseas')
}

export function enableBlockOverseas() {
  return apiClient.post('/geo/block-overseas')
}

export function disableBlockOverseas() {
  return apiClient.delete('/geo/block-overseas')
}
