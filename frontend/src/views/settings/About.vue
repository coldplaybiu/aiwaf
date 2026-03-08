<template>
  <div class="page-container">
    <PageHeader title="关于系统" description="系统信息、系统设置与数据管理" />

    <a-card title="系统信息" class="mb-12">
      <a-descriptions :column="2" bordered size="small">
        <a-descriptions-item label="项目名称">{{ about.project_name || 'AI-WAF' }}</a-descriptions-item>
        <a-descriptions-item label="版本号">{{ about.version || '-' }}</a-descriptions-item>
        <a-descriptions-item label="运行时间">{{ uptimeText }}</a-descriptions-item>
        <a-descriptions-item label="Python版本">{{ about.python_version || '-' }}</a-descriptions-item>
        <a-descriptions-item label="操作系统">{{ about.os || '-' }}</a-descriptions-item>
        <a-descriptions-item label="数据库版本">{{ about.database_version || '-' }}</a-descriptions-item>
        <a-descriptions-item label="Redis版本">{{ about.redis_version || '-' }}</a-descriptions-item>
        <a-descriptions-item label="前端版本">{{ about.frontend_version || '-' }}</a-descriptions-item>
      </a-descriptions>
    </a-card>

    <a-card v-if="isAdmin" title="系统设置" class="mb-12">
      <a-form layout="vertical">
        <a-row :gutter="16">
          <a-col :span="8"><a-form-item label="日志保留天数"><a-input-number v-model:value="form.log_retention_days" :min="1" :max="3650" style="width:100%" /></a-form-item></a-col>
          <a-col :span="8"><a-form-item label="自动封禁阈值"><a-input-number v-model:value="form.auto_ban_threshold" :min="1" :max="100000" style="width:100%" /></a-form-item></a-col>
          <a-col :span="8"><a-form-item label="自动封禁时长(秒)"><a-input-number v-model:value="form.auto_ban_duration_seconds" :min="1" style="width:100%" /></a-form-item></a-col>
        </a-row>
        <a-row :gutter="16">
          <a-col :span="8"><a-form-item label="管理员会话有效期(秒)"><a-input-number v-model:value="form.admin_session_ttl" :min="300" style="width:100%" /></a-form-item></a-col>
          <a-col :span="8"><a-form-item label="登录失败锁定次数"><a-input-number v-model:value="form.login_fail_threshold" :min="1" :max="20" style="width:100%" /></a-form-item></a-col>
          <a-col :span="8"><a-form-item label="登录失败锁定时长(秒)"><a-input-number v-model:value="form.login_fail_lock_seconds" :min="60" style="width:100%" /></a-form-item></a-col>
        </a-row>

        <a-space wrap>
          <a-switch v-model:checked="form.access_log_enabled" checked-children="访问日志开" un-checked-children="访问日志关" />
          <a-switch v-model:checked="form.auto_ban_enabled" checked-children="自动封禁开" un-checked-children="自动封禁关" />
          <a-switch v-model:checked="form.hide_server_header" checked-children="隐藏Server头开" un-checked-children="隐藏Server头关" />
        </a-space>

        <div class="mt-12">
          <a-button type="primary" :loading="saving" @click="saveSettings">保存设置</a-button>
        </div>
      </a-form>
    </a-card>

    <a-card v-if="isAdmin" title="数据管理">
      <a-space class="mb-12">
        <a-button type="primary" :loading="backuping" @click="runBackup">备份数据</a-button>
      </a-space>

      <a-table :data-source="about.backups || []" :columns="backupColumns" row-key="filename" size="small" :pagination="{ pageSize: 5 }">
        <template #bodyCell="{ column, record }">
          <template v-if="column.key === 'size'">{{ formatSize(record.size) }}</template>
          <template v-if="column.key === 'actions'">
            <a :href="record.download_url" target="_blank">下载</a>
          </template>
        </template>
      </a-table>

      <a-upload :before-upload="beforeUpload" :show-upload-list="false" accept=".sql">
        <a-button class="mt-12">选择恢复文件（.sql）</a-button>
      </a-upload>
      <div v-if="restoreFileName" class="mt-8">已选择：{{ restoreFileName }}</div>
      <a-popconfirm title="确认执行数据恢复？该操作会覆盖现有数据" ok-text="确认恢复" cancel-text="取消" @confirm="runRestore">
        <a-button danger class="mt-8" :disabled="!restoreFile" :loading="restoring">恢复数据</a-button>
      </a-popconfirm>
    </a-card>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { message } from 'ant-design-vue'
import PageHeader from '../../components/common/PageHeader.vue'
import { backupDatabase, getSystemAbout, getSystemSettings, restoreDatabase, updateSystemSettings } from '../../api/system/system'
import { useAuthStore } from '../../store/auth'

