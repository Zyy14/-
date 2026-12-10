<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import axios from 'axios'
import { ElMessage } from 'element-plus'
import {
  Document,
  Download,
  Upload,
  OfficeBuilding,
  Warning,
} from '@element-plus/icons-vue'
import { API_BASE, api } from '../api/client'
import { useBatchesStore, type Batch } from '../stores/batches'
import { prepActivityLabel } from '../utils/pipelineProgress'

interface PrepSummary {
  batch_id: string
  batch_name: string
  alive: boolean
  ocr: string
  ocr_progress: number
  qcc_import: string
  duns: string
  duns_progress: number
  aftersales: string
  got: number
  submitted: number
  failed: number
  filling: number
  empty: number
  skipped?: number
  pending?: number
  manual: number
  total_rows?: number
  usable_ratio?: number
  usable_label?: string
  has_id_info: boolean
  has_query: boolean
  has_verified: boolean
  has_aftersales: boolean
  updated_at: string
  stage?: string
}

const props = defineProps<{ batch: Batch }>()
const emit = defineEmits<{ refreshed: [] }>()
const store = useBatchesStore()
const router = useRouter()

const ocrStatus = computed(() => String(props.batch.prep_status?.ocr ?? 'idle'))
const ocrProgress = computed(() =>
  Number(props.batch.prep_status?.ocr_progress ?? 0),
)
const dunsProgress = computed(() =>
  Number(props.batch.prep_status?.duns_progress ?? 0),
)
const dunsStatus = computed(() => String(props.batch.prep_status?.duns ?? 'idle'))
const afterStatus = computed(() =>
  String(props.batch.prep_status?.aftersales ?? 'idle'),
)
const running = computed(() => ocrStatus.value === 'running')
const uploading = ref(false)
const genAfter = ref(false)
const finishing = ref(false)
const basicInput = ref<HTMLInputElement | null>(null)
const riskInput = ref<HTMLInputElement | null>(null)
const pendingBasic = ref<File | null>(null)
const isPrep = computed(() => String(props.batch.stage || 'prep') === 'prep')

const summary = ref<PrepSummary | null>(null)
let summaryTimer: number | undefined

const hasIdInfo = computed(() => Boolean(props.batch.artifact_paths?.id_info))
const hasQueryList = computed(() =>
  Boolean(props.batch.artifact_paths?.query_list),
)
const hasAftersales = computed(() =>
  Boolean(props.batch.artifact_paths?.aftersales),
)
const hasVerified = computed(() =>
  Boolean(props.batch.artifact_paths?.qcc_verified),
)

const dunsLabel = computed(() => {
  if (dunsStatus.value === 'running') return `进行中 ${dunsProgress.value}%`
  if (dunsStatus.value === 'done') {
    return dunsProgress.value > 0 && dunsProgress.value < 100
      ? `已完成 ${dunsProgress.value}%`
      : '已完成'
  }
  if (hasVerified.value) return '打开看板'
  return '待企查查'
})

const afterLabel = computed(() => {
  if (genAfter.value) return '生成中…'
  if (hasAftersales.value) return '下载'
  if (hasVerified.value || hasIdInfo.value) return '生成'
  return '暂无'
})

function stepTone(status: string, hasArtifact: boolean): 'done' | 'run' | 'idle' | 'warn' {
  if (status === 'running') return 'run'
  if (status === 'done' || hasArtifact) return 'done'
  if (status === 'error' || status === 'failed') return 'warn'
  return 'idle'
}

function stepLabel(key: string, s: PrepSummary): string {
  if (key === 'ocr') {
    if (s.ocr === 'running') return `OCR ${s.ocr_progress}%`
    if (s.ocr === 'done' || s.has_id_info) return 'OCR 完成'
    return 'OCR 待跑'
  }
  if (key === 'qcc') {
    if (s.qcc_import === 'running') return '企查查回填中'
    if (s.has_verified) return '企查查已回填'
    if (s.has_query) return '等企查查表'
    return '企查查未开始'
  }
  if (key === 'duns') {
    if (s.alive || s.duns === 'running') return `邓白氏 ${s.duns_progress || 0}%`
    if (s.duns === 'done') {
      const p = s.duns_progress || 0
      return p >= 100 ? '邓白氏完成 100%' : `邓白氏完成 ${p}%`
    }
    if (s.has_verified) return '邓白氏可跑'
    return '邓白氏未开始'
  }
  if (s.has_aftersales || s.aftersales === 'done') return '售后已出'
  return '售后待出'
}

