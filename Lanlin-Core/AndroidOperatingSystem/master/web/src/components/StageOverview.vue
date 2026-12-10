<script setup lang="ts">
import { computed } from 'vue'
import { storeToRefs } from 'pinia'
import {
  FolderOpened,
  EditPen,
  Lock,
  Promotion,
} from '@element-plus/icons-vue'
import { useBatchesStore } from '../stores/batches'
import {
  PIPELINE_STAGES,
  normalizeStageKey,
  prepActivityLabel,
} from '../utils/pipelineProgress'

const store = useBatchesStore()
const { batches } = storeToRefs(store)

const icons = {
  prep: FolderOpened,
  register: EditPen,
  audit: Lock,
  ops: Promotion,
} as const

const placeholders: Record<string, string> = {
  prep: '资料收集与预审',
  register: '企业信息注册',
  audit: '环境配置与参数',
  ops: '持续迭代与优化',
}

const cards = computed(() =>
  PIPELINE_STAGES.map((stage) => {
    const inStage = batches.value.filter(
      (b) => normalizeStageKey(b.stage) === stage.key,
    )
    const current = inStage[0]
    const extra = Math.max(0, inStage.length - 1)
    let activity = placeholders[stage.key]
    let eta = '—'
    if (current && stage.key === 'prep') {
      activity = prepActivityLabel(current.prep_status)
      eta = current.updated_at
        ? current.updated_at.slice(0, 10)
        : '—'
    } else if (current) {
      activity = placeholders[stage.key]
      eta = '待接入'
    } else {
      eta = stage.key === 'prep' ? '—' : '待接入'
    }
    const names = inStage.map((b) => b.name)
    const currentName =
      !current
        ? '—'
        : extra > 0
          ? `${current.name} +${extra}`
          : current.name
    return {
      ...stage,
      icon: icons[stage.key],
      currentName,
      currentId: current?.id || '',
      names,
      ids: inStage.map((b) => b.id),
      activity,
      eta,
      empty: !current,
      count: inStage.length,
      extra,
    }
  }),
)

function scrollToBatches(card: (typeof cards.value)[number]) {
  if (!card.ids.length) return
  const target =
    document.getElementById(`batch-card-${card.ids[0]}`) ||
    document.getElementById(`batch-card-${card.currentId}`)
  target?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}
</script>

<template>
  <section class="overview">
    <div class="section-title">阶段动态概览</div>
    <div class="grid">
      <div
        v-for="card in cards"
        :key="card.key"
        class="card"
        :class="{ dim: card.empty && card.key !== 'prep' }"
      >
        <div class="card-title">
          <el-icon :size="16"><component :is="card.icon" /></el-icon>
          <span>{{ card.label }}</span>
        </div>
        <div class="row">
          <span class="k">当前批次</span>
          <button
            v-if="card.count > 0 && card.key === 'prep'"
            class="v link"
            type="button"
            :title="card.names.join('、')"
            @click="scrollToBatches(card)"
          >
            <span>{{ card.currentName.split(' +')[0] }}</span>
            <span v-if="card.extra > 0" class="plus">+{{ card.extra }}</span>
          </button>
          <span
            v-else
            class="v"
            :title="card.names.join('、')"
          >{{ card.currentName }}</span>
        </div>
        <div v-if="card.count > 1" class="row multi">
          <span class="k">同阶段</span>
          <span class="v muted">{{ card.names.join(' · ') }}</span>
        </div>
        <div class="row">
          <span class="k">正在处理</span>
          <span class="v">{{ card.activity }}</span>
        </div>
        <div class="row">
          <span class="k">预计完成</span>
          <span class="v">{{ card.eta }}</span>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.overview {
  margin-top: 20px;
}

.section-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text);
  margin-bottom: 12px;
}

.grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}

@media (max-width: 1100px) {
  .grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

.card {
  padding: 16px;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(139, 92, 246, 0.18);
  min-height: 140px;
}

.card.dim {
  opacity: 0.65;
}

.card-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  font-weight: 700;
  color: #c4b5fd;
  margin-bottom: 14px;
}

.row {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
  font-size: 12px;
}

.k {
  color: var(--text-dim);
  flex-shrink: 0;
}

.v {
  color: var(--text);
  text-align: right;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

button.v.link {
  border: 0;
  background: transparent;
  padding: 0;
  font: inherit;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 70%;
  color: #c4b5fd;
}

button.v.link:hover {
  color: #e9d5ff;
  text-decoration: underline;
}

.plus {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 22px;
  height: 18px;
  padding: 0 6px;
  border-radius: 999px;
  background: rgba(251, 191, 36, 0.18);
  border: 1px solid rgba(251, 191, 36, 0.35);
  color: #fcd34d;
  font-size: 11px;
  font-weight: 700;
}

.v.muted {
  color: var(--text-muted);
  font-size: 11px;
  white-space: normal;
}

.row.multi {
  align-items: flex-start;
}
</style>
