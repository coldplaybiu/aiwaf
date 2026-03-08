<template>
  <div>
    <PageHeader title="频率限制" description="基于滑动窗口的请求频控策略">
      <template #actions>
        <a-button type="primary" @click="openCreate">添加规则</a-button>
      </template>
    </PageHeader>

    <a-card>
      <a-table :loading="loading" :columns="columns" :data-source="rows" row-key="id" :pagination="{ pageSize: 20 }">
        <template #bodyCell="{ column, record }">
          <template v-if="column.key === 'http_methods'">
            <a-space wrap>
              <a-tag v-for="method in record.http_methods" :key="method" :color="methodColor(method)">{{ method }}</a-tag>
            </a-space>
          </template>

          <template v-if="column.key === 'action'">
            <a-tag :color="actionColor(record.action)">{{ actionText(record.action) }}</a-tag>
          </template>

          <template v-if="column.key === 'site_id'">
            <span>{{ siteName(record.site_id) }}</span>
          </template>

          <template v-if="column.key === 'enabled'">
            <a-switch :checked="record.enabled" @change="(checked) => onToggleStatus(record, checked)" />
          </template>

          <template v-if="column.key === 'actions'">
            <a-space>
              <a-button type="link" size="small" @click="openEdit(record)">编辑</a-button>
              <a-popconfirm title="确认删除该规则吗？" ok-text="删除" cancel-text="取消" @confirm="onDelete(record)">
                <a-button type="link" size="small" danger>删除</a-button>
              </a-popconfirm>
            </a-space>
          </template>
        </template>
      </a-table>
    </a-card>

    <a-modal
      v-model:open="modalOpen"
      :title="editingId ? '编辑规则' : '添加规则'"
      ok-text="保存"
      cancel-text="取消"
      :confirm-loading="submitting"
      @ok="submit"
    >
      <a-form layout="vertical">
        <a-form-item label="规则名称" required>
          <a-input v-model:value="form.name" placeholder="如 登录接口限流" />
        </a-form-item>

        <a-form-item label="适用URL路径" required>
          <a-input v-model:value="form.path_pattern" placeholder="默认 *，支持 re:^/api/auth/login$" />
        </a-form-item>

        <a-form-item label="HTTP方法" required>
          <a-checkbox-group v-model:value="form.http_methods" :options="methodOptions" />
        </a-form-item>

        <a-row :gutter="12">
          <a-col :span="12">
            <a-form-item label="时间窗口(秒)" required>
              <a-input-number v-model:value="form.time_window" :min="1" :max="86400" style="width: 100%" />
            </a-form-item>
          </a-col>
          <a-col :span="12">
            <a-form-item label="最大请求数" required>
              <a-input-number v-model:value="form.max_requests" :min="1" :max="1000000" style="width: 100%" />
            </a-form-item>
          </a-col>
        </a-row>

        <a-form-item label="触发动作" required>
          <a-select v-model:value="form.action">
            <a-select-option value="block">🚫 直接拦截(block)</a-select-option>
            <a-select-option value="captcha">🤖 人机验证(captcha)</a-select-option>
            <a-select-option value="delay">⏳ 延迟响应(delay)</a-select-option>
            <a-select-option value="temp_ban">⛔ 临时封禁(temp_ban)</a-select-option>
          </a-select>
        </a-form-item>

        <a-form-item v-if="form.action === 'delay'" label="延迟秒数">
          <a-input-number v-model:value="form.delay_seconds" :min="0" :max="120" style="width: 100%" />
        </a-form-item>

        <a-form-item v-if="form.action === 'temp_ban'" label="封禁时长(秒)">
          <a-input-number v-model:value="form.ban_duration" :min="1" :max="604800" style="width: 100%" />
        </a-form-item>

        <a-form-item label="关联站点">
          <a-select v-model:value="form.site_id" allow-clear placeholder="留空表示全局规则">
            <a-select-option v-for="site in sites" :key="site.id" :value="site.id">{{ site.name }}</a-select-option>
          </a-select>
        </a-form-item>
      </a-form>
    </a-modal>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { message } from 'ant-design-vue'
import PageHeader from '../../components/common/PageHeader.vue'
import { getSites } from '../../api/system/sites'
import {
  createRateLimitRule,
  deleteRateLimitRule,
  getRateLimitRules,
  updateRateLimitRule,
  updateRateLimitRuleStatus
} from '../../api/protection/rateLimit'

