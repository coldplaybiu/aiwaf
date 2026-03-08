<template>
  <div class="page-container">
    <PageHeader :title="isEdit ? '编辑AI模型' : '添加AI模型'" description="配置本地或在线模型参数" />

    <a-card>
      <a-form ref="formRef" layout="vertical" :model="form" :rules="rules">
        <a-row :gutter="16">
          <a-col :span="12">
            <a-form-item label="模型名称" name="name" required>
              <a-input v-model:value="form.name" placeholder="如 本地Qwen2 / DeepSeek在线" />
            </a-form-item>
          </a-col>
          <a-col :span="12">
            <a-form-item label="模型类型" name="type" required>
              <a-radio-group v-model:value="form.type">
                <a-radio value="local">🖥️ 本地模型(Ollama)</a-radio>
                <a-radio value="online">☁️ 在线API模型</a-radio>
              </a-radio-group>
            </a-form-item>
          </a-col>
        </a-row>

        <template v-if="form.type === 'local'">
          <a-row :gutter="16">
            <a-col :span="12">
              <a-form-item label="Ollama地址" name="api_base_url" required>
                <a-input v-model:value="form.api_base_url" placeholder="http://localhost:11434" />
              </a-form-item>
            </a-col>
            <a-col :span="12">
              <a-form-item label="模型名称" name="model_name" required>
                <a-input v-model:value="form.model_name" placeholder="如 qwen2:7b" />
              </a-form-item>
            </a-col>
          </a-row>
        </template>

        <template v-else>
          <a-row :gutter="16">
            <a-col :span="8">
              <a-form-item label="快速预设">
                <a-select v-model:value="providerPreset" allow-clear placeholder="选择预设后自动填充" @change="onSelectPreset">
                  <a-select-option v-for="item in providerOptions" :key="item.value" :value="item.value">{{ item.label }}</a-select-option>
                </a-select>
              </a-form-item>
            </a-col>
            <a-col :span="16">
              <a-form-item label="API Base URL" name="api_base_url" required>
                <a-input v-model:value="form.api_base_url" placeholder="https://api.openai.com/v1" />
              </a-form-item>
            </a-col>
          </a-row>

          <a-row :gutter="16">
            <a-col :span="12">
              <a-form-item label="API Key" name="api_key" :required="!isEdit">
                <a-input-password v-model:value="form.api_key" placeholder="请输入API Key">
                  <template #addonAfter>
                    <a-button type="link" size="small" @click="copyApiKey">复制</a-button>
                  </template>
                </a-input-password>
              </a-form-item>
            </a-col>
            <a-col :span="12">
              <a-form-item label="模型名称" name="model_name" required>
                <a-input v-model:value="form.model_name" placeholder="如 gpt-4o / deepseek-chat" />
              </a-form-item>
            </a-col>
          </a-row>
        </template>

        <a-collapse>
          <a-collapse-panel key="advanced" header="高级参数">
            <a-row :gutter="16">
              <a-col :span="8">
                <a-form-item label="temperature">
                  <a-slider v-model:value="form.temperature" :min="0" :max="1" :step="0.05" />
                </a-form-item>
              </a-col>
              <a-col :span="8">
                <a-form-item label="max_tokens">
                  <a-input-number v-model:value="form.max_tokens" :min="1" :max="8192" style="width: 100%" />
                </a-form-item>
              </a-col>
              <a-col :span="8">
                <a-form-item label="top_p">
                  <a-slider v-model:value="form.top_p" :min="0" :max="1" :step="0.05" />
                </a-form-item>
              </a-col>
            </a-row>
          </a-collapse-panel>
        </a-collapse>

        <a-row :gutter="16" class="mt-16">
          <a-col :span="6">
            <a-form-item label="最大并发数">
              <a-input-number v-model:value="form.max_concurrency" :min="1" :max="100" style="width: 100%" />
            </a-form-item>
          </a-col>
          <a-col :span="6">
            <a-form-item label="QPS限制">
              <a-input-number v-model:value="form.qps_limit" :min="0" :max="10000" style="width: 100%" />
            </a-form-item>
          </a-col>
          <a-col :span="6">
            <a-form-item label="超时时间(秒)">
              <a-input-number v-model:value="form.timeout_seconds" :min="1" :max="30" style="width: 100%" />
            </a-form-item>
          </a-col>
          <a-col :span="6">
            <a-form-item label="优先级(越小越优先)">
              <a-input-number v-model:value="form.priority" :min="1" :max="10000" style="width: 100%" />
            </a-form-item>
          </a-col>
        </a-row>

        <a-form-item label="自定义系统提示词">
          <a-textarea v-model:value="form.system_prompt" :rows="4" placeholder="留空则使用全局Prompt模板" />
        </a-form-item>

        <a-space>
          <a-button :loading="testing" @click="onTest">测试连接</a-button>
          <a-button type="primary" :loading="submitting" @click="onSubmit">保存</a-button>
          <a-button @click="goBack">取消</a-button>
        </a-space>
      </a-form>
    </a-card>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { message } from 'ant-design-vue'
