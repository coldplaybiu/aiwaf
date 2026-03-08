<template>
  <div class="page-container">
    <PageHeader :title="isEdit ? '编辑站点' : '新增站点'" description="分步配置站点、后端服务器与安全策略" />

    <a-card>
      <a-steps :current="currentStep" class="mb-24">
        <a-step title="基本信息" />
        <a-step title="后端服务器" />
        <a-step title="安全配置" />
      </a-steps>

      <a-form ref="formRef" layout="vertical" :model="form" :rules="rules">
        <template v-if="currentStep === 0">
          <a-form-item label="站点名称" name="name" required>
            <a-input v-model:value="form.name" placeholder="请输入站点名称" />
          </a-form-item>

          <a-form-item label="监听端口" name="listen_port" required>
            <a-input-number v-model:value="form.listen_port" :min="1" :max="65535" style="width: 220px" />
          </a-form-item>

          <a-form-item label="域名配置" required>
            <a-space direction="vertical" style="width: 100%">
              <a-space v-for="(domain, index) in form.domains" :key="index" style="display: flex">
                <a-input v-model:value="form.domains[index]" placeholder="例如 example.com 或 *.example.com" />
                <a-button danger :disabled="form.domains.length <= 1" @click="removeDomain(index)">删除</a-button>
              </a-space>
              <a-button type="dashed" @click="addDomain">添加域名</a-button>
            </a-space>
          </a-form-item>
        </template>

        <template v-if="currentStep === 1">
          <a-form-item label="后端服务器" required>
            <a-space direction="vertical" style="width: 100%">
              <a-row v-for="(server, index) in form.upstream_servers" :key="index" :gutter="8" style="width: 100%">
                <a-col :span="10">
                  <a-input v-model:value="server.host" placeholder="后端地址（IP/域名）" />
                </a-col>
                <a-col :span="6">
                  <a-input-number v-model:value="server.port" :min="1" :max="65535" style="width: 100%" />
                </a-col>
                <a-col :span="4">
                  <a-input-number v-model:value="server.weight" :min="1" :max="100" style="width: 100%" />
                </a-col>
                <a-col :span="4">
                  <a-button danger :disabled="form.upstream_servers.length <= 1" @click="removeUpstream(index)">删除</a-button>
                </a-col>
              </a-row>
              <a-button type="dashed" @click="addUpstream">添加后端服务器</a-button>
            </a-space>
          </a-form-item>

          <a-collapse>
            <a-collapse-panel key="advanced" header="高级超时配置">
              <a-row :gutter="12">
                <a-col :span="12">
                  <a-form-item label="连接超时（秒）">
                    <a-input-number v-model:value="form.request_timeout_seconds" :min="1" :max="300" style="width: 100%" />
                  </a-form-item>
                </a-col>
                <a-col :span="12">
                  <a-form-item label="读取超时（秒）">
                    <a-input-number v-model:value="form.read_timeout_seconds" :min="1" :max="300" style="width: 100%" />
                  </a-form-item>
                </a-col>
                <a-col :span="12">
                  <a-form-item label="写入超时（秒）">
                    <a-input-number v-model:value="form.write_timeout_seconds" :min="1" :max="300" style="width: 100%" />
                  </a-form-item>
                </a-col>
                <a-col :span="12">
                  <a-form-item label="请求体大小限制（MB）">
                    <a-input-number v-model:value="maxBodySizeMB" :min="1" :max="1024" style="width: 100%" />
                  </a-form-item>
                </a-col>
              </a-row>
            </a-collapse-panel>
          </a-collapse>
        </template>

        <template v-if="currentStep === 2">
          <a-form-item label="HTTPS开关">
            <a-switch v-model:checked="form.ssl_enabled" />
          </a-form-item>

          <template v-if="form.ssl_enabled">
            <a-form-item label="证书选择" required>
              <a-select v-model:value="form.certificate_id" allow-clear placeholder="请选择证书">
                <a-select-option v-for="cert in certificates" :key="cert.id" :value="cert.id">
                  {{ cert.name }}（{{ cert.domain }}）
                </a-select-option>
              </a-select>
            </a-form-item>
            <a-form-item label="HTTP自动跳转HTTPS">
              <a-switch v-model:checked="form.force_https" />
            </a-form-item>
          </template>

          <a-form-item label="防护模式">
            <a-radio-group v-model:value="form.protection_mode">
              <a-radio value="block">🔴 拦截模式 — 命中规则直接拦截请求</a-radio>
              <a-radio value="monitor">🟡 监控模式 — 仅记录日志，不拦截</a-radio>
              <a-radio value="learning">🔵 学习模式 — 记录请求特征</a-radio>
            </a-radio-group>
          </a-form-item>

          <a-form-item label="AI检测">
            <a-switch v-model:checked="form.ai_enabled" />
          </a-form-item>

          <a-form-item v-if="form.ai_enabled" label="AI模式">
            <a-radio-group v-model:value="aiMode">
              <a-radio value="assist">辅助</a-radio>
              <a-radio value="full">全量</a-radio>
            </a-radio-group>
          </a-form-item>

          <a-form-item label="人机验证">
            <a-switch v-model:checked="botProtectionEnabled" />
          </a-form-item>

          <a-form-item label="访问认证">
            <a-switch v-model:checked="challengeEnabled" />
          </a-form-item>

          <a-form-item v-if="challengeEnabled" label="认证密码">
            <a-input-password v-model:value="challengePassword" placeholder="请输入认证密码" />
          </a-form-item>

          <a-collapse>
            <a-collapse-panel key="headers" header="自定义请求头注入">
              <a-space direction="vertical" style="width: 100%">
                <a-row v-for="(header, index) in customHeaders" :key="index" :gutter="8">
                  <a-col :span="10"><a-input v-model:value="header.key" placeholder="Header Key" /></a-col>
                  <a-col :span="10"><a-input v-model:value="header.value" placeholder="Header Value" /></a-col>
                  <a-col :span="4"><a-button danger @click="removeHeader(index)">删除</a-button></a-col>
                </a-row>
                <a-button type="dashed" @click="addHeader">添加请求头</a-button>
              </a-space>
            </a-collapse-panel>
          </a-collapse>
        </template>
      </a-form>

      <a-space class="mt-24">
        <a-button :disabled="currentStep === 0" @click="prevStep">上一步</a-button>
        <a-button v-if="currentStep < 2" type="primary" @click="nextStep">下一步</a-button>
        <a-button v-else type="primary" :loading="submitting" @click="submit">提交</a-button>
        <a-button @click="goBack">取消</a-button>
      </a-space>
    </a-card>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { message } from 'ant-design-vue'
