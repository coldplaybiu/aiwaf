<!-- 文件路径: frontend/src/views/protection/URLWhitelist.vue -->
<template>
  <div>
    <PageHeader title="URL白名单" description="命中后跳过规则与AI检测">
      <template #actions>
        <a-button type="primary" @click="openCreate">添加规则</a-button>
      </template>
    </PageHeader>

    <a-card>
      <a-table :columns="columns" :data-source="rows" row-key="id" :loading="loading">
        <template #bodyCell="{ column, record }">
          <template v-if="column.dataIndex === 'match_type'">
            <a-tag v-if="record.match_type === 'exact'" color="blue">精确</a-tag>
            <a-tag v-else-if="record.match_type === 'regex'" color="purple">正则</a-tag>
            <a-tag v-else color="gold">前缀</a-tag>
          </template>
          <template v-if="column.dataIndex === 'enabled'">
            <a-switch :checked="record.enabled" @change="(checked) => toggleEnabled(record, checked)" />
          </template>
          <template v-if="column.dataIndex === 'actions'">
            <a-space>
              <a-button type="link" @click="openEdit(record)">编辑</a-button>
              <a-button type="link" danger @click="remove(record)">删除</a-button>
            </a-space>
          </template>
        </template>
      </a-table>
    </a-card>

    <a-modal v-model:open="modalOpen" :title="editingId ? '编辑URL白名单' : '添加URL白名单'" ok-text="保存" cancel-text="取消" :confirm-loading="submitting" @ok="submit">
      <a-form layout="vertical">
        <a-form-item label="URL路径规则" required>
          <a-input v-model:value="form.path_pattern" placeholder="如 /api/public 或 ^/health$" />
        </a-form-item>
        <a-form-item label="匹配方式">
          <a-select v-model:value="form.match_type">
            <a-select-option value="exact">精确</a-select-option>
            <a-select-option value="regex">正则</a-select-option>
            <a-select-option value="prefix">前缀</a-select-option>
          </a-select>
        </a-form-item>
        <a-form-item label="关联站点ID（可选）">
          <a-input-number v-model:value="form.site_id" :min="1" style="width: 100%" />
        </a-form-item>
        <a-form-item label="备注">
          <a-input v-model:value="form.reason" />
        </a-form-item>
      </a-form>
    </a-modal>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { message, Modal } from 'ant-design-vue'
import PageHeader from '../../components/common/PageHeader.vue'
import { addURLWhitelist, deleteURLWhitelist, listURLWhitelist, updateURLWhitelist } from '../../api/protection/urlWhitelist'

const loading = ref(false)
const submitting = ref(false)
const modalOpen = ref(false)
const editingId = ref(null)
const rows = ref([])

const form = ref({
  path_pattern: '',
  match_type: 'exact',
  site_id: null,
  reason: '',
  enabled: true
})

const columns = [
  { title: 'URL路径规则', dataIndex: 'path_pattern', key: 'path_pattern' },
  { title: '匹配方式', dataIndex: 'match_type', key: 'match_type', width: 100 },
  { title: '关联站点', dataIndex: 'site_id', key: 'site_id', width: 120 },
  { title: '启用状态', dataIndex: 'enabled', key: 'enabled', width: 100 },
  { title: '备注', dataIndex: 'reason', key: 'reason' },
  { title: '操作', dataIndex: 'actions', key: 'actions', width: 130 }
]

const fetchData = async () => {
  loading.value = true
  try {
    const res = await listURLWhitelist()
    rows.value = res.data.items || []
  } finally {
    loading.value = false
  }
}

const openCreate = () => {
  editingId.value = null
  form.value = { path_pattern: '', match_type: 'exact', site_id: null, reason: '', enabled: true }
  modalOpen.value = true
}

const openEdit = (record) => {
  editingId.value = record.id
  form.value = {
    path_pattern: record.path_pattern,
    match_type: record.match_type,
    site_id: record.site_id,
    reason: record.reason || '',
    enabled: record.enabled
  }
  modalOpen.value = true
}

const submit = async () => {
  if (!form.value.path_pattern) {
    message.warning('请填写路径规则')
    return
  }
  submitting.value = true
  try {
    if (editingId.value) {
      await updateURLWhitelist(editingId.value, form.value)
      message.success('更新成功')
    } else {
      await addURLWhitelist(form.value)
      message.success('添加成功')
    }
    modalOpen.value = false
    fetchData()
  } finally {
    submitting.value = false
  }
}

const toggleEnabled = async (record, checked) => {
  await updateURLWhitelist(record.id, { enabled: checked })
  record.enabled = checked
  message.success('状态更新成功')
}

const remove = (record) => {
  Modal.confirm({
    title: '确认删除',
    content: `确认删除规则 ${record.path_pattern} 吗？`,
    onOk: async () => {
      await deleteURLWhitelist(record.id)
      message.success('删除成功')
      fetchData()
    }
  })
}

fetchData()
</script>
