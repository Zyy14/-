<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { API_BASE, api } from '../api/client'
import { useBatchesStore } from '../stores/batches'

interface RecentRow {
  row: number
  status: string
  company: string
  duns: string
  remark: string
  submitted_at?: string
  screenshots?: string[]
  has_screenshot?: boolean
}

interface DunsBoard {
  error: string
  alive: boolean
  time: string
  batch_id: string
  batch_name: string
  batch_tag?: string
  excel: string
  excel_mtime: string
  log: string
  progress: string
  current: string
  status: Record<string, number>
  got: number
  submitted: number
  failed: number
  filling: number
  empty: number
  skipped?: number
  pending?: number
  anomaly_count: number
  manual_count: number
  recent: RecentRow[]
  anomalies: RecentRow[]
  manual: RecentRow[]
  log_tail: string[]
}

const store = useBatchesStore()
const { batches } = storeToRefs(store)
const route = useRoute()
const router = useRouter()
const batchId = ref('')
const board = ref<DunsBoard | null>(null)
const loading = ref(false)
const starting = ref(false)
const retrying = ref(false)
const opening = ref(false)
const tab = ref<'all' | 'anomaly' | 'manual'>('all')
const fillDraft = ref<Record<number, string>>({})
const fillingRow = ref<number | null>(null)
const shotOpen = ref(false)
const shotTitle = ref('')
const shotUrls = ref<string[]>([])
const shotLoading = ref(false)
const remoteOpen = ref(false)
const remoteSubmitting = ref(false)
const remotePrefilling = ref(false)
const regions = ref<string[]>(['China mainland', 'Hong Kong', 'Macao', 'Taiwan'])
const provinces = ref<string[]>([])
const remoteForm = ref({
  row: 0 as number,
  公司中文名: '',
  公司英文名: '',
  公司地址: '',
  城市: '',
  省份: '',
  邮政编码: '',
  国家地区: 'China mainland',
})
let timer: number | undefined

const isLocalHost = computed(() => {
  const h = window.location.hostname
  return h === '127.0.0.1' || h === 'localhost' || h === '::1'
})

const batchOptions = computed(() =>
  batches.value.map((b) => ({ id: b.id, name: b.name, tag: b.tag })),
)

const tableRows = computed(() => {
  if (!board.value) return []
  if (tab.value === 'anomaly') return board.value.anomalies || []
  if (tab.value === 'manual') return board.value.manual || []
  return board.value.recent || []
})

const canRetry = computed(
  () => Boolean(batchId.value) && (board.value?.failed || 0) > 0 && !board.value?.alive,
)

function shotUrl(name: string) {
  return `${API_BASE}/api/batches/duns-screenshots/${encodeURIComponent(name)}`
}

function resetRemoteForm() {
  remoteForm.value = {
    row: 0,
    公司中文名: '',
    公司英文名: '',
    公司地址: '',
    城市: '',
    省份: '',
    邮政编码: '',
    国家地区: 'China mainland',
  }
}

async function loadFormMeta() {
  try {
    const { data } = await api.get<{ regions: string[]; provinces: string[]; default_region: string }>(
      '/api/batches/duns-remote-form-meta',
    )
    if (data.regions?.length) regions.value = data.regions
    if (data.provinces?.length) provinces.value = data.provinces
    if (data.default_region) remoteForm.value.国家地区 = data.default_region
  } catch {
    /* ignore */
  }
}

