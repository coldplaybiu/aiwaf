// 文件路径: frontend/src/router/index.js
import { h } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import Login from '../views/Login.vue'
import MainLayout from '../layouts/MainLayout.vue'
import IPBlacklist from '../views/protection/IPBlacklist.vue'
import IPWhitelist from '../views/protection/IPWhitelist.vue'
import AttackDetail from '../views/protection/AttackDetail.vue'
import AttackEvents from '../views/protection/AttackEvents.vue'
import AIConfig from '../views/ai/AIConfig.vue'
import AILogs from '../views/ai/AILogs.vue'
import AIModelForm from '../views/ai/AIModelForm.vue'
import AIModels from '../views/ai/AIModels.vue'
import PromptTemplate from '../views/ai/PromptTemplate.vue'
import Analytics from '../views/analytics/Analytics.vue'
import BotProtection from '../views/protection/BotProtection.vue'
import GeoBlocking from '../views/protection/GeoBlocking.vue'
import Dashboard from '../views/Dashboard.vue'
import ResponseDetection from '../views/settings/ResponseDetection.vue'
import Notifications from '../views/settings/Notifications.vue'
import BlockPage from '../views/settings/BlockPage.vue'
import About from '../views/settings/About.vue'
import SystemLogs from '../views/settings/SystemLogs.vue'
import Certificates from '../views/settings/Certificates.vue'
import RuleForm from '../views/protection/RuleForm.vue'
import RuleList from '../views/protection/RuleList.vue'
import RateLimit from '../views/protection/RateLimit.vue'
import AutoBan from '../views/protection/AutoBan.vue'
import RuleTest from '../views/protection/RuleTest.vue'
import SiteForm from '../views/sites/SiteForm.vue'
import SiteList from '../views/sites/SiteList.vue'
import AccessLogs from '../views/logs/AccessLogs.vue'
import NetworkTest from '../views/settings/NetworkTest.vue'
import URLWhitelist from '../views/protection/URLWhitelist.vue'

const createPage = (title) => ({
  name: `${title}Page`,
  render() {
    return h('div', { style: 'padding: 24px; font-size: 16px;' }, `${title}（占位页面）`)
  }
})

