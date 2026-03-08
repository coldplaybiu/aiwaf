<template>
  <div ref="chartRef" :style="{ width: '100%', height: height + 'px' }"></div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import chinaGeoJson from '../../assets/china.json'

const props = defineProps({
  data: {
    type: Array,
    default: () => []
  },
  myLocation: {
    type: Object,
    default: null
  },
  height: {
    type: Number,
    default: 500
  }
})

const chartRef = ref(null)
let chart = null

// 省份名称后缀映射表: 短名称 -> GeoJSON 中的全名
const PROVINCE_SUFFIX_MAP = {
  '北京': '北京市', '天津': '天津市', '上海': '上海市', '重庆': '重庆市',
  '河北': '河北省', '山西': '山西省', '辽宁': '辽宁省', '吉林': '吉林省',
  '黑龙江': '黑龙江省', '江苏': '江苏省', '浙江': '浙江省', '安徽': '安徽省',
  '福建': '福建省', '江西': '江西省', '山东': '山东省', '河南': '河南省',
  '湖北': '湖北省', '湖南': '湖南省', '广东': '广东省', '海南': '海南省',
  '四川': '四川省', '贵州': '贵州省', '云南': '云南省', '陕西': '陕西省',
  '甘肃': '甘肃省', '青海': '青海省', '台湾': '台湾省',
  '内蒙古': '内蒙古自治区', '广西': '广西壮族自治区',
  '西藏': '西藏自治区', '宁夏': '宁夏回族自治区',
  '新疆': '新疆维吾尔自治区',
  '香港': '香港特别行政区', '澳门': '澳门特别行政区'
}

// 反向映射: 全名 -> 短名
const FULL_TO_SHORT = {}
for (const [short, full] of Object.entries(PROVINCE_SUFFIX_MAP)) {
  FULL_TO_SHORT[full] = short
}

// 将后端返回的短名称转为 GeoJSON 中的全名
const toFullName = (name) => PROVINCE_SUFFIX_MAP[name] || name

const renderChart = () => {
  if (!chartRef.value) return
  if (!chart) {
    chart = echarts.init(chartRef.value)
  }

  // 将数据映射为 GeoJSON 全名
  const mapData = (props.data || []).map(item => ({
    name: toFullName(item.name),
    value: item.value
  }))

  const maxVal = Math.max(10, ...mapData.map(d => d.value || 0))

  // 找出 top5 省份用于 effectScatter 涟漪效果
  const provinceCoords = {}
  if (chinaGeoJson && chinaGeoJson.features) {
    chinaGeoJson.features.forEach(f => {
      const name = f.properties.name
      const cp = f.properties.center || f.properties.cp
      if (cp) {
        provinceCoords[name] = cp
      }
    })
  }

  const topProvinces = mapData
    .filter(d => d.value > 0 && provinceCoords[d.name])
    .sort((a, b) => b.value - a.value)
    .slice(0, 8)
    .map(d => ({
      name: d.name,
      value: [...provinceCoords[d.name], d.value]
    }))

  const series = [
    {
      type: 'map',
      map: 'china',
      roam: true,
      zoom: 1.2,
      label: {
        show: false
      },
      emphasis: {
        label: { show: true, fontSize: 12 },
        itemStyle: { areaColor: '#3b82f6' }
      },
      itemStyle: {
        areaColor: '#e2e8f0',
        borderColor: '#94a3b8',
        borderWidth: 0.5
      },
      data: mapData
    },
    {
      type: 'effectScatter',
      coordinateSystem: 'geo',
      geoIndex: 0,
      symbolSize: (val) => Math.max(8, Math.min(30, (val[2] / maxVal) * 30)),
      rippleEffect: {
        brushType: 'stroke',
        scale: 4
      },
      itemStyle: {
        color: '#ef4444',
        shadowBlur: 10,
        shadowColor: '#ef4444'
      },
      data: topProvinces
    }
  ]

  // 管理员位置标记
  if (props.myLocation && props.myLocation.lng && props.myLocation.lat) {
    series.push({
      type: 'effectScatter',
      coordinateSystem: 'geo',
      geoIndex: 0,
      symbol: 'pin',
      symbolSize: 24,
      rippleEffect: {
        brushType: 'stroke',
        scale: 6
      },
      itemStyle: {
        color: '#22c55e',
        shadowBlur: 10,
        shadowColor: '#22c55e'
      },
      label: {
        show: true,
        formatter: () => '我的位置',
        position: 'top',
        fontSize: 12,
        color: '#22c55e',
        fontWeight: 'bold'
      },
      data: [{
        name: props.myLocation.province || '我的位置',
        value: [props.myLocation.lng, props.myLocation.lat, 1]
      }]
    })
  }

  chart.setOption({
    tooltip: {
      trigger: 'item',
      formatter: (params) => {
        if (params.seriesType === 'effectScatter') {
          const shortName = FULL_TO_SHORT[params.name] || params.name
          if (params.data && params.data.value && params.data.value[2] !== undefined) {
            return `${shortName}<br/>攻击次数: ${params.data.value[2]}`
          }
          return shortName
        }
        const shortName = FULL_TO_SHORT[params.name] || params.name
        return `${shortName}<br/>攻击次数: ${params.value || 0}`
      }
    },
    visualMap: {
      min: 0,
      max: maxVal,
      left: 20,
      bottom: 20,
      text: ['高', '低'],
      calculable: true,
      inRange: {
        color: ['#e2e8f0', '#fbbf24', '#f97316', '#ef4444', '#991b1b']
      },
      seriesIndex: 0
    },
    series
  }, true)
}

const onResize = () => {
  if (chart) chart.resize()
}

watch(
  () => [props.data, props.myLocation],
  () => renderChart(),
  { deep: true }
)

onMounted(() => {
  echarts.registerMap('china', chinaGeoJson)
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