async function openRemoteApply(row?: RecentRow) {
  const id = batchId.value
  if (!id) {
    ElMessage.warning('请先选择批次')
    return
  }
  resetRemoteForm()
  remoteOpen.value = true
  if (row?.row) {
    remotePrefilling.value = true
    try {
      const { data } = await api.get<Record<string, string | number>>(
        `/api/batches/${id}/duns-remote-prefill`,
        { params: { row: row.row } },
      )
      remoteForm.value = {
        row: Number(data.row || row.row),
        公司中文名: String(data.公司中文名 || row.company || ''),
        公司英文名: String(data.公司英文名 || ''),
        公司地址: String(data.公司地址 || ''),
        城市: String(data.城市 || ''),
        省份: String(data.省份 || ''),
        邮政编码: String(data.邮政编码 || ''),
        国家地区: String(data.国家地区 || 'China mainland'),
      }
    } catch (err: unknown) {
      remoteForm.value.row = row.row
      remoteForm.value.公司中文名 = row.company
      const msg =
        err && typeof err === 'object' && 'response' in err
          ? String((err as { response?: { data?: { detail?: string } } }).response?.data?.detail || '')
          : ''
      ElMessage.warning(msg || '预填失败，请手动补全')
    } finally {
      remotePrefilling.value = false
    }
  }
}

async function submitRemoteApply() {
  const id = batchId.value
  if (!id) return
  remoteSubmitting.value = true
  try {
    const { data } = await api.post<{ message?: string }>(
      `/api/batches/${id}/duns-remote-apply`,
      remoteForm.value,
    )
    ElMessage.success(data?.message || '已传到本机执行')
    remoteOpen.value = false
    await load()
  } catch (err: unknown) {
    const msg =
      err && typeof err === 'object' && 'response' in err
        ? String((err as { response?: { data?: { detail?: string } } }).response?.data?.detail || '')
        : ''
    ElMessage.error(msg || '提交失败')
  } finally {
    remoteSubmitting.value = false
  }
}

async function load() {
  if (!batchId.value) {
    board.value = null
    return
  }
  try {
    const { data } = await api.get<DunsBoard>('/api/batches/duns-board', {
      params: { batch_id: batchId.value },
    })
    board.value = data
  } catch {
    ElMessage.error('加载邓白氏看板失败')
  }
}

async function startDuns() {
  const id = batchId.value
  if (!id) {
    ElMessage.warning('请先选择批次')
    return
  }
  starting.value = true
  try {
    await api.post(`/api/batches/${id}/jobs`, { type: 'duns' })
    ElMessage.success('已启动邓白氏填表（当前批次）')
    await load()
  } catch {
    ElMessage.error('启动失败（可能已在跑，或还没有外部验证表）')
  } finally {
    starting.value = false
  }
}

async function retryAnomalies() {
  const id = batchId.value
  if (!id) return
  retrying.value = true
  try {
    const { data } = await api.post<{
      ok: boolean
      started: boolean
      reset: number
      message?: string
    }>(`/api/batches/${id}/duns-retry-anomalies`)
    if (!data.started) {
      ElMessage.info(data.message || `已清零 ${data.reset} 行，但未启动`)
    } else {
      ElMessage.success(`已清未获邓白氏 ${data.reset} 行并开始重跑`)
      tab.value = 'all'
    }
    await load()
  } catch (err: unknown) {
    const msg =
      err && typeof err === 'object' && 'response' in err
        ? String((err as { response?: { data?: { detail?: string } } }).response?.data?.detail || '')
        : ''
    ElMessage.error(msg || '重跑失败')
  } finally {
    retrying.value = false
  }
}

async function openBrowser() {
  opening.value = true
  try {
    const { data } = await api.post<{
      ok?: boolean
      started?: boolean
      already?: boolean
      message?: string
    }>('/api/batches/duns-open-browser')
    ElMessage.success(
      data?.message
        || (data?.already
          ? '自动登录已在跑'
          : '已开始自动登录邓白氏 + iCloud'),
    )
  } catch (err: unknown) {
    const msg =
      err && typeof err === 'object' && 'response' in err
        ? String((err as { response?: { data?: { detail?: string } } }).response?.data?.detail || '')
        : ''
    ElMessage.error(msg || '打开浏览器失败')
  } finally {
    opening.value = false
  }
}

async function submitFill(row: RecentRow) {
  const id = batchId.value
  if (!id) return
  const duns = (fillDraft.value[row.row] || '').trim()
  fillingRow.value = row.row
  try {
    await api.post(`/api/batches/${id}/duns-fill`, { row: row.row, duns })
    ElMessage.success(`已回填 ${row.company}`)
    fillDraft.value[row.row] = ''
    await load()
  } catch (err: unknown) {
    const msg =
      err && typeof err === 'object' && 'response' in err
        ? String((err as { response?: { data?: { detail?: string } } }).response?.data?.detail || '')
        : ''
    ElMessage.error(msg || '回填失败')
  } finally {
    fillingRow.value = null
  }
}

