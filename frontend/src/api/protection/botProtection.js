import apiClient from '../index'

export function getBotProtectionConfig() {
  return apiClient.get('/bot-protection/config')
}

export function updateBotProtectionConfig(payload) {
  return apiClient.put('/bot-protection/config', payload)
}
