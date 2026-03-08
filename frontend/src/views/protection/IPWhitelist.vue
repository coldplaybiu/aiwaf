<!-- 文件路径: frontend/src/views/protection/IPWhitelist.vue -->
<template>
  <div>
    <PageHeader title="IP白名单" description="白名单中的IP将跳过所有安全检测，不受任何防护规则限制">
      <template #actions>
        <a-space>
          <a-button danger :disabled="selectedRowKeys.length === 0" @click="onBatchDelete">批量删除</a-button>
          <a-button type="primary" @click="openCreate">添加白名单</a-button>
        </a-space>
      </template>
    </PageHeader>

    <a-card>
      <a-space class="mb-12" wrap>
        <a-input-search v-model:value="keyword" placeholder="搜索IP/CIDR" style="width: 240px" @search="fetchData" />
      </a-space>
      <a-table
        :columns="columns"
        :data-source="rows"
        :loading="loading"
        row-key="id"
        :pagination="pagination"
        :row-selection="{ selectedRowKeys, onChange: onSelectChange }"
        @change="onTableChange"
      >
        <template #bodyCell="{ column, record }">
          <template v-if="column.dataIndex === 'created_at'">
            {{ formatTime(record.created_at) }}
          </template>
          <template v-if="column.dataIndex === 'actions'">
            <a-button type="link" danger @click="onDelete(record)">删除</a-button>
          </template>
        </template>
      </a-table>
    </a-card>

    <a-modal v-model:open="modalOpen" title="添加白名单" ok-text="确认" cancel-text="取消" :confirm-loading="submitting" @ok="submit">
      <a-form layout="vertical">
        <a-form-item label="IP地址或CIDR" required>
          <a-input v-model:value="form.ip" placeholder="如 10.0.0.1 或 10.0.0.0/8" />
        </a-form-item>
        <a-form-item label="备注">
          <a-input v-model:value="form.remark" placeholder="可选，如：办公网络出口IP" />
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
import { addIPWhitelist, batchDeleteIPWhitelist, deleteIPWhitelist, getIPWhitelist } from '../../api/protection/ipLists'

const loading = ref(false)
const submitting = ref(false)
const modalOpen = ref(false)
const keyword = ref('')
const rows = ref([])
const selectedRowKeys = ref([])
const pagination = ref({ current: 1, pageSize: 20, total: 0 })
const form = ref({ ip: '', remark: '' })

const columns = [
  { title: 'IP/CIDR', dataIndex: 'ip_cidr', key: 'ip_cidr' },
  { title: '备注', dataIndex: 'remark', key: 'remark' },
  { title: '添加时间', dataIndex: 'created_at', key: 'created_at', width: 180 },
  { title: '操作', dataIndex: 'actions', key: 'actions', width: 80 }
]

const isValidIP = (input) => {
  const ipRegex = /^(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(\.(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3}(\/(3[0-2]|[12]?\d))?$/
  return ipRegex.test(input)
}

const formatTime = (v) => (v ? dayjs(v).format('YYYY-MM-DD HH:mm:ss') : '-')

const fetchData = async () => {
  loading.value = true
  try {
    const res = await getIPWhitelist({
      page: pagination.value.current,
      page_size: pagination.value.pageSize,
      keyword: keyword.value || undefined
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
  form.value = { ip: '', remark: '' }
  modalOpen.value = true
}

const submit = async () => {
  if (!isValidIP(form.value.ip)) {
    message.warning('请输入合法IP或CIDR')
    return
  }
  submitting.value = true
  try {
    await addIPWhitelist({ ip_address: form.value.ip, remark: form.value.remark || null })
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
      await deleteIPWhitelist(record.id)
      message.success('删除成功')
      fetchData()
    }
  })
}

const onBatchDelete = () => {
  Modal.confirm({
    title: '批量删除确认',
    content: `确认删除选中的 ${selectedRowKeys.value.length} 条白名单记录吗？`,
    onOk: async () => {
      await batchDeleteIPWhitelist(selectedRowKeys.value)
      message.success('批量删除成功')
      selectedRowKeys.value = []
      fetchData()
    }
  })
}

fetchData()
</script>
