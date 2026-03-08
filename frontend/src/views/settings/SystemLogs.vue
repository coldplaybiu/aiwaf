<template>
  <div class="page-container">
    <PageHeader title="系统日志" description="查看系统运行日志（近实时）">
      <template #actions>
        <a-space>
          <a-button @click="exportLogs">导出日志</a-button>
          <a-button type="primary" @click="fetchLogs">刷新</a-button>
        </a-space>
      </template>
    </PageHeader>

    <a-card>
      <a-space wrap class="mb-12">
        <a-select v-model:value="level" style="width: 140px" @change="fetchLogs">
          <a-select-option value="ALL">ALL</a-select-option>
          <a-select-option value="ERROR">ERROR</a-select-option>
          <a-select-option value="WARNING">WARNING</a-select-option>
          <a-select-option value="INFO">INFO</a-select-option>
          <a-select-option value="DEBUG">DEBUG</a-select-option>
        </a-select>
        <a-input-search v-model:value="keyword" style="width: 260px" placeholder="关键词搜索" @search="fetchLogs" />
        <a-switch v-model:checked="autoScroll" checked-children="自动滚动" un-checked-children="手动滚动" />
      </a-space>

      <div ref="logContainer" class="log-panel">
        <div v-for="(item, idx) in logs" :key="idx" :class="['log-line', `log-${item.level.toLowerCase()}`]">
          {{ item.raw }}
        </div>
      </div>
    </a-card>
  </div>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import PageHeader from '../../components/common/PageHeader.vue'
import { getSystemLogs } from '../../api/system/system'

const logs = ref([])
const level = ref('ALL')
const keyword = ref('')
const autoScroll = ref(true)
const logContainer = ref(null)
let timer = null

const fetchLogs = async () => {
  const res = await getSystemLogs({ level: level.value, keyword: keyword.value || undefined, limit: 1000 })
  logs.value = res.data?.items || []
  if (autoScroll.value) {
    await nextTick()
    if (logContainer.value) {
      logContainer.value.scrollTop = logContainer.value.scrollHeight
    }
  }
}

const exportLogs = () => {
  const content = logs.value.map((item) => item.raw).join('\n')
  const blob = new Blob([content], { type: 'text/plain;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `system_logs_${Date.now()}.log`
  a.click()
  URL.revokeObjectURL(url)
}

onMounted(async () => {
  await fetchLogs()
  timer = window.setInterval(fetchLogs, 3000)
})

onBeforeUnmount(() => {
  if (timer) {
    clearInterval(timer)
    timer = null
  }
})
</script>

<style scoped>
.mb-12 {
  margin-bottom: 12px;
}

.log-panel {
  background: #111827;
  color: #e5e7eb;
  border-radius: 8px;
  padding: 12px;
  height: 560px;
  overflow: auto;
  font-family: Consolas, 'Courier New', monospace;
  font-size: 12px;
  line-height: 1.6;
}

.log-line {
  white-space: pre-wrap;
  word-break: break-all;
}

.log-error {
  color: #f87171;
}

.log-warning {
  color: #fbbf24;
}

.log-info {
  color: #e5e7eb;
}

.log-debug {
  color: #9ca3af;
}
</style>
