<!-- 文件路径: frontend/src/views/Dashboard.vue -->
<template>
  <div class="page-container">
    <PageHeader title="仪表盘" description="实时安全态势总览">
      <template #actions>
        <a-space>
          <span>自动刷新</span>
          <a-switch v-model:checked="autoRefresh" />
        </a-space>
      </template>
    </PageHeader>

    <a-row :gutter="16" class="mb-16">
      <a-col :xs="24" :sm="12" :md="12" :lg="6">
        <StatCard title="今日请求总量" :value="fmt(overview.today_requests)" :trend="overview.change_requests">
          <template #icon>📘</template>
        </StatCard>
      </a-col>
      <a-col :xs="24" :sm="12" :md="12" :lg="6">
        <StatCard title="今日拦截数" :value="fmt(overview.today_blocked)" :trend="overview.change_blocked">
          <template #icon>🛑</template>
        </StatCard>
      </a-col>
      <a-col :xs="24" :sm="12" :md="12" :lg="6">
        <StatCard title="今日放行数" :value="fmt(overview.today_allowed)">
          <template #icon>✅</template>
        </StatCard>
      </a-col>
      <a-col :xs="24" :sm="12" :md="12" :lg="6">
        <StatCard title="拦截率" :value="`${overview.block_rate || 0}%`">
          <template #icon>🟧</template>
        </StatCard>
      </a-col>
    </a-row>

    <a-card title="安全态势地图" class="mb-16">
      <template #extra>
        <span v-if="myLocation && myLocation.province" style="color: #22c55e; font-size: 13px">
          📍 我的位置: {{ myLocation.province }}{{ myLocation.city ? ' · ' + myLocation.city : '' }}
        </span>
      </template>
      <ChinaMap :data="provinceData" :my-location="myLocation" :height="520" />
    </a-card>

    <a-row :gutter="16" class="mb-16">
      <a-col :xs="24" :lg="14">
        <a-card>
          <a-tabs v-model:activeKey="trendRange" @change="loadTrends">
            <a-tab-pane key="24h" tab="24小时" />
            <a-tab-pane key="7d" tab="7天" />
            <a-tab-pane key="30d" tab="30天" />
          </a-tabs>
          <TrendChart title="请求趋势" :x-data="trends.x_data" :series="trends.series" />
        </a-card>
      </a-col>
      <a-col :xs="24" :lg="10">
        <a-card>
          <PieChart title="攻击类型分布" :data="attackTypes" />
        </a-card>
      </a-col>
    </a-row>

    <a-row :gutter="16" class="mb-16">
      <a-col :xs="24" :lg="12">
        <a-card title="AI模块概览">
          <a-row :gutter="12">
            <a-col :span="12"><StatCard title="模型总数" :value="ai.model_total || 0" /></a-col>
            <a-col :span="12"><StatCard title="在线模型" :value="ai.online_model_total || 0" /></a-col>
            <a-col :span="12"><StatCard title="今日AI调用" :value="ai.today_ai_calls || 0" /></a-col>
            <a-col :span="12"><StatCard title="缓存命中率" :value="`${ai.cache_hit_rate || 0}%`" /></a-col>
          </a-row>
        </a-card>
      </a-col>
      <a-col :xs="24" :lg="12">
        <a-card title="系统资源">
          <p>CPU: {{ sys.cpu_percent || 0 }}%</p>
          <a-progress :percent="Math.round(sys.cpu_percent || 0)" />
          <p>内存: {{ pct(sys.memory) }}%</p>
          <a-progress :percent="Math.round(pct(sys.memory))" status="active" />
          <p>磁盘: {{ pct(sys.disk) }}%</p>
          <a-progress :percent="Math.round(pct(sys.disk))" status="active" />
        </a-card>
      </a-col>
    </a-row>

    <a-row :gutter="16" class="mb-16">
      <a-col :xs="24" :lg="12">
        <a-card title="Top 10 攻击源IP">
          <a-table :data-source="topIps" :columns="ipColumns" size="small" row-key="ip" :pagination="false" />
        </a-card>
      </a-col>
      <a-col :xs="24" :lg="12">
        <a-card title="Top 10 被攻击URL">
          <a-table :data-source="topUrls" :columns="urlColumns" size="small" row-key="url" :pagination="false" />
        </a-card>
      </a-col>
    </a-row>

    <a-card title="最近攻击事件">
      <a-list :data-source="recentAttacks" size="small">
        <template #renderItem="{ item }">
          <a-list-item>
            <a-space>
              <span>{{ dayjs(item.created_at).format('YYYY-MM-DD HH:mm:ss') }}</span>
              <span>{{ item.source_ip }}</span>
              <span>{{ item.path }}</span>
              <a-tag color="volcano">{{ item.attack_type || '-' }}</a-tag>
              <a-tag :color="item.action === 'block' ? 'red' : 'gold'">{{ item.action }}</a-tag>
            </a-space>
          </a-list-item>
        </template>
      </a-list>
      <a class="mt-8" @click="goAttackList">查看全部</a>
    </a-card>
  </div>
