import apiClient from '../index'

export function runNetworkTest(payload) {
  return apiClient.post('/tools/network-test', payload, { timeout: 60000 })
}