import { useRoute, useRouter } from 'vue-router'
import PageHeader from '../../components/common/PageHeader.vue'
import { createAIModel, getAIModelDetail, testAIModel, updateAIModel } from '../../api/ai/aiModels'

const route = useRoute()
const router = useRouter()
const formRef = ref()
const submitting = ref(false)
const testing = ref(false)
const providerPreset = ref(undefined)

const isEdit = computed(() => Boolean(route.params.id))

const providerOptions = [
  { value: 'openai', label: 'OpenAI', url: 'https://api.openai.com/v1' },
  { value: 'deepseek', label: 'DeepSeek', url: 'https://api.deepseek.com/v1' },
  { value: 'qwen', label: '通义千问', url: 'https://dashscope.aliyuncs.com/compatible-mode/v1' },
  { value: 'glm', label: '智谱GLM', url: 'https://open.bigmodel.cn/api/paas/v4' },
  { value: 'kimi', label: 'Kimi', url: 'https://api.moonshot.cn/v1' }
]

const form = reactive({
  name: '',
  type: 'local',
  api_base_url: 'http://localhost:11434',
  api_key: '',
  model_name: '',
  temperature: 0.1,
  max_tokens: 1024,
  top_p: 0.9,
  max_concurrency: 5,
  qps_limit: 10,
  timeout_seconds: 30,
  priority: 10,
  system_prompt: ''
})

const rules = {
  name: [{ required: true, message: '请输入模型名称', trigger: 'blur' }],
  type: [{ required: true, message: '请选择模型类型', trigger: 'change' }],
  api_base_url: [{ required: true, message: '请输入API地址', trigger: 'blur' }],
  model_name: [{ required: true, message: '请输入模型名称', trigger: 'blur' }]
}

const onSelectPreset = (value) => {
  const target = providerOptions.find((item) => item.value === value)
  if (target) form.api_base_url = target.url
}

const copyApiKey = async () => {
  if (!form.api_key) {
    message.warning('当前没有可复制的API Key')
    return
  }
  try {
    await navigator.clipboard.writeText(form.api_key)
    message.success('API Key已复制')
  } catch {
    message.warning('复制失败，请手动复制')
  }
}

const loadDetail = async () => {
  if (!isEdit.value) return
  const res = await getAIModelDetail(route.params.id)
  const data = res.data || {}
  Object.assign(form, {
    name: data.name || '',
    type: data.type || 'online',
    api_base_url: data.api_base_url || '',
    model_name: data.model_name || '',
    temperature: Number(data.temperature ?? 0.1),
    max_tokens: Number(data.max_tokens ?? 1024),
    top_p: Number(data.top_p ?? 0.9),
    max_concurrency: Number(data.max_concurrency ?? 5),
    qps_limit: Number(data.qps_limit ?? 10),
    timeout_seconds: Number(data.timeout_seconds ?? 30),
    priority: Number(data.priority ?? 10),
    system_prompt: data.system_prompt || ''
  })
}

const buildPayload = () => {
  const payload = {
    name: form.name.trim(),
    type: form.type,
    api_base_url: form.api_base_url.trim(),
    model_name: form.model_name.trim(),
    temperature: Number(form.temperature),
    max_tokens: Number(form.max_tokens),
    top_p: Number(form.top_p),
    max_concurrency: Number(form.max_concurrency),
    qps_limit: Number(form.qps_limit),
    timeout_seconds: Number(form.timeout_seconds),
    priority: Number(form.priority),
    system_prompt: form.system_prompt || null
  }

  if (form.type === 'online' && form.api_key) {
    payload.api_key = form.api_key
  }
  return payload
}

const onTest = async () => {
  try {
    await formRef.value?.validate(['name', 'type', 'api_base_url', 'model_name'])
  } catch {
    return
  }

  if (isEdit.value) {
    testing.value = true
    try {
      const res = await testAIModel(route.params.id)
      if (res.data?.success) message.success(`连接成功，耗时 ${res.data?.response_time_ms || 0}ms`)
      else message.warning('连接失败')
    } finally {
      testing.value = false
    }
    return
  }

  message.info('请先保存模型，再进行连接测试')
}

const onSubmit = async () => {
  try {
    await formRef.value?.validate(['name', 'type', 'api_base_url', 'model_name'])
  } catch {
    return
  }

  submitting.value = true
  try {
    const payload = buildPayload()
    if (isEdit.value) {
      await updateAIModel(route.params.id, payload)
      message.success('模型更新成功')
    } else {
      await createAIModel(payload)
      message.success('模型创建成功')
    }
    router.replace('/ai-models')
  } finally {
    submitting.value = false
  }
}

const goBack = () => router.back()

onMounted(loadDetail)
</script>
