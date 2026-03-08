import apiClient from '../index'

export function getCertificates() {
  return apiClient.get('/certificates')
}

export function getCertificateDetail(certificateId) {
  return apiClient.get(`/certificates/${certificateId}`)
}

export function uploadCertificate(payload) {
  return apiClient.post('/certificates', payload)
}

export function deleteCertificate(certificateId) {
  return apiClient.delete(`/certificates/${certificateId}`)
}
