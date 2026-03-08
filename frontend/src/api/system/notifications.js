import apiClient from '../index'

export function getNotificationConfig() {
  return apiClient.get('/notifications/config')
}

export function updateNotificationConfig(payload) {
  return apiClient.put('/notifications/config', payload)
}

export function testNotificationChannel(channelId) {
  return apiClient.post('/notifications/test', { channel_id: channelId })
}

export function getAlertRules() {
  return apiClient.get('/notifications/rules')
}

export function createAlertRule(payload) {
  return apiClient.post('/notifications/rules', payload)
}

export function updateAlertRule(id, payload) {
  return apiClient.put(`/notifications/rules/${id}`, payload)
}

export function deleteAlertRule(id) {
  return apiClient.delete(`/notifications/rules/${id}`)
}
