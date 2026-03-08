// 文件路径: frontend/src/api/analytics.js
import apiClient from '../index'

export function getAnalyticsOverview(params) {
  return apiClient.get('/analytics/overview', { params })
}

export function getAnalyticsAttackTrends(params) {
  return apiClient.get('/analytics/attack-trends', { params })
}

export function getAnalyticsRuleHits() {
  return apiClient.get('/analytics/rule-hits')
}

export function getAnalyticsAiStats() {
  return apiClient.get('/analytics/ai-stats')
}

export function getAnalyticsGeoDistribution() {
  return apiClient.get('/analytics/geo-distribution')
}

export function exportAnalytics(payload) {
  return apiClient.post('/analytics/export', payload, { responseType: 'blob' })
}
