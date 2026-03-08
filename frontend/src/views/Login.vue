<!-- 文件路径: frontend/src/views/Login.vue -->
<template>
  <LoginLayout>
    <div class="login-card">
      <div class="logo-wrap">
        <div class="logo">🛡️</div>
        <h1>AI-WAF 管理后台</h1>
      </div>

      <a-form
        layout="vertical"
        :model="formState"
        :rules="rules"
        @finish="handleLogin"
      >
        <a-form-item label="用户名" name="username">
          <a-input v-model:value="formState.username" placeholder="请输入用户名" size="large" />
        </a-form-item>

        <a-form-item label="密码" name="password">
          <a-input-password v-model:value="formState.password" placeholder="请输入密码" size="large" />
        </a-form-item>

        <a-form-item>
          <a-checkbox v-model:checked="formState.remember">记住登录</a-checkbox>
        </a-form-item>

        <a-form-item>
          <a-button type="primary" html-type="submit" size="large" block :loading="authStore.loading">
            登录
          </a-button>
        </a-form-item>
      </a-form>
    </div>
  </LoginLayout>
</template>

<script setup>
import { reactive } from 'vue'
import { message } from 'ant-design-vue'
import { useRoute, useRouter } from 'vue-router'
import LoginLayout from '../layouts/LoginLayout.vue'
import { useAuthStore } from '../store/auth'

const router = useRouter()
const route = useRoute()
const authStore = useAuthStore()

const formState = reactive({
  username: '',
  password: '',
  remember: true
})

const rules = {
  username: [{ required: true, message: '请输入用户名' }],
  password: [
    { required: true, message: '请输入密码' },
    { min: 6, message: '密码至少6位' }
  ]
}

const handleLogin = async () => {
  try {
    await authStore.login({
      username: formState.username,
      password: formState.password
    })
    message.success('登录成功')
    const redirect = route.query.redirect || '/dashboard'
    router.replace(String(redirect))
  } catch (error) {
    const detail = error?.response?.data?.detail
    const errorMsg = (typeof detail === 'object' ? detail?.message : detail) || error?.response?.data?.message || '登录失败，请检查账号密码'
    message.error(errorMsg)
  }
}
</script>

<style scoped>
.login-card {
  width: 420px;
  padding: 32px;
  border-radius: 16px;
  background: rgba(255, 255, 255, 0.96);
  box-shadow: 0 20px 45px rgba(0, 0, 0, 0.18);
}

.logo-wrap {
  text-align: center;
  margin-bottom: 24px;
}

.logo {
  font-size: 48px;
  line-height: 1;
  margin-bottom: 8px;
}

h1 {
  margin: 0;
  font-size: 24px;
  color: #1f2937;
}
</style>
