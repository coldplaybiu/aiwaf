<!-- 文件路径: frontend/src/views/settings/Users.vue -->
<template>
  <div>
    <PageHeader title="用户管理" description="管理系统用户、角色与操作审计日志">
      <template #actions>
        <a-button v-if="activeTab === 'users'" type="primary" @click="openCreateModal">添加用户</a-button>
      </template>
    </PageHeader>

    <a-card>
      <a-tabs v-model:activeKey="activeTab">
        <a-tab-pane key="users" tab="用户列表">
          <div class="toolbar">
            <a-input-search v-model:value="keyword" placeholder="请输入用户名搜索" style="width: 260px" allow-clear />
          </div>

          <a-table :columns="columns" :data-source="filteredUsers" :loading="loading" row-key="id">
            <template #bodyCell="{ column, record }">
              <template v-if="column.dataIndex === 'role'">
                <a-tag :color="roleColor(record.role)">{{ roleText(record.role) }}</a-tag>
              </template>

              <template v-if="column.dataIndex === 'status'">
                <StatusBadge :status="record.status === 'active' ? 'active' : 'disabled'" :text="record.status === 'active' ? '启用' : '锁定'" />
              </template>

              <template v-if="column.dataIndex === 'actions'">
                <a-space>
                  <a-button type="link" class="table-action-btn" @click="openEditModal(record)">编辑</a-button>
                  <a-button type="link" danger class="table-action-btn" @click="openDeleteConfirm(record)">删除</a-button>
                </a-space>
              </template>
            </template>
          </a-table>
        </a-tab-pane>

        <a-tab-pane key="audit" tab="操作审计日志">
          <a-space wrap class="toolbar">
            <a-range-picker v-model:value="auditRange" show-time />
            <a-input v-model:value="auditFilters.username" placeholder="操作人" style="width: 160px" />
            <a-select v-model:value="auditFilters.action" style="width: 180px">
              <a-select-option value="all">全部操作</a-select-option>
              <a-select-option value="create">create</a-select-option>
              <a-select-option value="update">update</a-select-option>
              <a-select-option value="delete">delete</a-select-option>
              <a-select-option value="login">login</a-select-option>
            </a-select>
            <a-button type="primary" @click="fetchAuditLogs">查询</a-button>
          </a-space>

          <a-table :columns="auditColumns" :data-source="auditRows" :loading="auditLoading" row-key="id" :pagination="auditPagination" @change="onAuditPageChange">
            <template #bodyCell="{ column, record }">
              <template v-if="column.key === 'action'">
                <a-tag :color="actionColor(record.action)">{{ actionText(record.action) }}</a-tag>
              </template>

              <template v-if="column.key === 'detail'">
                <a-popover title="变更详情" trigger="click" placement="left" :overlay-style="{ maxWidth: '520px' }">
                  <template #content>
                    <pre class="json-detail">{{ prettyJson(record.detail) }}</pre>
                  </template>
                  <a-button type="link" size="small">查看详情</a-button>
                </a-popover>
              </template>
            </template>
          </a-table>
        </a-tab-pane>
      </a-tabs>
    </a-card>

    <a-modal
      v-model:open="formModalOpen"
      :title="isEdit ? '编辑用户' : '添加用户'"
      ok-text="保存"
      cancel-text="取消"
      :confirm-loading="submitting"
      @ok="submitUser"
    >
      <a-form layout="vertical">
        <a-form-item label="用户名" required>
          <a-input v-model:value="formState.username" :disabled="isEdit" placeholder="请输入用户名" />
        </a-form-item>
        <a-form-item :label="isEdit ? '密码（留空则不修改）' : '密码'" :required="!isEdit">
          <a-input-password v-model:value="formState.password" placeholder="请输入密码（至少6位）" />
        </a-form-item>
        <a-form-item label="角色" required>
          <a-radio-group v-model:value="formState.role">
            <a-radio value="admin">管理员</a-radio>
            <a-radio value="operator">运维员</a-radio>
            <a-radio value="auditor">安全审计员</a-radio>
          </a-radio-group>
        </a-form-item>
        <a-form-item label="状态">
          <a-radio-group v-model:value="formState.status">
            <a-radio value="active">启用</a-radio>
            <a-radio value="locked">锁定</a-radio>
          </a-radio-group>
        </a-form-item>
      </a-form>
    </a-modal>

    <ConfirmDialog
      v-model:open="deleteConfirmOpen"
      title="确认删除用户"
      :content="`确认删除用户 ${selectedUser?.username || ''} 吗？该操作不可恢复。`"
      ok-text="确认删除"
      :confirm-loading="submitting"
      @confirm="confirmDelete"
    />
  </div>
