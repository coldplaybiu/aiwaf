<!-- 文件路径: frontend/src/views/protection/RuleList.vue -->
<template>
  <div>
    <PageHeader title="规则管理" description="管理内置规则与自定义规则">
      <template #actions>
        <a-space>
          <a-button @click="goTest">规则测试</a-button>
          <a-button type="primary" @click="goCreate">添加规则</a-button>
          <a-upload :show-upload-list="false" accept="application/json" @change="onImportChange">
            <a-button>导入规则</a-button>
          </a-upload>
          <a-button @click="handleExport">导出规则</a-button>
          <a-button @click="saveSort">保存排序</a-button>
        </a-space>
      </template>
    </PageHeader>

    <a-card>
      <a-space wrap class="mb-12">
        <a-select v-model:value="filterTags" mode="multiple" allow-clear placeholder="攻击类型Tag" style="width: 280px">
          <a-select-option value="sqli">sqli</a-select-option>
          <a-select-option value="xss">xss</a-select-option>
          <a-select-option value="cmd-injection">cmd-injection</a-select-option>
          <a-select-option value="path-traversal">path-traversal</a-select-option>
          <a-select-option value="ssrf">ssrf</a-select-option>
        </a-select>
        <a-select v-model:value="filterSeverity" allow-clear placeholder="严重等级" style="width: 160px">
          <a-select-option value="critical">critical</a-select-option>
          <a-select-option value="high">high</a-select-option>
          <a-select-option value="medium">medium</a-select-option>
          <a-select-option value="low">low</a-select-option>
          <a-select-option value="info">info</a-select-option>
        </a-select>
        <a-select v-model:value="filterEnabled" allow-clear placeholder="启用状态" style="width: 140px">
          <a-select-option :value="true">启用</a-select-option>
          <a-select-option :value="false">禁用</a-select-option>
        </a-select>
        <a-button type="primary" @click="fetchRules">筛选</a-button>
      </a-space>

      <a-tabs v-model:activeKey="activeTab" @change="fetchRules">
        <a-tab-pane key="builtin" tab="内置规则" />
        <a-tab-pane key="custom" tab="自定义规则" />
      </a-tabs>

      <a-table
        :loading="loading"
        :columns="columns"
        :data-source="rules"
        row-key="id"
        :pagination="pagination"
        :custom-row="customRow"
        @change="handleTableChange"
      >
        <template #bodyCell="{ column, record }">
          <template v-if="column.dataIndex === 'tags'">
            <a-space wrap>
              <a-tag v-for="tag in record.tags" :key="tag" color="blue">{{ tag }}</a-tag>
            </a-space>
          </template>
          <template v-if="column.dataIndex === 'severity'">
            <SeverityTag :level="record.severity" />
          </template>
          <template v-if="column.dataIndex === 'enabled'">
            <a-switch :checked="record.enabled" @change="(checked) => toggleStatus(record, checked)" />
          </template>
          <template v-if="column.dataIndex === 'actions'">
            <a-space>
              <a-button type="link" @click="goEdit(record.id)">编辑</a-button>
              <a-button type="link" danger :disabled="record.is_builtin" @click="removeRule(record)">删除</a-button>
            </a-space>
          </template>
        </template>
      </a-table>
    </a-card>
  </div>
</template>

<script setup>
import dayjs from 'dayjs'
import { ref } from 'vue'
import { message, Modal } from 'ant-design-vue'
import { useRouter } from 'vue-router'
import PageHeader from '../../components/common/PageHeader.vue'
import SeverityTag from '../../components/common/SeverityTag.vue'
import {
  deleteRule,
  exportRules,
  getRules,
  importRules,
  sortRules,
  updateRuleStatus
} from '../../api/protection/rules'

const router = useRouter()
const loading = ref(false)
const activeTab = ref('builtin')
const rules = ref([])
const draggedRow = ref(null)

const filterTags = ref([])
const filterSeverity = ref(undefined)
const filterEnabled = ref(undefined)

const pagination = ref({ current: 1, pageSize: 20, total: 0 })

const columns = [
  { title: '规则ID', dataIndex: 'rule_code', key: 'rule_code', width: 110 },
  { title: '名称', dataIndex: 'name', key: 'name' },
  { title: '攻击类型标签', dataIndex: 'tags', key: 'tags' },
  { title: '严重等级', dataIndex: 'severity', key: 'severity', width: 110 },
  { title: '优先级', dataIndex: 'priority', key: 'priority', width: 90 },
  { title: '命中次数', dataIndex: 'hit_count', key: 'hit_count', width: 100 },
  { title: '最后命中时间', dataIndex: 'last_hit_at', key: 'last_hit_at', width: 190 },
  { title: '启用状态', dataIndex: 'enabled', key: 'enabled', width: 100 },
  { title: '操作', dataIndex: 'actions', key: 'actions', width: 140 }
]

const fetchRules = async () => {
  loading.value = true
  try {
    const res = await getRules({
      page: pagination.value.current,
      page_size: pagination.value.pageSize,
      is_builtin: activeTab.value === 'builtin',
      tags: filterTags.value,
      severity: filterSeverity.value,
      enabled: filterEnabled.value
    })
    rules.value = (res.data?.items || []).map((item) => ({
      ...item,
      last_hit_at: item.last_hit_at ? dayjs(item.last_hit_at).format('YYYY-MM-DD HH:mm:ss') : '-'
    }))
    pagination.value.total = res.data?.total || 0
  } finally {
    loading.value = false
  }
}

const handleTableChange = (pager) => {
  pagination.value.current = pager.current
  pagination.value.pageSize = pager.pageSize
  fetchRules()
}

const goCreate = () => router.push('/rules/create')
const goEdit = (id) => router.push(`/rules/${id}/edit`)
const goTest = () => router.push('/rules/test')

const toggleStatus = async (record, checked) => {
  await updateRuleStatus(record.id, checked)
  record.enabled = checked
  message.success('状态更新成功')
}

const removeRule = (record) => {
  Modal.confirm({
    title: '确认删除规则',
    content: `确认删除规则 ${record.name} 吗？`,
    onOk: async () => {
      await deleteRule(record.id)
      message.success('删除成功')
      fetchRules()
    }
  })
}

const onImportChange = async (info) => {
  const file = info.file?.originFileObj
  if (!file) return
  const content = await file.text()
  let parsed
  try {
    parsed = JSON.parse(content)
  } catch {
    message.error('JSON格式错误，请检查文件内容')
    return
  }
  await importRules({ rules: parsed })
  message.success('规则导入成功')
  fetchRules()
}

const handleExport = async () => {
  const blob = await exportRules()
  const url = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = 'rules_export.json'
  link.click()
  window.URL.revokeObjectURL(url)
}

const customRow = (record, index) => {
  return {
    draggable: true,
    onDragstart: () => {
      draggedRow.value = { record, index }
    },
    onDragover: (event) => {
      event.preventDefault()
    },
    onDrop: () => {
      if (!draggedRow.value || draggedRow.value.index === index) return
      const arr = [...rules.value]
      const [moved] = arr.splice(draggedRow.value.index, 1)
      arr.splice(index, 0, moved)
      rules.value = arr
      draggedRow.value = null
    }
  }
}

const saveSort = async () => {
  const payload = rules.value.map((item, idx) => ({ id: item.id, priority: idx + 1 }))
  await sortRules(payload)
  message.success('排序保存成功')
  fetchRules()
}

fetchRules()
</script>
