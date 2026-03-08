<template>
  <div class="page-container">
    <PageHeader title="证书管理" description="上传和维护站点 HTTPS 证书">
      <template #actions>
        <a-button type="primary" @click="openUploadModal">上传证书</a-button>
      </template>
    </PageHeader>

    <a-card>
      <a-table :loading="loading" :columns="columns" :data-source="certificates" row-key="id" :pagination="{ pageSize: 10 }">
        <template #bodyCell="{ column, record }">
          <template v-if="column.key === 'domains'">
            <a-space wrap>
              <a-tag v-for="domain in domainList(record)" :key="domain">{{ domain }}</a-tag>
            </a-space>
          </template>

          <template v-else-if="column.key === 'valid_to'">
            <a-space direction="vertical" size="small">
              <span>{{ formatDate(record.valid_to) }}</span>
              <a-tag :color="expireColor(record.valid_to)">{{ expireText(record.valid_to) }}</a-tag>
            </a-space>
          </template>

          <template v-else-if="column.key === 'fingerprint'">
            <a-typography-text>{{ shortFingerprint(record.fingerprint_sha256) }}</a-typography-text>
          </template>

          <template v-else-if="column.key === 'ops'">
            <a-space>
              <a-button type="link" size="small" @click="showDetail(record.id)">查看详情</a-button>
              <a-popconfirm title="确认删除该证书吗？" ok-text="删除" cancel-text="取消" @confirm="removeCertificate(record)">
                <a-button type="link" danger size="small">删除</a-button>
              </a-popconfirm>
            </a-space>
          </template>
        </template>
      </a-table>
    </a-card>

    <a-modal
      v-model:open="uploadModalOpen"
      title="上传证书"
      ok-text="提交"
      cancel-text="取消"
      :confirm-loading="submitting"
      @ok="submitUpload"
    >
      <a-form layout="vertical">
        <a-form-item label="证书名称" required>
          <a-input v-model:value="uploadForm.name" placeholder="请输入证书名称" />
        </a-form-item>

        <a-form-item label="证书文件（.crt/.pem）或粘贴证书内容" required>
          <a-upload-dragger :before-upload="preventUpload" :max-count="1" @change="onCertFileChange" accept=".crt,.pem">
            <p>拖拽或点击上传证书文件</p>
          </a-upload-dragger>
          <a-textarea v-model:value="uploadForm.cert_pem" :rows="5" placeholder="-----BEGIN CERTIFICATE-----" class="mt-12" />
        </a-form-item>

        <a-form-item label="私钥文件（.key）或粘贴私钥内容" required>
          <a-upload-dragger :before-upload="preventUpload" :max-count="1" @change="onKeyFileChange" accept=".key,.pem">
            <p>拖拽或点击上传私钥文件</p>
          </a-upload-dragger>
          <a-textarea v-model:value="uploadForm.key_pem" :rows="5" placeholder="-----BEGIN PRIVATE KEY-----" class="mt-12" />
        </a-form-item>
      </a-form>
    </a-modal>

    <a-modal v-model:open="detailModalOpen" title="证书详情" :footer="null" width="720">
      <a-descriptions :column="1" bordered size="small">
        <a-descriptions-item label="证书名称">{{ detail.name || '-' }}</a-descriptions-item>
        <a-descriptions-item label="关联域名">
          <a-space wrap>
            <a-tag v-for="domain in detail.san_domains || []" :key="domain">{{ domain }}</a-tag>
          </a-space>
        </a-descriptions-item>
        <a-descriptions-item label="颁发机构">{{ detail.issuer || '-' }}</a-descriptions-item>
        <a-descriptions-item label="有效期">{{ formatDate(detail.valid_from) }} ~ {{ formatDate(detail.valid_to) }}</a-descriptions-item>
        <a-descriptions-item label="SHA256指纹">{{ detail.fingerprint_sha256 || '-' }}</a-descriptions-item>
        <a-descriptions-item label="剩余有效天数">{{ expireText(detail.valid_to) }}</a-descriptions-item>
      </a-descriptions>
    </a-modal>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { message } from 'ant-design-vue'
