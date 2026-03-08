// 文件路径: frontend/src/api/dashboard.js
import apiClient from '../index'

export function getDashboardOverview() {
  return apiClient.get('/dashboard/overview')
}

export function getDashboardTrends(params) {
  return apiClient.get('/dashboard/trends', { params })
}

export function getDashboardTopIps() {
  return apiClient.get('/dashboard/top-ips')
}

export function getDashboardTopUrls() {
  return apiClient.get('/dashboard/top-urls')
}

export function getDashboardAttackTypes() {
  return apiClient.get('/dashboard/attack-types')
}

export function getDashboardSystemInfo() {
  return apiClient.get('/dashboard/system-info')
}

export function getDashboardAiOverview() {
  return apiClient.get('/dashboard/ai-overview')
}

export function getDashboardProvinceDistribution() {
  return apiClient.get('/dashboard/province-distribution')
}

export function getDashboardMyLocation() {
  return apiClient.get('/dashboard/my-location')
}