</template>

<script setup>
import dayjs from 'dayjs'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { message } from 'ant-design-vue'
import ConfirmDialog from '../../components/common/ConfirmDialog.vue'
import PageHeader from '../../components/common/PageHeader.vue'
import StatusBadge from '../../components/common/StatusBadge.vue'
import { createUser, deleteUser, listAuditLogs, listUsers, updateUser } from '../../api/system/users'

const activeTab = ref('users')

const loading = ref(false)
const submitting = ref(false)
const keyword = ref('')
const users = ref([])

const formModalOpen = ref(false)
const deleteConfirmOpen = ref(false)
const isEdit = ref(false)
const selectedUser = ref(null)

const auditLoading = ref(false)
const auditRows = ref([])
const auditRange = ref([])
const auditFilters = reactive({ username: '', action: 'all' })
const auditPagination = ref({ current: 1, pageSize: 20, total: 0 })

const formState = reactive({
  id: null,
  username: '',
  password: '',
  role: 'auditor',
  status: 'active'
})

const columns = [
  { title: '用户名', dataIndex: 'username', key: 'username' },
  { title: '角色', dataIndex: 'role', key: 'role' },
  { title: '状态', dataIndex: 'status', key: 'status' },
  { title: '创建时间', dataIndex: 'created_at', key: 'created_at' },
  { title: '最后登录时间', dataIndex: 'last_login_at', key: 'last_login_at' },
  { title: '操作', dataIndex: 'actions', key: 'actions', width: 180 }
]

const auditColumns = [
  { title: '时间', dataIndex: 'created_at', key: 'created_at', width: 180 },
  { title: '操作人', dataIndex: 'username', key: 'username', width: 120 },
  { title: '操作类型', key: 'action', width: 140 },
  { title: '目标类型', dataIndex: 'target_type', key: 'target_type', width: 120 },
  { title: '目标ID', dataIndex: 'target_id', key: 'target_id', width: 100 },
  { title: '变更详情', key: 'detail', width: 120 },
  { title: '操作IP', dataIndex: 'ip_address', key: 'ip_address', width: 150 }
]

const filteredUsers = computed(() => {
  const key = keyword.value.trim().toLowerCase()
  if (!key) return users.value
  return users.value.filter((user) => user.username.toLowerCase().includes(key))
})

const roleColor = (role) => {
  if (role === 'admin') return 'red'
  if (role === 'operator') return 'blue'
  if (role === 'auditor') return 'green'
  return 'default'
}

const roleText = (role) => {
  if (role === 'admin') return '管理员'
  if (role === 'operator') return '运维员'
  if (role === 'auditor') return '安全审计员'
  return role
}

const actionColor = (action) => {
  const text = String(action || '').toLowerCase()
  if (text.includes('delete')) return 'red'
  if (text.includes('update')) return 'orange'
  if (text.includes('create')) return 'green'
  if (text.includes('login')) return 'blue'
  return 'default'
}

const actionText = (action) => {
  const text = String(action || '').toLowerCase()
  if (text.includes('delete')) return 'delete'
  if (text.includes('update')) return 'update'
  if (text.includes('create')) return 'create'
  if (text.includes('login')) return 'login'
  return action || '-'
}

