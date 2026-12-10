<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api/client'

interface LogEntry {
  batch_id: string
  batch_name: string
  job_id: string
  path: string
  mtime: number
  preview_tail: string
}

const loading = ref(false)
const logs = ref<LogEntry[]>([])
const batchFilter = ref('')

const batchOptions = computed(() => {
  const names = new Set<string>()
  for (const row of logs.value) {
    if (row.batch_name) names.add(row.batch_name)
  }
  return [...names].sort()
})

const filteredLogs = computed(() => {
  if (!batchFilter.value) return logs.value
  return logs.value.filter((row) => row.batch_name === batchFilter.value)
})

function formatMtime(ts: number): string {
  if (!ts) return '—'
  return new Date(ts * 1000).toLocaleString()
}

async function fetchLogs() {
  loading.value = true
  try {
    const { data } = await api.get<LogEntry[]>('/api/logs')
    logs.value = data
  } catch {
    ElMessage.error('加载日志失败')
  } finally {
    loading.value = false
  }
}

onMounted(fetchLogs)
</script>

<template>
  <div class="logs-view">
    <div class="logs-toolbar">
      <div>
        <h2>全局日志</h2>
        <p class="meta">OCR / 整理等任务的运行记录（data/logs），点左侧箭头可看末尾内容</p>
      </div>
      <div class="logs-toolbar-actions">
        <el-select
          v-model="batchFilter"
          clearable
          placeholder="按批次筛选"
          style="width: 220px"
        >
          <el-option
            v-for="name in batchOptions"
            :key="name"
            :label="name"
            :value="name"
          />
        </el-select>
        <el-button :loading="loading" @click="fetchLogs">刷新</el-button>
      </div>
    </div>

    <el-table
      class="logs-table"
      v-loading="loading"
      :data="filteredLogs"
      row-key="path"
      empty-text="暂无日志"
    >
      <el-table-column type="expand">
        <template #default="{ row }">
          <pre class="log-preview">{{ row.preview_tail || '(空)' }}</pre>
        </template>
      </el-table-column>
      <el-table-column prop="batch_name" label="批次" min-width="160" />
      <el-table-column prop="job_id" label="Job ID" min-width="180" />
      <el-table-column prop="batch_id" label="批次 ID" min-width="140" show-overflow-tooltip />
      <el-table-column label="更新时间" min-width="160">
        <template #default="{ row }">
          {{ formatMtime(row.mtime) }}
        </template>
      </el-table-column>
      <el-table-column prop="path" label="路径" min-width="220" show-overflow-tooltip />
    </el-table>
  </div>
</template>

<style scoped>
.logs-view {
  max-width: 1100px;
}

.logs-toolbar {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}

.logs-toolbar h2 {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
}

.meta {
  margin: 6px 0 0;
  font-size: 13px;
  color: var(--text-muted);
}

.logs-toolbar-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.logs-table {
  --el-table-bg-color: rgba(255, 255, 255, 0.03);
  --el-table-tr-bg-color: rgba(255, 255, 255, 0.03);
  --el-table-header-bg-color: rgba(255, 255, 255, 0.05);
  --el-table-row-hover-bg-color: rgba(139, 92, 246, 0.08);
  --el-table-border-color: rgba(255, 255, 255, 0.06);
  --el-table-text-color: var(--text);
  --el-table-header-text-color: var(--text-muted);
  --el-table-striped-bg-color: transparent;
  border-radius: 10px;
  overflow: hidden;
}
.logs-table :deep(.el-table__row) {
  background-color: rgba(255, 255, 255, 0.03) !important;
}
.logs-table :deep(.el-table__cell) {
  color: var(--text);
}

.log-preview {
  margin: 0;
  padding: 12px 16px;
  max-height: 320px;
  overflow: auto;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 12px;
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-all;
  background: rgba(0, 0, 0, 0.35);
  color: #d7d7d7;
  border-radius: 8px;
}
</style>
