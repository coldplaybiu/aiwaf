<!-- 文件路径: frontend/src/views/protection/AttackDetail.vue -->
<template>
  <div>
    <PageHeader title="攻击事件详情" description="查看完整HTTP请求和检测结果" />

    <a-card class="mb-12" title="基本信息">
      <a-descriptions :column="3" bordered>
        <a-descriptions-item label="时间">{{ formatTime(detail.created_at) }}</a-descriptions-item>
        <a-descriptions-item label="源IP">{{ detail.source_ip }}</a-descriptions-item>
        <a-descriptions-item label="站点ID">{{ detail.site_id || '-' }}</a-descriptions-item>
        <a-descriptions-item label="攻击类型">{{ detail.attack_type || '-' }}</a-descriptions-item>
        <a-descriptions-item label="动作">{{ detail.action }}</a-descriptions-item>
        <a-descriptions-item label="响应码">{{ detail.status_code || '-' }}</a-descriptions-item>
      </a-descriptions>
    </a-card>

    <a-row :gutter="16">
      <a-col :span="12">
        <a-card title="完整HTTP请求" class="mb-12">
          <div class="mb-12"><strong>{{ detail.method }}</strong> {{ detail.path }}{{ detail.query_string ? '?' + detail.query_string : '' }}</div>
          <JsonViewer :value="detail.headers || {}" />
          <a-divider />
          <a-typography-paragraph>{{ detail.request_body || '-' }}</a-typography-paragraph>
        </a-card>
      </a-col>

      <a-col :span="12">
        <a-card title="规则引擎检测结果" class="mb-12">
          <template v-if="detail.rule_info">
            <p>命中规则：{{ detail.rule_info.rule_code }} - {{ detail.rule_info.rule_name }}</p>
            <p>匹配内容：<a-typography-text code>{{ detail.rule_info.matched_content }}</a-typography-text></p>
          </template>
          <a-empty v-else description="无规则命中信息" />
        </a-card>

        <a-card title="AI分析结果" class="mb-12">
          <template v-if="detail.ai_result">
            <p>模型：{{ detail.ai_result.model_name || '-' }}</p>
            <p>置信度：<a-progress :percent="Math.round((detail.ai_result.confidence || 0) * 100)" /></p>
            <p>攻击类型：{{ detail.ai_result.threat_type || '-' }}</p>
            <p>分析理由：{{ detail.ai_result.reason || '-' }}</p>
          </template>
          <a-empty v-else description="未经过AI检测" />
        </a-card>
      </a-col>
    </a-row>

    <a-space>
      <a-button @click="toggleFP">{{ detail.is_false_positive ? '取消误报' : '标记误报' }}</a-button>
      <a-button danger @click="addToBlacklist">加入黑名单</a-button>
      <a-button @click="addToWhitelist">加入白名单</a-button>
    </a-space>
  </div>
</template>

<script setup>
import dayjs from 'dayjs'
import { reactive } from 'vue'
import { message } from 'ant-design-vue'
import { useRoute } from 'vue-router'
import JsonViewer from '../../components/common/JsonViewer.vue'
import PageHeader from '../../components/common/PageHeader.vue'
import { addIPBlacklist, addIPWhitelist } from '../../api/protection/ipLists'
import { getAttackLogDetail, markFalsePositive } from '../../api/monitoring/attackLogs'

const route = useRoute()
const detail = reactive({})

const formatTime = (v) => (v ? dayjs(v).format('YYYY-MM-DD HH:mm:ss') : '-')

const loadDetail = async () => {
  const res = await getAttackLogDetail(route.params.id)
  Object.assign(detail, res.data || {})
}

const toggleFP = async () => {
  await markFalsePositive(detail.id, !detail.is_false_positive)
  message.success('操作成功')
  loadDetail()
}

const addToBlacklist = async () => {
  await addIPBlacklist({ ip_address: detail.source_ip, reason: '攻击事件详情页操作' })
  message.success('已加入黑名单')
}

const addToWhitelist = async () => {
  await addIPWhitelist({ ip_address: detail.source_ip, remark: '攻击事件详情页操作' })
  message.success('已加入白名单')
}

loadDetail()
</script>
