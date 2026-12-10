<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { API_BASE, api } from '../api/client'
import { useBatchesStore } from '../stores/batches'

interface WorkbookSummary {
  total: number
  usable: number
  unusable: number
  got: number
  anomaly: number
  manual: number
  skipped: number
  pending: number
  submitted: number
  filling: number
}

interface WorkbookData {
  batch_id: string
  batch_name: string
  excel: string
  source: string
  filter: string
  columns: string[]
  summary: WorkbookSummary
  rows: Record<string, string | number>[]
  count: number
}

const store = useBatchesStore()
const { batches } = storeToRefs(store)
const route = useRoute()
const batchId = ref('')
const filter = ref('all')
const keyword = ref('')
const loading = ref(false)
const data = ref<WorkbookData | null>(null)

const filters = [
  { key: 'all', label: '全部', countKey: 'total' as const },
  { key: 'got', label: '已获编码', countKey: 'got' as const },
  { key: 'submitted', label: '已提交', countKey: 'submitted' as const },
  { key: 'anomaly', label: '未获邓白氏', countKey: 'anomaly' as const },
  { key: 'manual', label: '需人工', countKey: 'manual' as const },
  { key: 'usable', label: '有效=是', countKey: 'usable' as const },
  { key: 'unusable', label: '有效=否', countKey: 'unusable' as const },
  { key: 'skipped', label: '料子异常', countKey: 'skipped' as const },
  { key: 'pending', label: '有效未跑', countKey: 'pending' as const },
]

const fixedCols = new Set(['公司名称', '是否有效', '是否可用', 'DUNS编码', '邓白氏状态'])

const batchOptions = computed(() =>
  batches.value.map((b) => ({ id: b.id, name: b.name })),
)

const summaryCards = computed(() => {
  const s = data.value?.summary
  if (!s) return []
  return [
    { key: 'all', n: s.total, l: '总行数', tone: '' },
    { key: 'usable', n: s.usable, l: '有效', tone: 'ok' },
    { key: 'got', n: s.got, l: '已获编码', tone: 'ok' },
    { key: 'submitted', n: s.submitted, l: '已提交', tone: '' },
    { key: 'anomaly', n: s.anomaly, l: '未获邓白氏', tone: 'warn' },
    { key: 'skipped', n: s.skipped, l: '料子异常', tone: 'dim' },
    { key: 'pending', n: s.pending, l: '有效未跑', tone: 'warn' },
  ]
})

const displayRows = computed(() => {
  const rows = data.value?.rows || []
  const q = keyword.value.trim().toLowerCase()
  if (!q) return rows
  return rows.filter((row) =>
    Object.entries(row).some(([k, v]) => {
      if (k === 'row' || k === 'usable' || k === 'status' || k === 'duns') {
        /* still searchable */
      }
      return String(v ?? '')
        .toLowerCase()
        .includes(q)
    }),
  )
})

function colWidth(col: string): number {
  if (col.includes('地址') || col.includes('住所') || col.includes('备注') || col.includes('英文')) {
    return 200
  }
  if (col.includes('公司') || col.includes('信用')) return 160
  if (col.length >= 6) return 120
  return 100
}

function setFilter(key: string) {
  filter.value = key
}

async function load() {
  if (!batchId.value) {
    data.value = null
    return
  }
  loading.value = true
  try {
    const { data: res } = await api.get<WorkbookData>(
      `/api/batches/${batchId.value}/workbook`,
      { params: { filter: filter.value } },
    )
    data.value = res
  } catch (err: unknown) {
    const msg =
      err && typeof err === 'object' && 'response' in err
        ? String((err as { response?: { data?: { detail?: string } } }).response?.data?.detail || '')
        : ''
    ElMessage.error(msg || '加载总表失败')
    data.value = null
  } finally {
    loading.value = false
  }
}