async function loadSummary() {
  try {
    const { data } = await api.get<PrepSummary>(
      `/api/batches/${props.batch.id}/prep-summary`,
    )
    summary.value = data
  } catch {
    /* 卡片仍可用，摘要失败不打断 */
  }
}

async function startOcr() {
  try {
    await store.startOcr(props.batch.id)
  } catch (err: unknown) {
    if (axios.isAxiosError(err) && err.response?.status === 409) {
      ElMessage.warning('任务进行中')
      store.watchEvents(props.batch.id)
      return
    }
    ElMessage.error('启动 OCR 失败')
  }
}

async function finishPrep() {
  finishing.value = true
  try {
    const { data } = await api.post<{
      ok: boolean
      message?: string
      batch?: Batch
    }>(`/api/batches/${props.batch.id}/finish-prep`)
    if (data.batch) store.upsert(data.batch)
    ElMessage.success(data.message || '已结束准备阶段')
    emit('refreshed')
  } catch (err: unknown) {
    const msg =
      err && typeof err === 'object' && 'response' in err
        ? String((err as { response?: { data?: { detail?: string } } }).response?.data?.detail || '')
        : ''
    ElMessage.error(msg || '结束准备阶段失败')
  } finally {
    finishing.value = false
  }
}

function openArtifact(name: 'id_info' | 'query_list' | 'aftersales' | 'qcc_verified') {
  window.open(
    `${API_BASE}/api/batches/${props.batch.id}/artifacts/${name}`,
    '_blank',
  )
}

function openWorkbook() {
  void router.push({ path: '/workbook', query: { batch: props.batch.id } })
}

function pickBasic() {
  ElMessage.info('请先选「工商信息」表，再选「风险排查」表')
  basicInput.value?.click()
}

function onBasicPicked(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  pendingBasic.value = file
  riskInput.value?.click()
}

async function onRiskPicked(e: Event) {
  const input = e.target as HTMLInputElement
  const risk = input.files?.[0]
  input.value = ''
  const basic = pendingBasic.value
  pendingBasic.value = null
  if (!basic || !risk) {
    ElMessage.warning('需要工商信息表 + 风险排查表各一份')
    return
  }
  uploading.value = true
  try {
    const form = new FormData()
    form.append('basic', basic)
    form.append('risk', risk)
    const { data } = await api.post(
      `/api/batches/${props.batch.id}/upload-qcc`,
      form,
      { headers: { 'Content-Type': 'multipart/form-data' } },
    )
    if (data.batch) store.upsert(data.batch)
    ElMessage.success('企查查已回填')
    emit('refreshed')
    await store.fetchBatches()
    void loadSummary()
  } catch (err: unknown) {
    const detail =
      axios.isAxiosError(err) ? String(err.response?.data?.detail || '') : ''
    ElMessage.error(detail || '上传回填失败')
  } finally {
    uploading.value = false
  }
}

async function onAfterClick() {
  if (hasAftersales.value) {
    openArtifact('aftersales')
    return
  }
  if (!hasVerified.value && !hasIdInfo.value) {
    ElMessage.warning('请先完成 OCR')
    return
  }
  genAfter.value = true
  try {
    const { data } = await api.post(`/api/batches/${props.batch.id}/aftersales`)
    if (data.batch) store.upsert(data.batch)
    ElMessage.success('售后表已生成')
    await store.fetchBatches()
    openArtifact('aftersales')
    void loadSummary()
  } catch (err: unknown) {
    const detail =
      axios.isAxiosError(err) ? String(err.response?.data?.detail || '') : ''
    ElMessage.error(detail || '生成售后表失败')
  } finally {
    genAfter.value = false
  }
}

function onDunsClick() {
  void router.push('/duns')
}

