<template>
  <div class="page-container">
    <PageHeader title="人机验证" description="配置 JS Challenge / CAPTCHA 验证策略" />

    <a-space direction="vertical" style="width: 100%" size="middle">
      <a-card title="验证方式选择">
        <a-radio-group v-model:value="form.challenge_type" :options="challengeOptions" />
      </a-card>

      <a-card title="验证Token有效期">
        <a-form-item label="Token有效期（分钟）">
          <a-input-number v-model:value="tokenTtlMinutes" :min="1" :max="1440" style="width: 240px" />
        </a-form-item>
        <div class="hint">验证通过后，在此时间内不再重复验证。</div>
      </a-card>

      <a-card v-if="form.challenge_type === 'js_challenge'" title="JS Challenge难度">
        <a-row :gutter="16" align="middle">
          <a-col :span="20"><a-slider v-model:value="form.js_challenge_difficulty" :min="1" :max="5" :step="1" /></a-col>
          <a-col :span="4">{{ form.js_challenge_difficulty }}</a-col>
        </a-row>
        <div class="hint">1=最简单（约0.5秒），5=最难（约5秒）。</div>
      </a-card>

      <a-space>
        <a-button type="primary" :loading="saving" @click="saveConfig">保存配置</a-button>
      </a-space>
    </a-space>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { message } from 'ant-design-vue'
import PageHeader from '../../components/common/PageHeader.vue'
import { getBotProtectionConfig, updateBotProtectionConfig } from '../../api/protection/botProtection'

const saving = ref(false)

const form = reactive({
  challenge_type: 'js_challenge',
  token_ttl: 1800,
  js_challenge_difficulty: 3
})

const challengeOptions = [
  { label: '🧠 JS Challenge（推荐，对用户无感知）', value: 'js_challenge' },
  { label: '🖼️ 验证码（CAPTCHA）', value: 'captcha' }
]

const tokenTtlMinutes = computed({
  get: () => Math.max(1, Math.round((form.token_ttl || 1800) / 60)),
  set: (v) => {
    form.token_ttl = Number(v || 30) * 60
  }
})

const loadConfig = async () => {
  const res = await getBotProtectionConfig()
  Object.assign(form, {
    challenge_type: res.data?.challenge_type || 'js_challenge',
    token_ttl: Number(res.data?.token_ttl ?? 1800),
    js_challenge_difficulty: Number(res.data?.js_challenge_difficulty ?? 3)
  })
}

const saveConfig = async () => {
  saving.value = true
  try {
    await updateBotProtectionConfig({
      challenge_type: form.challenge_type,
      token_ttl: Number(form.token_ttl),
      js_challenge_difficulty: Number(form.js_challenge_difficulty)
    })
    message.success('人机验证配置保存成功')
  } finally {
    saving.value = false
  }
}

onMounted(loadConfig)
</script>

<style scoped>
.hint {
  color: #6b7280;
  font-size: 13px;
}
</style>
