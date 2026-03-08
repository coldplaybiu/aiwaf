<template>
  <div class="page-container">
    <PageHeader title="AI配置" description="配置AI分析模式、决策策略与缓存参数" />

    <a-space direction="vertical" style="width: 100%" size="middle">
      <a-card title="AI分析模式">
        <a-radio-group v-model:value="form.analysis_mode" :options="analysisModeOptions" />
      </a-card>

      <a-card title="模型工作模式">
        <a-radio-group v-model:value="form.model_work_mode" :options="workModeOptions" />
      </a-card>

      <a-card v-if="form.model_work_mode === 'multi'" title="多模型决策策略">
        <a-radio-group v-model:value="form.decision_strategy" :options="decisionOptions" />
      </a-card>

      <a-card title="置信度阈值">
        <a-row :gutter="16" align="middle">
          <a-col :span="20"><a-slider v-model:value="form.confidence_threshold" :min="0" :max="1" :step="0.05" /></a-col>
          <a-col :span="4">{{ form.confidence_threshold.toFixed(2) }}</a-col>
        </a-row>
        <div class="hint">AI判定恶意且置信度≥阈值才执行拦截，否则仅记录日志。</div>
      </a-card>

      <a-card title="缓存配置">
        <a-row :gutter="16" align="middle">
          <a-col :span="8">
            <a-form-item label="缓存开关"><a-switch v-model:checked="form.cache_enabled" /></a-form-item>
          </a-col>
          <a-col :span="8">
            <a-form-item label="缓存TTL(秒)"><a-input-number v-model:value="form.cache_ttl" :min="1" :max="86400" style="width: 100%" /></a-form-item>
          </a-col>
          <a-col :span="8">
            <a-statistic title="当前缓存命中率" :value="cacheHitRate" suffix="%" />
          </a-col>
        </a-row>
      </a-card>

      <a-card title="健康检查">
        <a-form-item label="健康检查间隔(秒)">
          <a-input-number v-model:value="form.health_check_interval" :min="5" :max="3600" style="width: 300px" />
        </a-form-item>
      </a-card>

      <a-space>
        <a-button type="primary" :loading="submitting" @click="saveConfig">保存配置</a-button>
        <a-button @click="resetDefault">重置为默认</a-button>
      </a-space>
    </a-space>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { message } from 'ant-design-vue'
import PageHeader from '../../components/common/PageHeader.vue'
import { getAIConfig, updateAIConfig } from '../../api/ai/aiConfig'

const submitting = ref(false)
const cacheHitRate = ref(0)

const form = reactive({
  analysis_mode: 'assist',
  model_work_mode: 'single',
  decision_strategy: 'confidence',
  confidence_threshold: 0.7,
  cache_enabled: true,
  cache_ttl: 300,
  health_check_interval: 30
})

const analysisModeOptions = [
  { label: '🚫 关闭模式 — 不使用AI分析，仅传统规则引擎工作', value: 'off' },
  { label: '🤝 辅助模式（推荐）— 仅规则引擎判定可疑时调用AI', value: 'assist' },
  { label: '🔍 全量模式 — 所有请求都经过AI分析', value: 'full' }
]

const workModeOptions = [
  { label: '1️⃣ 单模型模式 — 只使用优先级最高模型', value: 'single' },
  { label: '🔄 主备模式 — 主模型异常时自动切换', value: 'fallback' },
  { label: '⚡ 多路分流模式 — 不同请求分流到不同模型，提升吞吐', value: 'load_balance' },
  { label: '👥 多模型协同模式 — 同一请求同时调用多个模型交叉验证', value: 'multi' }
]

const decisionOptions = [
  { label: '🗳️ 投票制 — 多数模型判定恶意则拦截', value: 'strict' },
  { label: '📊 最高置信度 — 取置信度最高结果', value: 'confidence' },
  { label: '⚖️ 加权平均 — 按模型优先级加权', value: 'weighted_avg' }
]

const loadConfig = async () => {
  const res = await getAIConfig()
  Object.assign(form, {
    analysis_mode: res.data?.analysis_mode || 'assist',
    model_work_mode: res.data?.model_work_mode || 'single',
    decision_strategy: res.data?.decision_strategy || 'confidence',
    confidence_threshold: Number(res.data?.confidence_threshold ?? 0.7),
    cache_enabled: Boolean(res.data?.cache_enabled),
    cache_ttl: Number(res.data?.cache_ttl ?? 300),
    health_check_interval: Number(res.data?.health_check_interval ?? 30)
  })
  cacheHitRate.value = Number(res.data?.cache_hit_rate ?? 0)
}

const saveConfig = async () => {
  submitting.value = true
  try {
    await updateAIConfig({ ...form })
    message.success('AI配置已保存并实时生效')
  } finally {
    submitting.value = false
  }
}

const resetDefault = async () => {
  Object.assign(form, {
    analysis_mode: 'assist',
    model_work_mode: 'single',
    decision_strategy: 'confidence',
    confidence_threshold: 0.7,
    cache_enabled: true,
    cache_ttl: 300,
    health_check_interval: 30
  })
  await saveConfig()
}

onMounted(loadConfig)
</script>

<style scoped>
.hint {
  color: #6b7280;
  font-size: 13px;
}
</style>
