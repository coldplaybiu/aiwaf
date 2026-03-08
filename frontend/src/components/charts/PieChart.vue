<!-- 文件路径: frontend/src/components/PieChart.vue -->
<template>
  <v-chart class="chart" :option="option" autoresize />
</template>

<script setup>
import { computed } from 'vue'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { PieChart as Pie } from 'echarts/charts'
import { LegendComponent, TooltipComponent, TitleComponent } from 'echarts/components'
import VChart from 'vue-echarts'

use([CanvasRenderer, Pie, LegendComponent, TooltipComponent, TitleComponent])

const props = defineProps({
  title: { type: String, default: '' },
  data: { type: Array, default: () => [] }
})

const option = computed(() => ({
  title: { text: props.title, left: 'center', textStyle: { fontSize: 14 } },
  tooltip: { trigger: 'item' },
  legend: { bottom: 0 },
  series: [
    {
      type: 'pie',
      radius: ['35%', '70%'],
      center: ['50%', '48%'],
      data: props.data,
      label: { formatter: '{b}: {d}%' }
    }
  ]
}))
</script>

<style scoped>
.chart {
  width: 100%;
  height: 320px;
}
</style>