import PageHeader from '../../components/common/PageHeader.vue'
import { deleteCertificate, getCertificateDetail, getCertificates, uploadCertificate } from '../../api/system/certificates'

const loading = ref(false)
const submitting = ref(false)
const certificates = ref([])
const uploadModalOpen = ref(false)
const detailModalOpen = ref(false)
const detail = reactive({})

const uploadForm = reactive({
  name: '',
  cert_pem: '',
  key_pem: ''
})

const columns = [
  { title: '证书名称', dataIndex: 'name', key: 'name', width: 160 },
  { title: '关联域名', key: 'domains', width: 220 },
  { title: '颁发机构', dataIndex: 'issuer', key: 'issuer', ellipsis: true },
  { title: '生效时间', dataIndex: 'valid_from', key: 'valid_from', width: 170 },
  { title: '到期时间', key: 'valid_to', width: 200 },
  { title: '指纹', key: 'fingerprint', width: 180 },
  { title: '操作', key: 'ops', width: 130 }
]

const formatDate = (value) => {
  if (!value) return '-'
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

const shortFingerprint = (fingerprint) => (fingerprint ? `${fingerprint.slice(0, 16)}...` : '-')

const remainingDays = (validTo) => {
  if (!validTo) return 0
  const diff = new Date(validTo).getTime() - Date.now()
  return Math.ceil(diff / (1000 * 60 * 60 * 24))
}

const expireColor = (validTo) => {
  const days = remainingDays(validTo)
  if (days < 0) return 'red'
  if (days <= 30) return 'orange'
  return 'green'
}

const expireText = (validTo) => {
  const days = remainingDays(validTo)
  if (days < 0) return `已过期${Math.abs(days)}天`
  return `还剩${days}天`
}

const domainList = (record) => {
  const sans = record.san_domains || []
  if (sans.length) return sans
  return record.domain ? [record.domain] : []
}

const preventUpload = () => false

const readFileText = async (rawFile) => {
  if (!rawFile) return ''
  if (typeof rawFile.text === 'function') {
    return rawFile.text()
  }
  return ''
}

const onCertFileChange = async ({ file }) => {
  uploadForm.cert_pem = await readFileText(file?.originFileObj)
}

const onKeyFileChange = async ({ file }) => {
  uploadForm.key_pem = await readFileText(file?.originFileObj)
}

const loadCertificates = async () => {
  loading.value = true
  try {
    const res = await getCertificates()
    certificates.value = res.data?.items || []
  } finally {
    loading.value = false
  }
}

const openUploadModal = () => {
  uploadForm.name = ''
  uploadForm.cert_pem = ''
  uploadForm.key_pem = ''
  uploadModalOpen.value = true
}

const submitUpload = async () => {
  if (!uploadForm.name.trim() || !uploadForm.cert_pem.trim() || !uploadForm.key_pem.trim()) {
    message.warning('请完整填写证书上传信息')
    return
  }

  submitting.value = true
  try {
    await uploadCertificate({
      name: uploadForm.name.trim(),
      cert_pem: uploadForm.cert_pem,
      key_pem: uploadForm.key_pem
    })
    message.success('证书上传成功')
    uploadModalOpen.value = false
    await loadCertificates()
  } finally {
    submitting.value = false
  }
}

const showDetail = async (id) => {
  const res = await getCertificateDetail(id)
  Object.assign(detail, res.data || {})
  detailModalOpen.value = true
}

const removeCertificate = async (record) => {
  try {
    await deleteCertificate(record.id)
    message.success('证书删除成功')
    await loadCertificates()
  } catch {
    message.warning('该证书可能正在被站点引用，无法删除')
  }
}

onMounted(loadCertificates)
</script>
