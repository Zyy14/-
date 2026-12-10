<script setup lang="ts">
import { computed } from 'vue'
import { storeToRefs } from 'pinia'
import { useBatchesStore, type Batch } from '../stores/batches'
import {
  PIPELINE_STAGES,
  globalPipelinePercent,
} from '../utils/pipelineProgress'

const store = useBatchesStore()
const { batches } = storeToRefs(store)

type Cursor = { batch: Batch; pct: number; lane: number }

const cursors = computed((): Cursor[] => {
  const byBucket = new Map<number, number>()
  return batches.value.map((batch) => {
    const pct = globalPipelinePercent(batch)
    // 同一位置附近错开：按 2% 分桶
    const bucket = Math.round(pct / 2)
    const lane = byBucket.get(bucket) ?? 0
    byBucket.set(bucket, lane + 1)
    return { batch, pct, lane }
  })
})

/** 段边界节点：0 / 25 / 50 / 75 / 100 */
const nodes = [0, 25, 50, 75, 100]
</script>

<template>
  <section class="progress-card">
    <div class="card-head">项目进度总览</div>

    <div class="stage-labels">
      <div
        v-for="stage in PIPELINE_STAGES"
        :key="stage.key"
        class="stage-label"
      >
        {{ stage.label }}
      </div>
    </div>

    <div class="track-area">
      <div class="track">
        <div class="track-glow" />
      </div>

      <div
        v-for="n in nodes"
        :key="'node-' + n"
        class="node"
        :style="{ left: n + '%' }"
      />

      <div
        v-for="c in cursors"
        :key="c.batch.id"
        class="marker"
        :class="{ stacked: c.lane > 0 }"
        :style="{
          left: c.pct + '%',
          '--lane': String(c.lane),
        }"
        :title="`${c.batch.name} · ${c.pct}%`"
      >
        <span class="marker-tri" />
        <span class="marker-name">{{ c.batch.name }}</span>
      </div>
    </div>

    <p v-if="!batches.length" class="hint">新建批次后，光标会出现在进度条上</p>
  </section>
</template>

<style scoped>
.progress-card {
  padding: 20px 24px 28px;
  background: linear-gradient(
    180deg,
    rgba(30, 27, 75, 0.55) 0%,
    rgba(15, 17, 32, 0.9) 100%
  );
  border: 1px solid rgba(139, 92, 246, 0.22);
  border-radius: 16px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.35);
}

.card-head {
  font-size: 14px;
  font-weight: 600;
  color: var(--text);
  margin-bottom: 18px;
}

.stage-labels {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  margin-bottom: 10px;
}

.stage-label {
  text-align: center;
  font-size: 13px;
  font-weight: 600;
  color: #c4b5fd;
}

.track-area {
  position: relative;
  height: 72px;
  margin: 8px 12px 0;
}

.track {
  position: absolute;
  left: 0;
  right: 0;
  top: 22px;
  height: 10px;
  border-radius: 999px;
  background: linear-gradient(
    90deg,
    #7c3aed 0%,
    #8b5cf6 35%,
    #38bdf8 70%,
    #67e8f9 100%
  );
  box-shadow:
    0 0 24px rgba(139, 92, 246, 0.45),
    0 0 40px rgba(56, 189, 248, 0.2);
  overflow: visible;
}

.track-glow {
  position: absolute;
  inset: -6px;
  border-radius: 999px;
  background: linear-gradient(
    90deg,
    rgba(124, 58, 237, 0.35),
    rgba(56, 189, 248, 0.25)
  );
  filter: blur(10px);
  z-index: -1;
}

.node {
  position: absolute;
  top: 18px;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  transform: translateX(-50%);
  background: radial-gradient(circle at 30% 30%, #e9d5ff, #7c3aed 55%, #4c1d95);
  border: 2px solid rgba(255, 255, 255, 0.55);
  box-shadow: 0 0 12px rgba(167, 139, 250, 0.8);
  z-index: 2;
}

.marker {
  position: absolute;
  top: 0;
  transform: translateX(-50%);
  display: flex;
  flex-direction: column;
  align-items: center;
  z-index: calc(5 + var(--lane, 0));
  transition: left 0.4s cubic-bezier(0.16, 1, 0.3, 1);
}

.marker.stacked {
  top: calc(var(--lane) * 14px);
}

.marker-tri {
  width: 0;
  height: 0;
  border-left: 7px solid transparent;
  border-right: 7px solid transparent;
  border-top: 10px solid #a78bfa;
  filter: drop-shadow(0 0 6px rgba(167, 139, 250, 0.9));
}

.marker-name {
  margin-top: 28px;
  max-width: 96px;
  font-size: 11px;
  font-weight: 600;
  color: #e2e8f0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  text-align: center;
}

.hint {
  margin: 8px 0 0;
  font-size: 12px;
  color: var(--text-dim);
}
</style>
