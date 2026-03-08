<!-- 文件路径: frontend/src/components/BarChart.vue -->
<template>
  <v-chart class="chart" :option="option" autoresize />
</template>

<script setup>
import { computed } from 'vue'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { BarChart as Bar } from 'echarts/charts'
import { GridComponent, TooltipComponent, TitleComponent } from 'echarts/components'
import VChart from 'vue-echarts'

use([CanvasRenderer, Bar, GridComponent, TooltipComponent, TitleComponent])

const props = defineProps({
  title: { type: String, default: '' },
  xData: { type: Array, default: () => [] },
  yData: { type: Array, default: () => [] }
})

const option = computed(() => ({
  title: { text: props.title, left: 'center', textStyle: { fontSize: 14 } },
  tooltip: { trigger: 'axis' },
  grid: { left: 70, right: 20, top: 50, bottom: 20 },
  xAxis: { type: 'value' },
  yAxis: { type: 'category', data: props.xData },
  series: [{ type: 'bar', data: props.yData, itemStyle: { color: '#1677ff' } }]
}))
</script>

<style scoped>
.chart {
  width: 100%;
  height: 360px;
}
</style>
