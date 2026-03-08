<template>
  <div class="page-container">
    <PageHeader title="通知配置" description="配置告警通知渠道与告警规则" />

    <a-card>
      <a-tabs v-model:activeKey="activeTab">
        <a-tab-pane key="channels" tab="通知渠道">
          <a-space class="mb-12">
            <a-button type="primary" @click="openChannelCreate">添加渠道</a-button>
          </a-space>

          <a-table :loading="loadingChannels" :data-source="channels" :columns="channelColumns" row-key="id" :pagination="{ pageSize: 20 }">
            <template #bodyCell="{ column, record }">
              <template v-if="column.key === 'channel_type'">
                <a-tag>{{ channelTypeText(record.channel_type) }}</a-tag>
              </template>
              <template v-if="column.key === 'enabled'">
                <a-switch :checked="record.enabled" @change="(checked) => onToggleChannel(record, checked)" />
              </template>
              <template v-if="column.key === 'actions'">
                <a-space>
                  <a-button type="link" size="small" @click="openChannelEdit(record)">编辑</a-button>
                  <a-button type="link" size="small" @click="onTest(record)">测试发送</a-button>
                  <a-popconfirm title="确认删除该渠道吗？" ok-text="删除" cancel-text="取消" @confirm="onDeleteChannel(record)">
                    <a-button type="link" size="small" danger>删除</a-button>
                  </a-popconfirm>
                </a-space>
              </template>
            </template>
          </a-table>
        </a-tab-pane>

        <a-tab-pane key="rules" tab="告警规则">
          <a-space class="mb-12">
            <a-button type="primary" @click="openRuleCreate">添加规则</a-button>
          </a-space>

          <a-table :loading="loadingRules" :data-source="rules" :columns="ruleColumns" row-key="id" :pagination="{ pageSize: 20 }">
            <template #bodyCell="{ column, record }">
              <template v-if="column.key === 'event_type'">
                <a-tag color="blue">{{ eventTypeText(record.event_type) }}</a-tag>
              </template>
              <template v-if="column.key === 'channel_ids'">
                <a-space wrap>
                  <a-tag v-for="id in record.channel_ids || []" :key="id">{{ channelName(id) }}</a-tag>
                </a-space>
              </template>
              <template v-if="column.key === 'enabled'">
                <a-switch :checked="record.enabled" @change="(checked) => onToggleRule(record, checked)" />
              </template>
              <template v-if="column.key === 'actions'">
                <a-space>
                  <a-button type="link" size="small" @click="openRuleEdit(record)">编辑</a-button>
                  <a-popconfirm title="确认删除该规则吗？" ok-text="删除" cancel-text="取消" @confirm="onDeleteRule(record)">
                    <a-button type="link" size="small" danger>删除</a-button>
                  </a-popconfirm>
                </a-space>
              </template>
            </template>
          </a-table>
        </a-tab-pane>
      </a-tabs>
    </a-card>

    <a-modal
      v-model:open="channelModalOpen"
      :title="editingChannelId ? '编辑通知渠道' : '添加通知渠道'"
      ok-text="保存"
      cancel-text="取消"
      :confirm-loading="channelSubmitting"
      @ok="submitChannel"
    >
      <a-form layout="vertical">
        <a-form-item label="渠道名称" required>
          <a-input v-model:value="channelForm.name" />
        </a-form-item>
        <a-form-item label="类型" required>
          <a-radio-group v-model:value="channelForm.channel_type">
            <a-radio value="email">邮件</a-radio>
            <a-radio value="webhook">Webhook</a-radio>
            <a-radio value="wecom">企业微信</a-radio>
            <a-radio value="dingtalk">钉钉</a-radio>
          </a-radio-group>
        </a-form-item>

        <template v-if="channelForm.channel_type === 'email'">
          <a-form-item label="SMTP地址" required><a-input v-model:value="channelForm.config.smtp_host" /></a-form-item>
          <a-form-item label="端口" required><a-input-number v-model:value="channelForm.config.smtp_port" :min="1" :max="65535" style="width: 100%" /></a-form-item>
          <a-form-item label="用户名"><a-input v-model:value="channelForm.config.username" /></a-form-item>
          <a-form-item label="密码"><a-input-password v-model:value="channelForm.config.password" /></a-form-item>
          <a-form-item label="发件人"><a-input v-model:value="channelForm.config.sender" /></a-form-item>
          <a-form-item label="收件人列表（每行一个）"><a-textarea v-model:value="emailRecipientsText" :rows="4" /></a-form-item>
          <a-form-item label="SSL"><a-switch v-model:checked="channelForm.config.use_ssl" /></a-form-item>
        </template>

        <template v-if="channelForm.channel_type === 'webhook'">
          <a-form-item label="URL" required><a-input v-model:value="channelForm.config.url" /></a-form-item>
          <a-form-item label="请求方法"><a-select v-model:value="channelForm.config.method"><a-select-option value="POST">POST</a-select-option><a-select-option value="GET">GET</a-select-option></a-select></a-form-item>
          <a-form-item label="自定义Headers(JSON)"><a-textarea v-model:value="webhookHeadersText" :rows="4" /></a-form-item>
        </template>

        <template v-if="channelForm.channel_type === 'wecom'">
          <a-form-item label="Webhook URL" required><a-input v-model:value="channelForm.config.webhook_url" /></a-form-item>
        </template>

        <template v-if="channelForm.channel_type === 'dingtalk'">
          <a-form-item label="Webhook URL" required><a-input v-model:value="channelForm.config.webhook_url" /></a-form-item>
          <a-form-item label="签名密钥"><a-input-password v-model:value="channelForm.config.sign_secret" /></a-form-item>
        </template>

        <a-form-item label="启用状态"><a-switch v-model:checked="channelForm.enabled" /></a-form-item>
      </a-form>
    </a-modal>

    <a-modal
      v-model:open="ruleModalOpen"
      :title="editingRuleId ? '编辑告警规则' : '添加告警规则'"
      ok-text="保存"
      cancel-text="取消"
      :confirm-loading="ruleSubmitting"
      @ok="submitRule"
    >
      <a-form layout="vertical">
        <a-form-item label="规则名称" required><a-input v-model:value="ruleForm.name" /></a-form-item>
        <a-form-item label="告警类型" required>
          <a-select v-model:value="ruleForm.event_type">
            <a-select-option value="high_freq_attack">高频攻击</a-select-option>
            <a-select-option value="ai_model_offline">模型离线</a-select-option>
            <a-select-option value="all_models_offline">全部模型离线</a-select-option>
            <a-select-option value="backend_down">后端宕机</a-select-option>
            <a-select-option value="abnormal_traffic">异常流量</a-select-option>
            <a-select-option value="daily_report">每日报告</a-select-option>
          </a-select>
        </a-form-item>

        <a-row :gutter="12">
          <a-col :span="12"><a-form-item label="阈值参数"><a-input-number v-model:value="ruleForm.threshold_count" :min="1" style="width: 100%" /></a-form-item></a-col>
          <a-col :span="12"><a-form-item label="窗口秒数"><a-input-number v-model:value="ruleForm.window_seconds" :min="10" style="width: 100%" /></a-form-item></a-col>
        </a-row>

        <a-form-item label="通知渠道" required>
          <a-checkbox-group v-model:value="ruleForm.channel_ids">
            <a-space direction="vertical">
              <a-checkbox v-for="item in channels" :key="item.id" :value="item.id">{{ item.name }}</a-checkbox>
            </a-space>
          </a-checkbox-group>
        </a-form-item>

        <a-form-item label="冷却时间(秒)">
          <a-input-number v-model:value="ruleForm.cooldown_seconds" :min="30" style="width: 100%" />
        </a-form-item>

        <a-form-item label="启用状态"><a-switch v-model:checked="ruleForm.enabled" /></a-form-item>
      </a-form>
    </a-modal>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { message } from 'ant-design-vue'
