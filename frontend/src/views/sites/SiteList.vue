<template>
  <div class="page-container">
    <PageHeader title="站点管理" description="管理反向代理站点与安全策略">
      <template #actions>
        <a-space>
          <a-radio-group v-model:value="viewMode" button-style="solid">
            <a-radio-button value="table">表格</a-radio-button>
            <a-radio-button value="card">卡片</a-radio-button>
          </a-radio-group>
          <a-button type="primary" @click="goCreate">添加站点</a-button>
        </a-space>
      </template>
    </PageHeader>

    <a-card v-if="viewMode === 'table'">
      <a-table :loading="loading" :data-source="sites" :columns="columns" row-key="id" :pagination="{ pageSize: 10 }">
        <template #bodyCell="{ column, record }">
          <template v-if="column.key === 'domains'">
            <a-space wrap>
              <a-tag v-for="domain in record.domains" :key="domain">{{ domain }}</a-tag>
            </a-space>
          </template>

          <template v-else-if="column.key === 'upstream'">
            <a-typography-text ellipsis :content="upstreamSummary(record.upstream_servers)" />
          </template>

          <template v-else-if="column.key === 'enabled'">
            <a-switch :checked="record.enabled" @change="(checked) => onToggleStatus(record, checked)" />
          </template>

          <template v-else-if="column.key === 'mode'">
            <a-tag :color="modeColor(record.protection_mode)">{{ modeText(record.protection_mode) }}</a-tag>
          </template>

          <template v-else-if="column.key === 'ai'">
            <a-badge :status="record.ai_enabled ? 'processing' : 'default'" :text="record.ai_enabled ? '开' : '关'" />
          </template>

          <template v-else-if="column.key === 'ops'">
            <a-space>
              <a-button type="link" size="small" @click="goEdit(record.id)">编辑</a-button>
              <a-popconfirm :title="`确认删除站点「${record.name}」吗？`" ok-text="删除" cancel-text="取消" @confirm="onDelete(record)">
                <a-button type="link" danger size="small">删除</a-button>
              </a-popconfirm>
            </a-space>
          </template>
        </template>
      </a-table>
    </a-card>

    <a-row v-else :gutter="16">
      <a-col v-for="site in sites" :key="site.id" :xs="24" :md="12" :xl="8" class="mb-16">
        <a-card :title="site.name" :loading="loading" size="small">
          <template #extra>
            <a-switch :checked="site.enabled" @change="(checked) => onToggleStatus(site, checked)" />
          </template>
          <a-space direction="vertical" style="width: 100%" size="small">
            <div><strong>域名：</strong><a-tag v-for="domain in site.domains" :key="domain">{{ domain }}</a-tag></div>
            <div><strong>监听端口：</strong>{{ site.listen_port }}</div>
            <div><strong>后端地址：</strong>{{ upstreamSummary(site.upstream_servers) }}</div>
            <div>
              <strong>防护模式：</strong>
              <a-tag :color="modeColor(site.protection_mode)">{{ modeText(site.protection_mode) }}</a-tag>
            </div>
            <div><strong>AI检测：</strong>{{ site.ai_enabled ? '开启' : '关闭' }}</div>
            <div><strong>今日请求：</strong>{{ site.today_requests }}</div>
            <div><strong>今日拦截：</strong>{{ site.today_blocked }}</div>
            <a-space>
              <a-button type="link" size="small" @click="goEdit(site.id)">编辑</a-button>
              <a-popconfirm :title="`确认删除站点「${site.name}」吗？`" ok-text="删除" cancel-text="取消" @confirm="onDelete(site)">
                <a-button type="link" danger size="small">删除</a-button>
              </a-popconfirm>
            </a-space>
          </a-space>
        </a-card>
      </a-col>
    </a-row>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { message } from 'ant-design-vue'
import { useRouter } from 'vue-router'
import PageHeader from '../../components/common/PageHeader.vue'
import { deleteSite, getSiteStats, getSites, updateSiteStatus } from '../../api/system/sites'

const router = useRouter()
const loading = ref(false)
const viewMode = ref('table')
const sites = ref([])

const columns = [
  { title: '站点名称', dataIndex: 'name', key: 'name', width: 140 },
  { title: '域名', key: 'domains', width: 220 },
  { title: '监听端口', dataIndex: 'listen_port', key: 'listen_port', width: 100 },
  { title: '后端地址', key: 'upstream', width: 220 },
  { title: '状态', key: 'enabled', width: 90 },
  { title: '防护模式', key: 'mode', width: 110 },
  { title: 'AI检测', key: 'ai', width: 90 },
  { title: '今日请求数', dataIndex: 'today_requests', key: 'today_requests', width: 110 },
  { title: '今日拦截数', dataIndex: 'today_blocked', key: 'today_blocked', width: 110 },
  { title: '操作', key: 'ops', fixed: 'right', width: 120 }
]

const modeColor = (mode) => ({ block: 'red', monitor: 'gold', learning: 'blue' }[mode] || 'default')
const modeText = (mode) => ({ block: '拦截', monitor: '监控', learning: '学习' }[mode] || mode)

const upstreamSummary = (upstreamServers) => {
  if (!Array.isArray(upstreamServers) || upstreamServers.length === 0) return '-'
  return upstreamServers.map((item) => `${item.host}:${item.port}(w${item.weight || 1})`).join(', ')
}

const loadSites = async () => {
  loading.value = true
  try {
    const res = await getSites()
    const items = (res.data?.items || []).map((item) => ({
      ...item,
      today_requests: 0,
      today_blocked: 0
    }))

    await Promise.all(
      items.map(async (site) => {
        try {
          const statsRes = await getSiteStats(site.id)
          site.today_requests = statsRes.data?.access_24h || 0
          site.today_blocked = statsRes.data?.attack_24h || 0
        } catch {
          site.today_requests = 0
          site.today_blocked = 0
        }
      })
    )

    sites.value = items
  } finally {
    loading.value = false
  }
}

const onToggleStatus = async (site, enabled) => {
  await updateSiteStatus(site.id, enabled)
  site.enabled = enabled
  message.success('站点状态已更新')
}

const onDelete = async (site) => {
  await deleteSite(site.id)
  message.success(`已删除站点：${site.name}`)
  await loadSites()
}

const goCreate = () => router.push('/sites/create')
const goEdit = (id) => router.push(`/sites/${id}/edit`)

onMounted(loadSites)
</script>