const loading = ref(false)
const submitting = ref(false)
const modalOpen = ref(false)
const editingId = ref(null)
const rows = ref([])
const sites = ref([])

const methodOptions = ['ALL', 'GET', 'POST', 'PUT', 'DELETE', 'PATCH']

const form = reactive({
  name: '',
  path_pattern: '*',
  http_methods: ['ALL'],
  time_window: 60,
  max_requests: 100,
  action: 'block',
  delay_seconds: 3,
  ban_duration: 1800,
  site_id: undefined,
  enabled: true
})

const columns = [
  { title: '规则名称', dataIndex: 'name', key: 'name', width: 140 },
  { title: '适用路径', dataIndex: 'path_pattern', key: 'path_pattern' },
  { title: 'HTTP方法', key: 'http_methods', width: 170 },
  { title: '时间窗口(秒)', dataIndex: 'time_window', key: 'time_window', width: 110 },
  { title: '最大请求数', dataIndex: 'max_requests', key: 'max_requests', width: 110 },
  { title: '触发动作', key: 'action', width: 140 },
  { title: '关联站点', key: 'site_id', width: 120 },
  { title: '启用', key: 'enabled', width: 80 },
  { title: '操作', key: 'actions', width: 120 }
]

const methodColor = (method) => {
  const map = { GET: 'green', POST: 'blue', PUT: 'purple', DELETE: 'red', PATCH: 'orange', ALL: 'default' }
  return map[method] || 'default'
}

const actionColor = (action) => {
  const map = { block: 'red', captcha: 'gold', delay: 'blue', temp_ban: 'orange' }
  return map[action] || 'default'
}

const actionText = (action) => {
  const map = { block: 'block', captcha: 'captcha', delay: 'delay', temp_ban: 'temp_ban' }
  return map[action] || action
}

const siteName = (siteId) => {
  if (!siteId) return '全局'
  return sites.value.find((item) => item.id === siteId)?.name || `站点#${siteId}`
}

const resetForm = () => {
  editingId.value = null
  Object.assign(form, {
    name: '',
    path_pattern: '*',
    http_methods: ['ALL'],
    time_window: 60,
    max_requests: 100,
    action: 'block',
    delay_seconds: 3,
    ban_duration: 1800,
    site_id: undefined,
    enabled: true
  })
}

const loadData = async () => {
  loading.value = true
  try {
    const [ruleRes, siteRes] = await Promise.all([getRateLimitRules(), getSites()])
    rows.value = ruleRes.data?.items || []
    sites.value = siteRes.data?.items || []
  } finally {
    loading.value = false
  }
}

const openCreate = () => {
  resetForm()
  modalOpen.value = true
}

const openEdit = (record) => {
  editingId.value = record.id
  Object.assign(form, {
    name: record.name,
    path_pattern: record.path_pattern,
    http_methods: record.http_methods || ['ALL'],
    time_window: record.time_window,
    max_requests: record.max_requests,
    action: record.action,
    delay_seconds: record.delay_seconds,
    ban_duration: record.ban_duration,
    site_id: record.site_id ?? undefined,
    enabled: record.enabled
  })
  modalOpen.value = true
}

const submit = async () => {
  if (!form.name.trim() || !form.path_pattern.trim() || !form.http_methods.length) {
    message.warning('请填写完整规则信息')
    return
  }

  submitting.value = true
  try {
    const payload = {
      ...form,
      name: form.name.trim(),
      path_pattern: form.path_pattern.trim(),
      http_methods: form.http_methods.includes('ALL') ? ['ALL'] : form.http_methods,
      site_id: form.site_id ?? null
    }

    if (editingId.value) {
      await updateRateLimitRule(editingId.value, payload)
      message.success('规则更新成功')
    } else {
      await createRateLimitRule(payload)
      message.success('规则创建成功')
    }
    modalOpen.value = false
    await loadData()
  } finally {
    submitting.value = false
  }
}

const onDelete = async (record) => {
  await deleteRateLimitRule(record.id)
  message.success('规则已删除')
  await loadData()
}

const onToggleStatus = async (record, enabled) => {
  await updateRateLimitRuleStatus(record.id, enabled)
  record.enabled = enabled
  message.success('状态更新成功')
}

onMounted(loadData)
</script>
