<!-- 文件路径: frontend/src/components/JsonViewer.vue -->
<template>
  <div class="json-viewer">
    <div class="toolbar">
      <a-button size="small" @click="expanded = !expanded">{{ expanded ? '折叠' : '展开' }}</a-button>
    </div>
    <pre v-if="expanded" class="json-content" v-html="highlighted"></pre>
    <pre v-else class="json-content">{{ collapsedText }}</pre>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'

const props = defineProps({
  value: {
    type: [Object, Array, String, Number, Boolean],
    default: () => ({})
  }
})

const expanded = ref(true)

const prettyText = computed(() => {
  try {
    return JSON.stringify(props.value, null, 2)
  } catch {
    return String(props.value)
  }
})

const collapsedText = computed(() => {
  const source = prettyText.value.replace(/\n/g, ' ')
  return source.length > 120 ? `${source.slice(0, 120)}...` : source
})

const highlighted = computed(() => {
  const escaped = prettyText.value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
  return escaped
    .replace(/("(\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*")\s*:/g, '<span class="key">$1</span>:')
    .replace(/:\s*("(\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*")/g, ': <span class="string">$1</span>')
    .replace(/\b(true|false)\b/g, '<span class="boolean">$1</span>')
    .replace(/\b(null)\b/g, '<span class="null">$1</span>')
    .replace(/\b(-?\d+(?:\.\d+)?)\b/g, '<span class="number">$1</span>')
})
</script>

<style scoped>
.json-viewer {
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  overflow: hidden;
}

.toolbar {
  padding: 8px;
  background: #f9fafb;
  border-bottom: 1px solid #e5e7eb;
}

.json-content {
  margin: 0;
  padding: 12px;
  max-height: 420px;
  overflow: auto;
  background: #111827;
  color: #e5e7eb;
  font-size: 13px;
}

:deep(.key) {
  color: #93c5fd;
}

:deep(.string) {
  color: #86efac;
}

:deep(.number) {
  color: #fca5a5;
}

:deep(.boolean) {
  color: #fcd34d;
}

:deep(.null) {
  color: #d1d5db;
}
</style>
