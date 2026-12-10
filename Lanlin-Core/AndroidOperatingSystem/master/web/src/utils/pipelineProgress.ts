import type { Batch, PrepStatus } from '../stores/batches'

export const PIPELINE_STAGES = [
  { key: 'prep', label: '准备阶段' },
  { key: 'register', label: '注册阶段' },
  { key: 'audit', label: '配置阶段' },
  { key: 'ops', label: '迭代阶段' },
] as const

export type PipelineStageKey = (typeof PIPELINE_STAGES)[number]['key']

/** 准备阶段内 0–100：识别25 → 企查查/可申请75 → 邓白氏完成100 */
export function prepInnerPercent(status: PrepStatus | undefined): number {
  const s = status ?? {}
  const ocr = String(s.ocr ?? 'idle')
  const qcc = String(s.qcc_import ?? 'idle')
  const duns = String(s.duns ?? 'idle')
  const ocrProg = Number(s.ocr_progress ?? 0)
  const dunsProg = Number(s.duns_progress ?? 0)

  if (duns === 'done') return 100
  if (duns === 'running') {
    return Math.round(75 + Math.min(100, Math.max(0, dunsProg)) * 0.25)
  }
  if (qcc === 'done') return 75
  if (ocr === 'done') return 25
  if (ocr === 'running') {
    return Math.round(Math.min(24, Math.max(0, ocrProg) * 0.25))
  }
  return 0
}

export function normalizeStageKey(stage: string | undefined): PipelineStageKey {
  const s = stage || 'prep'
  if (s === 'register') return 'register'
  if (s === 'audit' || s === 'review') return 'audit'
  if (s === 'ops' || s === 'shop') return 'ops'
  return 'prep'
}

export function stageIndex(stage: string | undefined): number {
  const key = normalizeStageKey(stage)
  return PIPELINE_STAGES.findIndex((x) => x.key === key)
}

/** 全流程 0–100：四段各占 25%，段内按准备进度（或后段默认 50%） */
export function globalPipelinePercent(batch: Batch): number {
  const i = stageIndex(batch.stage)
  const inner =
    i === 0 ? prepInnerPercent(batch.prep_status) / 100 : 0.45
  return Math.round(i * 25 + inner * 25)
}

export function prepActivityLabel(status: PrepStatus | undefined): string {
  const s = status ?? {}
  const ocr = String(s.ocr ?? 'idle')
  const qcc = String(s.qcc_import ?? 'idle')
  const duns = String(s.duns ?? 'idle')
  if (duns === 'running') return `邓白氏申请 ${Number(s.duns_progress ?? 0)}%`
  if (duns === 'done') return '邓白氏已完成'
  if (qcc === 'done') return '待申请邓白氏'
  if (ocr === 'running') return `资料识别 ${Number(s.ocr_progress ?? 0)}%`
  if (ocr === 'done') return '待企查查回填'
  if (ocr === 'failed') return '识别失败'
  return '待启动 OCR'
}
