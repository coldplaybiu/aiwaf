<!-- 文件路径: frontend/src/components/StatCard.vue -->
<template>
  <a-card class="stat-card" :bordered="false">
    <div class="stat-head">
      <div class="icon-wrap">
        <slot name="icon" />
      </div>
      <div v-if="trend !== null" :class="['trend', trend >= 0 ? 'up' : 'down']">
        {{ trend >= 0 ? '↑' : '↓' }} {{ Math.abs(trend) }}%
      </div>
    </div>
    <div class="stat-value">{{ value }}</div>
    <div class="stat-title">{{ title }}</div>
  </a-card>
</template>

<script setup>
defineProps({
  title: {
    type: String,
    required: true
  },
  value: {
    type: [String, Number],
    required: true
  },
  trend: {
    type: Number,
    default: null
  }
})
</script>

<style scoped>
.stat-card {
  border-radius: 12px;
}

.stat-head {
  display: flex;
  justify-content: space-between;
}

.icon-wrap {
  font-size: 20px;
}

.stat-value {
  margin-top: 12px;
  font-size: 30px;
  font-weight: 600;
}

.stat-title {
  color: #6b7280;
  margin-top: 4px;
}

.trend {
  font-size: 13px;
}

.up {
  color: #52c41a;
}

.down {
  color: #f5222d;
}
</style>