</template>

<script setup>
import dayjs from 'dayjs'
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import ChinaMap from '../components/charts/ChinaMap.vue'
import PageHeader from '../components/common/PageHeader.vue'
import PieChart from '../components/charts/PieChart.vue'
import StatCard from '../components/common/StatCard.vue'
import TrendChart from '../components/charts/TrendChart.vue'
import {
  getDashboardAiOverview,
  getDashboardAttackTypes,
  getDashboardMyLocation,
  getDashboardOverview,
  getDashboardProvinceDistribution,
  getDashboardSystemInfo,
  getDashboardTopIps,
  getDashboardTopUrls,
  getDashboardTrends
} from '../api/monitoring/dashboard'
import { getAttackLogs } from '../api/monitoring/attackLogs'

const router = useRouter()
const autoRefresh = ref(true)
const trendRange = ref('24h')
let timer = null

const overview = reactive({})
const trends = reactive({ x_data: [], series: [] })
const ai = reactive({})
const sys = reactive({})
const attackTypes = ref([])
const topIps = ref([])
const topUrls = ref([])
const recentAttacks = ref([])
const provinceData = ref([])
const myLocation = ref(null)

const ipColumns = [
  { title: 'IP', dataIndex: 'ip', key: 'ip' },
  { title: '次数', dataIndex: 'count', key: 'count', width: 80 },
  { title: '地区', dataIndex: 'country', key: 'country', width: 80 },
  { title: '省份', dataIndex: 'province', key: 'province', width: 80 }
]
const urlColumns = [
  { title: 'URL', dataIndex: 'url', key: 'url' },
  { title: '次数', dataIndex: 'count', key: 'count', width: 80 },
  { title: '类型', dataIndex: 'attack_type', key: 'attack_type', width: 120 }
]

const fmt = (n) => Number(n || 0).toLocaleString('zh-CN')
const pct = (obj) => (obj && obj.total ? (obj.used * 100) / obj.total : obj?.percent || 0)

const loadTrends = async () => {
  const res = await getDashboardTrends({ type: 'request', range: trendRange.value })
  Object.assign(trends, res.data || {})
}

const loadAll = async () => {
  const results = await Promise.allSettled([
    getDashboardOverview(),
    getDashboardTrends({ type: 'request', range: trendRange.value }),
    getDashboardTopIps(),
    getDashboardTopUrls(),
    getDashboardAttackTypes(),
    getDashboardSystemInfo(),
    getDashboardAiOverview(),
    getAttackLogs({ page: 1, page_size: 10 }),
    getDashboardProvinceDistribution(),
    getDashboardMyLocation()
  ])

  const val = (i) => results[i].status === 'fulfilled' ? results[i].value : null
  const o = val(0), t = val(1), ips = val(2), urls = val(3), types = val(4)
  const s = val(5), a = val(6), attacks = val(7), prov = val(8), loc = val(9)

  if (o) Object.assign(overview, o.data || {})
  if (t) Object.assign(trends, t.data || {})
  topIps.value = ips?.data || []
  topUrls.value = urls?.data || []
  attackTypes.value = (types?.data || []).map((item) => ({ name: item.name, value: item.value }))
  if (s) Object.assign(sys, s.data || {})
  if (a) Object.assign(ai, a.data || {})
  recentAttacks.value = attacks?.data?.items || []
  provinceData.value = prov?.data || []
  myLocation.value = loc?.data || null
}

const goAttackList = () => router.push('/logs/attack')

onMounted(async () => {
  await loadAll()
  timer = setInterval(() => {
    if (autoRefresh.value) {
      loadAll()
    }
  }, 30000)
})

onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
})
</script>