async function viewScreenshots(row: RecentRow) {
  shotTitle.value = row.company || `行 ${row.row}`
  shotLoading.value = true
  shotOpen.value = true
  shotUrls.value = []
  try {
    let names = row.screenshots || []
    if (!names.length) {
      const { data } = await api.get<{ files: { name: string }[] }>(
        '/api/batches/duns-screenshots',
        { params: { company: row.company } },
      )
      names = (data.files || []).map((f) => f.name)
    }
    if (!names.length) {
      ElMessage.info('没有找到对应截图')
      shotOpen.value = false
      return
    }
    shotUrls.value = names.map(shotUrl)
  } catch {
    ElMessage.error('加载截图失败')
    shotOpen.value = false
  } finally {
    shotLoading.value = false
  }
}

watch(batchId, (id) => {
  fillDraft.value = {}
  tab.value = 'all'
  void load()
  if (id && String(route.query.batch || '') !== id) {
    void router.replace({ query: { ...route.query, batch: id } })
  }
})

watch(
  () => String(route.query.batch || ''),
  (q) => {
    if (q && q !== batchId.value && batches.value.some((b) => b.id === q)) {
      batchId.value = q
    }
  },
)

onMounted(async () => {
  loading.value = true
  void loadFormMeta()
  try {
    await store.fetchBatches()
  } catch {
    ElMessage.error('加载批次失败')
  }
  const q = String(route.query.batch || '')
  if (q && batches.value.some((b) => b.id === q)) {
    batchId.value = q
  } else if (!batchId.value && batches.value.length) {
    batchId.value = batches.value[0].id
  } else {
    await load()
  }
  loading.value = false
  timer = window.setInterval(() => {
    void load()
  }, 8000)
})

onUnmounted(() => {
  if (timer) window.clearInterval(timer)
})
</script>

