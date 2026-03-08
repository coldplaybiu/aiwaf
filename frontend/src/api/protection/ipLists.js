// 文件路径: frontend/src/api/ipLists.js
import apiClient from '../index'

export function getIPBlacklist(params) {
  return apiClient.get('/ip/blacklist', { params })
}

export function addIPBlacklist(payload) {
  return apiClient.post('/ip/blacklist', payload)
}

export function deleteIPBlacklist(id) {
  return apiClient.delete(`/ip/blacklist/${id}`)
}

export function batchDeleteIPBlacklist(ids) {
  return apiClient.delete('/ip/blacklist/batch', { data: { ids } })
}

export function getIPWhitelist(params) {
  return apiClient.get('/ip/whitelist', { params })
}

export function addIPWhitelist(payload) {
  return apiClient.post('/ip/whitelist', payload)
}

export function deleteIPWhitelist(id) {
  return apiClient.delete(`/ip/whitelist/${id}`)
}

export function batchDeleteIPWhitelist(ids) {
  return apiClient.delete('/ip/whitelist/batch', { data: { ids } })
}
