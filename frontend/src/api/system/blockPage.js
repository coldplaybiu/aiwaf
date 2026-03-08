import apiClient from '../index'

export function getBlockPageConfig() {
  return apiClient.get('/block-page/config')
}

export function updateBlockPageConfig(payload) {
  return apiClient.put('/block-page/config', payload)
}

export function resetBlockPageConfig() {
  return apiClient.post('/block-page/reset')
}

export function previewBlockPage(payload) {
  return apiClient.post('/block-page/preview', payload)
}
