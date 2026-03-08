import apiClient from '../index'

export function getSites() {
  return apiClient.get('/sites')
}

export function getSiteDetail(siteId) {
  return apiClient.get(`/sites/${siteId}`)
}

export function createSite(payload) {
  return apiClient.post('/sites', payload)
}

export function updateSite(siteId, payload) {
  return apiClient.put(`/sites/${siteId}`, payload)
}

export function deleteSite(siteId) {
  return apiClient.delete(`/sites/${siteId}`, { params: { confirm: true } })
}

export function updateSiteStatus(siteId, enabled) {
  return apiClient.put(`/sites/${siteId}/status`, null, { params: { enabled } })
}

export function getSiteStats(siteId) {
  return apiClient.get(`/sites/${siteId}/stats`)
}
