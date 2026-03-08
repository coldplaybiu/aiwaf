import apiClient from '../index'

export function getAIConfig() {
  return apiClient.get('/ai/config')
}

export function updateAIConfig(payload) {
  return apiClient.put('/ai/config', payload)
}

export function getPromptTemplate() {
  return apiClient.get('/ai/prompt')
}

export function updatePromptTemplate(payload) {
  return apiClient.put('/ai/prompt', payload)
}

export function resetPromptTemplate() {
  return apiClient.post('/ai/prompt/reset')
}

export function previewPrompt(payload) {
  return apiClient.post('/ai/prompt/preview', payload)
}