<template>
  <div class="duns-board" v-loading="loading">
    <header class="head">
      <div>
        <h2>邓白氏看板</h2>
        <p class="meta">
          按批次查看 · {{ board?.batch_name || '未选批次' }}
          <span v-if="board?.batch_tag">（{{ board.batch_tag }}）</span>
          <span v-if="board?.time"> · {{ board.time }}</span>
          <span v-if="board?.excel_mtime"> · 表更新 {{ board.excel_mtime }}</span>
        </p>
      </div>
      <div class="actions">
        <el-select
          v-model="batchId"
          placeholder="选择批次"
          style="width: 220px"
          filterable
        >
          <el-option
            v-for="b in batchOptions"
            :key="b.id"
            :label="b.name"
            :value="b.id"
          />
        </el-select>
        <el-button v-if="isLocalHost" :loading="opening" @click="openBrowser">
          手动申请（自动登录）
        </el-button>
        <el-button v-else type="primary" plain :disabled="!batchId" @click="openRemoteApply()">
          远程填写申请（传本机执行）
        </el-button>
        <el-button
          type="warning"
          plain
          :loading="retrying"
          :disabled="!canRetry"
          @click="retryAnomalies"
        >
          只重跑未获邓白氏（{{ board?.failed ?? 0 }}）
        </el-button>
        <el-button
          type="primary"
          :loading="starting"
          :disabled="!batchId || board?.alive"
          @click="startDuns"
        >
          {{ board?.alive ? '自动填表中' : '开始自动填表' }}
        </el-button>
      </div>
    </header>

    <p v-if="board?.error" class="err">{{ board.error }}</p>

    <div class="hero">
      <div class="progress">{{ board?.progress || '等待开始…' }}</div>
      <div :class="board?.alive ? 'ok' : 'bad'">
        {{ board?.alive ? '脚本运行中' : '未检测到脚本' }}
      </div>
      <p class="current">当前：{{ board?.current || '—' }}</p>
    </div>

    <div class="cards">
      <div class="card"><div class="n">{{ board?.got ?? 0 }}</div><div class="l">已获编码</div></div>
      <div class="card"><div class="n">{{ board?.submitted ?? 0 }}</div><div class="l">已提交待回填</div></div>
      <div class="card warn"><div class="n">{{ board?.failed ?? 0 }}</div><div class="l">未获邓白氏</div></div>
      <div class="card"><div class="n">{{ board?.filling ?? 0 }}</div><div class="l">填写中</div></div>
      <div class="card dim"><div class="n">{{ board?.skipped ?? board?.empty ?? 0 }}</div><div class="l">料子异常</div></div>
      <div class="card accent"><div class="n">{{ board?.manual_count ?? 0 }}</div><div class="l">需人工</div></div>
    </div>

    <div class="tabs">
      <button :class="{ on: tab === 'all' }" @click="tab = 'all'">全部近期</button>
      <button :class="{ on: tab === 'anomaly' }" @click="tab = 'anomaly'">
        未获邓白氏（{{ board?.anomaly_count ?? board?.failed ?? 0 }}）
      </button>
      <button :class="{ on: tab === 'manual' }" @click="tab = 'manual'">
        需人工（{{ board?.manual_count ?? 0 }}）
      </button>
    </div>

    <el-table
      class="duns-table"
      :data="tableRows"
      empty-text="还没有记录"
      size="small"
    >
      <el-table-column prop="row" label="行" width="64" />
      <el-table-column prop="status" label="状态" width="110" />
      <el-table-column prop="company" label="公司" min-width="160" />
      <el-table-column prop="submitted_at" label="申请时间" width="160" />
      <el-table-column prop="duns" label="DUNS" width="110" />
      <el-table-column prop="remark" label="备注" min-width="140" />
      <el-table-column v-if="tab === 'anomaly'" label="截图" width="110">
        <template #default="{ row }">
          <el-button size="small" @click="viewScreenshots(row)">
            看截图
          </el-button>
        </template>
      </el-table-column>
      <el-table-column
        v-if="!isLocalHost && (tab === 'anomaly' || tab === 'manual' || tab === 'all')"
        label="远程申请"
        width="120"
      >
        <template #default="{ row }">
          <el-button size="small" type="primary" plain @click="openRemoteApply(row)">
            填表提交
          </el-button>
        </template>
      </el-table-column>
      <el-table-column v-if="tab === 'manual'" label="手填 DUNS" width="200">
        <template #default="{ row }">
          <div class="fill-row">
            <el-input
              v-model="fillDraft[row.row]"
              size="small"
              placeholder="9 位编码"
              maxlength="12"
            />
            <el-button
              type="primary"
              size="small"
              :loading="fillingRow === row.row"
              @click="submitFill(row)"
            >
              回填
            </el-button>
          </div>
        </template>
      </el-table-column>
    </el-table>

    <h3>日志尾部 <span class="log-name">{{ board?.log }}</span></h3>
    <pre class="log">{{ (board?.log_tail || []).join('\n') || '暂无日志' }}</pre>

    <el-dialog
      v-model="shotOpen"
      :title="`未获邓白氏截图 · ${shotTitle}`"
      width="720px"
      destroy-on-close
      class="shot-dialog"
    >
      <div v-loading="shotLoading" class="shot-body">
        <div v-for="(url, i) in shotUrls" :key="url" class="shot-item">
          <img :src="url" :alt="`截图 ${i + 1}`" />
        </div>
      </div>
    </el-dialog>

    <el-dialog
      v-model="remoteOpen"
      title="远程邓白氏申请（传到本机执行）"
      width="640px"
      destroy-on-close
    >
      <p class="remote-hint">
        在本机 Chrome 自动登录并填表。国家/地区必选；验证码若弹出需在主机上处理。
      </p>
      <el-form v-loading="remotePrefilling" label-width="110px">
        <el-form-item label="国家/地区" required>
          <el-select v-model="remoteForm.国家地区" filterable allow-create style="width: 100%">
            <el-option v-for="r in regions" :key="r" :label="r" :value="r" />
          </el-select>
        </el-form-item>
        <el-form-item label="公司中文名" required>
          <el-input v-model="remoteForm.公司中文名" />
        </el-form-item>
        <el-form-item label="公司英文名" required>
          <el-input v-model="remoteForm.公司英文名" />
        </el-form-item>
        <el-form-item label="英文街道地址" required>
          <el-input v-model="remoteForm.公司地址" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="城市" required>
          <el-input v-model="remoteForm.城市" />
        </el-form-item>
        <el-form-item label="省份/地区" required>
          <el-select v-model="remoteForm.省份" filterable allow-create style="width: 100%">
            <el-option v-for="p in provinces" :key="p" :label="p" :value="p" />
          </el-select>
        </el-form-item>
        <el-form-item label="邮政编码" required>
          <el-input v-model="remoteForm.邮政编码" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="remoteOpen = false">取消</el-button>
        <el-button type="primary" :loading="remoteSubmitting" @click="submitRemoteApply">
          传到本机执行
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
}
.actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
h2 {
  margin: 0;
  font-size: 20px;
}
.meta,
.current,
.log-name {
  color: var(--text-muted);
  font-size: 13px;
}
.err {
  color: #f87171;
}
.hero {
  margin-bottom: 16px;
}
.progress {
  font-size: 22px;
  font-weight: 700;
  color: var(--text);
}
.ok {
  color: #34d399;
  margin-top: 6px;
}
.bad {
  color: #f87171;
  margin-top: 6px;
}
.cards {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  margin: 16px 0 18px;
}
.card {
  min-width: 100px;
  padding: 14px 18px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(139, 92, 246, 0.18);
}
.card.accent {
  border-color: rgba(251, 191, 36, 0.45);
}
.card.warn {
  border-color: rgba(248, 113, 113, 0.4);
}
.card.dim {
  border-color: rgba(148, 163, 184, 0.25);
  opacity: 0.92;
}
.card .n {
  font-size: 24px;
  font-weight: 700;
}
.card .l {
  font-size: 12px;
  color: var(--text-dim);
  margin-top: 4px;
}
.tabs {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
}
.tabs button {
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(255, 255, 255, 0.03);
  color: var(--text-muted);
  border-radius: 999px;
  padding: 6px 14px;
  cursor: pointer;
  font-size: 13px;
}
.tabs button.on {
  background: rgba(139, 92, 246, 0.2);
  color: #e9d5ff;
  border-color: rgba(139, 92, 246, 0.45);
}
.duns-table {
  --el-table-bg-color: rgba(255, 255, 255, 0.03);
  --el-table-tr-bg-color: rgba(255, 255, 255, 0.03);
  --el-table-header-bg-color: rgba(255, 255, 255, 0.05);
  --el-table-row-hover-bg-color: rgba(139, 92, 246, 0.08);
  --el-table-border-color: rgba(255, 255, 255, 0.06);
  --el-table-text-color: var(--text);
  --el-table-header-text-color: var(--text-muted);
  border-radius: 10px;
  overflow: hidden;
}
.duns-table :deep(.el-table__row) {
  background-color: rgba(255, 255, 255, 0.03) !important;
}
.duns-table :deep(.el-table__cell) {
  color: var(--text);
}
.fill-row {
  display: flex;
  gap: 6px;
  align-items: center;
}
.remote-hint {
  margin: 0 0 14px;
  font-size: 13px;
  color: var(--text-muted);
  line-height: 1.5;
}
h3 {
  font-size: 14px;
  margin: 22px 0 10px;
}
.log {
  background: #111;
  color: #d7d7d7;
  padding: 12px;
  border-radius: 10px;
  max-height: 320px;
  overflow: auto;
  font-size: 12px;
  white-space: pre-wrap;
}
.shot-body {
  min-height: 120px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.shot-item img {
  width: 100%;
  border-radius: 10px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: #0a0a12;
}
</style>
