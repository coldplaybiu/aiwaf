import apiClient from '../index'

export function getSystemSettings() {
  return apiClient.get('/system/settings')
}

export function updateSystemSettings(payload) {
  return apiClient.put('/system/settings', payload)
}

export function backupDatabase() {
  return apiClient.post('/system/backup')
}

export function restoreDatabase(file, confirm = true) {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('confirm', String(confirm))
  return apiClient.post('/system/restore', formData, {
    headers: { 'Content-Type': 'multipart/form-data' }
  })
}

export function getSystemAbout() {
  return apiClient.get('/system/about')
}

export function getSystemLogs(params) {
  return apiClient.get('/system/logs', { params })
}
