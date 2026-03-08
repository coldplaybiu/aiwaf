<template>
  <div ref="chartRef" style="width: 100%; height: 420px"></div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

const props = defineProps({
  data: {
    type: Array,
    default: () => []
  }
})

const emit = defineEmits(['country-click'])
const chartRef = ref(null)
let chart = null

const renderChart = () => {
  if (!chartRef.value) return
  if (!chart) {
    chart = echarts.init(chartRef.value)
    chart.on('click', (params) => {
      emit('country-click', params?.name)
    })
  }

  chart.setOption({
    tooltip: {
      trigger: 'item',
      formatter: (params) => `${params.name}<br/>攻击次数：${params.value || 0}`
    },
    visualMap: {
      min: 0,
      max: Math.max(10, ...props.data.map((item) => item.value || 0)),
      text: ['高', '低'],
      realtime: false,
      calculable: true,
      left: 20,
      bottom: 20
    },
    series: [
      {
        type: 'map',
        map: 'world',
        roam: true,
        emphasis: { label: { show: false } },
        data: props.data
      }
    ]
  })
}

const onResize = () => {
  if (chart) chart.resize()
}

watch(
  () => props.data,
  () => renderChart(),
  { deep: true }
)

onMounted(async () => {
  const world = await import('echarts/map/json/world.json')
  echarts.registerMap('world', world.default || world)
  renderChart()
  window.addEventListener('resize', onResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  if (chart) {
    chart.dispose()
    chart = null
  }
})
</script>