const routes = [
  { path: '/login', name: 'login', component: Login, meta: { requiresAuth: false, title: '登录' } },
  {
    path: '/',
    component: MainLayout,
    redirect: '/dashboard',
    children: [
      { path: 'dashboard', name: 'dashboard', component: Dashboard, meta: { title: '仪表盘' } },
      { path: 'sites', name: 'sites', component: SiteList, meta: { title: '站点管理', roles: ['admin', 'operator'] } },
      { path: 'sites/create', name: 'sitesCreate', component: SiteForm, meta: { title: '新增站点', roles: ['admin', 'operator'] } },
      { path: 'sites/:id/edit', name: 'sitesEdit', component: SiteForm, meta: { title: '编辑站点', roles: ['admin', 'operator'] } },
      { path: 'certificates', name: 'certificates', component: Certificates, meta: { title: '证书管理', roles: ['admin', 'operator'] } },
      { path: 'rules', name: 'rules', component: RuleList, meta: { title: '规则管理', roles: ['admin', 'operator'] } },
      { path: 'rules/create', name: 'rulesCreate', component: RuleForm, meta: { title: '新增规则', roles: ['admin', 'operator'] } },
      { path: 'rules/:id/edit', name: 'rulesEdit', component: RuleForm, meta: { title: '编辑规则', roles: ['admin', 'operator'] } },
      { path: 'rules/test', name: 'rulesTest', component: RuleTest, meta: { title: '规则测试', roles: ['admin', 'operator', 'auditor'] } },
      { path: 'ip-blacklist', name: 'ipBlacklist', component: IPBlacklist, meta: { title: 'IP黑名单', roles: ['admin', 'operator'] } },
      { path: 'ip-whitelist', name: 'ipWhitelist', component: IPWhitelist, meta: { title: 'IP白名单', roles: ['admin', 'operator'] } },
      { path: 'url-whitelist', name: 'urlWhitelist', component: URLWhitelist, meta: { title: 'URL白名单', roles: ['admin', 'operator'] } },
      { path: 'rate-limit', name: 'rateLimit', component: RateLimit, meta: { title: '频率限制', roles: ['admin', 'operator'] } },
      { path: 'geo-rules', name: 'geoRules', component: GeoBlocking, meta: { title: '地理封禁', roles: ['admin', 'operator'] } },
      { path: 'auto-ban', name: 'autoBan', component: AutoBan, meta: { title: 'IP自动封禁', roles: ['admin', 'operator'] } },
      { path: 'ai-center', name: 'aiCenter', component: AIModels, meta: { title: 'AI中心', roles: ['admin', 'operator'] } },
      { path: 'ai-models', name: 'aiModels', component: AIModels, meta: { title: '模型管理', roles: ['admin', 'operator'] } },
      { path: 'ai-models/create', name: 'aiModelsCreate', component: AIModelForm, meta: { title: '新增模型', roles: ['admin', 'operator'] } },
      { path: 'ai-models/:id/edit', name: 'aiModelsEdit', component: AIModelForm, meta: { title: '编辑模型', roles: ['admin', 'operator'] } },
      { path: 'ai-config', name: 'aiConfig', component: AIConfig, meta: { title: 'AI配置', roles: ['admin', 'operator'] } },
      { path: 'ai-prompt-templates', name: 'aiPromptTemplates', component: PromptTemplate, meta: { title: 'Prompt模板', roles: ['admin', 'operator'] } },
      { path: 'ai-analysis-logs', name: 'aiAnalysisLogs', component: AILogs, meta: { title: 'AI分析日志', roles: ['admin', 'operator'] } },
      { path: 'ai-routing', name: 'aiRouting', component: createPage('AI路由调度'), meta: { title: 'AI路由调度', roles: ['admin', 'operator'] } },
      { path: 'bot-protection', name: 'botProtection', component: BotProtection, meta: { title: '人机验证', roles: ['admin', 'operator'] } },
      { path: 'response-detection', name: 'responseDetection', component: ResponseDetection, meta: { title: '响应体检测', roles: ['admin', 'operator'] } },
      { path: 'notification/channels', name: 'notificationChannels', component: Notifications, meta: { title: '通知配置', roles: ['admin', 'operator'] } },
      { path: 'notification/rules', name: 'notificationRules', component: Notifications, meta: { title: '告警规则', roles: ['admin', 'operator'] } },
      { path: 'logs/attack', name: 'attackLogs', component: AttackEvents, meta: { title: '攻击事件' } },
      { path: 'logs/attack/:id', name: 'attackDetail', component: AttackDetail, meta: { title: '攻击详情' } },
      { path: 'logs/access', name: 'accessLogs', component: AccessLogs, meta: { title: '访问日志' } },
      { path: 'logs/audit', name: 'auditLogs', component: SystemLogs, meta: { title: '系统日志', roles: ['admin', 'auditor'] } },
      { path: 'analytics/overview', name: 'analyticsOverview', component: Analytics, meta: { title: '统计概览' } },
      { path: 'analytics/trends', name: 'analyticsTrends', component: Analytics, meta: { title: '趋势分析' } },
      { path: 'analytics/top-ips', name: 'analyticsTopIps', component: Analytics, meta: { title: '高风险IP排行' } },
      { path: 'users', name: 'users', component: () => import('../views/settings/Users.vue'), meta: { title: '用户管理', roles: ['admin'] } },
      { path: 'roles', name: 'roles', component: createPage('角色权限'), meta: { title: '角色权限', roles: ['admin'] } },
      { path: 'block-page', name: 'blockPage', component: BlockPage, meta: { title: '拦截页面', roles: ['admin', 'operator'] } },
      { path: 'network-test', name: 'networkTest', component: NetworkTest, meta: { title: '网络测试', roles: ['admin', 'operator'] } },
      { path: 'system/settings', name: 'systemSettings', component: About, meta: { title: '系统设置', roles: ['admin'] } },
      { path: 'system/about', name: 'systemAbout', component: About, meta: { title: '关于系统' } },
      { path: 'profile', name: 'profile', component: createPage('个人信息'), meta: { title: '个人信息' } }
    ]
  },
  { path: '/:pathMatch(.*)*', name: 'notFound', component: createPage('页面不存在'), meta: { requiresAuth: false, title: '页面不存在' } }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach((to, _, next) => {
  const token = localStorage.getItem('access_token')
  const role = localStorage.getItem('user_role') || ''
  const requiresAuth = to.meta.requiresAuth !== false

  if (requiresAuth && !token) {
    next({ path: '/login', query: { redirect: to.fullPath } })
    return
  }

  if (to.path === '/login' && token) {
    next('/dashboard')
    return
  }

  if (Array.isArray(to.meta.roles) && to.meta.roles.length > 0 && role && !to.meta.roles.includes(role)) {
    next('/dashboard')
    return
  }

  next()
})

export default router
