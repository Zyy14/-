<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { storeToRefs } from 'pinia'
import { ElMessage } from 'element-plus'
import BatchCard from '../components/BatchCard.vue'
import NewBatchDialog from '../components/NewBatchDialog.vue'
import StageOverview from '../components/StageOverview.vue'
import StageProgress from '../components/StageProgress.vue'
import { useBatchesStore } from '../stores/batches'
import { normalizeStageKey } from '../utils/pipelineProgress'

const store = useBatchesStore()
const { batches } = storeToRefs(store)
const dialogOpen = ref(false)

const todayText = computed(() => {
  const d = new Date()
  const y = d.getFullYear()
  const m = d.getMonth() + 1
  const day = d.getDate()
  return `今天是 ${y}年${m}月${day}日，继续加油哦！`
})

const prepBatches = computed(() =>
  batches.value.filter((b) => normalizeStageKey(b.stage) === 'prep'),
)

onMounted(async () => {
  try {
    await store.fetchBatches()
  } catch {
    ElMessage.error('加载批次失败')
  }
})

onUnmounted(() => {
  store.closeAll()
})
</script>

<template>
  <div class="prep-home">
    <header class="welcome">
      <div>
        <h1 class="welcome-title">安卓谷歌运维系统</h1>
        <p class="welcome-sub">{{ todayText }}</p>
      </div>
      <el-button type="primary" @click="dialogOpen = true">新建批次</el-button>
    </header>

    <StageProgress />
    <StageOverview />

    <section class="exec-section">
      <div class="section-title">批次状态与执行</div>
      <p class="section-sub">进度数字与操作合在一张卡里；点「料子总体结果」进总表看板</p>
      <div v-if="prepBatches.length" class="exec-grid">
        <BatchCard
          v-for="batch in prepBatches"
          :key="batch.id"
          :batch="batch"
        />
      </div>
      <el-empty v-else description="暂无准备阶段批次，点击新建批次开始" />
    </section>

    <NewBatchDialog v-model="dialogOpen" />
  </div>
</template>

<style scoped>
.prep-home {
  max-width: 1200px;
}

.welcome {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 20px;
}

.welcome-title {
  margin: 0;
  font-size: 22px;
  font-weight: 700;
  color: var(--text);
}

.welcome-sub {
  margin: 6px 0 0;
  font-size: 13px;
  color: var(--text-muted);
}

.exec-section {
  margin-top: 20px;
}

.section-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text);
}

.section-sub {
  margin: 4px 0 12px;
  font-size: 12px;
  color: var(--text-dim);
}

.exec-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
  gap: 14px;
}
</style>
