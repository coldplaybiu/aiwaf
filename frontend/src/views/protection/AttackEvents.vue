<!-- 文件路径: frontend/src/views/protection/AttackEvents.vue -->
<template>
  <div>
    <PageHeader title="攻击事件" description="查看并分析WAF检测到的攻击行为">
      <template #actions>
        <a-space>
          <a-button @click="markSelectedTruePositive(false)" :disabled="selectedRowKeys.length === 0">批量取消误报</a-button>
          <a-button @click="markSelectedTruePositive(true)" :disabled="selectedRowKeys.length === 0">批量标记误报</a-button>
          <a-dropdown>
            <a-button>批量导出</a-button>
            <template #overlay>
              <a-menu @click="onExportMenu">
                <a-menu-item key="csv">导出CSV</a-menu-item>
                <a-menu-item key="json">导出JSON</a-menu-item>
              </a-menu>
            </template>
          </a-dropdown>
          <a-button danger :disabled="selectedRowKeys.length === 0" @click="batchDelete">删除</a-button>
        </a-space>
      </template>
    </PageHeader>

    <a-card class="mb-12">
      <a-space wrap>
        <a-range-picker v-model:value="filters.timeRange" show-time />
        <a-select v-model:value="filters.attackTypes" mode="multiple" placeholder="攻击类型" style="width: 220px" allow-clear>
          <a-select-option value="sqli">SQL注入</a-select-option>
          <a-select-option value="xss">XSS</a-select-option>
          <a-select-option value="cmd-injection">命令注入</a-select-option>
          <a-select-option value="path-traversal">路径遍历</a-select-option>
          <a-select-option value="ssrf">SSRF</a-select-option>
          <a-select-option value="xxe">XXE</a-select-option>
          <a-select-option value="upload">文件上传</a-select-option>
          <a-select-option value="scanner">扫描器</a-select-option>
        </a-select>
        <a-radio-group v-model:value="filters.detectionMethod">
          <a-radio-button value="all">全部</a-radio-button>
          <a-radio-button value="rule">🛡️规则检测</a-radio-button>
          <a-radio-button value="ai">🤖AI检测</a-radio-button>
        </a-radio-group>
        <a-radio-group v-model:value="filters.action">
          <a-radio-button value="all">全部</a-radio-button>
          <a-radio-button value="blocked">拦截</a-radio-button>
          <a-radio-button value="allowed">放行</a-radio-button>
          <a-radio-button value="logged">记录</a-radio-button>
        </a-radio-group>
        <a-input v-model:value="filters.sourceIp" placeholder="源IP搜索" style="width: 160px" />
        <a-input v-model:value="filters.urlKeyword" placeholder="URL关键词" style="width: 180px" />
        <a-button type="primary" @click="fetchData">查询</a-button>
        <a-button @click="resetFilters">重置</a-button>
      </a-space>
    </a-card>

    <a-card>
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
            <a-tooltip :title="formatTime(record.created_at)">{{ relativeTime(record.created_at) }}</a-tooltip>
          </template>
          <template v-if="column.dataIndex === 'source_ip'">
            <a-space>
              <a @click="quickBan(record.source_ip)">{{ record.source_ip }}</a>
            </a-space>
          </template>
          <template v-if="column.dataIndex === 'source_country_name'">
            <span>{{ record.source_country_name || '-' }}{{ record.source_province ? ' / ' + record.source_province : '' }}</span>
          </template>
          <template v-if="column.dataIndex === 'method'">
            <a-tag :color="methodColor(record.method)">{{ record.method }}</a-tag>
          </template>
          <template v-if="column.dataIndex === 'path'">
            <a-tooltip :title="record.path"><span>{{ truncate(record.path, 42) }}</span></a-tooltip>
          </template>
          <template v-if="column.dataIndex === 'attack_type'">
            <a-tag color="volcano">{{ record.attack_type || '-' }}</a-tag>
          </template>
          <template v-if="column.dataIndex === 'detection_method'">
            <span>{{ detectionLabel(record.detection_method) }}</span>
          </template>
          <template v-if="column.dataIndex === 'ai_score'">
            <a-progress v-if="record.ai_score !== null && record.ai_score !== undefined" :percent="Math.round((record.ai_score || 0) * 100)" size="small" />
            <span v-else>-</span>
          </template>
          <template v-if="column.dataIndex === 'action'">
            <a-tag :color="actionColor(record.action)">{{ actionText(record.action) }}</a-tag>
          </template>
          <template v-if="column.dataIndex === 'site_id'">
            <span>{{ record.site_id || '-' }}</span>
          </template>
          <template v-if="column.dataIndex === 'operations'">
            <a-space>
              <a-button type="link" @click="goDetail(record.id)">详情</a-button>
              <a-button type="link" @click="toggleFalsePositive(record)">{{ record.is_false_positive ? '取消误报' : '标记误报' }}</a-button>
            </a-space>
          </template>
        </template>
      </a-table>
    </a-card>
  </div>
</template>