import { useRoute } from 'vue-router'
import PageHeader from '../../components/common/PageHeader.vue'
import {
  createAlertRule,
  deleteAlertRule,
  getAlertRules,
  getNotificationConfig,
  testNotificationChannel,
  updateAlertRule,
  updateNotificationConfig
} from '../../api/system/notifications'

const activeTab = ref('channels')
const route = useRoute()
const loadingChannels = ref(false)
const loadingRules = ref(false)

const channelModalOpen = ref(false)
const channelSubmitting = ref(false)
const editingChannelId = ref(null)

const ruleModalOpen = ref(false)
const ruleSubmitting = ref(false)
const editingRuleId = ref(null)

const channels = ref([])
const rules = ref([])

const channelColumns = [
  { title: '渠道名称', dataIndex: 'name', key: 'name', width: 180 },
  { title: '类型', key: 'channel_type', width: 120 },
  { title: '启用', key: 'enabled', width: 90 },
  { title: '操作', key: 'actions', width: 220 }
]

const ruleColumns = [
  { title: '规则名称', dataIndex: 'name', key: 'name', width: 180 },
  { title: '告警类型', key: 'event_type', width: 140 },
  { title: '阈值', dataIndex: 'threshold_count', key: 'threshold_count', width: 90 },
  { title: '窗口(秒)', dataIndex: 'window_seconds', key: 'window_seconds', width: 100 },
  { title: '通知渠道', key: 'channel_ids' },
  { title: '冷却(秒)', dataIndex: 'cooldown_seconds', key: 'cooldown_seconds', width: 100 },
  { title: '启用', key: 'enabled', width: 90 },
  { title: '操作', key: 'actions', width: 140 }
]

