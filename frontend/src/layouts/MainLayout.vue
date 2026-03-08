<!-- 文件路径: frontend/src/layouts/MainLayout.vue -->
<template>
  <a-layout class="main-layout">
    <a-layout-sider
      class="main-sider"
      :collapsed="collapsed"
      :width="240"
      :collapsed-width="80"
      breakpoint="md"
      @breakpoint="onBreakpoint"
    >
      <div class="sider-logo" @click="goPath('/dashboard')">
        <div class="logo-icon">🛡️</div>
        <span v-if="!collapsed" class="logo-text">AI-WAF</span>
      </div>

      <a-menu
        theme="dark"
        mode="inline"
        :selected-keys="selectedKeys"
        :open-keys="openKeys"
        :items="menuItems"
        @openChange="handleOpenChange"
        @click="handleMenuClick"
      />

      <div class="sider-footer">
        <a-button type="text" class="collapse-btn" @click="toggleCollapsed">
          <template #icon>
            <MenuFoldOutlined v-if="!collapsed" />
            <MenuUnfoldOutlined v-else />
          </template>
          <span v-if="!collapsed">收起导航</span>
        </a-button>
      </div>
    </a-layout-sider>

    <a-layout>
      <a-layout-header class="main-header">
        <a-breadcrumb>
          <a-breadcrumb-item v-for="item in breadcrumbs" :key="item.path">
            {{ item.title }}
          </a-breadcrumb-item>
        </a-breadcrumb>

        <a-dropdown>
          <a-space class="user-trigger">
            <a-avatar>
              <template #icon><UserOutlined /></template>
            </a-avatar>
            <span>{{ authStore.user?.username || '未登录用户' }}</span>
            <DownOutlined />
          </a-space>

          <template #overlay>
            <a-menu @click="onUserMenuClick">
              <a-menu-item key="profile">个人信息</a-menu-item>
              <a-menu-item key="password">修改密码</a-menu-item>
              <a-menu-divider />
              <a-menu-item key="logout">退出登录</a-menu-item>
            </a-menu>
          </template>
        </a-dropdown>
      </a-layout-header>

      <a-layout-content class="main-content">
        <transition name="fade" mode="out-in">
          <router-view />
        </transition>
      </a-layout-content>
    </a-layout>
  </a-layout>

  <a-modal
    v-model:open="passwordModalOpen"
    title="修改密码"
    ok-text="确认修改"
    cancel-text="取消"
    :confirm-loading="passwordSubmitting"
    @ok="submitPasswordChange"
  >
    <a-form layout="vertical">
      <a-form-item label="旧密码">
        <a-input-password v-model:value="passwordForm.oldPassword" placeholder="请输入旧密码" />
      </a-form-item>
      <a-form-item label="新密码">
        <a-input-password v-model:value="passwordForm.newPassword" placeholder="请输入新密码（至少6位）" />
      </a-form-item>
      <a-form-item label="确认新密码">
        <a-input-password v-model:value="passwordForm.confirmPassword" placeholder="请再次输入新密码" />
      </a-form-item>
      <div class="password-strength">
        密码强度：
        <span :class="strengthClass">{{ passwordStrengthText }}</span>
      </div>
    </a-form>
  </a-modal>
</template>

