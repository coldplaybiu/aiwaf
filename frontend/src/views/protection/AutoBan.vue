<template>
  <div>
    <PageHeader title="IP自动封禁" description="基于攻击行为的自动封禁策略，支持多策略、多攻击类型、灵活封禁时长">
      <template #actions>
        <a-button type="primary" @click="openCreate">添加策略</a-button>
      </template>
    </PageHeader>

    <a-card>
      <a-table :loading="loading" :columns="columns" :data-source="rows" row-key="id" :pagination="{ pageSize: 20 }">
        <template #bodyCell="{ column, record }">
          <template v-if="column.key === 'attack_types'">
            <template v-if="record.attack_types && record.attack_types.length">
              <a-space wrap>
                <a-tag v-for="t in record.attack_types" :key="t" color="red">{{ t }}</a-tag>
              </a-space>
            </template>
            <a-tag v-else color="blue">全部类型</a-tag>
          </template>

          <template v-if="column.key === 'time_window'">
            {{ durationText(record.time_window) }}
          </template>

          <template v-if="column.key === 'ban_duration'">
            <a-tag :color="record.ban_duration === 0 ? 'red' : 'orange'">
              {{ record.ban_duration === 0 ? '永久封禁' : durationText(record.ban_duration) }}
            </a-tag>
          </template>

          <template v-if="column.key === 'condition'">
            <span>{{ durationText(record.time_window) }}内 ≥ {{ record.threshold }} 次</span>
          </template>

          <template v-if="column.key === 'enabled'">
            <a-switch :checked="record.enabled" @change="(checked) => onToggleStatus(record, checked)" />
          </template>

          <template v-if="column.key === 'actions'">
            <a-space>
              <a-button type="link" size="small" @click="openEdit(record)">编辑</a-button>
              <a-popconfirm title="确认删除该策略吗？" ok-text="删除" cancel-text="取消" @confirm="onDelete(record)">
                <a-button type="link" size="small" danger>删除</a-button>
              </a-popconfirm>
            </a-space>
          </template>
        </template>
      </a-table>
    </a-card>

    <a-modal
      v-model:open="modalOpen"
      :title="editingId ? '编辑策略' : '添加策略'"
      ok-text="保存"
      cancel-text="取消"
      :confirm-loading="submitting"
      :width="560"
      @ok="submit"
    >
      <a-form layout="vertical">
        <a-form-item label="策略名称" required>
          <a-input v-model:value="form.name" placeholder="如：SQL注入高频封禁" />
        </a-form-item>

        <a-form-item label="策略描述">
          <a-textarea v-model:value="form.description" placeholder="可选描述" :rows="2" />
        </a-form-item>

        <a-form-item label="攻击类型">
          <a-select
            v-model:value="form.attack_types"
            mode="multiple"
            placeholder="留空表示匹配全部攻击类型"
            :options="attackTypeOptions"
            allow-clear
          />
        </a-form-item>

        <a-row :gutter="12">
          <a-col :span="12">
            <a-form-item label="触发阈值(次数)" required>
              <a-input-number v-model:value="form.threshold" :min="1" :max="10000" style="width: 100%" />
            </a-form-item>
          </a-col>
          <a-col :span="12">
            <a-form-item label="统计时间窗口" required>
              <a-select v-model:value="form.time_window" style="width: 100%">
                <a-select-option :value="60">1 分钟</a-select-option>
                <a-select-option :value="180">3 分钟</a-select-option>
                <a-select-option :value="300">5 分钟</a-select-option>
                <a-select-option :value="600">10 分钟</a-select-option>
                <a-select-option :value="1800">30 分钟</a-select-option>
                <a-select-option :value="3600">1 小时</a-select-option>
              </a-select>
            </a-form-item>
          </a-col>
        </a-row>

        <a-row :gutter="12">
          <a-col :span="12">
            <a-form-item label="封禁时长" required>
              <a-select v-model:value="form.ban_duration" style="width: 100%">
                <a-select-option :value="180">3 分钟</a-select-option>
                <a-select-option :value="300">5 分钟</a-select-option>
                <a-select-option :value="1800">30 分钟</a-select-option>
                <a-select-option :value="3600">1 小时</a-select-option>
                <a-select-option :value="21600">6 小时</a-select-option>
                <a-select-option :value="86400">24 小时</a-select-option>
                <a-select-option :value="0">永久封禁</a-select-option>
              </a-select>
            </a-form-item>
          </a-col>
          <a-col :span="12">
            <a-form-item label="优先级(越小越先)">
              <a-input-number v-model:value="form.priority" :min="1" :max="9999" style="width: 100%" />
            </a-form-item>
          </a-col>
        </a-row>
      </a-form>
    </a-modal>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { message } from 'ant-design-vue'
