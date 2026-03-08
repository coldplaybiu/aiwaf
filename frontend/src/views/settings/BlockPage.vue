<template>
  <div class="page-container">
    <PageHeader title="拦截页面" description="自定义拦截响应HTML模板与状态码" />

    <a-card>
      <a-row :gutter="16">
        <a-col :span="14">
          <div class="editor-title">HTML编辑区（可用变量：{event_id}）</div>
          <a-textarea v-model:value="form.html_content" :rows="24" class="editor" @change="debouncedPreview" />
        </a-col>
        <a-col :span="10">
          <div class="editor-title">实时预览（sandbox iframe）</div>
          <iframe class="preview-frame" sandbox="allow-same-origin" :srcdoc="previewHtml"></iframe>
        </a-col>
      </a-row>

      <a-space class="mt-12" wrap>
        <span>HTTP状态码：</span>
        <a-select v-model:value="form.status_code" style="width: 140px">
          <a-select-option :value="403">403</a-select-option>
          <a-select-option :value="406">406</a-select-option>
          <a-select-option :value="429">429</a-select-option>
          <a-select-option :value="503">503</a-select-option>
        </a-select>
        <a-button type="primary" :loading="saving" @click="onSave">保存</a-button>
        <a-button :loading="saving" @click="onReset">恢复默认</a-button>
        <a-button @click="openFullPreview">全屏预览</a-button>
      </a-space>
    </a-card>

    <a-modal v-model:open="fullPreviewOpen" title="全屏预览" :footer="null" width="90%">
      <iframe class="preview-frame-full" sandbox="allow-same-origin" :srcdoc="previewHtml"></iframe>
    </a-modal>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { message } from 'ant-design-vue'
import PageHeader from '../../components/common/PageHeader.vue'
import { getBlockPageConfig, previewBlockPage, resetBlockPageConfig, updateBlockPageConfig } from '../../api/system/blockPage'

const saving = ref(false)
const previewHtml = ref('')
const fullPreviewOpen = ref(false)
let previewTimer = null

const form = reactive({
  title: '请求已被AI-WAF拦截',
  html_content: '',
  status_code: 403
})

const runPreview = async () => {
  const res = await previewBlockPage({ html_content: form.html_content, event_id: 'preview-event-id' })
  previewHtml.value = res.data?.html || ''
}

const debouncedPreview = () => {
  if (previewTimer) clearTimeout(previewTimer)
  previewTimer = setTimeout(() => {
    runPreview()
  }, 250)
}

const loadData = async () => {
  const res = await getBlockPageConfig()
  Object.assign(form, {
    title: res.data?.title || '请求已被AI-WAF拦截',
    html_content: res.data?.html_content || '',
    status_code: res.data?.status_code || 403
  })
  await runPreview()
}

const onSave = async () => {
  if (!form.html_content.trim()) {
    message.warning('HTML内容不能为空')
    return
  }
  saving.value = true
  try {
    await updateBlockPageConfig({ title: form.title, html_content: form.html_content, status_code: form.status_code })
    message.success('拦截页面保存成功')
    await runPreview()
  } finally {
    saving.value = false
  }
}

const onReset = async () => {
  saving.value = true
  try {
    await resetBlockPageConfig()
    message.success('已恢复默认模板')
    await loadData()
  } finally {
    saving.value = false
  }
}

const openFullPreview = () => {
  fullPreviewOpen.value = true
}

onMounted(loadData)
</script>

<style scoped>
.editor-title {
  margin-bottom: 8px;
  font-weight: 600;
}

.editor {
  font-family: Consolas, 'Courier New', monospace;
}

.preview-frame {
  width: 100%;
  height: 520px;
  border: 1px solid #f0f0f0;
  border-radius: 6px;
  background: #fff;
}

.preview-frame-full {
  width: 100%;
  height: 72vh;
  border: 1px solid #f0f0f0;
}

.mt-12 {
  margin-top: 12px;
}
</style>
