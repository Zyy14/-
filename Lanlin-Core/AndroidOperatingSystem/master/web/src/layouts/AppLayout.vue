<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ArrowDown,
  Document,
  EditPen,
  Expand,
  Fold,
  FolderOpened,
  Grid,
  OfficeBuilding,
  PhoneFilled,
} from '@element-plus/icons-vue'
import { api } from '../api/client'
import SosDrawer from '../components/SosDrawer.vue'

const route = useRoute()
const collapsed = ref(false)
const sosOpen = ref(false)
const prepOpen = ref(true)
const backendOk = ref<boolean | null>(null)
let healthTimer: number | undefined

const asideWidth = computed(() => (collapsed.value ? '64px' : '240px'))

const pageTitle = computed(() => {
  if (route.path === '/duns') return '邓白氏看板'
  if (route.path === '/workbook') return '料子总表'
  if (route.path === '/logs') return '全局日志'
  return '准备阶段'
})

const healthTitle = computed(() => {
  if (backendOk.value === null) return '正在检测后端…'
  if (backendOk.value) {
    const host = window.location.hostname || '127.0.0.1'
    return `后端正常 · 本机/局域网可连（当前 ${host}）`
  }
  return '后端不通。请在本机跑：./scripts/dev.sh'
})

function isActive(path: string) {
  return route.path === path
}

function toggleCollapse() {
  collapsed.value = !collapsed.value
}

function togglePrep() {
  if (collapsed.value) {
    collapsed.value = false
    prepOpen.value = true
    return
  }
  prepOpen.value = !prepOpen.value
}

async function pollHealth() {
  try {
    const { data } = await api.get<{ ok: boolean }>('/api/health', {
      timeout: 2500,
    })
    const ok = Boolean(data?.ok)
    if (backendOk.value === false && ok) {
      ElMessage.success('后端已恢复')
    }
    backendOk.value = ok
  } catch {
    if (backendOk.value !== false) {
      ElMessage.error('后端挂了，请跑 ./scripts/dev.sh')
    }
    backendOk.value = false
  }
}

onMounted(() => {
  void pollHealth()
  healthTimer = window.setInterval(() => {
    void pollHealth()
  }, 5000)
})

onUnmounted(() => {
  if (healthTimer) window.clearInterval(healthTimer)
})
</script>

