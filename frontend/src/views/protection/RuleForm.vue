<!-- 文件路径: frontend/src/views/protection/RuleForm.vue -->
<template>
  <div>
    <PageHeader :title="isEdit ? '编辑规则' : '添加规则'" />
    <a-card>
      <a-form layout="vertical">
        <a-form-item label="规则编码" required v-if="!isEdit">
          <a-input v-model:value="form.rule_code" placeholder="如 R12001" />
        </a-form-item>
        <a-form-item label="规则名称" required>
          <a-input v-model:value="form.name" />
        </a-form-item>
        <a-form-item label="描述">
          <a-input v-model:value="form.description" />
        </a-form-item>
        <a-form-item label="检测位置" required>
          <a-checkbox-group v-model:value="form.detection_target" :options="targetOptions" />
        </a-form-item>
        <a-form-item label="匹配类型" required>
          <a-select v-model:value="form.match_type">
            <a-select-option value="regex">regex</a-select-option>
            <a-select-option value="contains">contains</a-select-option>
            <a-select-option value="equals">equals</a-select-option>
            <a-select-option value="starts_with">starts_with</a-select-option>
          </a-select>
        </a-form-item>
        <a-form-item label="匹配模式/正则表达式" required>
          <a-textarea v-model:value="form.pattern" :rows="4" style="font-family: Consolas, monospace; font-size: 14px" />
        </a-form-item>
        <a-form-item label="动作" required>
          <a-radio-group v-model:value="form.action">
            <a-radio value="block">拦截 block</a-radio>
            <a-radio value="allow">放行 allow</a-radio>
            <a-radio value="log">仅记录 log</a-radio>
            <a-radio value="captcha">人机验证 captcha</a-radio>
          </a-radio-group>
        </a-form-item>
        <a-form-item label="严重等级" required>
          <a-select v-model:value="form.severity">
            <a-select-option value="critical">critical</a-select-option>
            <a-select-option value="high">high</a-select-option>
            <a-select-option value="medium">medium</a-select-option>
            <a-select-option value="low">low</a-select-option>
            <a-select-option value="info">info</a-select-option>
          </a-select>
        </a-form-item>
        <a-form-item label="优先级" required>
          <a-input-number v-model:value="form.priority" :min="1" :max="10000" style="width: 180px" />
        </a-form-item>
        <a-form-item label="标签（逗号分隔）">
          <a-input v-model:value="tagsInput" placeholder="例如 sqli,owasp-a03" />
        </a-form-item>
        <a-form-item>
          <a-space>
            <a-button type="primary" :loading="submitting" @click="submit">保存</a-button>
            <a-button @click="goBack">取消</a-button>
          </a-space>
        </a-form-item>
      </a-form>
    </a-card>
  </div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { message } from 'ant-design-vue'
import { useRoute, useRouter } from 'vue-router'
import PageHeader from '../../components/common/PageHeader.vue'
import { createRule, getRuleDetail, updateRule } from '../../api/protection/rules'

const route = useRoute()
const router = useRouter()
const submitting = ref(false)

const isEdit = computed(() => Boolean(route.params.id))

const targetOptions = [
  { label: 'url_path', value: 'url_path' },
  { label: 'url_params', value: 'url_params' },
  { label: 'headers', value: 'headers' },
  { label: 'body', value: 'body' },
  { label: 'cookie', value: 'cookie' },
  { label: 'all', value: 'all' }
]

const form = reactive({
  rule_code: '',
  name: '',
  description: '',
  detection_target: ['url_params', 'body'],
  match_type: 'regex',
  pattern: '',
  action: 'block',
  severity: 'medium',
  priority: 100,
  enabled: true
})

const tagsInput = ref('')

const loadDetail = async () => {
  if (!isEdit.value) return
  const res = await getRuleDetail(route.params.id)
  Object.assign(form, {
    name: res.data.name,
    description: res.data.description || '',
    detection_target: res.data.detection_target || ['all'],
    match_type: res.data.match_type,
    pattern: res.data.pattern,
    action: res.data.action,
    severity: res.data.severity,
    priority: res.data.priority,
    enabled: res.data.enabled
  })
  tagsInput.value = (res.data.tags || []).join(',')
}

const submit = async () => {
  if (!form.name || !form.pattern || !form.detection_target?.length) {
    message.warning('请完整填写必填项')
    return
  }
  if (!isEdit.value && !form.rule_code) {
    message.warning('请填写规则编码')
    return
  }

  const payload = {
    ...form,
    tags: tagsInput.value
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean)
  }

  submitting.value = true
  try {
    if (isEdit.value) {
      await updateRule(route.params.id, payload)
      message.success('规则更新成功')
    } else {
      await createRule(payload)
      message.success('规则创建成功')
    }
    router.replace('/rules')
  } finally {
    submitting.value = false
  }
}

const goBack = () => router.back()

loadDetail()
</script>
