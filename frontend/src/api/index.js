// 文件路径: frontend/src/api/index.js
import axios from 'axios'
import { message } from 'ant-design-vue'

const ACCESS_TOKEN_KEY = 'access_token'
const REFRESH_TOKEN_KEY = 'refresh_token'

const apiClient = axios.create({
  baseURL: '/api',
  timeout: 15000
})

let isRefreshing = false
let pendingQueue = []

const processQueue = (error, token = '') => {
  pendingQueue.forEach((promise) => {
    if (error) {
      promise.reject(error)
    } else {
      promise.resolve(token)
    }
  })
  pendingQueue = []
}

apiClient.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem(ACCESS_TOKEN_KEY)
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  },
  (error) => Promise.reject(error)
)

apiClient.interceptors.response.use(
  (response) => response.data,
  async (error) => {
    const originalRequest = error.config
    const statusCode = error?.response?.status

    // 登录接口的 401 不走刷新/跳转逻辑，直接抛给调用方处理
    const isLoginRequest = originalRequest?.url?.includes('/auth/login')

    if (statusCode === 401 && !originalRequest._retry && !isLoginRequest) {
      originalRequest._retry = true
      const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY)
      if (!refreshToken) {
        window.location.href = '/login'
        return Promise.reject(error)
      }

      if (isRefreshing) {
        return new Promise((resolve, reject) => {
          pendingQueue.push({ resolve, reject })
        })
          .then((token) => {
            originalRequest.headers.Authorization = `Bearer ${token}`
            return apiClient(originalRequest)
          })
          .catch((err) => Promise.reject(err))
      }

      isRefreshing = true
      try {
        const refreshResp = await axios.post('/api/auth/refresh', { refresh_token: refreshToken })
        const newAccessToken = refreshResp?.data?.data?.access_token
        if (!newAccessToken) {
          throw new Error('刷新Token失败')
        }
        localStorage.setItem(ACCESS_TOKEN_KEY, newAccessToken)
        processQueue(null, newAccessToken)
        originalRequest.headers.Authorization = `Bearer ${newAccessToken}`
        return apiClient(originalRequest)
      } catch (refreshError) {
        processQueue(refreshError, '')
        localStorage.removeItem(ACCESS_TOKEN_KEY)
        localStorage.removeItem(REFRESH_TOKEN_KEY)
        window.location.href = '/login'
        return Promise.reject(refreshError)
      } finally {
        isRefreshing = false
      }
    }

    // 登录接口的错误由调用方自行处理，不在此全局弹窗
    if (!isLoginRequest) {
      const detail = error?.response?.data?.detail
      const errorMsg = (typeof detail === 'object' ? detail?.message : detail) || error?.response?.data?.message || '请求失败，请稍后重试'
      message.error(errorMsg)
    }
    return Promise.reject(error)
  }
)

export default apiClient