<template>
  <div class="layout">
    <div class="bg-blobs" aria-hidden="true">
      <div class="blob blob-a" />
      <div class="blob blob-b" />
    </div>

    <aside class="sidebar" :style="{ width: asideWidth, minWidth: asideWidth }">
      <div class="sidebar-logo">
        <div class="logo-mark">
          <svg width="18" height="18" viewBox="0 0 18 18" fill="none">
            <rect x="0" y="0" width="8" height="8" rx="2" fill="currentColor" opacity="0.9" />
            <rect x="10" y="0" width="8" height="8" rx="2" fill="currentColor" opacity="0.5" />
            <rect x="0" y="10" width="8" height="8" rx="2" fill="currentColor" opacity="0.5" />
            <rect x="10" y="10" width="8" height="8" rx="2" fill="currentColor" opacity="0.9" />
          </svg>
        </div>
        <div v-show="!collapsed" class="logo-text">
          <span class="logo-title">平台运营中心</span>
          <span class="logo-subtitle">Ops Console</span>
        </div>
      </div>

      <nav class="sidebar-nav">
        <div class="nav-group">
          <button class="nav-item" type="button" @click="togglePrep">
            <div class="nav-item-inner">
              <el-icon :size="16"><FolderOpened /></el-icon>
              <span v-show="!collapsed" class="nav-label">准备阶段</span>
              <el-icon v-show="!collapsed" class="chevron" :class="{ open: prepOpen }">
                <ArrowDown />
              </el-icon>
            </div>
          </button>
          <div v-show="prepOpen && !collapsed" class="nav-children">
            <router-link
              to="/"
              class="nav-item child"
              :class="{ active: isActive('/') }"
            >
              <div class="nav-item-inner">
                <el-icon :size="15"><FolderOpened /></el-icon>
                <span class="nav-label">批次总览</span>
              </div>
            </router-link>
            <router-link
              to="/duns"
              class="nav-item child"
              :class="{ active: isActive('/duns') }"
            >
              <div class="nav-item-inner">
                <el-icon :size="15"><OfficeBuilding /></el-icon>
                <span class="nav-label">邓白氏看板</span>
              </div>
            </router-link>
            <router-link
              to="/workbook"
              class="nav-item child"
              :class="{ active: isActive('/workbook') }"
            >
              <div class="nav-item-inner">
                <el-icon :size="15"><Grid /></el-icon>
                <span class="nav-label">料子总表</span>
              </div>
            </router-link>
          </div>
        </div>

        <div class="nav-item disabled" title="即将接入">
          <div class="nav-item-inner">
            <el-icon :size="16"><EditPen /></el-icon>
            <span v-show="!collapsed" class="nav-label">注册阶段</span>
          </div>
        </div>

        <router-link
          to="/logs"
          class="nav-item"
          :class="{ active: isActive('/logs') }"
        >
          <div class="nav-item-inner">
            <el-icon :size="16"><Document /></el-icon>
            <span v-show="!collapsed" class="nav-label">全局日志</span>
          </div>
        </router-link>
      </nav>

      <button class="collapse-btn" type="button" @click="toggleCollapse">
        <el-icon>
          <Expand v-if="collapsed" />
          <Fold v-else />
        </el-icon>
        <span v-show="!collapsed">折叠侧栏</span>
      </button>
    </aside>

    <div class="main-wrapper">
      <header class="topbar">
        <div class="topbar-left">
          <span class="topbar-slash">/</span>
          <h1 class="page-title">{{ pageTitle }}</h1>
        </div>
        <button
          class="health"
          type="button"
          :title="healthTitle"
          :class="{
            ok: backendOk === true,
            bad: backendOk === false,
            wait: backendOk === null,
          }"
          @click="pollHealth"
        >
          <span class="health-dot" />
          <span class="health-label">
            {{ backendOk === true ? '服务正常' : backendOk === false ? '服务异常' : '检测中' }}
          </span>
        </button>
      </header>
      <main class="page-content">
        <router-view />
      </main>
    </div>

    <button class="sos-fab" type="button" aria-label="SOS" @click="sosOpen = true">
      <el-icon :size="22"><PhoneFilled /></el-icon>
    </button>
    <SosDrawer v-model="sosOpen" />
  </div>
</template>

<style scoped>
.layout {
  display: flex;
  height: 100vh;
  width: 100%;
  position: relative;
  background: var(--bg);
  color: var(--text);
  overflow: hidden;
}

.bg-blobs {
  position: fixed;
  inset: 0;
  pointer-events: none;
  z-index: 0;
  overflow: hidden;
}

.blob {
  position: absolute;
  border-radius: 50%;
  filter: blur(100px);
}

.blob-a {
  width: 480px;
  height: 480px;
  background: radial-gradient(circle, rgba(139, 92, 246, 0.1) 0%, transparent 70%);
  top: -80px;
  left: -60px;
}

.blob-b {
  width: 400px;
  height: 400px;
  background: radial-gradient(circle, rgba(168, 85, 247, 0.07) 0%, transparent 70%);
  bottom: -60px;
  right: -40px;
}

.sidebar {
  display: flex;
  flex-direction: column;
  background: rgba(7, 8, 17, 0.6);
  backdrop-filter: blur(24px) saturate(180%);
  -webkit-backdrop-filter: blur(24px) saturate(180%);
  border-right: 1px solid var(--border);
  overflow: hidden;
  z-index: 20;
  transition: width 0.2s ease, min-width 0.2s ease;
}

.sidebar-logo {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 22px 16px 20px;
  border-bottom: 1px solid var(--border-subtle);
}