const rows = computed(() => [
  {
    key: 'id_info',
    icon: Document,
    color: '#8b5cf6',
    label: '料子总体结果',
    action: '打开总表',
    disabled: !hasIdInfo.value && !hasVerified.value,
    onClick: openWorkbook,
    tag: '',
  },
  {
    key: 'query',
    icon: Download,
    color: '#22d3ee',
    label: '待查企业信息',
    action: '下载',
    disabled: !hasQueryList.value,
    onClick: () => openArtifact('query_list'),
    tag: '',
  },
  {
    key: 'qcc',
    icon: Upload,
    color: '#34d399',
    label: '企业查询结果',
    action: uploading.value ? '回填中…' : '上传',
    disabled: !hasIdInfo.value || uploading.value,
    onClick: pickBasic,
    tag: '',
  },
  {
    key: 'duns',
    icon: OfficeBuilding,
    color: '#fbbf24',
    label: '邓白氏查询结果',
    action: dunsLabel.value,
    disabled: false,
    onClick: onDunsClick,
    tag: '',
  },
  {
    key: 'after',
    icon: Warning,
    color: '#f87171',
    label: '异常整理售后',
    action: afterLabel.value,
    disabled: afterLabel.value === '暂无' || genAfter.value,
    onClick: () => void onAfterClick(),
    tag: afterStatus.value === 'done' ? '已有' : '',
  },
])

watch(
  () => props.batch.updated_at,
  () => {
    void loadSummary()
  },
)

onMounted(() => {
  void loadSummary()
  summaryTimer = window.setInterval(() => {
    void loadSummary()
  }, 10000)
})

onUnmounted(() => {
  if (summaryTimer) window.clearInterval(summaryTimer)
})
</script>

