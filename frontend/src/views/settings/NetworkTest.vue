<template>
  <div>
    <PageHeader title="网络测试" description="Ping / TCP端口连通性测试工具，用于排查网络问题" />

    <a-card>
      <a-form layout="inline" style="margin-bottom: 20px; flex-wrap: wrap; gap: 8px;">
        <a-form-item label="测试类型">
          <a-select v-model:value="form.type" style="width: 150px;">
            <a-select-option value="ping">Ping 测试</a-select-option>
            <a-select-option value="tcping">TCP 端口测试</a-select-option>
          </a-select>
        </a-form-item>

        <a-form-item label="目标主机">
          <a-input v-model:value="form.host" placeholder="IP地址或域名" style="width: 240px;" @pressEnter="runTest" />
        </a-form-item>

        <a-form-item v-if="form.type === 'tcping'" label="端口">
          <a-input-number v-model:value="form.port" :min="1" :max="65535" style="width: 100px;" />
        </a-form-item>

        <a-form-item label="次数">
          <a-input-number v-model:value="form.count" :min="1" :max="10" style="width: 80px;" />
        </a-form-item>

        <a-form-item>
          <a-button type="primary" :loading="testing" @click="runTest">
            {{ testing ? '测试中...' : '开始测试' }}
          </a-button>
        </a-form-item>
      </a-form>

      <!-- 错误提示 -->
      <a-alert v-if="errorMsg" type="error" :message="errorMsg" show-icon closable style="margin-bottom: 16px;" @close="errorMsg = ''" />

      <!-- 结果区域 -->
      <template v-if="result">
        <a-divider>测试结果</a-divider>

        <a-descriptions bordered :column="2" size="small" style="margin-bottom: 16px;">
          <a-descriptions-item label="目标主机">{{ result.host }}</a-descriptions-item>
          <a-descriptions-item label="解析IP">{{ result.resolved_ip }}</a-descriptions-item>
          <a-descriptions-item label="连通状态">
            <a-tag :color="result.success ? 'green' : 'red'">{{ result.success ? '可达' : '不可达' }}</a-tag>
          </a-descriptions-item>
          <a-descriptions-item v-if="result.port" label="端口">{{ result.port }}</a-descriptions-item>
          <a-descriptions-item v-if="result.avg_latency_ms !== undefined" label="平均延迟">{{ result.avg_latency_ms }} ms</a-descriptions-item>
          <a-descriptions-item v-if="result.success_count !== undefined" label="成功/总数">
            {{ result.success_count }} / {{ result.total }}
            <span style="margin-left: 8px; color: #999;">
              (丢包率 {{ Math.round(((result.fail_count || 0) / result.total) * 100) }}%)
            </span>
          </a-descriptions-item>
        </a-descriptions>

        <!-- Ping 原始输出 -->
        <div v-if="form.type === 'ping' && result.output" class="terminal-output">
          <pre>{{ result.output }}</pre>
        </div>

        <!-- TCPing 明细表格 -->
        <a-table
          v-if="form.type === 'tcping' && result.results"
          :data-source="result.results"
          :columns="tcpColumns"
          row-key="seq"
          :pagination="false"
          size="small"
        >
          <template #bodyCell="{ column, record }">
            <template v-if="column.key === 'success'">
              <a-tag :color="record.success ? 'green' : 'red'">{{ record.success ? '成功' : '失败' }}</a-tag>
            </template>
            <template v-if="column.key === 'latency_ms'">
              {{ record.latency_ms }} ms
            </template>
          </template>
        </a-table>

        <!-- 错误信息 -->
        <a-alert v-if="result.error" type="error" :message="result.error" show-icon style="margin-top: 12px;" />
      </template>
    </a-card>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { message } from 'ant-design-vue'
import PageHeader from '../../components/common/PageHeader.vue'
import { runNetworkTest } from '../../api/system/networkTest'

const testing = ref(false)
const result = ref(null)
const errorMsg = ref('')

const form = reactive({
  type: 'ping',
  host: '',
  port: 80,
  count: 4
})

const tcpColumns = [
  { title: '序号', dataIndex: 'seq', key: 'seq', width: 80 },
  { title: '状态', key: 'success', width: 100 },
  { title: '延迟', key: 'latency_ms', width: 120 },
  { title: '错误信息', dataIndex: 'error', key: 'error' }
]

const runTest = async () => {
  const host = form.host.trim()
  if (!host) {
    message.warning('请输入目标主机')
    return
  }

  testing.value = true
  result.value = null
  errorMsg.value = ''

  try {
    const res = await runNetworkTest({
      type: form.type,
      host,
      port: form.port,
      count: form.count
    })
    result.value = res.data
  } catch (e) {
    errorMsg.value = e?.response?.data?.detail?.message || e?.message || '测试请求失败'
  } finally {
    testing.value = false
  }
}
</script>

<style scoped>
.terminal-output {
  background: #1e1e1e;
  border-radius: 6px;
  padding: 16px;
  overflow-x: auto;
}

.terminal-output pre {
  color: #d4d4d4;
  margin: 0;
  white-space: pre-wrap;
  word-break: break-all;
  font-family: 'Courier New', Courier, monospace;
  font-size: 13px;
  line-height: 1.6;
}
</style>
