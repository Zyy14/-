<script setup lang="ts">
import { nextTick, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { PhoneFilled, Promotion } from '@element-plus/icons-vue'
import { api } from '../api/client'

interface SosMessage {
  id: string
  text: string
  source: string
  created_at: string
}

const visible = defineModel<boolean>({ default: false })
const messages = ref<SosMessage[]>([])
const text = ref('')
const sending = ref(false)
const listRef = ref<HTMLElement | null>(null)

function formatTime(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleString()
}

function sourceLabel(source: string): string {
  if (source === 'ui') return '我'
  if (source === 'ops') return '值班'
  if (source === 'feishu') return '飞书'
  return source
}

async function scrollBottom() {
  await nextTick()
  const el = listRef.value
  if (el) el.scrollTop = el.scrollHeight
}

async function load() {
  try {
    const { data } = await api.get<SosMessage[]>('/api/sos/messages')
    messages.value = data
    await scrollBottom()
  } catch {
    ElMessage.error('加载 SOS 消息失败（请确认后端已启动）')
  }
}

async function send() {
  const payload = text.value.trim()
  if (!payload || sending.value) return
  sending.value = true
  try {
    await api.post<SosMessage>('/api/sos/messages', { text: payload })
    text.value = ''
    await load()
  } catch {
    ElMessage.error('发送失败')
  } finally {
    sending.value = false
  }
}

onMounted(load)
watch(visible, (open) => {
  if (open) void load()
})
</script>

<template>
  <el-drawer
    v-model="visible"
    direction="rtl"
    size="380px"
    :with-header="false"
    class="sos-drawer"
  >
    <div class="sos-shell">
      <header class="sos-header">
        <div class="sos-header-icon">
          <el-icon :size="18"><PhoneFilled /></el-icon>
        </div>
        <div>
          <div class="sos-title">SOS 支援通道</div>
          <div class="sos-sub">控制台 → 飞书群（单向）</div>
        </div>
      </header>

      <div ref="listRef" class="sos-list">
        <div v-if="!messages.length" class="sos-empty">
          还没有消息。描述卡在哪一步，会推到飞书群；群里回复暂不会回写这里。
        </div>
        <div
          v-for="msg in messages"
          :key="msg.id"
          class="sos-item"
          :class="msg.source === 'ui' ? 'mine' : 'theirs'"
        >
          <div class="sos-meta">
            {{ sourceLabel(msg.source) }} · {{ formatTime(msg.created_at) }}
          </div>
          <div class="sos-bubble">{{ msg.text }}</div>
        </div>
      </div>

      <div class="sos-compose">
        <el-input
          v-model="text"
          type="textarea"
          :rows="3"
          resize="none"
          placeholder="描述问题，Enter 发送"
          @keydown.enter.exact.prevent="send"
        />
        <el-button
          type="primary"
          :loading="sending"
          :disabled="!text.trim()"
          @click="send"
        >
          <el-icon class="btn-icon"><Promotion /></el-icon>
          发送
        </el-button>
      </div>
    </div>
  </el-drawer>
</template>

<style scoped>
.sos-shell {
  display: flex;
  flex-direction: column;
  height: 100%;
  margin: -20px;
  background: #0b0d18;
}

.sos-header {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 18px 16px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(248, 113, 113, 0.08);
}

.sos-header-icon {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f43f5e;
  color: #fff;
  box-shadow: 0 4px 14px rgba(244, 63, 94, 0.45);
}

.sos-title {
  font-size: 15px;
  font-weight: 700;
  color: #f1f5f9;
}

.sos-sub {
  margin-top: 2px;
  font-size: 11px;
  color: #94a3b8;
}

.sos-list {
  flex: 1;
  overflow: auto;
  padding: 14px 14px 8px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.sos-empty {
  color: #64748b;
  font-size: 13px;
  line-height: 1.5;
  padding: 12px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.03);
}

.sos-item {
  display: flex;
  flex-direction: column;
  max-width: 88%;
}

.sos-item.mine {
  align-self: flex-end;
  align-items: flex-end;
}

.sos-item.theirs {
  align-self: flex-start;
  align-items: flex-start;
}

.sos-meta {
  font-size: 11px;
  color: #64748b;
  margin-bottom: 4px;
}

.sos-bubble {
  padding: 10px 12px;
  border-radius: 12px;
  font-size: 13px;
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-word;
}

.sos-item.mine .sos-bubble {
  background: linear-gradient(135deg, #8b5cf6, #7c3aed);
  color: #fff;
  border-bottom-right-radius: 4px;
}

.sos-item.theirs .sos-bubble {
  background: rgba(255, 255, 255, 0.06);
  color: #e2e8f0;
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-bottom-left-radius: 4px;
}

.sos-compose {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 14px 16px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
}

.btn-icon {
  margin-right: 4px;
}
</style>
