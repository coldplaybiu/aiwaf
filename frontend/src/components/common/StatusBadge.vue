<!-- 文件路径: frontend/src/components/StatusBadge.vue -->
<template>
  <a-badge :status="badgeStatus" :text="text" />
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  status: {
    type: String,
    default: 'active'
  },
  text: {
    type: String,
    default: ''
  }
})

const statusMap = {
  online: 'success',
  offline: 'error',
  busy: 'warning',
  active: 'success',
  disabled: 'default'
}

const badgeStatus = computed(() => statusMap[props.status] || 'default')
</script>