function downloadFull() {
  if (!batchId.value || !data.value) {
    ElMessage.warning('请先选择有总表的批次')
    return
  }
  const key = data.value.source === 'id_info' ? 'id_info' : 'qcc_verified'
  window.open(`${API_BASE}/api/batches/${batchId.value}/artifacts/${key}`, '_blank')
}

function exportGot() {
  if (!batchId.value) return
  window.open(
    `${API_BASE}/api/batches/${batchId.value}/workbook/export-got`,
    '_blank',
  )
}

watch([batchId, filter], () => {
  void load()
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
  }
})
</script>

<template>
  <div class="workbook" v-loading="loading">
    <header class="head">
      <div>
        <h2>料子总表</h2>
        <p class="meta">
          全字段显示 ·
          {{ data?.excel ? data.excel.split('/').slice(-1)[0] : '未选批次' }}
          <template v-if="data">
            · {{ data.columns.length }} 列 · 筛选后 {{ displayRows.length }} / {{ data.count }} 行
          </template>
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
        <el-input
          v-model="keyword"
          clearable
          placeholder="关键字（公司 / DUNS / 任意列）"
          style="width: 240px"
        />
        <el-button type="primary" :disabled="!batchId || !data" @click="downloadFull">
          下载总表
        </el-button>
        <el-button :disabled="!batchId" @click="exportGot">
          导出已获编码一览
        </el-button>
      </div>
    </header>

    <div v-if="summaryCards.length" class="cards">
      <button
        v-for="c in summaryCards"
        :key="c.l"
        type="button"
        class="card"
        :class="[c.tone, { on: filter === c.key }]"
        @click="setFilter(c.key)"
      >
        <div class="n">{{ c.n }}</div>
        <div class="l">{{ c.l }}</div>
      </button>
    </div>

    <div class="tabs">
      <button
        v-for="f in filters"
        :key="f.key"
        type="button"
        :class="{ on: filter === f.key }"
        @click="setFilter(f.key)"
      >
        {{ f.label }}
        <span v-if="data?.summary">（{{ data.summary[f.countKey] ?? 0 }}）</span>
      </button>
    </div>

    <el-table
      v-if="data"
      class="wb-table"
      :data="displayRows"
      size="small"
      empty-text="没有匹配行"
      max-height="620"
      border
    >
      <el-table-column prop="row" label="行" width="64" fixed />
      <el-table-column
        v-for="col in data.columns"
        :key="col"
        :prop="col"
        :label="col"
        :min-width="colWidth(col)"
        :fixed="fixedCols.has(col) ? 'left' : false"
        show-overflow-tooltip
      />
    </el-table>
    <el-empty v-else description="请选择批次" />
  </div>
</template>

<style scoped>
.head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}
.actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
}
h2 {
  margin: 0;
  font-size: 20px;
}
.meta {
  margin: 6px 0 0;
  color: var(--text-muted);
  font-size: 13px;
}
.cards {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}
.card {
  min-width: 96px;
  padding: 12px 14px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(139, 92, 246, 0.18);
  color: inherit;
  cursor: pointer;
  text-align: left;
  font: inherit;
}
.card:hover {
  border-color: rgba(167, 139, 250, 0.45);
}
.card.on {
  background: rgba(139, 92, 246, 0.18);
  border-color: rgba(139, 92, 246, 0.55);
}
.card.ok {
  border-color: rgba(52, 211, 153, 0.35);
}
.card.warn {
  border-color: rgba(251, 191, 36, 0.4);
}
.card.dim {
  border-color: rgba(148, 163, 184, 0.25);
  opacity: 0.9;
}
.card .n {
  font-size: 22px;
  font-weight: 700;
}
.card .l {
  margin-top: 4px;
  font-size: 11px;
  color: var(--text-dim);
}
.tabs {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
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
.wb-table {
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
.wb-table :deep(.el-table__row) {
  background-color: rgba(255, 255, 255, 0.03) !important;
}
.wb-table :deep(.el-table__cell) {
  color: var(--text);
}
</style>
