<template>
  <div class="page-container">
    <PageHeader title="AI模型管理" description="模型状态监控与模型配置维护">
      <template #actions>
        <a-button type="primary" @click="goCreate">添加模型</a-button>
      </template>
    </PageHeader>

    <a-row :gutter="16" class="mb-16">
      <a-col v-for="item in monitorCards" :key="item.id" :xs="24" :sm="12" :lg="8" :xl="6" class="mb-16">
        <a-card :title="item.name" size="small">
          <template #extra>
            <a-tag :color="item.type === 'local' ? 'blue' : 'green'">{{ item.type === 'local' ? '本地' : '在线' }}</a-tag>
          </template>
          <a-space direction="vertical" size="small" style="width: 100%">
            <div>
              <strong>状态：</strong>
              <a-badge :status="statusBadge(item.realtime_status)" :text="statusText(item.realtime_status)" />
            </div>
            <div>
              <strong>队列长度：</strong>
              <span :class="{ queueBusy: item.queue_length >= item.max_concurrency }">{{ item.queue_length }}</span>
            </div>
            <div><strong>平均响应：</strong>{{ item.avg_response_ms }} ms</div>
            <div><strong>今日调用：</strong>{{ item.calls || 0 }}</div>
            <div><strong>今日检出：</strong>{{ item.detect_count || 0 }}</div>
            <div><strong>错误率：</strong>{{ item.error_rate || 0 }}%</div>
            <a-space>
              <a-button size="small" :loading="testingMap[item.id]" @click="onTest(item)">测试连接</a-button>
              <a-switch :checked="item.enabled" @change="(checked) => onToggleStatus(item, checked)" />
            </a-space>
          </a-space>
        </a-card>
      </a-col>
    </a-row>

    <a-card>
      <a-table :loading="loading" :columns="columns" :data-source="models" row-key="id" :pagination="{ pageSize: 10 }">
        <template #bodyCell="{ column, record }">
          <template v-if="column.key === 'type'">
            <a-tag :color="record.type === 'local' ? 'blue' : 'green'">{{ record.type === 'local' ? '本地' : '在线' }}</a-tag>
          </template>
          <template v-else-if="column.key === 'api_base_url'">
            <a-typography-text>{{ maskUrl(record.api_base_url) }}</a-typography-text>
          </template>
          <template v-else-if="column.key === 'status'">
            <a-switch :checked="record.enabled" @change="(checked) => onToggleStatus(record, checked)" />
          </template>
          <template v-else-if="column.key === 'ops'">
            <a-space>
              <a-button type="link" size="small" @click="goEdit(record.id)">编辑</a-button>
              <a-button type="link" size="small" :loading="testingMap[record.id]" @click="onTest(record)">测试</a-button>
              <a-popconfirm title="确认删除该模型吗？" ok-text="删除" cancel-text="取消" @confirm="onDelete(record)">
                <a-button type="link" danger size="small">删除</a-button>
              </a-popconfirm>
            </a-space>
          </template>
        </template>
      </a-table>
    </a-card>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { message } from 'ant-design-vue'
import { useRouter } from 'vue-router'
import PageHeader from '../../components/common/PageHeader.vue'
import {
  deleteAIModel,
  getAIModels,
  getAIModelStats,
  testAIModel,
  updateAIModelStatus
} from '../../api/ai/aiModels'

const router = useRouter()
const loading = ref(false)
const models = ref([])
const monitorCards = ref([])
const testingMap = ref({})
let timer = null

const columns = [
  { title: '名称', dataIndex: 'name', key: 'name', width: 150 },
  { title: '类型', key: 'type', width: 90 },
  { title: '模型名称', dataIndex: 'model_name', key: 'model_name', width: 150 },
  { title: 'API地址', key: 'api_base_url', ellipsis: true },
  { title: '优先级', dataIndex: 'priority', key: 'priority', width: 80 },
  { title: '最大并发', dataIndex: 'max_concurrency', key: 'max_concurrency', width: 100 },
  { title: '超时(秒)', dataIndex: 'timeout_seconds', key: 'timeout_seconds', width: 100 },
  { title: '状态', key: 'status', width: 90 },
  { title: '操作', key: 'ops', width: 180 }
]

const statusText = (status) => {
  if (status === 'online') return '🟢在线'
  if (status === 'busy') return '🟡繁忙'
  if (status === 'offline') return '🔴离线'
  return '⚪未知'
}

const statusBadge = (status) => {
  if (status === 'online') return 'success'
  if (status === 'busy') return 'warning'
  if (status === 'offline') return 'error'
  return 'default'
}

const maskUrl = (url) => {
  if (!url) return '-'
  return url.replace(/(https?:\/\/[^/]+).*/, '$1/***')
}

const loadModels = async () => {
  loading.value = true
  try {
    const res = await getAIModels()
    const items = res.data?.items || []
    models.value = items

    const cards = await Promise.all(
      items.map(async (item) => {
        let stats = { calls: 0, detect_rate: 0, error_rate: 0 }
        try {
          const statRes = await getAIModelStats(item.id)
          stats = statRes.data || stats
        } catch {
          stats = { calls: 0, detect_rate: 0, error_rate: 0 }
        }

        return {
          ...item,
          queue_length: Number(item.queue_length || 0),
          avg_response_ms: Number(item.avg_response_ms || 0),
          calls: Number(stats.calls || 0),
          detect_count: Math.round(Number(stats.calls || 0) * Number(stats.detect_rate || 0) / 100),
          error_rate: Number(stats.error_rate || 0)
        }
      })
    )

    monitorCards.value = cards
  } finally {
    loading.value = false
  }
}

const onToggleStatus = async (row, enabled) => {
  await updateAIModelStatus(row.id, enabled)
  row.enabled = enabled
  const target = monitorCards.value.find((item) => item.id === row.id)
  if (target) target.enabled = enabled
  message.success('模型状态已更新')
}

const onDelete = async (row) => {
  await deleteAIModel(row.id)
  message.success('模型已删除')
  await loadModels()
}

const onTest = async (row) => {
  testingMap.value[row.id] = true
  try {
    const res = await testAIModel(row.id)
    const ok = Boolean(res.data?.success)
    if (ok) {
      message.success(`测试成功，耗时 ${res.data?.response_time_ms || 0}ms`)
    } else {
      message.warning('测试失败')
    }
  } catch (error) {
    // 拦截器已弹过全局错误提示，这里不重复弹窗
  } finally {
    testingMap.value[row.id] = false
  }
}

const goCreate = () => router.push('/ai-models/create')
const goEdit = (id) => router.push(`/ai-models/${id}/edit`)

onMounted(async () => {
  await loadModels()
  timer = setInterval(loadModels, 10000)
})

onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
})
</script>

<style scoped>
.queueBusy {
  color: #faad14;
  font-weight: 600;
}
</style>