<template>
  <section class="exec-card" :id="`batch-card-${batch.id}`">
    <input
      ref="basicInput"
      type="file"
      accept=".xlsx,.xls"
      class="hidden"
      @change="onBasicPicked"
    />
    <input
      ref="riskInput"
      type="file"
      accept=".xlsx,.xls"
      class="hidden"
      @change="onRiskPicked"
    />
    <div class="exec-head">
      <div>
        <div class="exec-title">{{ batch.name }}</div>
        <div class="exec-sub">
          {{ prepActivityLabel(batch.prep_status) }}
          <span v-if="summary?.updated_at" class="dot">·</span>
          <span v-if="summary?.updated_at">
            更新 {{ summary.updated_at.slice(0, 16) }}
          </span>
        </div>
      </div>
      <div class="head-actions">
        <el-button
          v-if="isPrep"
          size="small"
          plain
          :loading="finishing"
          @click="finishPrep"
        >
          结束准备阶段
        </el-button>
        <el-button
          type="primary"
          size="small"
          :loading="running"
          :disabled="running"
          @click="startOcr"
        >
          {{ running ? `OCR ${ocrProgress}%` : '开始 OCR/整理' }}
        </el-button>
      </div>
    </div>

    <div v-if="summary" class="status-block">
      <div class="steps">
        <div class="step" :class="stepTone(summary.ocr, summary.has_id_info)">
          <span class="dot-i" />
          <span>{{ stepLabel('ocr', summary) }}</span>
        </div>
        <div
          class="step"
          :class="stepTone(summary.qcc_import, summary.has_verified)"
        >
          <span class="dot-i" />
          <span>{{ stepLabel('qcc', summary) }}</span>
        </div>
        <div
          class="step"
          :class="
            stepTone(
              summary.alive || summary.duns === 'running' ? 'running' : summary.duns,
              summary.has_verified && summary.duns === 'done',
            )
          "
        >
          <span class="dot-i" />
          <span>{{ stepLabel('duns', summary) }}</span>
        </div>
        <div
          class="step"
          :class="stepTone(summary.aftersales, summary.has_aftersales)"
        >
          <span class="dot-i" />
          <span>{{ stepLabel('after', summary) }}</span>
        </div>
      </div>
      <div class="metrics">
        <div class="metric m-ratio">
          <div class="n">{{ summary.usable_ratio ?? 0 }}%</div>
          <div class="l">可用 {{ summary.usable_label || `${summary.got}/—` }}</div>
        </div>
        <div class="metric m-got">
          <div class="n">{{ summary.got }}</div>
          <div class="l">已获编码</div>
        </div>
        <div class="metric m-sub">
          <div class="n">{{ summary.submitted }}</div>
          <div class="l">已提交</div>
        </div>
        <div class="metric m-fail">
          <div class="n">{{ summary.failed }}</div>
          <div class="l">未获邓白氏</div>
        </div>
        <div class="metric m-empty">
          <div class="n">{{ summary.skipped ?? summary.empty }}</div>
          <div class="l">料子异常</div>
        </div>
      </div>
    </div>

    <ul class="rows">
      <li v-for="row in rows" :key="row.key" class="row">
        <span class="icon" :style="{ color: row.color }">
          <el-icon :size="18"><component :is="row.icon" /></el-icon>
        </span>
        <span class="label">{{ row.label }}</span>
        <span v-if="row.tag" class="tag">{{ row.tag }}</span>
        <el-button
          type="primary"
          size="small"
          :disabled="row.disabled"
          @click="row.onClick"
        >
          {{ row.action }}
        </el-button>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.exec-card {
  padding: 16px 18px 10px;
  border-radius: 16px;
  background: linear-gradient(
    145deg,
    rgba(99, 102, 241, 0.08) 0%,
    rgba(255, 255, 255, 0.03) 42%,
    rgba(16, 185, 129, 0.05) 100%
  );
  border: 1px solid rgba(167, 139, 250, 0.22);
  box-shadow: 0 8px 28px rgba(0, 0, 0, 0.14);
}
.exec-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}
.head-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}
.exec-title {
  font-size: 15px;
  font-weight: 700;
  color: #e9d5ff;
}
.exec-sub {
  margin-top: 4px;
  font-size: 12px;
  color: var(--text-muted);
}
.dot {
  margin: 0 4px;
  opacity: 0.5;
}
.status-block {
  margin-bottom: 6px;
}
.steps {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}
.step {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 5px 11px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 500;
  background: rgba(148, 163, 184, 0.1);
  color: #94a3b8;
  border: 1px solid rgba(148, 163, 184, 0.14);
}
.step .dot-i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: currentColor;
}
.step.done {
  background: rgba(52, 211, 153, 0.12);
  border-color: rgba(52, 211, 153, 0.28);
  color: #6ee7b7;
}
.step.run {
  background: rgba(96, 165, 250, 0.14);
  border-color: rgba(96, 165, 250, 0.32);
  color: #93c5fd;
}
.step.run .dot-i {
  box-shadow: 0 0 0 3px rgba(96, 165, 250, 0.25);
  animation: pulse 1.4s ease-in-out infinite;
}
.step.warn {
  background: rgba(251, 191, 36, 0.12);
  border-color: rgba(251, 191, 36, 0.3);
  color: #fcd34d;
}
.metrics {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 8px;
  margin-bottom: 8px;
}
@media (max-width: 700px) {
  .metrics {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
.metric {
  padding: 10px 8px;
  border-radius: 12px;
  text-align: center;
  border: 1px solid transparent;
}
.metric .n {
  font-size: 20px;
  font-weight: 700;
  line-height: 1.1;
}
.metric .l {
  margin-top: 3px;
  font-size: 11px;
  opacity: 0.85;
}
.m-ratio {
  background: rgba(167, 139, 250, 0.14);
  border-color: rgba(167, 139, 250, 0.32);
  color: #ddd6fe;
}
.m-got {
  background: rgba(52, 211, 153, 0.12);
  border-color: rgba(52, 211, 153, 0.22);
  color: #6ee7b7;
}
.m-sub {
  background: rgba(129, 140, 248, 0.12);
  border-color: rgba(129, 140, 248, 0.22);
  color: #a5b4fc;
}
.m-fail {
  background: rgba(251, 191, 36, 0.12);
  border-color: rgba(251, 191, 36, 0.28);
  color: #fcd34d;
}
.m-fill {
  background: rgba(56, 189, 248, 0.12);
  border-color: rgba(56, 189, 248, 0.22);
  color: #7dd3fc;
}
.m-empty {
  background: rgba(148, 163, 184, 0.1);
  border-color: rgba(148, 163, 184, 0.16);
  color: #cbd5e1;
}
.rows {
  list-style: none;
  margin: 0;
  padding: 0;
}
.row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 0;
  border-top: 1px solid rgba(255, 255, 255, 0.04);
}
.icon {
  display: flex;
}
.label {
  flex: 1;
  font-size: 13px;
  color: var(--text);
}
.tag {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.08);
  color: var(--text-muted);
}
.hidden {
  display: none;
}
@keyframes pulse {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.45;
  }
}
</style>