const channelForm = reactive({
  name: '',
  channel_type: 'email',
  config: { smtp_host: '', smtp_port: 465, username: '', password: '', sender: '', recipients: [], use_ssl: true },
  enabled: true
})

const ruleForm = reactive({
  name: '',
  event_type: 'high_freq_attack',
  severity: 'high',
  threshold_count: 50,
  window_seconds: 300,
  channel_ids: [],
  cooldown_seconds: 300,
  enabled: true
})

const emailRecipientsText = ref('')
const webhookHeadersText = ref('{}')

const channelTypeText = (type) => ({ email: '邮件', webhook: 'Webhook', wecom: '企业微信', dingtalk: '钉钉' }[type] || type)
const eventTypeText = (type) => ({
  high_freq_attack: '高频攻击',
  ai_model_offline: '模型离线',
  all_models_offline: '全部模型离线',
  backend_down: '后端宕机',
  abnormal_traffic: '异常流量',
  daily_report: '每日报告'
}[type] || type)

const channelName = (id) => channels.value.find((item) => item.id === id)?.name || `渠道#${id}`

const resetChannelForm = () => {
  editingChannelId.value = null
  Object.assign(channelForm, {
    name: '',
    channel_type: 'email',
    config: { smtp_host: '', smtp_port: 465, username: '', password: '', sender: '', recipients: [], use_ssl: true },
    enabled: true
  })
  emailRecipientsText.value = ''
  webhookHeadersText.value = '{}'
}

const resetRuleForm = () => {
  editingRuleId.value = null
  Object.assign(ruleForm, {
    name: '',
    event_type: 'high_freq_attack',
    severity: 'high',
    threshold_count: 50,
    window_seconds: 300,
    channel_ids: [],
    cooldown_seconds: 300,
    enabled: true
  })
}

const loadChannels = async () => {
  loadingChannels.value = true
  try {
    const res = await getNotificationConfig()
    channels.value = res.data?.items || []
  } finally {
    loadingChannels.value = false
  }
}

const loadRules = async () => {
  loadingRules.value = true
  try {
    const res = await getAlertRules()
    rules.value = res.data?.items || []
  } finally {
    loadingRules.value = false
  }
}

const openChannelCreate = () => {
  resetChannelForm()
  channelModalOpen.value = true
}

const openChannelEdit = (record) => {
  editingChannelId.value = record.id
  Object.assign(channelForm, {
    name: record.name,
    channel_type: record.channel_type,
    config: { ...(record.config || {}) },
    enabled: record.enabled
  })
  emailRecipientsText.value = Array.isArray(channelForm.config.recipients) ? channelForm.config.recipients.join('\n') : ''
  webhookHeadersText.value = JSON.stringify(channelForm.config.headers || {}, null, 2)
  channelModalOpen.value = true
}

