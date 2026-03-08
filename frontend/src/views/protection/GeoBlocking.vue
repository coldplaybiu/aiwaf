<template>
  <div>
    <PageHeader title="地理封禁" description="基于国家/地区维度进行访问控制">
      <template #actions>
        <a-space>
          <a-popconfirm
            :title="overseasBlocked ? '确认关闭海外访问封禁？关闭后所有海外IP将恢复正常访问' : '确认封禁所有海外IP？启用后仅允许中国大陆IP访问'"
            :ok-text="overseasBlocked ? '关闭封禁' : '确认封禁'"
            cancel-text="取消"
            @confirm="toggleBlockOverseas"
          >
            <a-button :type="overseasBlocked ? 'default' : 'primary'" :danger="!overseasBlocked">
              <template #icon>
                <GlobalOutlined />
              </template>
              {{ overseasBlocked ? '已封禁海外访问（点击关闭）' : '一键禁止海外访问' }}
            </a-button>
          </a-popconfirm>
          <a-button type="primary" @click="openCreate">添加规则</a-button>
        </a-space>
      </template>
    </PageHeader>

    <!-- 海外封禁提示 -->
    <a-alert
      v-if="overseasBlocked"
      type="warning"
      show-icon
      closable
      style="margin-bottom: 16px"
      message="海外访问封禁已启用"
      description="当前仅允许中国大陆IP访问，所有海外IP将被拦截。此功能通过全局「仅允许CN」规则实现，如需更精细控制请手动管理规则。"
    />

    <a-card>
      <a-table :loading="loading" :columns="columns" :data-source="rows" row-key="id" :pagination="{ pageSize: 20 }">
        <template #bodyCell="{ column, record }">
          <template v-if="column.key === 'country_name'">
            <a-space>
              <span>{{ flagEmoji(record.country_code) }}</span>
              <span>{{ record.country_name }}</span>
            </a-space>
          </template>

          <template v-if="column.key === 'action'">
            <a-tag :color="actionColor(record.action)">{{ actionText(record.action) }}</a-tag>
          </template>

          <template v-if="column.key === 'site_id'">
            <span>{{ siteName(record.site_id) }}</span>
          </template>

          <template v-if="column.key === 'enabled'">
            <a-switch :checked="record.enabled" @change="(checked) => onToggleStatus(record, checked)" />
          </template>

          <template v-if="column.key === 'actions'">
            <a-space>
              <a-button type="link" size="small" @click="openEdit(record)">编辑</a-button>
              <a-popconfirm title="确认删除该规则吗？" ok-text="删除" cancel-text="取消" @confirm="onDelete(record)">
                <a-button type="link" size="small" danger>删除</a-button>
              </a-popconfirm>
            </a-space>
          </template>
        </template>
      </a-table>
    </a-card>

    <a-modal
      v-model:open="modalOpen"
      :title="editingId ? '编辑地理规则' : '添加地理规则'"
      ok-text="保存"
      cancel-text="取消"
      :confirm-loading="submitting"
      @ok="submit"
    >
      <a-form layout="vertical">
        <a-form-item label="国家/地区" required>
          <a-select
            v-model:value="selectedCountries"
            mode="multiple"
            show-search
            :filter-option="filterCountry"
            :disabled="!!editingId"
            placeholder="可搜索国家名称或代码，支持批量添加"
          >
            <a-select-option
              v-for="item in countryOptions"
              :key="item.country_code"
              :value="item.country_code"
              :disabled="isCountryDisabled(item.country_code)"
            >
              <a-space>
                <span>{{ flagEmoji(item.country_code) }}</span>
                <span>{{ item.country_name }}</span>
                <span style="opacity: 0.6">({{ item.country_code }})</span>
              </a-space>
            </a-select-option>
          </a-select>
        </a-form-item>

        <a-form-item label="动作" required>
          <a-radio-group v-model:value="form.action">
            <a-radio value="block">封禁</a-radio>
            <a-radio value="allow">仅允许</a-radio>
            <a-radio value="log">仅记录</a-radio>
          </a-radio-group>
        </a-form-item>

        <a-form-item label="关联站点">
          <a-select v-model:value="form.site_id" allow-clear placeholder="留空表示全局规则">
            <a-select-option v-for="site in sites" :key="site.id" :value="site.id">{{ site.name }}</a-select-option>
          </a-select>
        </a-form-item>

        <a-form-item label="备注">
          <a-input v-model:value="form.remark" maxlength="255" />
        </a-form-item>

        <a-form-item label="启用状态">
          <a-switch v-model:checked="form.enabled" />
        </a-form-item>
      </a-form>
    </a-modal>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { message } from 'ant-design-vue'
import { GlobalOutlined } from '@ant-design/icons-vue'
import PageHeader from '../../components/common/PageHeader.vue'
import {
  createGeoRule,
  deleteGeoRule,
  getGeoCountries,
  getGeoRules,
  updateGeoRule,
  getBlockOverseasStatus,
  enableBlockOverseas,
  disableBlockOverseas
} from '../../api/protection/geo'
import { getSites } from '../../api/system/sites'

