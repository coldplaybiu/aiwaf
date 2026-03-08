<!-- 文件路径: frontend/src/components/TrendChart.vue -->
<template>
  <v-chart class="chart" :option="option" autoresize />
</template>

<script setup>
import { computed } from 'vue'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart } from 'echarts/charts'
import { GridComponent, LegendComponent, TooltipComponent, DataZoomComponent } from 'echarts/components'
import VChart from 'vue-echarts'

use([CanvasRenderer, LineChart, GridComponent, LegendComponent, TooltipComponent, DataZoomComponent])

const props = defineProps({
  title: { type: String, default: '' },
  xData: { type: Array, default: () => [] },
  series: { type: Array, default: () => [] }
})

const option = computed(() => ({
  title: { text: props.title, left: 'center', textStyle: { fontSize: 14 } },
  tooltip: { trigger: 'axis' },
  legend: { top: 26 },
  grid: { left: 40, right: 20, top: 60, bottom: 70 },
  dataZoom: [{ type: 'inside' }, { type: 'slider' }],
  xAxis: { type: 'category', data: props.xData },
  yAxis: { type: 'value' },
  series: props.series.map((item, idx) => ({
    type: 'line',
    name: item.name,
    data: item.data,
    smooth: true,
    areaStyle: { opacity: 0.08 },
    lineStyle: { width: 2 },
    color: idx === 0 ? '#1677ff' : '#f5222d'
  }))
}))
</script>

<style scoped>
.chart {
  width: 100%;
  height: 320px;
}
</style>