<script setup>
import dayjs from 'dayjs'
import relativeTimePlugin from 'dayjs/plugin/relativeTime'
import 'dayjs/locale/zh-cn'
import { reactive, ref } from 'vue'
import { message, Modal } from 'ant-design-vue'
import { useRouter } from 'vue-router'
import PageHeader from '../../components/common/PageHeader.vue'
import { addIPBlacklist } from '../../api/protection/ipLists'
import { batchDeleteAttackLogs, exportAttackLogs, getAttackLogs, markFalsePositive } from '../../api/monitoring/attackLogs'

dayjs.extend(relativeTimePlugin)
dayjs.locale('zh-cn')

const router = useRouter()
const loading = ref(false)
const rows = ref([])
const selectedRowKeys = ref([])

const pagination = ref({ current: 1, pageSize: 20, total: 0 })
const filters = reactive({
  timeRange: [],
  attackTypes: [],
  detectionMethod: 'all',
  action: 'all',
  sourceIp: '',
  urlKeyword: ''
})

const columns = [
  { title: '时间', dataIndex: 'created_at', key: 'created_at', width: 140 },
  { title: '源IP', dataIndex: 'source_ip', key: 'source_ip', width: 150 },
  { title: '国家/地区', dataIndex: 'source_country_name', key: 'source_country_name', width: 120 },
  { title: '方法', dataIndex: 'method', key: 'method', width: 80 },
  { title: 'URL', dataIndex: 'path', key: 'path' },
  { title: '攻击类型', dataIndex: 'attack_type', key: 'attack_type', width: 120 },
  { title: '检测方式', dataIndex: 'detection_method', key: 'detection_method', width: 110 },
  { title: 'AI置信度', dataIndex: 'ai_score', key: 'ai_score', width: 140 },
  { title: '动作', dataIndex: 'action', key: 'action', width: 90 },
  { title: '站点', dataIndex: 'site_id', key: 'site_id', width: 80 },
  { title: '操作', dataIndex: 'operations', key: 'operations', width: 180 }
]

const truncate = (text, len) => (text && text.length > len ? `${text.slice(0, len)}...` : text)
const formatTime = (v) => dayjs(v).format('YYYY-MM-DD HH:mm:ss')
const relativeTime = (v) => dayjs(v).fromNow()
const methodColor = (m) => (m === 'GET' ? 'green' : m === 'POST' ? 'blue' : 'default')
const actionColor = (v) => (v === 'block' ? 'red' : v === 'allow' ? 'green' : 'gold')
const actionText = (v) => (v === 'block' ? '拦截' : v === 'allow' ? '放行' : '记录')
const detectionLabel = (v) => (v === 'ai' ? '🤖AI' : v === 'both' ? '🛡️+🤖' : '🛡️规则')

const fetchData = async () => {
  loading.value = true
  try {
    const params = {
      page: pagination.value.current,
      page_size: pagination.value.pageSize,
      detection_method: filters.detectionMethod,
      action: filters.action,
      source_ip: filters.sourceIp || undefined,
      url_keyword: filters.urlKeyword || undefined,
      attack_type: filters.attackTypes
    }
    if (filters.timeRange.length === 2) {
      params.time_start = dayjs(filters.timeRange[0]).toISOString()
      params.time_end = dayjs(filters.timeRange[1]).toISOString()
    }
    const res = await getAttackLogs(params)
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

const resetFilters = () => {
  filters.timeRange = []
  filters.attackTypes = []
  filters.detectionMethod = 'all'
  filters.action = 'all'
  filters.sourceIp = ''
  filters.urlKeyword = ''
  fetchData()
}

const goDetail = (id) => router.push(`/logs/attack/${id}`)

const toggleFalsePositive = async (record) => {
  await markFalsePositive(record.id, !record.is_false_positive)
  message.success('状态已更新')
  fetchData()
}

const markSelectedTruePositive = async (isFP) => {
  for (const id of selectedRowKeys.value) {
    await markFalsePositive(id, isFP)
  }
  message.success('批量操作成功')
  fetchData()
}

const batchDelete = () => {
  Modal.confirm({
    title: '确认删除',
    content: `确定要删除选中的 ${selectedRowKeys.value.length} 条攻击日志吗？`,
    okText: '确定',
    cancelText: '取消',
    onOk: async () => {
      await batchDeleteAttackLogs(selectedRowKeys.value)
      message.success('批量删除成功')
      selectedRowKeys.value = []
      fetchData()
    }
  })
}

const onExportMenu = async ({ key }) => {
  const blob = await exportAttackLogs(key, {})
  const url = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `attack_logs.${key}`
  link.click()
  window.URL.revokeObjectURL(url)
}

const quickBan = (ip) => {
  Modal.confirm({
    title: '一键封禁IP',
    content: `确认将 ${ip} 加入黑名单吗？`,
    onOk: async () => {
      await addIPBlacklist({ ip_address: ip, reason: '来自攻击事件一键封禁' })
      message.success('已加入黑名单')
    }
  })
}

fetchData()
</script>