const prettyJson = (data) => {
  try {
    return JSON.stringify(data || {}, null, 2)
  } catch {
    return String(data || '{}')
  }
}

const resetForm = () => {
  formState.id = null
  formState.username = ''
  formState.password = ''
  formState.role = 'auditor'
  formState.status = 'active'
}

const formatTime = (v) => (v ? dayjs(v).format('YYYY-MM-DD HH:mm:ss') : '-')

const fetchUsers = async () => {
  loading.value = true
  try {
    const res = await listUsers()
    users.value = (res.data?.items || []).map((item) => ({
      ...item,
      created_at: formatTime(item.created_at),
      last_login_at: formatTime(item.last_login_at)
    }))
  } finally {
    loading.value = false
  }
}

const fetchAuditLogs = async () => {
  auditLoading.value = true
  try {
    const params = {
      page: auditPagination.value.current,
      page_size: auditPagination.value.pageSize,
      username: auditFilters.username || undefined,
      action: auditFilters.action,
      start_time: auditRange.value?.[0] ? dayjs(auditRange.value[0]).toISOString() : undefined,
      end_time: auditRange.value?.[1] ? dayjs(auditRange.value[1]).toISOString() : undefined
    }
    const res = await listAuditLogs(params)
    auditRows.value = (res.data?.items || []).map((item) => ({
      ...item,
      created_at: formatTime(item.created_at)
    }))
    auditPagination.value.total = res.data?.total || 0
  } finally {
    auditLoading.value = false
  }
}

const onAuditPageChange = (pager) => {
  auditPagination.value.current = pager.current
  auditPagination.value.pageSize = pager.pageSize
  fetchAuditLogs()
}

const openCreateModal = () => {
  isEdit.value = false
  resetForm()
  formModalOpen.value = true
}

const openEditModal = (record) => {
  isEdit.value = true
  formState.id = record.id
  formState.username = record.username
  formState.password = ''
  formState.role = record.role
  formState.status = record.status
  formModalOpen.value = true
}

const submitUser = async () => {
  if (!formState.username) {
    message.warning('用户名不能为空')
    return
  }
  if (!isEdit.value && formState.password.length < 6) {
    message.warning('密码至少6位')
    return
  }
  if (isEdit.value && formState.password && formState.password.length < 6) {
    message.warning('密码至少6位')
    return
  }

  submitting.value = true
  try {
    if (isEdit.value) {
      const payload = {
        role: formState.role,
        status: formState.status
      }
      if (formState.password) {
        payload.password = formState.password
      }
      await updateUser(formState.id, payload)
      message.success('用户更新成功')
    } else {
      await createUser({
        username: formState.username,
        password: formState.password,
        role: formState.role
      })
      message.success('用户创建成功')
    }
    formModalOpen.value = false
    await fetchUsers()
    if (activeTab.value === 'audit') {
      await fetchAuditLogs()
    }
  } finally {
    submitting.value = false
  }
}

const openDeleteConfirm = (record) => {
  selectedUser.value = record
  deleteConfirmOpen.value = true
}

const confirmDelete = async () => {
  if (!selectedUser.value) return
  submitting.value = true
  try {
    await deleteUser(selectedUser.value.id)
    message.success('用户删除成功')
    deleteConfirmOpen.value = false
    selectedUser.value = null
    await fetchUsers()
    if (activeTab.value === 'audit') {
      await fetchAuditLogs()
    }
  } finally {
    submitting.value = false
  }
}

watch(activeTab, async (value) => {
  if (value === 'audit' && auditRows.value.length === 0) {
    await fetchAuditLogs()
  }
})

onMounted(async () => {
  await fetchUsers()
})
</script>

<style scoped>
.toolbar {
  margin-bottom: 12px;
  display: flex;
  justify-content: flex-start;
}

.json-detail {
  margin: 0;
  padding: 8px;
  border-radius: 6px;
  background: #111827;
  color: #e5e7eb;
  font-size: 12px;
  max-height: 320px;
  overflow: auto;
}
</style>
