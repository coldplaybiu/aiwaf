<!-- 文件路径: frontend/src/views/protection/RuleTest.vue -->
<template>
  <div>
    <PageHeader title="规则测试" description="模拟请求并查看命中规则" />
    <a-row :gutter="16">
      <a-col :span="12">
        <a-card title="请求输入">
          <a-form layout="vertical">
            <a-form-item label="请求方法">
              <a-select v-model:value="form.method">
                <a-select-option value="GET">GET</a-select-option>
                <a-select-option value="POST">POST</a-select-option>
                <a-select-option value="PUT">PUT</a-select-option>
                <a-select-option value="DELETE">DELETE</a-select-option>
                <a-select-option value="PATCH">PATCH</a-select-option>
              </a-select>
            </a-form-item>
            <a-form-item label="URL">
              <a-input v-model:value="form.url" placeholder="https://example.com/search?q=1" />
            </a-form-item>
            <a-form-item label="请求头（每行 key:value）">
              <a-textarea v-model:value="headerText" :rows="6" />
            </a-form-item>
            <a-form-item label="请求体">
              <a-textarea v-model:value="form.body" :rows="8" />
            </a-form-item>
            <a-button type="primary" :loading="testing" @click="runTest">开始测试</a-button>
          </a-form>
        </a-card>
      </a-col>

      <a-col :span="12">
        <a-card title="测试结果">
          <template v-if="result.hit_rules.length === 0">
            <a-empty description="所有规则未命中，请求安全" />
          </template>
          <template v-else>
            <a-list :data-source="result.hit_rules" bordered>
              <template #renderItem="{ item }">
                <a-list-item>
                  <a-space direction="vertical" style="width: 100%">
                    <a-space>
                      <a-tag color="blue">{{ item.rule_code }}</a-tag>
                      <span>{{ item.name }}</span>
                      <SeverityTag :level="item.severity" />
                    </a-space>
                    <div>命中内容：<a-typography-text code>{{ item.matched_content }}</a-typography-text></div>
                  </a-space>
                </a-list-item>
              </template>
            </a-list>
          </template>
        </a-card>
      </a-col>
    </a-row>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { message } from 'ant-design-vue'
import PageHeader from '../../components/common/PageHeader.vue'
import SeverityTag from '../../components/common/SeverityTag.vue'
import { testRules } from '../../api/protection/rules'

const testing = ref(false)
const headerText = ref('User-Agent: Mozilla/5.0')
const result = reactive({ hit_rules: [], is_safe: true })

const form = reactive({
  method: 'GET',
  url: 'https://example.com/?id=1',
  body: ''
})

const parseHeaders = () => {
  const headers = {}
  headerText.value
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
    .forEach((line) => {
      const idx = line.indexOf(':')
      if (idx > 0) {
        const key = line.slice(0, idx).trim()
        const value = line.slice(idx + 1).trim()
        headers[key] = value
      }
    })
  return headers
}

const runTest = async () => {
  if (!form.url) {
    message.warning('请输入URL')
    return
  }
  testing.value = true
  try {
    const res = await testRules({
      method: form.method,
      url: form.url,
      headers: parseHeaders(),
      body: form.body
    })
    result.hit_rules = res.data.hit_rules || []
    result.is_safe = res.data.is_safe
  } finally {
    testing.value = false
  }
}
</script>
