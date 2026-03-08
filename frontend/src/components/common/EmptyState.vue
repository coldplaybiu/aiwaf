<!-- 文件路径: frontend/src/components/EmptyState.vue -->
<template>
  <div class="empty-state">
    <InboxOutlined class="empty-icon" />
    <p class="empty-text">{{ text }}</p>
    <div v-if="$slots.action" class="empty-action">
      <slot name="action" />
    </div>
  </div>
</template>

<script setup>
import { InboxOutlined } from '@ant-design/icons-vue'

defineProps({
  text: {
    type: String,
    default: '暂无数据'
  }
})
</script>

<style scoped>
.empty-state {
  text-align: center;
  padding: 48px 0;
  color: #6b7280;
}

.empty-icon {
  font-size: 40px;
  color: #9ca3af;
}

.empty-text {
  margin-top: 12px;
}

.empty-action {
  margin-top: 12px;
}
</style>
