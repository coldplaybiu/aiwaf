<template>
  <div class="page-container">
    <PageHeader title="响应体检测" description="检测并过滤后端响应中的敏感信息">
      <template #actions>
        <a-button type="primary" @click="openCreate">添加规则</a-button>
      </template>
    </PageHeader>

    <a-card>
      <a-table :loading="loading" :columns="columns" :data-source="rows" row-key="id" :pagination="{ pageSize: 20 }">
        <template #bodyCell="{ column, record }">
          <template v-if="column.key === 'data_type'">
            <a-tag>{{ dataTypeText(record.data_type) }}</a-tag>
          </template>

          <template v-if="column.key === 'pattern'">
            <span class="mono" :title="record.pattern">{{ truncate(record.pattern, 56) }}</span>
          </template>

          <template v-if="column.key === 'action'">
            <a-tag :color="actionColor(record.action)">{{ actionText(record.action) }}</a-tag>
          </template>

          <template v-if="column.key === 'is_builtin'">
            <a-tag :color="record.is_builtin ? 'blue' : 'default'">{{ record.is_builtin ? '内置' : '自定义' }}</a-tag>
          </template>

          <template v-if="column.key === 'enabled'">
            <a-switch :checked="record.enabled" @change="(checked) => onToggleStatus(record, checked)" />
          </template>

          <template v-if="column.key === 'ops'">
            <a-space>
              <a-button type="link" size="small" @click="openEdit(record)">编辑</a-button>
              <a-popconfirm
                v-if="!record.is_builtin"
                title="确认删除该规则吗？"
                ok-text="删除"
                cancel-text="取消"
                @confirm="onDelete(record)"
              >
                <a-button type="link" size="small" danger>删除</a-button>
              </a-popconfirm>
            </a-space>
          </template>
        </template>
      </a-table>
    </a-card>

    <a-modal v-model:open="modalOpen" :title="editingId ? '编辑规则' : '添加规则'" ok-text="保存" cancel-text="取消" :confirm-loading="submitting" @ok="submit">
      <a-form layout="vertical">
        <a-form-item label="规则名称" required>
          <a-input v-model:value="form.name" />
        </a-form-item>

        <a-form-item label="描述">
          <a-textarea v-model:value="form.description" :rows="2" />
        </a-form-item>

        <a-form-item label="数据类型" required>
          <a-select v-model:value="form.data_type">
            <a-select-option value="id_card">身份证号</a-select-option>
            <a-select-option value="phone">手机号</a-select-option>
            <a-select-option value="bank_card">银行卡号</a-select-option>
            <a-select-option value="email">邮箱地址</a-select-option>
            <a-select-option value="db_error">数据库错误</a-select-option>
            <a-select-option value="server_path">服务器路径</a-select-option>
            <a-select-option value="stack_trace">堆栈跟踪</a-select-option>
            <a-select-option value="custom">自定义</a-select-option>
          </a-select>
        </a-form-item>

        <a-form-item label="正则表达式" required>
          <a-input v-model:value="form.pattern" class="mono" />
        </a-form-item>

        <a-form-item label="动作" required>
          <a-radio-group v-model:value="form.action">
            <a-radio value="mask">脱敏(mask)</a-radio>
            <a-radio value="block">拦截(block)</a-radio>
            <a-radio value="log">仅记录(log)</a-radio>
          </a-radio-group>
        </a-form-item>

        <a-form-item v-if="form.action === 'mask'" label="脱敏替换字符">
          <a-input v-model:value="form.mask_char" placeholder="默认 ***" />
        </a-form-item>

        <a-card size="small" title="规则测试（可选）">
          <a-textarea v-model:value="testText" :rows="4" placeholder="粘贴测试文本" />
          <a-space class="mt-8">
            <a-button @click="runTest">测试匹配</a-button>
          </a-space>
          <pre v-if="testResult" class="test-result">{{ testResult }}</pre>
        </a-card>
      </a-form>
    </a-modal>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { message } from 'ant-design-vue'
import PageHeader from '../../components/common/PageHeader.vue'
import {
  createResponseDetectionRule,
  deleteResponseDetectionRule,
  getResponseDetectionRules,
  updateResponseDetectionRule,
  updateResponseDetectionRuleStatus
} from '../../api/protection/responseDetection'

