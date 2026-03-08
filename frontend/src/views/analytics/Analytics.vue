<!-- 文件路径: frontend/src/views/analytics/Analytics.vue -->
<template>
  <div class="page-container">
    <PageHeader title="统计分析" description="全局统计与报表导出" />

    <a-card class="mb-12">
      <a-space wrap>
        <a-select v-model:value="days" style="width: 180px" @change="loadAll">
          <a-select-option :value="1">最近24小时</a-select-option>
          <a-select-option :value="7">最近7天</a-select-option>
          <a-select-option :value="30">最近30天</a-select-option>
        </a-select>
        <a-button @click="exportData('csv')">导出CSV</a-button>
        <a-button @click="exportData('json')">导出JSON</a-button>
      </a-space>
    </a-card>

    <a-row :gutter="16" class="mb-16">
      <a-col :xs="24" :sm="12" :md="8" :lg="6"><StatCard title="总请求" :value="overview.total_requests || 0" /></a-col>
      <a-col :xs="24" :sm="12" :md="8" :lg="6"><StatCard title="总拦截" :value="overview.total_blocked || 0" /></a-col>
      <a-col :xs="24" :sm="12" :md="8" :lg="6"><StatCard title="总放行" :value="overview.total_allowed || 0" /></a-col>
      <a-col :xs="24" :sm="12" :md="8" :lg="6"><StatCard title="拦截率" :value="`${overview.block_rate || 0}%`" /></a-col>
    </a-row>

    <a-row :gutter="16" class="mb-16">
      <a-col :xs="24" :lg="14"><a-card><TrendChart title="攻击趋势" :x-data="trends.x_data" :series="[{ name: '攻击量', data: trends.y_data || [] }]" /></a-card></a-col>
      <a-col :xs="24" :lg="10"><a-card><PieChart title="地理分布" :data="geoPie" /></a-card></a-col>
    </a-row>

    <a-row :gutter="16" class="mb-16">
      <a-col :xs="24" :lg="12"><a-card><BarChart title="规则命中Top20" :x-data="ruleHitNames" :y-data="ruleHitValues" /></a-card></a-col>
      <a-col :xs="24" :lg="12">
        <a-card title="AI模型统计">
          <a-table :data-source="aiStats" :columns="aiColumns" row-key="model_name" :pagination="false" size="small" />
        </a-card>
      </a-col>
    </a-row>
  </div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import BarChart from '../../components/charts/BarChart.vue'
import PageHeader from '../../components/common/PageHeader.vue'
import PieChart from '../../components/charts/PieChart.vue'
import StatCard from '../../components/common/StatCard.vue'
import TrendChart from '../../components/charts/TrendChart.vue'
import {
  exportAnalytics,
  getAnalyticsAiStats,
  getAnalyticsAttackTrends,
  getAnalyticsGeoDistribution,
  getAnalyticsOverview,
  getAnalyticsRuleHits
} from '../../api/monitoring/analytics'

const days = ref(7)
const overview = reactive({})
const trends = reactive({ x_data: [], y_data: [] })
const ruleHits = ref([])
const aiStats = ref([])
const geoData = ref([])

const aiColumns = [
  { title: '模型名称', dataIndex: 'model_name', key: 'model_name' },
  { title: '调用次数', dataIndex: 'call_count', key: 'call_count' },
  { title: '平均耗时', dataIndex: 'avg_latency', key: 'avg_latency' },
  { title: '检出率', dataIndex: 'detect_rate', key: 'detect_rate' },
  { title: '错误率', dataIndex: 'error_rate', key: 'error_rate' }
]

const ruleHitNames = computed(() => (ruleHits.value || []).map((item) => item.rule_name))
const ruleHitValues = computed(() => (ruleHits.value || []).map((item) => item.hit_count))
const geoPie = computed(() => (geoData.value || []).map((item) => ({ name: item.country, value: item.count })))

const loadAll = async () => {
  const [o, t, r, a, g] = await Promise.all([
    getAnalyticsOverview({ days: days.value }),
    getAnalyticsAttackTrends({ days: days.value }),
    getAnalyticsRuleHits(),
    getAnalyticsAiStats(),
    getAnalyticsGeoDistribution()
  ])
  Object.assign(overview, o.data || {})
  Object.assign(trends, t.data || {})
  ruleHits.value = r.data || []
  aiStats.value = a.data || []
  geoData.value = g.data || []
}

const exportData = async (format) => {
  const blob = await exportAnalytics({ format })
  const url = window.URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `analytics_report.${format}`
  a.click()
  window.URL.revokeObjectURL(url)
}

loadAll()
</script>
