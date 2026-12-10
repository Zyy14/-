<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import type { FormInstance, FormRules } from 'element-plus'
import { ElMessage } from 'element-plus'
import { api } from '../api/client'
import { useBatchesStore } from '../stores/batches'

const ZIP_KEY = 'prep_last_zip_start'

const visible = defineModel<boolean>({ default: false })
const store = useBatchesStore()
const formRef = ref<FormInstance>()
const submitting = ref(false)
const startNow = ref(true)
/** 用户手动改过料子目录后，不再跟着批次名自动改 */
const dirTouched = ref(false)
const zipHint = ref('')

const form = reactive({
  name: '',
  tag: '',
  material_dir: '',
  zip_start: '',
  skip_compress: false,
})

const rules: FormRules = {
  name: [{ required: true, message: '请填写批次名', trigger: 'blur' }],
  material_dir: [
    { required: true, message: '请选择料子目录', trigger: 'change' },
    {
      validator: (_rule, value, callback) => {
        const v = String(value || '').trim()
        if (!v) {
          callback(new Error('请选择料子目录'))
          return
        }
        if (!knownDirs.value.includes(v)) {
          callback(new Error('只能选择已有料子目录，禁止手填不存在的路径'))
          return
        }
        callback()
      },
      trigger: 'change',
    },
  ],
  zip_start: [{ required: true, message: '请填写整理起始号', trigger: 'blur' }],
}

function monthPrefix(): string {
  return `${new Date().getMonth() + 1}月`
}

const knownDirs = ref<string[]>([])
const dirHint = ref('')
const lastSuggested = ref('')

async function loadMaterialDir(name: string) {
  try {
    const { data } = await api.get<{ dirs: string[]; suggested: string }>(
      '/api/batches/material-dirs',
      { params: { name } },
    )
    knownDirs.value = data.dirs
    lastSuggested.value = data.suggested
    if (!dirTouched.value) {
      form.material_dir = data.dirs.includes(data.suggested)
        ? data.suggested
        : data.dirs[0] || ''
    } else if (!data.dirs.includes(form.material_dir)) {
      form.material_dir = data.dirs[0] || ''
    }
    const exists = data.dirs.includes(form.material_dir)
    dirHint.value = exists
      ? `已匹配到现有目录（共 ${data.dirs.length} 个可选）`
      : data.dirs.length
        ? `建议目录还不存在，请从下拉里选真实目录：${data.dirs.join('、')}`
        : '料子资源里还没有批次目录，请先建好文件夹再来选'
  } catch {
    if (!dirTouched.value) {
      form.material_dir = ''
    }
    dirHint.value = '读料子目录失败，请核对路径'
  }
}

async function loadZipDefault() {
  try {
    const { data } = await api.get<{
      zip_start: string
      max_seen: number
      count: number
    }>('/api/batches/next-zip-start')
    form.zip_start = data.zip_start
    zipHint.value =
      data.max_seen > 0
        ? `根据已有最大 GGT-${data.max_seen}，建议从 ${data.zip_start} 起`
        : `还没有 GGT 编号，建议从 ${data.zip_start} 起`
  } catch {
    const cached = localStorage.getItem(ZIP_KEY) || ''
    form.zip_start = cached
    zipHint.value = cached
      ? '读历史编号失败，暂用本机上次填写的号'
      : '读历史编号失败，请手填起始号'
  }
}

async function applyDefaults() {
  form.name = monthPrefix()
  form.tag = form.name
  form.skip_compress = false
  startNow.value = true
  dirTouched.value = false
  lastSuggested.value = ''
  form.zip_start = ''
  zipHint.value = '正在读取历史 GGT 编号…'
  dirHint.value = '正在匹配料子目录…'
  formRef.value?.clearValidate()
  await Promise.all([loadZipDefault(), loadMaterialDir(form.name)])
}

watch(visible, (open) => {
  if (open) void applyDefaults()
})

watch(
  () => form.name,
  (name) => {
    form.tag = name.trim()
    if (!dirTouched.value) {
      void loadMaterialDir(name)
    }
  },
)

watch(
  () => form.material_dir,
  (dir) => {
    if (lastSuggested.value && dir !== lastSuggested.value) {
      dirTouched.value = true
    }
  },
)

async function submit() {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return
  if (!knownDirs.value.includes(form.material_dir.trim())) {
    ElMessage.error('请从已有料子目录中选择，不能手填不存在的路径')
    return
  }
  form.tag = form.name.trim()
  submitting.value = true
  try {
    const batch = await store.createBatch({ ...form, tag: form.tag })
    if (form.zip_start.trim()) {
      localStorage.setItem(ZIP_KEY, form.zip_start.trim())
    }
    if (startNow.value) {
      try {
        await store.startOcr(batch.id)
      } catch {
        ElMessage.warning('批次已创建，但启动 OCR 失败')
      }
    }
    ElMessage.success('已创建批次')
    visible.value = false
  } catch {
    ElMessage.error('创建批次失败')
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <el-dialog
    v-model="visible"
    title="新建批次"
    width="520px"
    destroy-on-close
  >
    <el-form
      ref="formRef"
      :model="form"
      :rules="rules"
      label-width="120px"
    >
      <el-form-item label="批次名" prop="name">
        <el-input
          v-model="form.name"
          placeholder="如 9月第一批次（已填月份前缀）"
        />
      </el-form-item>
      <el-form-item label="料子目录" prop="material_dir">
        <el-select
          v-model="form.material_dir"
          filterable
          placeholder="从已有料子资源目录里选"
          style="width: 100%"
          :disabled="!knownDirs.length"
        >
          <el-option
            v-for="dir in knownDirs"
            :key="dir"
            :label="dir"
            :value="dir"
          />
        </el-select>
        <div class="field-hint">{{ dirHint }}</div>
      </el-form-item>
      <el-form-item label="整理起始号" prop="zip_start">
        <el-input v-model="form.zip_start" placeholder="如 t1410" />
        <div class="field-hint">{{ zipHint }}</div>
      </el-form-item>
      <el-form-item label="跳过整理">
        <el-checkbox v-model="form.skip_compress">只做 OCR，不改名整理</el-checkbox>
      </el-form-item>
      <el-form-item>
        <el-checkbox v-model="startNow">创建后立即开始 OCR</el-checkbox>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button type="primary" :loading="submitting" @click="submit">
        创建
      </el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.field-hint {
  margin-top: 4px;
  font-size: 12px;
  color: var(--text-dim, #64748b);
  line-height: 1.4;
}
</style>