import { useRoute, useRouter } from 'vue-router'
import PageHeader from '../../components/common/PageHeader.vue'
import { getCertificates } from '../../api/system/certificates'
import { createSite, getSiteDetail, updateSite } from '../../api/system/sites'

const route = useRoute()
const router = useRouter()
const formRef = ref()
const currentStep = ref(0)
const submitting = ref(false)
const certificates = ref([])

const aiMode = ref('assist')
const botProtectionEnabled = ref(false)
const challengeEnabled = ref(false)
const challengePassword = ref('')
const customHeaders = ref([{ key: '', value: '' }])

const isEdit = computed(() => Boolean(route.params.id))

const form = reactive({
  name: '',
  listen_port: 80,
  domains: [''],
  upstream_servers: [{ host: '', port: 8080, weight: 1 }],
  ssl_enabled: false,
  force_https: false,
  certificate_id: null,
  protection_mode: 'block',
  ai_enabled: true,
  request_timeout_seconds: 10,
  read_timeout_seconds: 30,
  write_timeout_seconds: 30,
  max_request_body_size: 10 * 1024 * 1024,
  description: ''
})

const maxBodySizeMB = computed({
  get: () => Math.round((form.max_request_body_size || 0) / 1024 / 1024),
  set: (val) => {
    form.max_request_body_size = Number(val || 10) * 1024 * 1024
  }
})

const rules = {
  name: [{ required: true, message: '请输入站点名称', trigger: 'blur' }],
  listen_port: [{ required: true, type: 'number', min: 1, max: 65535, message: '监听端口范围 1-65535', trigger: 'change' }]
}

const addDomain = () => form.domains.push('')
const removeDomain = (index) => form.domains.splice(index, 1)

const addUpstream = () => form.upstream_servers.push({ host: '', port: 8080, weight: 1 })
const removeUpstream = (index) => form.upstream_servers.splice(index, 1)

const addHeader = () => customHeaders.value.push({ key: '', value: '' })
const removeHeader = (index) => customHeaders.value.splice(index, 1)