<script setup>
import { computed, h, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { message } from 'ant-design-vue'
import {
  BarChartOutlined,
  DashboardOutlined,
  DownOutlined,
  GlobalOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  RobotOutlined,
  SecurityScanOutlined,
  SettingOutlined,
  UserOutlined
} from '@ant-design/icons-vue'
import { useRoute, useRouter } from 'vue-router'
import { changePassword } from '../api/auth'
import { useAuthStore } from '../store/auth'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

const collapsed = ref(localStorage.getItem('layout:sider-collapsed') === '1')
const openKeys = ref([])
const passwordModalOpen = ref(false)
const passwordSubmitting = ref(false)

const passwordForm = reactive({
  oldPassword: '',
  newPassword: '',
  confirmPassword: ''
})

const currentRole = computed(() => authStore.user?.role || localStorage.getItem('user_role') || 'auditor')

const isAdmin = computed(() => currentRole.value === 'admin')
const isOperator = computed(() => ['admin', 'operator'].includes(currentRole.value))
const isAuditor = computed(() => currentRole.value === 'auditor')

const selectedKeys = computed(() => [route.path])
const breadcrumbs = computed(() => route.matched.filter((m) => m.meta?.title).map((m) => ({ path: m.path, title: m.meta.title })))

const createMenuIcon = (icon) => () => h(icon)

const menuItems = computed(() => {
  const items = [
    {
      key: '/dashboard',
      label: '仪表盘',
      icon: createMenuIcon(DashboardOutlined)
    },
    {
      key: '/sites',
      label: '站点管理',
      icon: createMenuIcon(GlobalOutlined)
    },
    {
      key: '/protection',
      label: '防护中心',
      icon: createMenuIcon(SecurityScanOutlined),
      children: [
        { key: '/logs/attack', label: '攻击事件' },
        { key: '/logs/access', label: '访问日志' },
        { key: '/rules', label: '规则管理' },
        { key: '/ip-blacklist', label: 'IP黑名单' },
        { key: '/ip-whitelist', label: 'IP白名单' },
        { key: '/url-whitelist', label: 'URL白名单' },
        { key: '/rate-limit', label: '频率限制' },
        { key: '/bot-protection', label: '人机验证' },
        { key: '/geo-rules', label: '地理封禁' },
        { key: '/auto-ban', label: 'IP自动封禁' }
      ]
    },
    {
      key: '/ai-center',
      label: 'AI中心',
      icon: createMenuIcon(RobotOutlined),
      children: [
        { key: '/ai-models', label: '模型管理' },
        { key: '/ai-config', label: 'AI配置' },
        { key: '/ai-prompt-templates', label: 'Prompt模板' },
        { key: '/ai-analysis-logs', label: 'AI分析日志' }
      ]
    },
    {
      key: '/analytics/overview',
      label: '统计分析',
      icon: createMenuIcon(BarChartOutlined)
    }
  ]

  if (isOperator.value) {
    items.push({
      key: '/system',
      label: '系统设置',
      icon: createMenuIcon(SettingOutlined),
      children: [
        ...(isAdmin.value ? [{ key: '/users', label: '用户管理' }] : []),
        { key: '/certificates', label: '证书管理' },
        { key: '/notification/channels', label: '通知配置' },
        { key: '/response-detection', label: '响应体检测' },
        { key: '/block-page', label: '拦截页面' },
        { key: '/network-test', label: '网络测试' },
        { key: '/logs/audit', label: '系统日志' },
        { key: '/system/about', label: '关于系统' }
      ]
    })
  } else if (isAuditor.value) {
    items.push({
      key: '/system',
      label: '系统设置',
      icon: createMenuIcon(SettingOutlined),
      children: [
        { key: '/logs/audit', label: '系统日志' },
        { key: '/system/about', label: '关于系统' }
      ]
    })
  }

  return items
})

const passwordStrengthText = computed(() => {
  const pwd = passwordForm.newPassword
  if (pwd.length < 6) return '弱'
  if (/[A-Z]/.test(pwd) && /\d/.test(pwd) && /[^A-Za-z0-9]/.test(pwd) && pwd.length >= 10) return '强'
  return '中'
})

const strengthClass = computed(() => {
  if (passwordStrengthText.value === '强') return 'strong'
  if (passwordStrengthText.value === '中') return 'medium'
  return 'weak'
})

const toggleCollapsed = () => {
  collapsed.value = !collapsed.value
  localStorage.setItem('layout:sider-collapsed', collapsed.value ? '1' : '0')
}

const onBreakpoint = (broken) => {
  if (broken) {
    collapsed.value = true
  }
}

const goPath = (path) => {
  router.push(path)
}

const handleMenuClick = ({ key }) => {
  if (key.startsWith('/')) {
    router.push(key)
  }
}

const handleOpenChange = (keys) => {
  openKeys.value = keys
}

const onUserMenuClick = async ({ key }) => {
  if (key === 'profile') {
    router.push('/profile')
    return
  }
  if (key === 'password') {
    passwordModalOpen.value = true
    return
  }
  if (key === 'logout') {
    await authStore.logout()
    message.success('已退出登录')
    router.replace('/login')
  }
}

const submitPasswordChange = async () => {
  if (!passwordForm.oldPassword || !passwordForm.newPassword || !passwordForm.confirmPassword) {
    message.warning('请完整填写密码信息')
    return
  }
  if (passwordForm.newPassword.length < 6) {
    message.warning('新密码长度至少6位')
    return
  }
  if (passwordForm.newPassword !== passwordForm.confirmPassword) {
    message.warning('两次输入的新密码不一致')
    return
  }

  passwordSubmitting.value = true
  try {
    await changePassword({
      old_password: passwordForm.oldPassword,
      new_password: passwordForm.newPassword
    })
    message.success('密码修改成功，请重新登录')
    passwordModalOpen.value = false
    await authStore.logout()
    router.replace('/login')
  } finally {
    passwordSubmitting.value = false
  }
}

const onResize = () => {
  if (window.innerWidth < 768) {
    collapsed.value = true
  }
}

watch(
  () => route.path,
  () => {
    const parent = route.path.split('/')[1]
    const parentMap = {
      logs: '/protection',
      rules: '/protection',
      'ip-blacklist': '/protection',
      'ip-whitelist': '/protection',
      'url-whitelist': '/protection',
      'rate-limit': '/protection',
      'bot-protection': '/protection',
      'geo-rules': '/protection',
      'auto-ban': '/protection',
      'ai-models': '/ai-center',
      'ai-config': '/ai-center',
      'ai-prompt-templates': '/ai-center',
      'ai-analysis-logs': '/ai-center',
      users: '/system',
      certificates: '/system',
      notification: '/system',
      'response-detection': '/system',
      'block-page': '/system',
      'network-test': '/system',
      system: '/system'
    }
    const parentKey = parentMap[parent]
    if (parentKey && !openKeys.value.includes(parentKey)) {
      openKeys.value = [parentKey]
    }
  },
  { immediate: true }
)

onMounted(async () => {
  onResize()
  window.addEventListener('resize', onResize)
  if (!authStore.user && authStore.accessToken) {
    try {
      await authStore.fetchProfile()
    } catch {
      await authStore.logout()
      router.replace('/login')
    }
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
})
</script>

<style scoped>
.main-layout {
  min-height: 100vh;
  background: #f3f6fb;
}

.main-sider {
  display: flex;
  flex-direction: column;
  background: #001529;
}

.sider-logo {
  height: 64px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  cursor: pointer;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}

.logo-icon {
  font-size: 26px;
}

.logo-text {
  margin-left: 10px;
  font-size: 18px;
  font-weight: 600;
}

.sider-footer {
  margin-top: auto;
  padding: 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
}

.collapse-btn {
  width: 100%;
  color: #d9d9d9;
}

.main-header {
  height: 64px;
  background: #fff;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 20px;
  box-shadow: 0 1px 8px rgba(0, 0, 0, 0.06);
}

.user-trigger {
  cursor: pointer;
}

.main-content {
  padding: 16px;
  min-height: calc(100vh - 64px);
}

.password-strength {
  margin-top: 4px;
  font-size: 13px;
}

.weak {
  color: #f5222d;
}

.medium {
  color: #fa8c16;
}

.strong {
  color: #52c41a;
}
</style>
