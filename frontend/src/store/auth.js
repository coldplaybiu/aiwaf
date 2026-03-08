// 文件路径: frontend/src/store/auth.js
import { defineStore } from 'pinia'
import { login as loginApi, logout as logoutApi, profile as profileApi } from '../api/auth'

const ACCESS_TOKEN_KEY = 'access_token'
const REFRESH_TOKEN_KEY = 'refresh_token'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    accessToken: localStorage.getItem(ACCESS_TOKEN_KEY) || '',
    refreshToken: localStorage.getItem(REFRESH_TOKEN_KEY) || '',
    user: JSON.parse(localStorage.getItem('user_profile') || 'null'),
    loading: false
  }),
  getters: {
    isLoggedIn: (state) => Boolean(state.accessToken)
  },
  actions: {
    setTokens(accessToken, refreshToken) {
      this.accessToken = accessToken
      this.refreshToken = refreshToken
      localStorage.setItem(ACCESS_TOKEN_KEY, accessToken)
      localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken)
    },
    clearAuth() {
      this.accessToken = ''
      this.refreshToken = ''
      this.user = null
      localStorage.removeItem(ACCESS_TOKEN_KEY)
      localStorage.removeItem(REFRESH_TOKEN_KEY)
      localStorage.removeItem('user_role')
      localStorage.removeItem('user_profile')
    },
    async login(payload) {
      this.loading = true
      try {
        const res = await loginApi(payload)
        const data = res.data || {}
        this.setTokens(data.access_token, data.refresh_token)
        try {
          await this.fetchProfile()
        } catch {
          this.user = this.user || { username: payload?.username || 'admin' }
        }
        return res
      } finally {
        this.loading = false
      }
    },
    async fetchProfile() {
      if (!this.accessToken) {
        return null
      }
      const res = await profileApi()
      this.user = res.data || null
      if (this.user?.role) {
        localStorage.setItem('user_role', this.user.role)
      }
      localStorage.setItem('user_profile', JSON.stringify(this.user || null))
      return this.user
    },
    async logout() {
      try {
        if (this.accessToken) {
          await logoutApi()
        }
      } finally {
        this.clearAuth()
      }
    }
  }
})