const loading = ref(false)
const submitting = ref(false)
const modalOpen = ref(false)
const editingId = ref(null)
const overseasBlocked = ref(false)

const rows = ref([])
const sites = ref([])
const countries = ref([])
const selectedCountries = ref([])

const form = reactive({
  action: 'block',
  site_id: undefined,
  enabled: true,
  remark: ''
})

const columns = [
  { title: '国家/地区', key: 'country_name', width: 220 },
  { title: '国家代码', dataIndex: 'country_code', key: 'country_code', width: 110 },
  { title: '动作', key: 'action', width: 110 },
  { title: '关联站点', key: 'site_id', width: 140 },
  { title: '启用', key: 'enabled', width: 90 },
  { title: '备注', dataIndex: 'remark', key: 'remark' },
  { title: '操作', key: 'actions', width: 130 }
]

const countryOptions = computed(() => countries.value || [])

const disabledCountrySet = computed(() => {
  const map = {}
  rows.value.forEach((item) => {
    if (!editingId.value) {
      map[`${item.country_code}:${item.action}:${item.site_id ?? 'global'}`] = true
    }
  })
  return map
})

const isCountryDisabled = (countryCode) => {
  if (editingId.value) return false
  const key = `${countryCode}:${form.action}:${form.site_id ?? 'global'}`
  return !!disabledCountrySet.value[key]
}

const filterCountry = (input, option) => {
  const code = String(option?.value || '').toLowerCase()
  const keyword = String(input || '').toLowerCase()
  const country = countries.value.find((item) => item.country_code === option?.value)
  const name = String(country?.country_name || '').toLowerCase()
  return name.includes(keyword) || code.includes(keyword)
}

const actionColor = (action) => ({ block: 'red', allow: 'green', log: 'gold' }[action] || 'default')
const actionText = (action) => ({ block: '封禁', allow: '仅允许', log: '仅记录' }[action] || action)

const siteName = (siteId) => {
  if (!siteId) return '全局'
  return sites.value.find((item) => item.id === siteId)?.name || `站点#${siteId}`
}

const flagEmoji = (countryCode) => {
  const code = String(countryCode || '').toUpperCase()
  if (code.length !== 2) return '🏳️'
  return String.fromCodePoint(...[...code].map((c) => 127397 + c.charCodeAt()))
}

const resetForm = () => {
  editingId.value = null
  selectedCountries.value = []
  Object.assign(form, { action: 'block', site_id: undefined, enabled: true, remark: '' })
}

const loadData = async () => {
  loading.value = true
  try {
    const [ruleRes, siteRes, countryRes, overseasRes] = await Promise.all([
      getGeoRules(),
      getSites(),
      getGeoCountries(),
      getBlockOverseasStatus()
    ])
    rows.value = ruleRes.data?.items || []
    sites.value = siteRes.data?.items || []
    countries.value = countryRes.data?.items || []
    overseasBlocked.value = overseasRes.data?.enabled || false
  } finally {
    loading.value = false
  }
}

const toggleBlockOverseas = async () => {
  try {
    if (overseasBlocked.value) {
      await disableBlockOverseas()
      message.success('海外访问封禁已关闭')
    } else {
      await enableBlockOverseas()
      message.success('海外访问封禁已启用，仅允许中国大陆IP访问')
    }
    await loadData()
  } catch (e) {
    message.error('操作失败: ' + (e?.response?.data?.detail?.message || e.message))
  }
}

const openCreate = () => {
  resetForm()
  modalOpen.value = true
}

const openEdit = (record) => {
  editingId.value = record.id
  selectedCountries.value = [record.country_code]
  Object.assign(form, {
    action: record.action,
    site_id: record.site_id ?? undefined,
    enabled: record.enabled,
    remark: record.remark || ''
  })
  modalOpen.value = true
}

const submit = async () => {
  if (!selectedCountries.value.length) {
    message.warning('请选择至少一个国家/地区')
    return
  }

  submitting.value = true
  try {
    if (editingId.value) {
      const code = selectedCountries.value[0]
      const country = countries.value.find((item) => item.country_code === code)
      await updateGeoRule(editingId.value, {
        country_code: code,
        country_name: country?.country_name || code,
        action: form.action,
        site_id: form.site_id ?? null,
        enabled: form.enabled,
        remark: form.remark || null
      })
      message.success('地理规则更新成功')
    } else {
      for (const code of selectedCountries.value) {
        const country = countries.value.find((item) => item.country_code === code)
        await createGeoRule({
          country_code: code,
          country_name: country?.country_name || code,
          action: form.action,
          site_id: form.site_id ?? null,
          enabled: form.enabled,
          remark: form.remark || null
        })
      }
      message.success('地理规则创建成功')
    }
    modalOpen.value = false
    await loadData()
  } finally {
    submitting.value = false
  }
}

const onDelete = async (record) => {
  await deleteGeoRule(record.id)
  message.success('规则已删除')
  await loadData()
}

const onToggleStatus = async (record, enabled) => {
  await updateGeoRule(record.id, { enabled })
  record.enabled = enabled
  message.success('状态更新成功')
}

onMounted(loadData)
</script>