const validateCurrentStep = async () => {
  if (currentStep.value === 0) {
    await formRef.value?.validate(['name', 'listen_port'])
    const domains = form.domains.map((item) => item.trim()).filter(Boolean)
    if (!domains.length) {
      throw new Error('请至少配置一个域名')
    }
  }

  if (currentStep.value === 1) {
    const invalidServer = form.upstream_servers.some((item) => !item.host || !item.port || !item.weight)
    if (invalidServer || form.upstream_servers.length === 0) {
      throw new Error('请至少配置一个完整的后端服务器')
    }
  }

  if (currentStep.value === 2 && form.ssl_enabled && !form.certificate_id) {
    throw new Error('启用HTTPS后必须选择证书')
  }
}

const nextStep = async () => {
  try {
    await validateCurrentStep()
    currentStep.value += 1
  } catch (error) {
    message.warning(error.message || '请完成当前步骤必填项')
  }
}

const prevStep = () => {
  if (currentStep.value > 0) currentStep.value -= 1
}

const loadCertificates = async () => {
  const res = await getCertificates()
  certificates.value = res.data?.items || []
}

const loadDetail = async () => {
  if (!isEdit.value) return
  const res = await getSiteDetail(route.params.id)
  const data = res.data || {}
  Object.assign(form, {
    name: data.name || '',
    listen_port: data.listen_port || 80,
    domains: data.domains?.length ? data.domains : [''],
    upstream_servers: data.upstream_servers?.length ? data.upstream_servers : [{ host: '', port: 8080, weight: 1 }],
    ssl_enabled: Boolean(data.ssl_enabled),
    force_https: Boolean(data.force_https),
    certificate_id: data.certificate_id || null,
    protection_mode: data.protection_mode || 'block',
    ai_enabled: Boolean(data.ai_enabled),
    request_timeout_seconds: data.request_timeout_seconds || 10,
    read_timeout_seconds: data.read_timeout_seconds || 30,
    write_timeout_seconds: data.write_timeout_seconds || 30,
    max_request_body_size: data.max_request_body_size || 10 * 1024 * 1024,
    description: data.description || ''
  })
  aiMode.value = data.ai_mode || 'assist'
  botProtectionEnabled.value = Boolean(data.bot_protection_enabled)
  challengeEnabled.value = Boolean(data.auth_challenge_enabled)
  challengePassword.value = data.auth_challenge_password || ''
  customHeaders.value = data.custom_headers?.length ? data.custom_headers : [{ key: '', value: '' }]
}

const submit = async () => {
  try {
    await validateCurrentStep()
  } catch (error) {
    message.warning(error.message || '请完成必填项')
    return
  }

  const payload = {
    name: form.name.trim(),
    listen_port: Number(form.listen_port),
    domains: form.domains.map((item) => item.trim()).filter(Boolean),
    upstream_servers: form.upstream_servers.map((item) => ({
      host: item.host.trim(),
      port: Number(item.port),
      weight: Number(item.weight || 1)
    })),
    ssl_enabled: form.ssl_enabled,
    force_https: form.ssl_enabled ? form.force_https : false,
    certificate_id: form.ssl_enabled ? form.certificate_id : null,
    protection_mode: form.protection_mode,
    ai_enabled: Boolean(form.ai_enabled),
    ai_mode: form.ai_enabled ? aiMode.value : 'assist',
    custom_headers: customHeaders.value.filter(h => h.key && h.value),
    bot_protection_enabled: botProtectionEnabled.value,
    auth_challenge_enabled: challengeEnabled.value,
    auth_challenge_password: challengeEnabled.value ? challengePassword.value : null,
    request_timeout_seconds: Number(form.request_timeout_seconds),
    read_timeout_seconds: Number(form.read_timeout_seconds),
    write_timeout_seconds: Number(form.write_timeout_seconds),
    max_request_body_size: Number(form.max_request_body_size),
    description: form.description || ''
  }

  submitting.value = true
  try {
    if (isEdit.value) {
      await updateSite(route.params.id, payload)
      message.success('站点更新成功')
    } else {
      await createSite(payload)
      message.success('站点创建成功')
    }
    router.replace('/sites')
  } finally {
    submitting.value = false
  }
}

const goBack = () => router.back()

onMounted(async () => {
  await Promise.all([loadCertificates(), loadDetail()])
})
</script>