const authStore = useAuthStore()
const isAdmin = computed(() => authStore.user?.role === 'admin')

const saving = ref(false)
const backuping = ref(false)
const restoring = ref(false)
const about = ref({})
const settingsMap = ref({})
const restoreFile = ref(null)
const restoreFileName = ref('')
const uptimeSeconds = ref(0)
let uptimeTimer = null

const form = reactive({
  log_retention_days: 90,
  access_log_enabled: true,
  auto_ban_enabled: true,
  auto_ban_threshold: 10,
  auto_ban_duration_seconds: 1800,
  hide_server_header: true,
  admin_session_ttl: 86400,
  login_fail_threshold: 5,
  login_fail_lock_seconds: 900
})

const backupColumns = [
  { title: '文件名', dataIndex: 'filename', key: 'filename' },
  { title: '大小', key: 'size', width: 120 },
  { title: '时间', dataIndex: 'updated_at', key: 'updated_at', width: 200 },
  { title: '操作', key: 'actions', width: 80 }
]

const uptimeText = computed(() => {
  const total = Math.max(Number(uptimeSeconds.value || 0), 0)
  const days = Math.floor(total / 86400)
  const hours = Math.floor((total % 86400) / 3600)
  const mins = Math.floor((total % 3600) / 60)
  const secs = total % 60
  return `${days}天 ${hours}小时 ${mins}分 ${secs}秒`
})

const parseBool = (v) => String(v).toLowerCase() === 'true'
const parseIntValue = (v, fallback = 0) => {
  const n = Number(v)
  return Number.isFinite(n) ? n : fallback
}

const loadData = async () => {
  const [aboutRes, settingsRes] = await Promise.all([getSystemAbout(), getSystemSettings()])
  about.value = aboutRes.data || {}
  uptimeSeconds.value = Number(about.value.uptime_seconds || 0)

  const items = settingsRes.data?.items || []
  const map = {}
  items.forEach((item) => {
    map[item.key] = item.value
  })
  settingsMap.value = map

  form.log_retention_days = parseIntValue(map.log_retention_days, 90)
  form.access_log_enabled = parseBool(map.access_log_enabled)
  form.auto_ban_enabled = parseBool(map.auto_ban_enabled)
  form.auto_ban_threshold = parseIntValue(map.auto_ban_threshold, 10)
  form.auto_ban_duration_seconds = parseIntValue(map.auto_ban_duration_seconds, 1800)
  form.hide_server_header = parseBool(map.hide_server_header)
  form.admin_session_ttl = parseIntValue(map.admin_session_ttl, 86400)
  form.login_fail_threshold = parseIntValue(map.login_fail_threshold, 5)
  form.login_fail_lock_seconds = parseIntValue(map.login_fail_lock_seconds, 900)
}

const saveSettings = async () => {
  saving.value = true
  try {
    await updateSystemSettings({
      log_retention_days: form.log_retention_days,
      access_log_enabled: form.access_log_enabled,
      auto_ban_enabled: form.auto_ban_enabled,
      auto_ban_threshold: form.auto_ban_threshold,
      auto_ban_duration_seconds: form.auto_ban_duration_seconds,
      hide_server_header: form.hide_server_header,
      admin_session_ttl: form.admin_session_ttl,
      login_fail_threshold: form.login_fail_threshold,
      login_fail_lock_seconds: form.login_fail_lock_seconds
    })
    message.success('系统设置保存成功')
    await loadData()
  } finally {
    saving.value = false
  }
}

const runBackup = async () => {
  backuping.value = true
  try {
    await backupDatabase()
    message.success('备份成功')
    await loadData()
  } finally {
    backuping.value = false
  }
}

const beforeUpload = (file) => {
  restoreFile.value = file
  restoreFileName.value = file.name
  return false
}

const runRestore = async () => {
  if (!restoreFile.value) return
  restoring.value = true
  try {
    await restoreDatabase(restoreFile.value, true)
    message.success('数据恢复成功')
  } finally {
    restoring.value = false
  }
}

const formatSize = (size) => {
  const n = Number(size || 0)
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(2)} KB`
  return `${(n / (1024 * 1024)).toFixed(2)} MB`
}

onMounted(async () => {
  await loadData()
  uptimeTimer = window.setInterval(() => {
    uptimeSeconds.value += 1
  }, 1000)
})

onBeforeUnmount(() => {
  if (uptimeTimer) {
    clearInterval(uptimeTimer)
    uptimeTimer = null
  }
})
</script>

<style scoped>
.mb-12 {
  margin-bottom: 12px;
}

.mt-12 {
  margin-top: 12px;
}

.mt-8 {
  margin-top: 8px;
}
</style>
