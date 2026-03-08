<!-- 文件路径: frontend/src/views/protection/IPBlacklist.vue -->
<template>
  <div>
    <PageHeader title="IP黑名单" description="支持手动与自动来源封禁管理">
      <template #actions>
        <a-space>
          <a-button danger :disabled="selectedRowKeys.length === 0" @click="onBatchDelete">批量删除</a-button>
          <a-button type="primary" @click="openCreate">添加黑名单</a-button>
        </a-space>
      </template>
    </PageHeader>

    <a-card>
      <a-space class="mb-12" wrap>
        <a-input-search v-model:value="keyword" placeholder="搜索IP/CIDR" style="width: 240px" @search="fetchData" />
        <a-select v-model:value="source" allow-clear placeholder="来源筛选" style="width: 160px" @change="fetchData">
          <a-select-option value="manual">手动</a-select-option>
          <a-select-option value="auto">自动</a-select-option>
        </a-select>
      </a-space>

      <a-table
        row-key="id"
        :columns="columns"
        :data-source="rows"
        :loading="loading"
        :pagination="pagination"
        :row-selection="{ selectedRowKeys, onChange: onSelectChange }"
        @change="onTableChange"
      >
        <template #bodyCell="{ column, record }">
          <template v-if="column.dataIndex === 'created_at'">
            <span>{{ formatTime(record.created_at) }}</span>
          </template>
          <template v-if="column.dataIndex === 'source'">
            <a-tag :color="record.source === 'manual' ? 'blue' : 'orange'">{{ record.source === 'manual' ? '手动' : '自动' }}</a-tag>
          </template>
          <template v-if="column.dataIndex === 'expires_at'">
            <a-tag v-if="!record.expires_at" color="default">永久</a-tag>
            <a-tag v-else-if="isExpired(record.expires_at)" color="red">已过期</a-tag>
            <span v-else>{{ formatTime(record.expires_at) }}</span>
          </template>
          <template v-if="column.dataIndex === 'actions'">
            <a-button type="link" danger @click="onDelete(record)">删除</a-button>
          </template>
        </template>
      </a-table>
    </a-card>

    <a-modal v-model:open="modalOpen" title="添加黑名单" ok-text="确认" cancel-text="取消" :confirm-loading="submitting" @ok="submit">
      <a-form layout="vertical">
        <a-form-item label="IP地址或CIDR" required>
          <a-input v-model:value="form.ip" placeholder="如 192.168.1.10 或 192.168.1.0/24" />
        </a-form-item>
        <a-form-item label="过期时间">
          <a-select v-model:value="expireType">
            <a-select-option value="never">永久</a-select-option>
            <a-select-option value="30m">30分钟</a-select-option>
            <a-select-option value="1h">1小时</a-select-option>
            <a-select-option value="24h">24小时</a-select-option>
            <a-select-option value="7d">7天</a-select-option>
            <a-select-option value="custom">自定义</a-select-option>
          </a-select>
          <a-date-picker
            v-if="expireType === 'custom'"
            v-model:value="customExpireAt"
            show-time
            style="width: 100%; margin-top: 8px"
          />
        </a-form-item>
        <a-form-item label="备注">
          <a-input v-model:value="form.reason" />
        </a-form-item>
      </a-form>
    </a-modal>
  </div>
</template>

<script setup>
import dayjs from 'dayjs'
import { ref } from 'vue'
import { message, Modal } from 'ant-design-vue'
import PageHeader from '../../components/common/PageHeader.vue'
import { addIPBlacklist, batchDeleteIPBlacklist, deleteIPBlacklist, getIPBlacklist } from '../../api/protection/ipLists'

const loading = ref(false)
const submitting = ref(false)
const modalOpen = ref(false)
const keyword = ref('')
const source = ref(undefined)
const selectedRowKeys = ref([])

const rows = ref([])
const pagination = ref({ current: 1, pageSize: 20, total: 0 })

const expireType = ref('never')
const customExpireAt = ref(null)
const form = ref({ ip: '', reason: '' })

const columns = [
  { title: 'IP/CIDR', dataIndex: 'ip_cidr', key: 'ip_cidr' },
  { title: '来源', dataIndex: 'source', key: 'source', width: 100 },
  { title: '自动来源原因', dataIndex: 'auto_reason', key: 'auto_reason' },
  { title: '过期时间', dataIndex: 'expires_at', key: 'expires_at', width: 180 },
  { title: '备注', dataIndex: 'reason', key: 'reason' },
  { title: '添加时间', dataIndex: 'created_at', key: 'created_at', width: 180 },
  { title: '操作', dataIndex: 'actions', key: 'actions', width: 80 }
]

const isValidIP = (input) => {
  const ipRegex = /^(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(\.(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3}(\/(3[0-2]|[12]?\d))?$/
  return ipRegex.test(input)
}

const getExpireAt = () => {
  const now = dayjs()
  if (expireType.value === 'never') return null
  if (expireType.value === '30m') return now.add(30, 'minute').toISOString()
  if (expireType.value === '1h') return now.add(1, 'hour').toISOString()
  if (expireType.value === '24h') return now.add(24, 'hour').toISOString()
  if (expireType.value === '7d') return now.add(7, 'day').toISOString()
  if (expireType.value === 'custom' && customExpireAt.value) return dayjs(customExpireAt.value).toISOString()
  return null
}

const formatTime = (v) => (v ? dayjs(v).format('YYYY-MM-DD HH:mm:ss') : '-')
const isExpired = (v) => dayjs(v).isBefore(dayjs())

const fetchData = async () => {
  loading.value = true
  try {
    const res = await getIPBlacklist({
      page: pagination.value.current,
      page_size: pagination.value.pageSize,
      keyword: keyword.value || undefined,
      source: source.value
    })
    rows.value = res.data.items || []
    pagination.value.total = res.data.total || 0
  } finally {
    loading.value = false
  }
}

const onTableChange = (pager) => {
  pagination.value.current = pager.current
  pagination.value.pageSize = pager.pageSize
  fetchData()
}

const onSelectChange = (keys) => {
  selectedRowKeys.value = keys
}

const openCreate = () => {
  form.value = { ip: '', reason: '' }
  expireType.value = 'never'
  customExpireAt.value = null
  modalOpen.value = true
}

const submit = async () => {
  if (!isValidIP(form.value.ip)) {
    message.warning('请输入合法IP或CIDR')
    return
  }

  submitting.value = true
  try {
    await addIPBlacklist({
      ip_address: form.value.ip,
      reason: form.value.reason || null,
      expire_at: getExpireAt()
    })
    message.success('添加成功')
    modalOpen.value = false
    fetchData()
  } finally {
    submitting.value = false
  }
}

const onDelete = (record) => {
  Modal.confirm({
    title: '确认删除',
    content: `确认删除 ${record.ip_cidr} 吗？`,
    onOk: async () => {
      await deleteIPBlacklist(record.id)
      message.success('删除成功')
      fetchData()
    }
  })
}

const onBatchDelete = async () => {
  await batchDeleteIPBlacklist(selectedRowKeys.value)
  message.success('批量删除成功')
  selectedRowKeys.value = []
  fetchData()
}

fetchData()
</script>
