<template>
  <div class="page-container">
    <PageHeader title="Prompt模板管理" description="编辑全局Prompt模板并进行预览测试" />

    <a-row :gutter="16">
      <a-col :span="14">
        <a-card title="模板编辑区">
          <a-textarea v-model:value="promptTemplate" :rows="24" class="prompt-editor" />
          <a-space class="mt-12">
            <a-button type="primary" :loading="saving" @click="saveTemplate">保存</a-button>
            <a-button @click="resetTemplate">恢复默认</a-button>
            <a-button @click="openPreview">预览Prompt</a-button>
          </a-space>
        </a-card>
      </a-col>

      <a-col :span="10">
        <a-card title="可用变量列表" class="mb-16">
          <a-table :columns="varColumns" :data-source="varData" row-key="name" size="small" :pagination="false" />
        </a-card>

        <a-card title="Prompt预览测试">
          <a-form layout="vertical">
            <a-form-item label="请求方法">
              <a-select v-model:value="previewForm.method">
                <a-select-option value="GET">GET</a-select-option>
                <a-select-option value="POST">POST</a-select-option>
                <a-select-option value="PUT">PUT</a-select-option>
                <a-select-option value="DELETE">DELETE</a-select-option>
              </a-select>
            </a-form-item>
            <a-form-item label="URL"><a-input v-model:value="previewForm.url" /></a-form-item>
            <a-form-item label="请求头(JSON)"><a-textarea v-model:value="previewForm.headers" :rows="4" /></a-form-item>
            <a-form-item label="请求体"><a-textarea v-model:value="previewForm.body" :rows="4" /></a-form-item>
          </a-form>
          <a-space>
            <a-button type="primary" :loading="previewing" @click="generatePreview">生成预览</a-button>
          </a-space>
          <a-alert v-if="previewResult" class="mt-12" type="info" show-icon>
            <template #message>
              <pre class="preview-content">{{ previewResult }}</pre>
            </template>
          </a-alert>
        </a-card>
      </a-col>
    </a-row>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { message } from 'ant-design-vue'
import PageHeader from '../../components/common/PageHeader.vue'
import { getPromptTemplate, previewPrompt, resetPromptTemplate, updatePromptTemplate } from '../../api/ai/aiConfig'

const promptTemplate = ref('')
const saving = ref(false)
const previewing = ref(false)
const previewResult = ref('')

const previewForm = reactive({
  method: 'GET',
  url: '/api/system/users?id=1',
  headers: '{"User-Agent":"Mozilla/5.0"}',
  body: '{"username":"admin"}'
})

const varColumns = [
  { title: '变量名', dataIndex: 'name', key: 'name', width: 120 },
  { title: '说明', dataIndex: 'desc', key: 'desc' },
  { title: '示例值', dataIndex: 'sample', key: 'sample', width: 180 }
]

const varData = [
  { name: '{method}', desc: '请求方法', sample: 'GET' },
  { name: '{url}', desc: '完整URL', sample: '/api/system/users?id=1' },
  { name: '{headers}', desc: '请求头', sample: 'User-Agent: Mozilla/...' },
  { name: '{body}', desc: '请求体', sample: '{"username":"admin"}' },
  { name: '{client_ip}', desc: '客户端IP', sample: '192.168.1.100' },
  { name: '{rule_engine_result}', desc: '规则引擎判定', sample: '可疑：命中R1003规则' },
  { name: '{request_count_5min}', desc: '近5分钟请求次数', sample: '23' }
]

const loadTemplate = async () => {
  const res = await getPromptTemplate()
  promptTemplate.value = res.data?.prompt_template || ''
}

const saveTemplate = async () => {
  if (!promptTemplate.value.trim()) {
    message.warning('Prompt模板不能为空')
    return
  }
  saving.value = true
  try {
    await updatePromptTemplate({ prompt_template: promptTemplate.value })
    message.success('Prompt模板保存成功')
  } finally {
    saving.value = false
  }
}

const resetTemplate = async () => {
  await resetPromptTemplate()
  message.success('已恢复默认模板')
  await loadTemplate()
}

const openPreview = () => {
  previewResult.value = ''
}

const generatePreview = async () => {
  previewing.value = true
  try {
    let headersObj = {}
    try {
      headersObj = JSON.parse(previewForm.headers || '{}')
    } catch {
      headersObj = { raw: previewForm.headers }
    }

    const res = await previewPrompt({
      method: previewForm.method,
      url: previewForm.url,
      headers: headersObj,
      body: previewForm.body,
      client_ip: '192.168.1.100',
      rule_engine_result: 'suspicious',
      request_count_5min: 23
    })

    previewResult.value = res.data?.prompt || ''
  } finally {
    previewing.value = false
  }
}

onMounted(loadTemplate)
</script>

<style scoped>
.prompt-editor {
  font-family: Consolas, 'Courier New', monospace;
  font-size: 13px;
}

.preview-content {
  margin: 0;
  max-height: 260px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-word;
}
</style>
