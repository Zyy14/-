import { defineStore } from 'pinia'
import { ref } from 'vue'
import { API_BASE, api } from '../api/client'

export interface PrepStatus {
  ocr?: string
  query_list?: string
  qcc_import?: string
  duns?: string
  aftersales?: string
  ocr_progress?: number
  duns_progress?: number
  [key: string]: unknown
}

export interface Batch {
  id: string
  name: string
  tag: string
  material_dir: string
  zip_start: string
  skip_compress: boolean
  stage: string
  prep_status: PrepStatus
  artifact_paths: Record<string, unknown>
  created_at: string
  updated_at: string
}

export interface CreateBatchBody {
  name: string
  tag: string
  material_dir: string
  zip_start: string
  skip_compress: boolean
}

function parseJson(raw: string): unknown {
  try {
    return JSON.parse(raw)
  } catch {
    return null
  }
}

function isBatch(value: unknown): value is Batch {
  return (
    typeof value === 'object' &&
    value !== null &&
    'id' in value &&
    typeof (value as Batch).id === 'string'
  )
}

export const useBatchesStore = defineStore('batches', () => {
  const batches = ref<Batch[]>([])
  const sources = new Map<string, EventSource>()

  function upsert(batch: Batch) {
    const i = batches.value.findIndex((b) => b.id === batch.id)
    if (i >= 0) {
      batches.value[i] = { ...batches.value[i], ...batch }
    } else {
      batches.value.unshift(batch)
    }
  }

  function patchPrepStatus(id: string, patch: Record<string, unknown>) {
    const i = batches.value.findIndex((b) => b.id === id)
    if (i < 0) return
    const current = batches.value[i]
    batches.value[i] = {
      ...current,
      prep_status: { ...current.prep_status, ...patch },
    }
  }

  function closeEvents(id: string) {
    const es = sources.get(id)
    if (!es) return
    es.close()
    sources.delete(id)
  }

  function closeAll() {
    for (const id of [...sources.keys()]) {
      closeEvents(id)
    }
  }

  function watchEvents(id: string) {
    if (sources.has(id)) return
    const es = new EventSource(`${API_BASE}/api/batches/${id}/events`)
    sources.set(id, es)

    es.addEventListener('log', () => {
      /* log lines are consumed on the logs page */
    })

    es.addEventListener('progress', (e: MessageEvent<string>) => {
      const data = parseJson(e.data)
      if (data && typeof data === 'object') {
        patchPrepStatus(id, data as Record<string, unknown>)
      }
    })

    es.addEventListener('status', (e: MessageEvent<string>) => {
      const data = parseJson(e.data)
      if (isBatch(data)) upsert(data)
    })

    es.addEventListener('done', (e: MessageEvent<string>) => {
      const data = parseJson(e.data)
      if (isBatch(data)) upsert(data)
      closeEvents(id)
    })

    es.addEventListener('error', (e: Event) => {
      if (e instanceof MessageEvent && e.data) {
        closeEvents(id)
      }
    })
  }

  async function fetchBatches() {
    const { data } = await api.get<Batch[]>('/api/batches')
    batches.value = data
    for (const batch of data) {
      if (batch.prep_status?.ocr === 'running') {
        watchEvents(batch.id)
      }
    }
  }

  async function createBatch(body: CreateBatchBody) {
    const { data } = await api.post<Batch>('/api/batches', body)
    upsert(data)
    return data
  }

  async function startOcr(id: string) {
    await api.post(`/api/batches/${id}/jobs`, { type: 'ocr' })
    patchPrepStatus(id, { ocr: 'running' })
    watchEvents(id)
  }

  return {
    batches,
    fetchBatches,
    createBatch,
    startOcr,
    watchEvents,
    closeEvents,
    closeAll,
    upsert,
  }
})
