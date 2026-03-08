<!-- 文件路径: frontend/src/components/ConfirmDialog.vue -->
<template>
  <a-modal
    :open="open"
    :title="title"
    :ok-text="okText"
    :cancel-text="cancelText"
    :confirm-loading="confirmLoading"
    @ok="$emit('confirm')"
    @cancel="$emit('update:open', false)"
  >
    <div>{{ content }}</div>
    <slot />
  </a-modal>
</template>

<script setup>
defineProps({
  open: {
    type: Boolean,
    default: false
  },
  title: {
    type: String,
    default: '确认操作'
  },
  content: {
    type: String,
    default: '请确认是否继续执行该操作？'
  },
  okText: {
    type: String,
    default: '确认'
  },
  cancelText: {
    type: String,
    default: '取消'
  },
  confirmLoading: {
    type: Boolean,
    default: false
  }
})

defineEmits(['update:open', 'confirm'])
</script>