.logo-mark {
  width: 36px;
  height: 36px;
  min-width: 36px;
  background: linear-gradient(135deg, #8b5cf6 0%, #5e2fd6 100%);
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  box-shadow: 0 4px 16px rgba(139, 92, 246, 0.4);
}

.logo-title {
  display: block;
  font-size: 13px;
  font-weight: 700;
  color: var(--text);
  line-height: 1.2;
  white-space: nowrap;
}

.logo-subtitle {
  display: block;
  font-size: 10px;
  font-weight: 500;
  color: var(--text-dim);
  letter-spacing: 0.08em;
  text-transform: uppercase;
  margin-top: 1px;
}

.sidebar-nav {
  flex: 1;
  padding: 12px 10px;
  overflow-y: auto;
}

.nav-item {
  display: block;
  text-decoration: none;
  margin-bottom: 3px;
  overflow: hidden;
  width: 100%;
  border: 0;
  background: transparent;
  padding: 0;
  text-align: left;
  font: inherit;
}

.nav-item-inner {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 10px;
  border-radius: var(--radius-sm);
  color: var(--text-muted);
  cursor: pointer;
  white-space: nowrap;
  transition: background 0.15s, color 0.15s;
  position: relative;
}

.nav-item-inner::before {
  content: '';
  position: absolute;
  left: 0;
  top: 50%;
  transform: translateY(-50%) scaleY(0);
  width: 3px;
  height: 60%;
  background: var(--primary);
  border-radius: 0 2px 2px 0;
  transition: transform 0.15s cubic-bezier(0.34, 1.56, 0.64, 1);
}

.nav-item:hover .nav-item-inner {
  background: var(--bg-hover);
  color: var(--text);
}

.nav-item.active .nav-item-inner {
  background: var(--bg-active);
  color: var(--primary-light);
}

.nav-item.active .nav-item-inner::before {
  transform: translateY(-50%) scaleY(1);
}

.nav-item.disabled .nav-item-inner {
  opacity: 0.4;
  cursor: not-allowed;
}

.nav-label {
  font-size: 13.5px;
  font-weight: 500;
  flex: 1;
}

.chevron {
  font-size: 12px;
  transition: transform 0.15s;
  opacity: 0.6;
}

.chevron.open {
  transform: rotate(180deg);
}

.nav-children {
  padding-left: 10px;
  margin-bottom: 6px;
}

.nav-item.child .nav-item-inner {
  padding: 7px 10px;
}

.nav-item.child .nav-label {
  font-size: 13px;
}

.collapse-btn {
  margin: 8px 10px 14px;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-dim);
  cursor: pointer;
  font-size: 13px;
}

.collapse-btn:hover {
  background: var(--bg-hover);
  color: var(--text);
}

.main-wrapper {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  min-width: 0;
  position: relative;
  z-index: 1;
}

.topbar {
  height: 58px;
  min-height: 58px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 28px;
  background: rgba(7, 8, 17, 0.5);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  border-bottom: 1px solid var(--border);
  flex-shrink: 0;
}

.topbar-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.topbar-slash {
  font-size: 18px;
  color: var(--text-dim);
  font-weight: 300;
}

.page-title {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--text);
}

.health {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(255, 255, 255, 0.03);
  border-radius: 999px;
  padding: 6px 12px;
  color: var(--text-muted);
  cursor: pointer;
  font: inherit;
  font-size: 12px;
}

.health:hover {
  background: rgba(255, 255, 255, 0.06);
}

.health-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #64748b;
}

.health.ok {
  border-color: rgba(52, 211, 153, 0.35);
  color: #6ee7b7;
}

.health.ok .health-dot {
  background: #34d399;
  box-shadow: 0 0 0 3px rgba(52, 211, 153, 0.2);
}

.health.bad {
  border-color: rgba(248, 113, 113, 0.4);
  color: #fca5a5;
}

.health.bad .health-dot {
  background: #f87171;
  box-shadow: 0 0 0 3px rgba(248, 113, 113, 0.2);
}

.health.wait .health-dot {
  animation: health-blink 1.2s ease-in-out infinite;
}

@keyframes health-blink {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.35;
  }
}

.page-content {
  flex: 1;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 28px;
}

.sos-fab {
  position: fixed;
  right: 28px;
  bottom: 28px;
  z-index: 2000;
  width: 58px;
  height: 58px;
  border: none;
  border-radius: 50%;
  background: #f43f5e;
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 6px 20px rgba(244, 63, 94, 0.5);
  cursor: pointer;
}

.sos-fab:hover {
  background: #e11d48;
  transform: translateY(-1px);
}
</style>