import PageHeader from '../../components/common/PageHeader.vue'
import {
  getAutoBanPolicies,
  createAutoBanPolicy,
  updateAutoBanPolicy,
  deleteAutoBanPolicy,
  updateAutoBanPolicyStatus
} from '../../api/protection/autoBan'

const loading = ref(false)
const submitting = ref(false)
const modalOpen = ref(false)
const editingId = ref(null)
const rows = ref([])

const attackTypeOptions = [
  { label: 'SQL注入', value: 'SQLi' },
  { label: 'XSS', value: 'XSS' },
  { label: '命令注入', value: 'CMDi' },
  { label: '代码注入', value: 'CodeInject' },
  { label: '路径遍历', value: 'PathTraversal' },
  { label: '文件包含', value: 'LFI' },
  { label: 'SSRF', value: 'SSRF' },
  { label: 'XXE', value: 'XXE' },
  { label: 'SSTI', value: 'SSTI' },
  { label: 'NoSQL注入', value: 'NoSQLi' },
  { label: '反序列化', value: 'Deserialization' },
  { label: 'WebShell', value: 'WebShell' },
  { label: '扫描器', value: 'Scanner' },
  { label: '敏感文件', value: 'SensitiveFile' }
]

const form = reactive({
  name: '',
  description: '',
  attack_types: [],
  threshold: 10,
  time_window: 300,
  ban_duration: 1800,
  priority: 100,
  enabled: true
})

const columns = [
  { title: '策略名称', dataIndex: 'name', key: 'name', width: 160 },
  { title: '攻击类型', key: 'attack_types', width: 200 },
  { title: '触发条件', key: 'condition', width: 180 },
  { title: '封禁时长', key: 'ban_duration', width: 120 },
  { title: '优先级', dataIndex: 'priority', key: 'priority', width: 80 },
  { title: '启用', key: 'enabled', width: 80 },
  { title: '操作', key: 'actions', width: 120 }
]

const durationText = (seconds) => {
  if (seconds === 0) return '永久'
  if (seconds < 60) return `${seconds}秒`
  if (seconds < 3600) return `${Math.floor(seconds / 60)}分钟`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}小时`
  return `${Math.floor(seconds / 86400)}天`
}

const resetForm = () => {
  editingId.value = null
  Object.assign(form, {
    name: '',
    description: '',
    attack_types: [],
    threshold: 10,
    time_window: 300,
    ban_duration: 1800,
    priority: 100,
    enabled: true
  })
}

const loadData = async () => {
  loading.value = true
  try {
    const res = await getAutoBanPolicies()
    rows.value = res.data?.items || []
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
    description: record.description || '',
    attack_types: record.attack_types || [],
    threshold: record.threshold,
    time_window: record.time_window,
    ban_duration: record.ban_duration,
    priority: record.priority,
    enabled: record.enabled
  })
  modalOpen.value = true
}

const submit = async () => {
  if (!form.name.trim()) {
    message.warning('请输入策略名称')
    return
  }

  submitting.value = true
  try {
    const payload = { ...form, name: form.name.trim() }
    if (editingId.value) {
      await updateAutoBanPolicy(editingId.value, payload)
      message.success('策略更新成功')
    } else {
      await createAutoBanPolicy(payload)
      message.success('策略创建成功')
    }
    modalOpen.value = false
    await loadData()
  } finally {
    submitting.value = false
  }
}

const onDelete = async (record) => {
  await deleteAutoBanPolicy(record.id)
  message.success('策略已删除')
  await loadData()
}

const onToggleStatus = async (record, enabled) => {
  await updateAutoBanPolicyStatus(record.id, enabled)
  record.enabled = enabled
  message.success('状态更新成功')
}

onMounted(loadData)
</script>
