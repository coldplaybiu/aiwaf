<!-- 文件路径: frontend/src/components/SeverityTag.vue -->
<template>
  <a-tag :color="tagColor">{{ levelText }}</a-tag>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  level: {
    type: String,
    default: 'info'
  }
})

const map = {
  critical: { color: 'red', text: '严重' },
  high: { color: 'orange', text: '高' },
  medium: { color: 'gold', text: '中' },
  low: { color: 'blue', text: '低' },
  info: { color: 'default', text: '信息' }
}

const tagColor = computed(() => map[props.level]?.color || 'default')
const levelText = computed(() => map[props.level]?.text || '信息')
</script>
