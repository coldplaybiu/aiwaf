<template>
  <div class="page-container">
    <PageHeader title="AI分析日志" description="查看AI检测请求与模型返回详情" />

    <a-card class="mb-16">
      <a-form layout="inline">
        <a-form-item label="时间范围">
          <a-range-picker v-model:value="filters.timeRange" show-time />
        </a-form-item>
        <a-form-item label="模型">
          <a-select v-model:value="filters.model_name" allow-clear style="width: 180px">
            <a-select-option v-for="item in modelOptions" :key="item" :value="item">{{ item }}</a-select-option>
          </a-select>
        </a-form-item>
        <a-form-item label="判定结果">
          <a-select v-model:value="filters.result" style="width: 140px">
            <a-select-option value="all">全部</a-select-option>
            <a-select-option value="malicious">恶意</a-select-option>
            <a-select-option value="safe">安全</a-select-option>
          </a-select>
        </a-form-item>
        <a-form-item label="置信度范围">
          <a-slider v-model:value="filters.confidence" range :min="0" :max="1" :step="0.05" style="width: 220px" />
        </a-form-item>
        <a-form-item>
          <a-space>
            <a-button type="primary" @click="loadLogs">查询</a-button>
            <a-button @click="resetFilters">重置</a-button>
          </a-space>
        </a-form-item>
      </a-form>
    </a-card>

    <a-card>
      <a-table :loading="loading" :data-source="logs" :columns="columns" row-key="id" :pagination="pagination" @change="onTableChange">
        <template #bodyCell="{ column, record }">
          <template v-if="column.key === 'created_at'">
            {{ formatTime(record.created_at) }}
          </template>
          <template v-else-if="column.key === 'ai_model'">
            <a-tag color="purple">{{ record.ai_model || '-' }}</a-tag>
          </template>
          <template v-else-if="column.key === 'result'">
            <a-tag :color="record.action === 'block' ? 'red' : 'green'">{{ record.action === 'block' ? '恶意' : '安全' }}</a-tag>
          </template>
          <template v-else-if="column.key === 'ai_score'">
            <a-progress :percent="Math.round((record.ai_score || 0) * 100)" size="small" />
          </template>
          <template v-else-if="column.key === 'ai_cache_hit'">
            <span>{{ record.ai_cache_hit ? '✅' : '❌' }}</span>
          </template>
          <template v-else-if="column.key === 'ops'">
            <a-button type="link" size="small" @click="showDetail(record.id)">查看详情</a-button>
          </template>
        </template>
      </a-table>
    </a-card>

    <a-modal v-model:open="detailOpen" title="AI分析详情" :footer="null" width="900">
      <a-descriptions :column="2" bordered size="small" class="mb-16">
        <a-descriptions-item label="模型">{{ detail.ai_model || '-' }}</a-descriptions-item>
        <a-descriptions-item label="置信度">{{ detail.ai_score ?? '-' }}</a-descriptions-item>
        <a-descriptions-item label="攻击类型">{{ detail.attack_type || '-' }}</a-descriptions-item>
        <a-descriptions-item label="调用耗时">{{ detail.ai_response_ms || 0 }} ms</a-descriptions-item>
        <a-descriptions-item label="缓存命中">{{ detail.ai_cache_hit ? '是' : '否' }}</a-descriptions-item>
        <a-descriptions-item label="动作">{{ detail.action || '-' }}</a-descriptions-item>
      </a-descriptions>
      <a-card size="small" title="发送给模型的Prompt" class="mb-12"><pre class="code-block">{{ detail.ai_prompt || '-' }}</pre></a-card>
      <a-card size="small" title="模型原始返回" class="mb-12"><pre class="code-block">{{ detail.ai_raw_response || '-' }}</pre></a-card>
      <a-card size="small" title="解析结果"><pre class="code-block">{{ parsedResult }}</pre></a-card>
    </a-modal>
  </div>
</template>

<script setup>
import dayjs from 'dayjs'
import { computed, onMounted, reactive, ref } from 'vue'
import PageHeader from '../../components/common/PageHeader.vue'
import { getAILogDetail, getAILogs } from '../../api/ai/aiLogs'
import { getAIModels } from '../../api/ai/aiModels'

const formatTime = (v) => dayjs(v).format('YYYY-MM-DD HH:mm:ss')

const loading = ref(false)
const logs = ref([])
const modelOptions = ref([])
const detailOpen = ref(false)
const detail = ref({})
const pagination = reactive({ current: 1, pageSize: 20, total: 0 })

const filters = reactive({
  timeRange: [],
  model_name: undefined,
  result: 'all',
  confidence: [0, 1]
})

const columns = [
  { title: '时间', dataIndex: 'created_at', key: 'created_at', width: 170 },
  { title: '源IP', dataIndex: 'source_ip', key: 'source_ip', width: 130 },
  { title: 'URL', dataIndex: 'path', key: 'path', ellipsis: true },
  { title: '使用模型', key: 'ai_model', width: 140 },
  { title: '判定结果', key: 'result', width: 90 },
  { title: '置信度', key: 'ai_score', width: 130 },
  { title: '攻击类型', dataIndex: 'attack_type', key: 'attack_type', width: 140 },
  { title: '响应耗时(ms)', dataIndex: 'ai_response_ms', key: 'ai_response_ms', width: 120 },
  { title: '缓存命中', key: 'ai_cache_hit', width: 90 },
  { title: '操作', key: 'ops', width: 90 }
]

const parsedResult = computed(() => {
  const target = {
    is_malicious: detail.value?.action === 'block',
    threat_type: detail.value?.attack_type,
    confidence: detail.value?.ai_score,
    reason: detail.value?.reason,
    suggested_action: detail.value?.action
  }
  return JSON.stringify(target, null, 2)
})

const loadModelOptions = async () => {
  const res = await getAIModels()
  modelOptions.value = (res.data?.items || []).map((item) => item.model_name)
}

const loadLogs = async () => {
  loading.value = true
  try {
    const params = {
      page: pagination.current,
      page_size: pagination.pageSize,
      model_name: filters.model_name,
      confidence_min: filters.confidence[0],
      confidence_max: filters.confidence[1]
    }

    if (filters.result === 'malicious') params.is_malicious = true
    if (filters.result === 'safe') params.is_malicious = false

    if (filters.timeRange?.length === 2) {
      params.time_start = dayjs(filters.timeRange[0]).toISOString()
      params.time_end = dayjs(filters.timeRange[1]).toISOString()
    }

    const res = await getAILogs(params)
    logs.value = res.data?.items || []
    pagination.total = res.data?.total || 0
  } finally {
    loading.value = false
  }
}

const resetFilters = () => {
  filters.timeRange = []
  filters.model_name = undefined
  filters.result = 'all'
  filters.confidence = [0, 1]
  pagination.current = 1
  loadLogs()
}

const onTableChange = (pager) => {
  pagination.current = pager.current
  pagination.pageSize = pager.pageSize
  loadLogs()
}

const showDetail = async (id) => {
  const res = await getAILogDetail(id)
  detail.value = res.data || {}
  detailOpen.value = true
}

onMounted(async () => {
  await Promise.all([loadModelOptions(), loadLogs()])
})
</script>

<style scoped>
.code-block {
  margin: 0;
  max-height: 240px;
  overflow: auto;
  background: #0f172a;
  color: #e2e8f0;
  padding: 12px;
  border-radius: 8px;
  font-family: Consolas, 'Courier New', monospace;
}
</style>