const loading = ref(false)
const submitting = ref(false)
const modalOpen = ref(false)
const editingId = ref(null)
const rows = ref([])
const testText = ref('')
const testResult = ref('')

const form = reactive({
  name: '',
  description: '',
  data_type: 'custom',
  pattern: '',
  action: 'mask',
  mask_char: '***',
  enabled: true
})

const columns = [
  { title: '规则名称', dataIndex: 'name', key: 'name', width: 140 },
  { title: '描述', dataIndex: 'description', key: 'description' },
  { title: '数据类型', key: 'data_type', width: 120 },
  { title: '正则表达式', key: 'pattern', width: 260 },
  { title: '触发动作', key: 'action', width: 110 },
  { title: '脱敏字符', dataIndex: 'mask_char', key: 'mask_char', width: 100 },
  { title: '内置/自定义', key: 'is_builtin', width: 100 },
  { title: '启用', key: 'enabled', width: 80 },
  { title: '操作', key: 'ops', width: 120 }
]

const truncate = (text, len) => {
  const value = String(text || '')
  return value.length > len ? `${value.slice(0, len)}...` : value
}

const actionColor = (action) => ({ mask: 'green', block: 'red', log: 'gold' }[action] || 'default')
const actionText = (action) => ({ mask: '脱敏', block: '拦截', log: '记录' }[action] || action)

const dataTypeText = (type) => ({
  id_card: '身份证',
  phone: '手机号',
  bank_card: '银行卡',
  email: '邮箱',
  db_error: '数据库错误',
  server_path: '服务器路径',
  stack_trace: '堆栈跟踪',
  custom: '自定义'
}[type] || type)

const resetForm = () => {
  editingId.value = null
  Object.assign(form, {
    name: '',
    description: '',
    data_type: 'custom',
    pattern: '',
    action: 'mask',
    mask_char: '***',
    enabled: true
  })
  testText.value = ''
  testResult.value = ''
}

const loadData = async () => {
  loading.value = true
  try {
    const res = await getResponseDetectionRules()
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
    data_type: record.data_type || 'custom',
    pattern: record.pattern,
    action: record.action,
    mask_char: record.mask_char || '***',
    enabled: record.enabled
  })
  testText.value = ''
  testResult.value = ''
  modalOpen.value = true
}

const submit = async () => {
  if (!form.name.trim() || !form.pattern.trim()) {
    message.warning('请填写规则名称和正则表达式')
    return
  }

  submitting.value = true
  try {
    const payload = {
      name: form.name.trim(),
      description: form.description || null,
      data_type: form.data_type,
      pattern: form.pattern,
      action: form.action,
      mask_char: form.action === 'mask' ? (form.mask_char || '***') : '***',
      enabled: form.enabled
    }

    if (editingId.value) {
      await updateResponseDetectionRule(editingId.value, payload)
      message.success('规则更新成功')
    } else {
      await createResponseDetectionRule(payload)
      message.success('规则创建成功')
    }

    modalOpen.value = false
    await loadData()
  } finally {
    submitting.value = false
  }
}

const onDelete = async (record) => {
  await deleteResponseDetectionRule(record.id)
  message.success('规则已删除')
  await loadData()
}

const onToggleStatus = async (record, enabled) => {
  await updateResponseDetectionRuleStatus(record.id, enabled)
  record.enabled = enabled
  message.success('状态更新成功')
}

const runTest = () => {
  testResult.value = ''
  if (!testText.value || !form.pattern) return

  try {
    const regex = new RegExp(form.pattern, 'gi')
    const matches = [...testText.value.matchAll(regex)].map((item) => item[0])
    if (!matches.length) {
      testResult.value = '未匹配到内容'
      return
    }
    testResult.value = `命中 ${matches.length} 处:\n${matches.map((item, idx) => `${idx + 1}. ${item}`).join('\n')}`
  } catch (error) {
    testResult.value = `正则错误: ${error.message}`
  }
}

onMounted(loadData)
</script>

<style scoped>
.mono {
  font-family: Consolas, 'Courier New', monospace;
}

.test-result {
  margin: 8px 0 0;
  padding: 8px;
  border-radius: 6px;
  background: #f5f5f5;
  white-space: pre-wrap;
}
</style>