const submitChannel = async () => {
  if (!channelForm.name.trim()) {
    message.warning('请输入渠道名称')
    return
  }
  channelSubmitting.value = true
  try {
    const payloadConfig = { ...(channelForm.config || {}) }
    if (channelForm.channel_type === 'email') {
      payloadConfig.recipients = emailRecipientsText.value.split('\n').map((item) => item.trim()).filter(Boolean)
    }
    if (channelForm.channel_type === 'webhook') {
      try {
        payloadConfig.headers = JSON.parse(webhookHeadersText.value || '{}')
      } catch {
        message.warning('Webhook Headers JSON格式不正确')
        return
      }
    }

    const nextItems = [...channels.value]
    const itemPayload = {
      id: editingChannelId.value || undefined,
      name: channelForm.name.trim(),
      channel_type: channelForm.channel_type,
      config: payloadConfig,
      enabled: channelForm.enabled
    }

    if (editingChannelId.value) {
      const index = nextItems.findIndex((item) => item.id === editingChannelId.value)
      if (index >= 0) nextItems[index] = { ...nextItems[index], ...itemPayload }
    } else {
      nextItems.push(itemPayload)
    }

    await updateNotificationConfig({ items: nextItems })
    message.success('通知渠道保存成功')
    channelModalOpen.value = false
    await loadChannels()
  } finally {
    channelSubmitting.value = false
  }
}

const onDeleteChannel = async (record) => {
  const nextItems = channels.value.filter((item) => item.id !== record.id)
  await updateNotificationConfig({ items: nextItems })
  message.success('渠道已删除')
  await loadChannels()
}

const onToggleChannel = async (record, enabled) => {
  const nextItems = channels.value.map((item) => {
    if (item.id === record.id) return { ...item, enabled }
    return item
  })
  await updateNotificationConfig({ items: nextItems })
  record.enabled = enabled
  message.success('状态更新成功')
}

const onTest = async (record) => {
  await testNotificationChannel(record.id)
  message.success('测试发送成功')
}

const openRuleCreate = () => {
  resetRuleForm()
  ruleModalOpen.value = true
}

const openRuleEdit = (record) => {
  editingRuleId.value = record.id
  Object.assign(ruleForm, {
    name: record.name,
    event_type: record.event_type,
    severity: record.severity || 'high',
    threshold_count: record.threshold_count,
    window_seconds: record.window_seconds,
    channel_ids: record.channel_ids || [],
    cooldown_seconds: record.cooldown_seconds || 300,
    enabled: record.enabled
  })
  ruleModalOpen.value = true
}

const submitRule = async () => {
  if (!ruleForm.name.trim() || !ruleForm.channel_ids.length) {
    message.warning('请填写规则名称并至少选择一个通知渠道')
    return
  }

  ruleSubmitting.value = true
  try {
    const payload = {
      name: ruleForm.name.trim(),
      event_type: ruleForm.event_type,
      severity: ruleForm.severity,
      threshold_count: ruleForm.threshold_count,
      window_seconds: ruleForm.window_seconds,
      channel_ids: ruleForm.channel_ids,
      cooldown_seconds: ruleForm.cooldown_seconds,
      enabled: ruleForm.enabled
    }

    if (editingRuleId.value) {
      await updateAlertRule(editingRuleId.value, payload)
      message.success('告警规则更新成功')
    } else {
      await createAlertRule(payload)
      message.success('告警规则创建成功')
    }
    ruleModalOpen.value = false
    await loadRules()
  } finally {
    ruleSubmitting.value = false
  }
}

const onDeleteRule = async (record) => {
  await deleteAlertRule(record.id)
  message.success('规则已删除')
  await loadRules()
}

const onToggleRule = async (record, enabled) => {
  await updateAlertRule(record.id, {
    name: record.name,
    event_type: record.event_type,
    severity: record.severity,
    threshold_count: record.threshold_count,
    window_seconds: record.window_seconds,
    channel_ids: record.channel_ids,
    cooldown_seconds: record.cooldown_seconds,
    enabled
  })
  record.enabled = enabled
  message.success('状态更新成功')
}

onMounted(async () => {
  if (String(route.path || '').includes('/notification/rules')) {
    activeTab.value = 'rules'
  }
  await Promise.all([loadChannels(), loadRules()])
})
</script>
