// App 商店图批量生成 —— 前端（上传项目）
const allModels = window.MODELS || [];
// 仅剩上传生成一种模式；mode 恒为 'upload'，保留常量以兼容下游大量引用。
const mode = 'upload';
let currentProjectId = null;
let uploadProject = null;
let pollTimer = null;
// 最近一次生成任务里失败（被拦截/无图）的结果，叠加展示在画廊之后
let currentFailures = [];
// 多选模式：开启后项目列表显示复选框，可批量生成
let multiMode = false;

const $ = (sel) => document.querySelector(sel);

// ---------- 自定义标准化弹窗 (Alert/Confirm) ----------
function showModal(type, title, message) {
  return new Promise((resolve) => {
    const overlay = document.createElement('div');
    overlay.className = 'custom-modal-overlay';
    overlay.innerHTML = `
      <div class="custom-modal-box">
        <div class="custom-modal-title">${escapeHtml(title)}</div>
        <div class="custom-modal-content">${escapeHtml(message)}</div>
        <div class="custom-modal-actions">
          ${type === 'confirm' ? `<button class="secondary custom-modal-cancel">取消</button>` : ''}
          <button class="primary custom-modal-ok">确定</button>
        </div>
      </div>
    `;

    document.body.appendChild(overlay);

    // Force reflow
    overlay.offsetHeight;
    overlay.classList.add('show');

    const okBtn = overlay.querySelector('.custom-modal-ok');
    const cancelBtn = overlay.querySelector('.custom-modal-cancel');

    const close = (result) => {
      overlay.classList.remove('show');
      overlay.style.pointerEvents = 'none';
      setTimeout(() => {
        overlay.remove();
        resolve(result);
      }, 200);
    };

    okBtn.addEventListener('click', () => close(true));
    if (cancelBtn) {
      cancelBtn.addEventListener('click', () => close(false));
    }

    const handleKeydown = (e) => {
      if (e.key === 'Escape') {
        close(false);
        document.removeEventListener('keydown', handleKeydown);
      } else if (e.key === 'Enter') {
        close(true);
        document.removeEventListener('keydown', handleKeydown);
      }
    };
    document.addEventListener('keydown', handleKeydown);
  });
}

function showAlert(message, title = '提示') {
  return showModal('alert', title, message);
}

function showConfirm(message, title = '确认') {
  return showModal('confirm', title, message);
}

/**
 * 轻量非阻塞 toast：右下角浮层，带「去任务页」按钮。不复用 showModal 的遮罩，
 * 不阻塞后续操作。用于提交生成/批量生成后提示「已提交」并提供跳转任务 Tab。
 * @param {string} message 提示文案
 * @param {object} [opts]
 * @param {string} [opts.jobId] 关联任务 id（当前仅用于按钮存在性判断，跳转到任务 Tab 即可）
 * @param {number} [opts.duration] 自动消失毫秒数，默认 6000
 */
function showTaskToast(message, opts = {}) {
  const { jobId, duration = 6000 } = opts;
  let host = document.getElementById('task-toast-host');
  if (!host) {
    host = document.createElement('div');
    host.id = 'task-toast-host';
    host.className = 'task-toast-host';
    document.body.appendChild(host);
  }
  const toast = document.createElement('div');
  toast.className = 'task-toast';
  const msg = document.createElement('span');
  msg.className = 'task-toast-msg';
  msg.textContent = message;
  toast.appendChild(msg);

  let timer = null;
  const close = () => {
    if (timer) { clearTimeout(timer); timer = null; }
    toast.classList.remove('show');
    setTimeout(() => toast.remove(), 200);
  };

  const goBtn = document.createElement('button');
  goBtn.type = 'button';
  goBtn.className = 'task-toast-go';
  goBtn.textContent = '去任务页';
  goBtn.addEventListener('click', () => {
    if (typeof activateTab === 'function') activateTab('tasks');
    close();
  });
  toast.appendChild(goBtn);

  const closeBtn = document.createElement('button');
  closeBtn.type = 'button';
  closeBtn.className = 'task-toast-close';
  closeBtn.setAttribute('aria-label', '关闭');
  closeBtn.textContent = '×';
  closeBtn.addEventListener('click', close);
  toast.appendChild(closeBtn);

  host.appendChild(toast);
  // 触发进入动画（下一帧加 show 类）。
  requestAnimationFrame(() => toast.classList.add('show'));
  if (duration > 0) timer = setTimeout(close, duration);
  return close;
}

// 安全解析响应为 JSON：服务端若返回 HTML 错误页（如 404/500），
// 不抛出晦涩的 "Unexpected token '<'"，而是给出可读的状态码错误。
async function safeJson(r) {
  const text = await r.text();
  try {
    return JSON.parse(text);
  } catch {
    throw new Error(`服务异常 (HTTP ${r.status})`);
  }
}

function activeProduct() {
  return uploadProject;
}

// 打开编辑器时（弹窗尚未建好）的全屏 loading：返回一个移除函数。
function showOpenBusy(text = '加载中…') {
  const el = document.createElement('div');
  el.className = 'editor-open-busy';
  el.innerHTML = `<div class="spinner"></div><div class="editor-busy-text">${text}</div>`;
  document.body.appendChild(el);
  return () => el.remove();
}

// 在编辑器弹窗（.model-editor / .sticker-editor）上盖一层 loading 遮罩；
// 返回移除函数。box 传弹窗内层元素。
function showEditorBusy(box, text = '处理中…') {
  if (!box) return () => {};
  const el = document.createElement('div');
  el.className = 'editor-busy';
  el.innerHTML = `<div class="spinner"></div><div class="editor-busy-text">${text}</div>`;
  box.appendChild(el);
  return () => el.remove();
}

function uploadSrcUrl(pid, fname) {
  return `/upload_src/${encodeURIComponent(pid)}/${encodeURIComponent(fname)}`;
}

/** 顶部「模型」下拉框当前选项（生成 / 重试均以此为准，不用卡片上历史模型） */
function selectedColorFamily() {
  const panel = 'upload';
  const el = document.querySelector(`.color-family-select[data-panel="${panel}"]`);
  return el?.value || 'auto';
}

function selectedLayout() {
  const panel = 'upload';
  const el = document.querySelector(`.layout-select[data-panel="${panel}"]`);
  return el?.value || '';
}

function selectedTextStyle() {
  const panel = 'upload';
  const el = document.querySelector(`.text-style-select[data-panel="${panel}"]`);
  return el?.value || '';
}

function selectedFont() {
  const panel = 'upload';
  const el = document.querySelector(`.font-select[data-panel="${panel}"]`);
  const v = el?.value || '';
  // 「随机」(空串) 与「AI 抉择」(__ai__ 哨兵) 都归一为「不指定」，交后端
  // resolve_font 回落随机 / AI（ai_theme）链路；只有选具体字体才作为 override 下传。
  return v === '__ai__' ? '' : v;
}

function selectedModelSpec() {
  const panel = 'upload';
  const el = document.querySelector(`.model-spec-select[data-panel="${panel}"]`);
  return el?.value || '';
}

function selectedModelBackend() {
  const panel = 'upload';
  const el = document.querySelector(`.model-backend-select[data-panel="${panel}"]`);
  return el?.value || '';
}

function selectedFrameStyle() {
  const panel = 'upload';
  const el = document.querySelector(`.frame-style-select[data-panel="${panel}"]`);
  return el?.value || '';
}

function selectedGrade() {
  const panel = 'upload';
  const el = document.querySelector(`.grade-select[data-panel="${panel}"]`);
  return el?.value || '';
}

function selectedBgSource() {
  const panel = 'upload';
  const el = document.querySelector(`.bg-source-select[data-panel="${panel}"]`);
  return el?.value || 'ai';
}

function selectedBgPrompt() {
  const panel = 'upload';
  const el = document.querySelector(`.bg-prompt-select[data-panel="${panel}"]`);
  return el?.value || '';
}

/** 拉取可用布局，填充两个面板的布局下拉框。第一项为默认布局。 */
async function loadLayouts() {
  let items = [];
  try {
    const r = await fetch('/api/layouts');
    const data = await r.json();
    items = data.layouts || [];
  } catch {
    items = [{ id: 'centered_top', label: '居中吸顶（默认）' }];
  }
  window._LAYOUTS = items;  // 供结果卡 recompose 下拉同步取用
  document.querySelectorAll('.layout-select').forEach((sel) => {
    sel.innerHTML = items
      .map((it) => `<option value="${it.id}">${it.label}</option>`)
      .join('');
  });
}

/** 拉取可用文字样式预设，填充两个面板的下拉框。第一项为默认预设。 */
async function loadTextStyles() {
  let items = [];
  try {
    const r = await fetch('/api/text_styles');
    const data = await r.json();
    items = data.text_styles || [];
  } catch {
    items = [{ id: 'big_first', label: '超大首单词' }];
  }
  window._TEXT_STYLES = items;  // 供结果卡 recompose 下拉同步取用
  document.querySelectorAll('.text-style-select').forEach((sel) => {
    sel.innerHTML = items
      .map((it) => `<option value="${it.id}">${it.label}</option>`)
      .join('');
  });
}

/**
 * 拉取可用字体，填充两个面板的字体下拉框。
 * 固定首两项「随机（默认）」「AI 抉择」value 为空串：后端收到空 → 不传 font_id
 * override，回落 plan 28 随机 / plan 29 AI 链路。其余项为字体库具体 font_id。
 * 字体库为空时只展示「随机 / AI」两项，不报错（零漂移回落 None）。
 */
async function loadFonts() {
  let items = [];
  try {
    const r = await fetch('/api/fonts');
    const data = await r.json();
    items = data.fonts || [];
  } catch {
    items = [];
  }
  window._FONTS = items;
  const head = '<option value="" selected>随机（默认）</option><option value="__ai__">AI 抉择</option>';
  document.querySelectorAll('.font-select').forEach((sel) => {
    sel.innerHTML = head + items
      .map((it) => `<option value="${it.id}">${it.label}</option>`)
      .join('');
  });
}

/** 拉取可用模特预设，填充两个面板的下拉框。第一项为默认（右下大）。 */
async function loadModelSpecs() {
  let items = [];
  try {
    const r = await fetch('/api/model_specs');
    const data = await r.json();
    items = data.model_specs || [];
  } catch {
    items = [{ id: 'right_large', label: '右侧大（默认）' }];
  }
  window._MODEL_SPECS = items;  // 供结果卡 recompose 下拉同步取用
  document.querySelectorAll('.model-spec-select').forEach((sel) => {
    sel.innerHTML = items
      .map((it) => `<option value="${it.id}">${it.label}</option>`)
      .join('');
  });
}

/** 拉取截图边框样式，填充两个面板的下拉框。第一项为默认「自动（跟随背景）」。 */
async function loadFrameStyles() {
  let items = [];
  try {
    const r = await fetch('/api/frame_styles');
    const data = await r.json();
    items = data.frame_styles || [];
  } catch {
    items = [{ id: 'auto', label: '自动（跟随背景）' }];
  }
  window._FRAME_STYLES = items;  // 供结果卡 recompose 下拉同步取用
  document.querySelectorAll('.frame-style-select').forEach((sel) => {
    sel.innerHTML = items
      .map((it) => `<option value="${it.id}">${it.label}</option>`)
      .join('');
  });
}

/** 拉取模特生成后端，填充两个面板的下拉框。第一项为默认（Gemini 原生）。 */
async function loadModelBackends() {
  let items = [];
  try {
    const r = await fetch('/api/model_backends');
    const data = await r.json();
    items = data.model_backends || [];
  } catch {
    items = [{ id: 'gemini', label: 'Gemini 原生（默认）' }];
  }
  window._MODEL_BACKENDS = items;  // 供结果卡 recompose 下拉同步取用
  document.querySelectorAll('.model-backend-select').forEach((sel) => {
    sel.innerHTML = items
      .map((it) => `<option value="${it.id}">${it.label}</option>`)
      .join('');
  });
}

/** 拉取人像策略级别池，填充所有 .grade-select 下拉。缺省选 8 级（现状）。 */
async function loadGrades() {
  let items = [];
  try {
    const r = await fetch('/api/grades');
    const data = await r.json();
    items = data.grades || [];
  } catch {
    items = [{ id: '8', label: '8级 — 每页外放（现状）' }];
  }
  window._GRADES = items;  // 供项目设置下拉同步取用
  document.querySelectorAll('.grade-select, .project-grade-select').forEach((sel) => {
    const prev = sel.value;
    sel.innerHTML = items
      .map((it) => `<option value="${it.id}">${it.label}</option>`)
      .join('');
    // 保留原选中项；无原值时兜底 8 级（每页外放），否则浏览器会默认选到列表首项
    // 5 级（无人像），导致批量静默不放角落模特。与 project-grade-select 的
    // proj.grade || '8' 兜底保持一致。
    if (prev && items.some((it) => it.id === prev)) sel.value = prev;
    else if (items.some((it) => it.id === '8')) sel.value = '8';
  });
}

/** 拉取背景 prompt 池，填充两个面板的下拉框。第一项为默认（橙粉撞色）。 */
async function loadBgPrompts() {
  let items = [];
  try {
    const r = await fetch('/api/bg_prompts');
    const data = await r.json();
    items = data.bg_prompts || [];
  } catch {
    items = [{ id: 'clash_orange_pink', label: '橙粉撞色（默认）' }];
  }
  window._BG_PROMPTS = items;  // 供结果卡 recompose 下拉同步取用
  document.querySelectorAll('.bg-prompt-select').forEach((sel) => {
    const prev = sel.value;
    sel.innerHTML = items
      .map((it) => `<option value="${it.id}">${it.label}</option>`)
      .join('');
    // 刷新后尽量保留原选中项（如刚上传新条目时由调用方改写）。
    if (prev && items.some((it) => it.id === prev)) sel.value = prev;
  });
}

/** 上传一张背景图样本 → 多模态反推出描述片段入池 → 刷新下拉并默认选中新条目。 */
async function inferBgPromptFromUpload(input) {
  const file = input.files && input.files[0];
  if (!file) return;
  const fd = new FormData();
  fd.append('bg', file);
  input.disabled = true;
  try {
    const r = await fetch('/api/bg_prompts/infer', { method: 'POST', body: fd });
    const data = await safeJson(r);
    if (!r.ok || data.error) throw new Error(data.error || '背景反推失败');
    const item = data.item || {};
    await loadBgPrompts();
    // 刷新后把两个面板的背景描述下拉默认切到新入池条目。
    if (item.id) {
      document.querySelectorAll('.bg-prompt-select').forEach((sel) => {
        if (Array.from(sel.options).some((o) => o.value === item.id)) sel.value = item.id;
      });
    }
    await showAlert(`已入池：${item.label || '新背景描述'}`, '上传成功');
  } catch (err) {
    await showAlert('上传背景入池失败: ' + err.message);
  } finally {
    input.disabled = false;
    input.value = '';  // 允许再次选同一文件触发 change
  }
}

/** 绑定两个面板的「上传背景图入池」file input。 */
function initBgPromptInfer() {
  document.querySelectorAll('.bg-prompt-infer-input').forEach((inp) => {
    inp.addEventListener('change', () => inferBgPromptFromUpload(inp));
  });
}

/** 本地上传背景时，显示上传面板的「整项目兜底背景」入口；否则隐藏。 */
function syncBgSourceUI() {
  const upload = selectedBgSource() === 'upload' && mode === 'upload';
  const hint = document.getElementById('bg-upload-hint');
  const label = document.getElementById('bg-global-label');
  if (hint) hint.style.display = upload ? '' : 'none';
  if (label) label.style.display = upload ? '' : 'none';
  document.querySelectorAll('.slot-bg').forEach((el) => {
    el.style.display = upload ? '' : 'none';
  });
}

function selectedModelId() {
  const el = document.getElementById('model-select');
  return el?.value || '';
}

function modelShort(m) {
  return (m || '').replace('gemini-', '').replace('-image', '');
}

// 实际模特模式（person_strategy）中文标签。溯源用：反映合成「实际落地」的
// 模特形态，而非 planner 的计划值。未知值原样回显。
function personStrategyLabel(s) {
  return ({
    breakout: '内嵌突破',
    in_frame: '内嵌',
    corner: '角落美女',
    none: '无人像',
  })[s] || s;
}

// ---------- 上传槽位 ----------
function initSlots() {
  const el = $('#slots');
  el.innerHTML = '';
  for (let i = 1; i <= 4; i++) {
    const slot = document.createElement('div');
    slot.className = 'slot';
    slot.dataset.index = String(i);
    slot.innerHTML = `
      <div class="slot-head">图 ${i} · ${i <= 3 ? '女性' : '男性'}</div>
      <label class="slot-preview">
        <input type="file" accept="image/png,image/jpeg,image/webp" hidden />
        <div class="slot-thumb" data-idx="${i}">点击上传</div>
      </label>
      <input type="text" class="slot-title" placeholder="英文标题（可选）" data-idx="${i}" />
      <label class="slot-bg" data-idx="${i}" style="display:none">该页背景（可选）
        <input type="file" class="slot-bg-input" accept="image/png,image/jpeg,image/webp" data-idx="${i}" />
      </label>
      <details class="slot-advanced" data-idx="${i}">
        <summary>高级（逐页精调）</summary>
        <label>文案
          <select class="slot-headline" data-idx="${i}">
            <option value="on" selected>开</option>
            <option value="off">关</option>
          </select>
        </label>
        <label>贴纸
          <select class="slot-stickers" data-idx="${i}">
            <option value="on" selected>开</option>
            <option value="off">关</option>
          </select>
        </label>
        <label>角落模特
          <select class="slot-corner" data-idx="${i}">
            <option value="auto" selected>自动</option>
            <option value="on">强制开</option>
            <option value="off">强制关</option>
          </select>
        </label>
        <label>屏内换人
          <select class="slot-replace" data-idx="${i}">
            <option value="auto" selected>自动</option>
            <option value="on">强制开</option>
            <option value="off">强制关</option>
          </select>
        </label>
        <label>模特预设
          <select class="slot-model" data-idx="${i}">
            <option value="" selected>跟随全局</option>
          </select>
        </label>
        <label class="slot-model">该页人物图（可选，供两步共用）
          <input type="file" class="slot-model-input" accept="image/png,image/jpeg,image/webp" data-idx="${i}" />
          <div class="slot-model-thumb" data-idx="${i}"></div>
        </label>
        <div class="slot-breakout" data-idx="${i}" title="仅突破式内嵌页（replace_style=breakout）生效">
          <label>突破·冲出比例
            <input type="range" class="slot-bk-overshoot" data-idx="${i}"
                   min="0" max="0.5" step="0.05" value="0.3" />
          </label>
          <label>突破·水平位置
            <select class="slot-bk-align" data-idx="${i}">
              <option value="center" selected>中</option>
              <option value="left">左</option>
              <option value="right">右</option>
            </select>
          </label>
          <label>突破·缩放
            <input type="range" class="slot-bk-scale" data-idx="${i}"
                   min="0.7" max="1.5" step="0.05" value="1" />
          </label>
        </div>
      </details>`;
    el.appendChild(slot);
  }

  el.querySelectorAll('.slot-preview input[type="file"]').forEach((inp) => {
    inp.addEventListener('change', () => {
      const file = inp.files[0];
      const thumb = inp.closest('.slot').querySelector('.slot-thumb');
      if (!file) return;
      thumb.innerHTML = '';
      const img = document.createElement('img');
      img.src = URL.createObjectURL(file);
      thumb.appendChild(img);
    });
  });

  el.querySelectorAll('.slot-model-input').forEach((inp) => {
    inp.addEventListener('change', () => {
      const file = inp.files[0];
      const thumb = inp.closest('.slot').querySelector('.slot-model-thumb');
      if (!thumb) return;
      thumb.innerHTML = '';
      if (!file) return;
      const img = document.createElement('img');
      img.src = URL.createObjectURL(file);
      thumb.appendChild(img);
    });
  });

  // 逐页 .slot-model 已插入 DOM，注入「跟随全局 + 各预设」选项。
  fillPerPageModelSelects();
}

function collectUploadForm() {
  const titles = [];
  for (let i = 1; i <= 4; i++) {
    titles.push(($(`input.slot-title[data-idx="${i}"]`)?.value || '').trim());
  }
  return {
    name: ($('#proj-name').value || '').trim() || '未命名项目',
    description: ($('#proj-theme')?.value || '').trim(),
    titles,
  };
}

function renderProfile(profile) {
  const panel = $('#profile-panel');
  const body = $('#profile-body');
  if (!panel || !body) return;
  panel.style.display = '';
  if (!profile) {
    body.textContent = '暂无画像。填写上方「App 描述」并保存后，会自动派生；或点「重新生成」。';
    return;
  }
  const motifs = (profile.key_motifs || []).map((m) => m.label || m.subject).join('、');
  const rows = [];
  if (profile.positioning) rows.push(`<b>定位：</b>${profile.positioning}`);
  if (motifs) rows.push(`<b>贴纸主体：</b>${motifs}`);
  // 模特场景拆两片：屏内换人(完整实景) / 右下角模特(主题道具点缀)；旧画像回落 lifestyle_scene。
  const inScreen = profile.in_screen_scene || profile.lifestyle_scene;
  const corner = profile.corner_motif || profile.lifestyle_scene;
  if (inScreen) rows.push(`<b>屏内场景：</b>${inScreen}`);
  if (corner) rows.push(`<b>角落模特：</b>${corner}`);
  if (profile.mood_tone) rows.push(`<b>情绪调性：</b>${profile.mood_tone}`);
  body.innerHTML = rows.length ? rows.join('<br>') : '画像为空。';
}

async function loadProfile(pid) {
  const panel = $('#profile-panel');
  if (panel) panel.style.display = '';
  try {
    const r = await fetch(`/api/project/${pid}/profile`);
    const data = await r.json();
    renderProfile(data.profile);
    const pkgInp = $('#package-name-input');
    if (pkgInp) pkgInp.value = data.package_name || '';
  } catch (e) {
    renderProfile(null);
  }
}

async function regenProfile() {
  if (!currentProjectId) {
    showModal('alert', '提示', '请先保存项目再生成画像。');
    return;
  }
  const btn = $('#profile-regen');
  if (btn) { btn.disabled = true; btn.textContent = '生成中…'; }
  try {
    const fd = new FormData();
    fd.append('regenerate', '1');
    const r = await fetch(`/api/project/${currentProjectId}/profile`, { method: 'POST', body: fd });
    const data = await r.json();
    if (!r.ok || !data.ok) throw new Error(data.error || '生成失败');
    renderProfile(data.profile);
  } catch (e) {
    showModal('alert', '画像生成失败', e.message || String(e));
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '重新生成'; }
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const btn = $('#profile-regen');
  if (btn) btn.addEventListener('click', regenProfile);
  // 项目默认级别：改选即持久化到 meta.grade（复用 profile POST）。
  const gradeSel = document.querySelector('.project-grade-select');
  if (gradeSel) gradeSel.addEventListener('change', saveProjectGrade);
  // 包名：失焦 / 回车即持久化到 meta.package_name（复用 profile POST）。
  const pkgInp = $('#package-name-input');
  if (pkgInp) {
    pkgInp.addEventListener('blur', savePackageName);
    pkgInp.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') { e.preventDefault(); pkgInp.blur(); }
    });
  }
});

/** 把项目设置区的「默认级别」写回 meta.grade（复用 profile POST 表单）。 */
async function saveProjectGrade() {
  if (!currentProjectId) return;
  const sel = document.querySelector('.project-grade-select');
  if (!sel) return;
  try {
    const fd = new FormData();
    fd.append('grade', sel.value || '');
    await fetch(`/api/project/${currentProjectId}/profile`, { method: 'POST', body: fd });
  } catch (e) {
    // 静默失败：下次保存/切项目会重试；不阻塞其它编辑。
  }
}

/** 把包名写回 meta.package_name（复用 profile POST 表单，仿 grade 字段，plan 109）。 */
async function savePackageName() {
  if (!currentProjectId) return;
  const inp = $('#package-name-input');
  if (!inp) return;
  try {
    const fd = new FormData();
    fd.append('package_name', inp.value || '');
    await fetch(`/api/project/${currentProjectId}/profile`, { method: 'POST', body: fd });
  } catch (e) {
    // 静默失败：下次保存/切项目会重试；不阻塞其它编辑。
  }
}

/**
 * 过审状态徽标（纯函数，plan 113）。据 review.status 输出对应文案 + class 的
 * <span class="review-badge review-<status>">；review 为空 / 无 status 时返回空串。
 * status → 视觉：approved 绿✓ · reviewing 灰进行中 · closed 深灰已结束 ·
 * delisted 橙下架 · pending 浅灰待处理。
 */
function reviewBadgeHtml(review) {
  if (!review || !review.status) return '';
  const map = {
    approved: '✓ 已过审',
    reviewing: '审核中',
    closed: '已结束',
    delisted: '已下架',
    pending: '待处理',
  };
  const status = String(review.status);
  const label = map[status] || status;
  return `<span class="review-badge review-${escapeHtml(status)}">${escapeHtml(label)}</span>`;
}

function fillUploadForm(proj) {
  $('#up-title').textContent = projectDisplayName(proj.name, proj.package_name);
  $('#proj-name').value = proj.name;
  // 文本域承载 App 描述（输入）：新字段 description 优先，旧项目回落 theme（软迁移）。
  if ($('#proj-theme')) $('#proj-theme').value = proj.description || proj.theme || '';
  currentProjectId = proj.id;
  // 项目默认级别：回读 meta.grade，缺省选 8 级。
  const gradeSel = document.querySelector('.project-grade-select');
  if (gradeSel) gradeSel.value = proj.grade || '8';
  // 包名：回读 meta.package_name，缺省空串。
  const pkgInp = $('#package-name-input');
  if (pkgInp) pkgInp.value = proj.package_name || '';
  // 产品画像：已缓存则直接渲染，否则拉取（GET 会按需现派生）。
  if (proj.profile) renderProfile(proj.profile);
  else if (proj.id) loadProfile(proj.id);
  (proj.pages || []).forEach((pg) => {
    const i = pg.index;
    const titleInp = $(`input.slot-title[data-idx="${i}"]`);
    if (titleInp) titleInp.value = pg.title || '';
    if (pg.file) {
      const thumb = $(`.slot-thumb[data-idx="${i}"]`);
      if (thumb) {
        thumb.innerHTML = `<img src="${uploadSrcUrl(proj.id, pg.file)}" alt="图${i}" />`;
      }
    }
    // 恢复该页人物图缩略图
    if (pg.model_override) {
      const mthumb = $(`.slot-model-thumb[data-idx="${i}"]`);
      if (mthumb) {
        mthumb.innerHTML = `<img src="${uploadSrcUrl(proj.id, pg.model_override)}" alt="人物图${i}" />`;
      }
    }
    // 恢复显隐三态/开关（持久化值）；缺省回到默认。
    const ov = pg.overrides || {};
    const setSel = (cls, val, dflt) => {
      const sel = $(`select.${cls}[data-idx="${i}"]`);
      if (sel) sel.value = val || dflt;
    };
    setSel('slot-headline', ov.headline, 'on');
    setSel('slot-stickers', ov.stickers, 'on');
    setSel('slot-corner', ov.corner_model, 'auto');
    setSel('slot-replace', ov.screen_replace, 'auto');
    setSel('slot-model', ov.model_spec, '');
    // 突破式几何三参：缺省回到默认（0.3/center/1）。
    const setInput = (cls, val, dflt) => {
      const inp = $(`input.${cls}[data-idx="${i}"]`);
      if (inp) inp.value = (val != null ? val : dflt);
    };
    setInput('slot-bk-overshoot', ov.breakout_overshoot, 0.3);
    setSel('slot-bk-align', ov.breakout_h_align, 'center');
    setInput('slot-bk-scale', ov.breakout_scale_mul, 1);
  });
}

/** 给所有逐页 .slot-model 注入「跟随全局 + 各预设」选项。多次调用幂等。 */
async function fillPerPageModelSelects() {
  let items = [];
  try {
    const r = await fetch('/api/model_specs');
    const data = await r.json();
    items = data.model_specs || [];
  } catch {
    items = [];
  }
  const opts =
    `<option value="">跟随全局</option>` +
    items.map((it) => `<option value="${it.id}">${it.label}</option>`).join('');
  document.querySelectorAll('select.slot-model').forEach((sel) => {
    const cur = sel.value;
    sel.innerHTML = opts;
    if (cur) sel.value = cur;
  });
}

/** 读取单页四个 select，返回非默认字段组成的 override；全默认返回 null。 */
function collectPageOverride(i) {
  const get = (cls) => $(`select.${cls}[data-idx="${i}"]`)?.value;
  const headline = get('slot-headline');
  const stickers = get('slot-stickers');
  const corner = get('slot-corner');
  const replace = get('slot-replace');
  const modelSpec = get('slot-model');
  const getInput = (cls) => $(`input.${cls}[data-idx="${i}"]`)?.value;
  const bkOvershoot = getInput('slot-bk-overshoot');
  const bkAlign = $(`select.slot-bk-align[data-idx="${i}"]`)?.value;
  const bkScale = getInput('slot-bk-scale');
  const ov = {};
  if (headline === 'off') ov.headline = 'off';
  if (stickers === 'off') ov.stickers = 'off';
  if (corner && corner !== 'auto') ov.corner_model = corner;
  if (replace && replace !== 'auto') ov.screen_replace = replace;
  if (modelSpec) ov.model_spec = modelSpec;
  // 突破式几何三参：仅在非默认值时写入 override（默认 0.3/center/1 时省略，零漂移）。
  if (bkOvershoot != null && bkOvershoot !== '' && Number(bkOvershoot) !== 0.3) {
    ov.breakout_overshoot = Number(bkOvershoot);
  }
  if (bkAlign && bkAlign !== 'center') ov.breakout_h_align = bkAlign;
  if (bkScale != null && bkScale !== '' && Number(bkScale) !== 1) {
    ov.breakout_scale_mul = Number(bkScale);
  }
  return Object.keys(ov).length ? ov : null;
}

/** 收集全部页的 override，全默认的页省略。返回 {页号: {...}}。 */
function collectPageOverrides() {
  const out = {};
  for (let i = 1; i <= 4; i++) {
    const ov = collectPageOverride(i);
    if (ov) out[String(i)] = ov;
  }
  return out;
}

async function saveProject() {
  const { name, titles, description } = collectUploadForm();
  const fd = new FormData();
  fd.append('name', name);
  fd.append('titles', JSON.stringify(titles));
  fd.append('description', description);
  if (currentProjectId) fd.append('project_id', currentProjectId);

  for (let i = 1; i <= 4; i++) {
    const inp = document.querySelector(`.slot[data-index="${i}"] .slot-preview input[type="file"]`);
    if (inp?.files[0]) fd.append(`file_${i}`, inp.files[0]);
    // 该页本地背景（可选）
    const bgInp = document.querySelector(`.slot[data-index="${i}"] .slot-bg-input`);
    if (bgInp?.files[0]) fd.append(`bg_${i}`, bgInp.files[0]);
    // 该页本地人物图（可选）：供屏内换人与角落模特两步共用
    const modelInp = document.querySelector(`.slot[data-index="${i}"] .slot-model-input`);
    if (modelInp?.files[0]) fd.append(`model_${i}`, modelInp.files[0]);
  }
  // 整项目兜底背景（可选）
  const gInp = document.getElementById('bg-global-input');
  if (gInp?.files[0]) fd.append('bg_global', gInp.files[0]);
  // 整项目兜底人物图（可选）
  const gModelInp = document.getElementById('model-global-input');
  if (gModelInp?.files[0]) fd.append('model_global', gModelInp.files[0]);
  // 显隐三态/开关（持久化）：全默认页省略
  fd.append('page_overrides', JSON.stringify(collectPageOverrides()));

  const r = await fetch('/api/upload', { method: 'POST', body: fd });
  const data = await r.json();
  if (!r.ok || data.error) throw new Error(data.error || '上传失败');
  currentProjectId = data.project.id;
  uploadProject = {
    id: data.project.id,
    name: data.project.name,
    pages: data.project.pages,
  };
  await loadProjects();
  selectProject(data.project.id, false);
  return data.project;
}

// ---------- 项目列表 ----------
async function loadProjects() {
  try {
    // 先拉已选定集合（用于列表 ✅ 与日期组进度），再渲染，保证标记与列表同步。
    await refreshSelectionDoneIds();
    const r = await fetch('/api/projects');
    const data = await r.json();
    renderProjectList(data.projects || []);
  } catch {
    // 忽略
  }
}

// 最近一次拉到的项目列表（多选模式切换时无需重新请求即可重渲染）。
let lastProjects = [];

// 已选定（提审套件已确认）的 App 的 product_id 集合，供左侧列表打 ✅ 与日期组算进度。
// 由 refreshSelectionDoneIds() 从 /api/uploader/list 拉取，模块级持久，多选切换重渲不丢。
let selectionDoneIds = new Set();

// 拉取全部已选定包的 product_id 集合。复用上包 Tab 的 /api/uploader/list（只返回 done 项）。
// 自带兜底：请求失败保留旧值、绝不抛，避免拖垮项目列表渲染。
async function refreshSelectionDoneIds() {
  try {
    const r = await fetch('/api/uploader/list');
    const data = await r.json();
    const ids = new Set();
    (data.groups || []).forEach((g) => (g.apps || []).forEach((a) => a && a.product_id && ids.add(a.product_id)));
    selectionDoneIds = ids;
  } catch {
    // 忽略，保留旧值
  }
}

// 把项目列表按「本地时区的日」分组。
// 返回有序数组 [{date, count, items}, ...]：组间按日期字符串倒序，
// 组内沿用输入原序；created 缺失或非有限数的项目归入「未知日期」组并排在最末。
function groupProjectsByDay(list) {
  const UNKNOWN = '未知日期';
  const order = []; // 维护组首次出现顺序，便于稳定排序
  const map = new Map();
  (list || []).forEach((p) => {
    let key = UNKNOWN;
    const c = p && p.created;
    if (typeof c === 'number' && Number.isFinite(c)) {
      const d = new Date(c * 1000);
      const y = d.getFullYear();
      const m = String(d.getMonth() + 1).padStart(2, '0');
      const day = String(d.getDate()).padStart(2, '0');
      key = `${y}-${m}-${day}`;
    }
    if (!map.has(key)) {
      map.set(key, []);
      order.push(key);
    }
    map.get(key).push(p);
  });
  // 已知日期组按日期字符串倒序，未知日期组永远排最末。
  const dates = order.filter((k) => k !== UNKNOWN).sort((a, b) => (a < b ? 1 : a > b ? -1 : 0));
  if (order.includes(UNKNOWN)) dates.push(UNKNOWN);
  return dates.map((date) => {
    const items = map.get(date);
    return { date, count: items.length, items };
  });
}

// 构建单个项目 <li>（普通模式 / 多选模式）。
function renderProjectItem(p) {
  const li = document.createElement('li');
  li.dataset.id = p.id;

  // 已选定（提审套件已确认）标记：名字后缀 ✅。
  const doneMark = selectionDoneIds.has(p.id) ? ' <span class="product-done-mark" title="已选定提审套件">✅</span>' : '';

  if (multiMode) {
    // 多选模式：复选框 + 项目名，点整行切换勾选，不打开编辑。
    li.className = 'product-item multi' + (batchSelected.has(p.id) ? ' checked' : '');
    li.innerHTML = `
      <input type="checkbox" class="batch-check" ${batchSelected.has(p.id) ? 'checked' : ''} />
      <div class="product-info">
        <div class="product-name">${escapeHtml(projectDisplayName(p.name, p.package_name))}${doneMark}</div>
        <div class="product-type">${(p.pages || []).length} 张截图</div>
      </div>`;
    const cb = li.querySelector('.batch-check');
    const toggle = () => {
      if (cb.checked) batchSelected.add(p.id);
      else batchSelected.delete(p.id);
      li.classList.toggle('checked', cb.checked);
      updateBatchGenerateBtn();
    };
    cb.addEventListener('click', (e) => e.stopPropagation());
    cb.addEventListener('change', toggle);
    li.addEventListener('click', () => {
      cb.checked = !cb.checked;
      toggle();
    });
    return li;
  }

  // 普通模式：点开编辑 + 删除按钮。
  li.className = 'product-item' + (p.id === currentProjectId ? ' active' : '');
  li.innerHTML = `
    <div class="product-info">
      <div class="product-name">${escapeHtml(projectDisplayName(p.name, p.package_name))}${doneMark}</div>
      <div class="product-type">${(p.pages || []).length} 张截图</div>
    </div>
    <button class="delete-project-btn" title="删除项目">🗑</button>`;

  const deleteBtn = li.querySelector('.delete-project-btn');
  deleteBtn.addEventListener('click', async (e) => {
    e.stopPropagation();
    if (!(await showConfirm(`确定要删除项目 "${p.name}" 吗？`))) return;
    try {
      const r = await fetch(`/api/project/${p.id}/delete`, { method: 'POST' });
      const data = await r.json();
      if (!r.ok || !data.ok) {
        await showAlert('删除项目失败: ' + (data.error || '未知错误'));
        return;
      }
      if (p.id === currentProjectId) {
        $('#new-project').click();
      }
      await loadProjects();
    } catch (err) {
      await showAlert('请求失败: ' + err.message);
    }
  });

  li.addEventListener('click', () => selectProject(p.id));
  return li;
}

function renderProjectList(list) {
  lastProjects = list;
  const ul = $('#project-list');
  ul.innerHTML = '';
  // 剪枝：已不存在的项目从多选集合移除。
  const ids = new Set(list.map((p) => p.id));
  batchSelected = new Set([...batchSelected].filter((id) => ids.has(id)));

  const groups = groupProjectsByDay(list);
  groups.forEach((group) => {
    const groupLi = document.createElement('li');
    groupLi.className = 'date-group';

    // 该日期组的选套进度：M=组内 App 总数、N=其中已选定数；全完成追加 ✅。
    const doneN = group.items.filter((p) => selectionDoneIds.has(p.id)).length;
    const allDone = group.count > 0 && doneN === group.count;
    const progressText = `已完成 ${doneN}/${group.count}${allDone ? ' ✅' : ''}`;

    const header = document.createElement('div');
    header.className = 'date-group-header';
    header.innerHTML = `
      <span class="date-group-arrow">▾</span>
      <span class="date-group-date">${escapeHtml(group.date)}</span>
      <span class="date-group-count">(${group.count})</span>
      <span class="date-group-progress${allDone ? ' all-done' : ''}">${progressText}</span>`;

    const itemsUl = document.createElement('ul');
    itemsUl.className = 'date-group-items';
    group.items.forEach((p) => itemsUl.appendChild(renderProjectItem(p)));

    header.addEventListener('click', () => {
      groupLi.classList.toggle('collapsed');
    });

    groupLi.appendChild(header);
    groupLi.appendChild(itemsUl);
    ul.appendChild(groupLi);
  });
}

async function selectProject(pid, fetchDetail = true) {
  currentProjectId = pid;
  currentFailures = []; // 切换项目时清掉上一个项目遗留的失败卡
  document.querySelectorAll('#project-list .product-item').forEach((x) => {
    x.classList.toggle('active', x.dataset.id === pid);
  });
  // 选中项目：收起空白态介绍，露出编辑表单
  $('#welcome-panel')?.classList.add('hidden');
  $('#upload-panel')?.classList.remove('hidden');
  initSlots();
  $('#compare-wrap')?.classList.add('hidden');
  const cmpRes = $('#compare-results');
  if (cmpRes) cmpRes.innerHTML = '';
  if (fetchDetail) {
    try {
      const r = await fetch(`/api/project/${pid}`);
      const proj = await r.json();
      if (proj.error) throw new Error(proj.error);
      fillUploadForm(proj);
      uploadProject = { id: proj.id, name: proj.name, pages: proj.pages };
    } catch (e) {
      await showAlert('加载项目失败: ' + e.message);
      return;
    }
  } else if (uploadProject && uploadProject.id === pid) {
    fillUploadForm(uploadProject);
  }
  loadGallery();
}

$('#new-project').addEventListener('click', () => {
  // 显示上传表单，收起空白态介绍
  $('#welcome-panel')?.classList.add('hidden');
  $('#upload-panel').classList.remove('hidden');

  currentProjectId = null;
  uploadProject = null;
  $('#up-title').textContent = '新建项目';
  $('#proj-name').value = '';
  if ($('#proj-theme')) $('#proj-theme').value = '';
  if ($('#profile-panel')) $('#profile-panel').style.display = 'none';
  initSlots();
  document.querySelectorAll('#project-list .product-item').forEach((x) => x.classList.remove('active'));
  $('#results').innerHTML = '';
  $('#results-head').style.display = 'none';
  $('#progress-wrap').classList.add('hidden');

  // 给出明确反馈：滚动到表单并聚焦项目名称
  $('#upload-panel').scrollIntoView({ behavior: 'smooth', block: 'start' });
  $('#proj-name').focus();
});

function escapeHtml(s) {
  return String(s || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

/**
 * 项目展示名：有包名时拼成「项目名|包名」，包名为空则只显示项目名。
 * 返回纯文本，调用处自行 escapeHtml。
 */
function projectDisplayName(name, packageName) {
  const nm = String(name || '');
  const pkg = String(packageName || '').trim();
  return pkg ? `${nm}|${pkg}` : nm;
}

function formatBatchName(batch) {
  if (!batch || batch === '_unknown' || batch.startsWith('_mtime_')) {
    return '历史生成';
  }
  const match = batch.match(/^(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})/);
  if (match) {
    return `${match[1]}-${match[2]}-${match[3]} ${match[4]}:${match[5]}:${match[6]}`;
  }
  return batch;
}

// ---------- 画廊 ----------
// 当前在画廊里点选（尚未确认）的那一套 {batch, variant}；null=未选。
// 顶部「确认提审」按钮据此启用/禁用。
let pendingRowSelection = null;

// 顶部「确认提审所选套」按钮：把当前 pendingRowSelection 写入 selection，进完成态。
// 仅在 init 绑定一次。
function initConfirmSelectionBtn() {
  const btn = $('#confirm-selection-btn');
  if (!btn) return;
  btn.addEventListener('click', async () => {
    if (!pendingRowSelection) return;
    const pid = activeProduct()?.id || currentProjectId;
    if (!pid) return;
    const { batch, variant } = pendingRowSelection;
    btn.disabled = true;
    const orig = btn.textContent;
    btn.textContent = '确认中…';
    try {
      const r = await fetch('/api/selection/confirm', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ product_id: pid, batch, variant }),
      });
      const data = await safeJson(r);
      if (!r.ok || !data.ok) throw new Error(data.detail || data.error || '确认失败');
      pendingRowSelection = null;
      await loadProjects();  // 刷新左侧 ✅ 与日期组进度
      await loadGallery();   // 进完成态
    } catch (err) {
      btn.disabled = false;
      btn.textContent = orig;
      await showAlert('确认提审失败: ' + err.message);
    }
  });
}

function updateConfirmSelectionBtn() {
  const btn = $('#confirm-selection-btn');
  if (!btn) return;
  btn.disabled = !pendingRowSelection;
  // 恢复默认文案（覆盖确认过程中残留的「确认中…」）。
  btn.textContent = '✅ 确认提审所选套';
}

async function loadGallery() {
  const prod = activeProduct();
  const pid = prod?.id || currentProjectId;
  if (!pid) {
    $('#results').innerHTML = '';
    $('#results-head').style.display = 'none';
    return;
  }
  try {
    // 先查选定状态：已选定（done）则直接进「完成态」视图，不渲染完整画廊。
    let selection = null;
    try {
      const sr = await fetch(`/api/selection?product_id=${encodeURIComponent(pid)}`);
      const sd = await sr.json();
      selection = sd && sd.selection ? sd.selection : null;
    } catch {
      // 忽略，回落完整画廊
    }

    const r = await fetch(`/api/gallery?product_id=${encodeURIComponent(pid)}`);
    const data = await r.json();
    const items = (data.items || []).map((it) => ({
      ok: true,
      rel_path: it.rel_path,
      page_index: it.page_index,
      variant: it.variant,
      mtime: it.mtime,
      batch: it.batch,
      model: null,
      recompose_meta: it.recompose_meta || {},
    }));
    const toFailureCard = (f) => ({
      ok: false,
      page_index: f.page_index,
      variant: f.variant,
      batch: f.batch || f.batch_stamp,
      batch_stamp: f.batch_stamp || f.batch,
      error: f.error,
      detail: f.detail,
      reason: f.reason,
      blocked: !!f.blocked,
      model: f.model,
    });
    const failureKey = (f) =>
      `${f.batch || f.batch_stamp}-${f.variant}-${f.page_index}`;
    const failureBySlot = {};
    for (const f of (data.failures || []).map(toFailureCard)) {
      failureBySlot[failureKey(f)] = f;
    }
    for (const f of currentFailures) {
      failureBySlot[failureKey(f)] = toFailureCard(f);
    }
    const merged = mergeFailures(items, Object.values(failureBySlot));
    if (selection && selection.done) {
      renderSelectionDone(pid, selection, merged);
    } else {
      renderResults(merged);
    }
  } catch {
    // 忽略
  }
}

// 把本次生成失败的卡片插入到它本应所在的位置，保证与上排原图列号对齐。
// 与后端一致：按「批次(batch)」分组，组内按 (方案号→图序) 升序，组间按
// 批次号倒序（最新批次在前），使每行都是「新1 新2 新3 新4」。
function resolveFailureBatch(f, items) {
  if (f.batch || f.batch_stamp) return f.batch || f.batch_stamp;
  const v = f.variant;
  // 优先归入「同方案、已有部分成功图」的最新批次，避免失败卡掉到别的行
  const sameVariantBatches = [
    ...new Set(
      items
        .filter((it) => it.ok !== false && it.variant === v && it.batch)
        .map((it) => it.batch)
    ),
  ];
  if (sameVariantBatches.length) {
    return sameVariantBatches.sort().reverse()[0];
  }
  const batches = items.map((x) => x.batch).filter(Boolean);
  return batches.length ? batches.reduce((a, b) => (a > b ? a : b)) : '\uffff';
}

function mergeFailures(items, failures) {
  if (!failures || !failures.length) return items;

  const all = items.concat(
    failures.map((f) => ({
      ...f,
      batch: resolveFailureBatch(f, items),
    }))
  );

  const groups = {};
  for (const it of all) {
    const key = it.batch || '\uffff';
    if (!groups[key]) groups[key] = [];
    groups[key].push(it);
  }
  // 组内按 (方案号, 图序) 升序
  for (const g of Object.values(groups)) {
    g.sort((a, b) =>
      ((a.variant || 0) - (b.variant || 0)) ||
      ((a.page_index || 0) - (b.page_index || 0))
    );
  }
  // 组间按批次号倒序（最新批次在前）
  const orderedKeys = Object.keys(groups).sort((a, b) => (a > b ? -1 : a < b ? 1 : 0));
  return orderedKeys.flatMap((k) => groups[k]);
}

// 按「批次 → 方案」拆成多行，每行固定对应存在的页面，避免失败时下一行顶上来填空。
function buildResultRows(items) {
  const pages = activeProduct()?.pages || [];
  const pageIndexes = pages.map((p) => p.index).sort((a, b) => a - b);
  const byBatch = {};

  for (const it of items) {
    const b = it.batch || '_unknown';
    const v = it.variant || 1;
    const p = it.page_index;
    if (!p) continue;
    if (!byBatch[b]) byBatch[b] = {};
    if (!byBatch[b][v]) byBatch[b][v] = {};
    byBatch[b][v][p] = it;
  }

  const batchKeys = Object.keys(byBatch).sort((a, b) => (a > b ? -1 : a < b ? 1 : 0));
  const rows = [];
  for (const batch of batchKeys) {
    const variants = Object.keys(byBatch[batch]).map(Number).sort((a, b) => a - b);
    for (const v of variants) {
      const cells = [];
      for (const p of pageIndexes) {
        cells.push(byBatch[batch][v][p] || null);
      }
      rows.push({ batch, variant: v, cells, pageIndexes });
    }
  }
  return rows;
}

function failCodeLabel(res) {
  if (res.reason && res.reason !== 'EMPTY') return res.reason;
  const err = String(res.error || '');
  const http = err.match(/\b(429|500|502|503|504)\b/);
  if (http) return `HTTP ${http[1]}`;
  return '';
}

/** AI 重生背景前的「选背景描述」弹窗：下拉选池内条目 + 可选自定义文本覆盖。
 *  返回 {bg_prompt_id, bg_fragment} 或 null（取消）。bg_fragment 非空时优先用作背景描述，
 *  bg_prompt_id 仅用于快照回填；二者都空 → 后端回落原 meta（与旧行为一致）。 */
function showBgPromptPicker() {
  return new Promise((resolve) => {
    const items = window._BG_PROMPTS || [];
    const overlay = document.createElement('div');
    overlay.className = 'custom-modal-overlay';
    overlay.innerHTML = `
      <div class="custom-modal-box">
        <div class="custom-modal-title">AI 重生背景</div>
        <div class="custom-modal-content" style="text-align:left">
          <label style="display:block;margin-bottom:6px;font-size:13px;color:#555">背景描述（池内）</label>
          <select class="bg-picker-select" style="width:100%;padding:6px;margin-bottom:12px">
            ${items.map((it) => `<option value="${it.id}">${escapeHtml(it.label)}</option>`).join('')}
          </select>
          <label style="display:block;margin-bottom:6px;font-size:13px;color:#555">自定义描述（可选，填了优先用此文本）</label>
          <textarea class="bg-picker-text" rows="3" placeholder="例如：暖色木质桌面，柔和晨光，浅景深" style="width:100%;padding:6px;resize:vertical"></textarea>
          <div style="font-size:12px;color:#999;margin-top:6px">本行 4 张共享同一张新背景，耗时较长。</div>
        </div>
        <div class="custom-modal-actions">
          <button class="secondary custom-modal-cancel">取消</button>
          <button class="primary custom-modal-ok">开始生成</button>
        </div>
      </div>
    `;
    document.body.appendChild(overlay);
    overlay.offsetHeight;
    overlay.classList.add('show');

    const close = (result) => {
      overlay.classList.remove('show');
      overlay.style.pointerEvents = 'none';
      setTimeout(() => { overlay.remove(); resolve(result); }, 200);
    };
    overlay.querySelector('.custom-modal-cancel').addEventListener('click', () => close(null));
    overlay.querySelector('.custom-modal-ok').addEventListener('click', () => {
      const sel = overlay.querySelector('.bg-picker-select');
      const txt = overlay.querySelector('.bg-picker-text');
      close({
        bg_prompt_id: sel ? sel.value : '',
        bg_fragment: txt ? txt.value.trim() : '',
      });
    });
  });
}

/** 行级背景控制：上传本地背景（套用本行4张）/ AI 重生背景（套用本行4张）。
 *  本地上传走 /api/recompose/bg_set（同步、零 AI）；AI 重生走 /api/recompose/bg_regen
 *  （异步 job，删该行缓存后顺序重跑4页，4张共享同一张新背景）。 */
function attachRowBgControls(actionsEl, row) {
  const pid = activeProduct()?.id || currentProjectId || '';
  // 历史/未知批次（无规范批次号）不支持行级背景操作。
  if (!pid || !row.batch || row.batch === '_unknown' || row.batch.startsWith('_mtime_')) {
    return;
  }

  // 本地上传（套用4张）
  const upBtn = document.createElement('button');
  upBtn.className = 'ghost-btn small';
  upBtn.textContent = '🖼 换背景(本行)';
  const fileInput = document.createElement('input');
  fileInput.type = 'file';
  fileInput.accept = 'image/png,image/jpeg,image/webp';
  fileInput.hidden = true;
  upBtn.onclick = () => fileInput.click();
  fileInput.onchange = async () => {
    const file = fileInput.files && fileInput.files[0];
    if (!file) return;
    upBtn.disabled = true;
    const orig = upBtn.textContent;
    upBtn.textContent = '套用中…';
    try {
      const fd = new FormData();
      fd.append('product_id', pid);
      fd.append('batch_stamp', row.batch);
      fd.append('variant', String(row.variant));
      fd.append('bg', file);
      const r = await fetch('/api/recompose/bg_set', { method: 'POST', body: fd });
      const data = await safeJson(r);
      if (!r.ok || data.error) throw new Error(data.detail || data.error || '套用失败');
      await loadGallery();
    } catch (err) {
      await showAlert('换背景失败: ' + err.message);
    } finally {
      fileInput.value = '';
      upBtn.disabled = false;
      upBtn.textContent = orig;
    }
  };

  // AI 重生（套用4张）
  const aiBtn = document.createElement('button');
  aiBtn.className = 'ghost-btn small';
  aiBtn.textContent = '✨ AI重生背景(本行)';
  aiBtn.onclick = async () => {
    const model = selectedModelId();
    if (!model) { await showAlert('请先在顶部选择模型'); return; }
    const picked = await showBgPromptPicker();
    if (!picked) return;
    aiBtn.disabled = true;
    const orig = aiBtn.textContent;
    aiBtn.textContent = '生成中…';
    try {
      const r = await fetch('/api/recompose/bg_regen', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          product_id: pid, batch_stamp: row.batch,
          variant: row.variant, model,
          bg_prompt_id: picked.bg_prompt_id || '',
          bg_fragment: picked.bg_fragment || '',
        }),
      });
      const data = await safeJson(r);
      if (!r.ok || data.error) throw new Error(data.detail || data.error || '提交失败');
      pollRowJob(data.job_id, aiBtn, orig);
    } catch (err) {
      aiBtn.disabled = false;
      aiBtn.textContent = orig;
      await showAlert('AI 重生背景失败: ' + err.message);
    }
  };

  actionsEl.appendChild(upBtn);
  actionsEl.appendChild(fileInput);
  actionsEl.appendChild(aiBtn);
}

/** 轮询行级 AI 重生 job（独立于主进度条，不动 #progress-wrap）。完成即刷新画廊。 */
function pollRowJob(jobId, btn, origText) {
  const timer = setInterval(async () => {
    try {
      const r = await fetch(`/api/job/${jobId}`);
      const job = await r.json();
      if (job.done > 0) loadGallery();
      if (job.status === 'done' || job.status === 'error') {
        clearInterval(timer);
        btn.disabled = false;
        btn.textContent = origText;
        await loadGallery();
        if (job.status === 'error') {
          await showAlert('AI 重生背景出错: ' + (job.error || '未知'));
        }
      }
    } catch {
      clearInterval(timer);
      btn.disabled = false;
      btn.textContent = origText;
    }
  }, 2000);
}

/** 在成功结果卡上挂一组免 AI 即时调整下拉（布局/文字/模特/副标题）。
 *  下拉初值用后端回填的 recompose_meta；改任一项即调 /api/recompose 原位换图。 */
function attachRecomposeBar(card, res) {
  const m = res.recompose_meta || {};
  const optList = (items, cur) => (items || [])
    .map((it) => `<option value="${it.id}"${it.id === cur ? ' selected' : ''}>${it.label}</option>`)
    .join('');
  // 模特摆位下拉：有自定义框（拖拽/缩放过）时前置并默认选「自定义」，避免
  // 改其它即时调整项时把预设值发回后端、触发「选预设清框」而弹回预设位置。
  const hasBox = !!(m.model_box && m.model_box.w_frac != null);
  const modelSpecOpts = `<option value="__custom__"${hasBox ? ' selected' : ''}>自定义(拖拽)</option>`
    + (window._MODEL_SPECS || [])
        .map((it) => `<option value="${it.id}"${(!hasBox && it.id === m.model_spec_id) ? ' selected' : ''}>${it.label}</option>`)
        .join('');
  // 布局下拉：有自定义截图框（拖拽/缩放过）时前置「自定义」并默认选中，避免改其它
  // 即时调整项时把布局 id 发回后端、触发「选布局清 app_box」而弹回布局默认位置（与模特同构）。
  const hasAppBox = !!(m.app_box && m.app_box.w_frac != null);
  const layoutOpts = `<option value="__custom__"${hasAppBox ? ' selected' : ''}>自定义(拖拽)</option>`
    + (window._LAYOUTS || [])
        .map((it) => `<option value="${it.id}"${(!hasAppBox && it.id === m.layout_id) ? ' selected' : ''}>${it.label}</option>`)
        .join('');
  const bar = document.createElement('div');
  bar.className = 'recompose-bar';
  bar.dataset.rel = res.rel_path;
  bar.dataset.pid = res.product_id || activeProduct()?.id || currentProjectId || '';
  // 批次戳：供「套用到其他图」只在同一批次内取候选（避免误改整个项目）。
  bar.dataset.batch = res.batch || res.batch_stamp || res.recompose_meta?.batch_stamp || '';
  // 方案号：同批可能有多套方案，套用截图位置只落在「同一套」内，不波及同批其它方案。
  bar.dataset.variant = (res.variant ?? res.recompose_meta?.variant ?? '');
  // 模特三态：meta.show_model 缺省回退 force_corner_overlay；下拉默认项为「默认」(空)。
  // 背景相关项（背景描述/背景源/上传背景）已移到行头按钮，这里不再提供。
  // 字体下拉：与「文字样式」平级，首项「随机（默认）」value 为空（后端收空 →
  // 不传 font_id override，回落样式默认字体/随机/AI 链路）。初值取 m.font_id。
  const curFont = m.font_id || '';
  const fontOpts = `<option value=""${curFont ? '' : ' selected'}>字体(默认)</option>`
    + (window._FONTS || [])
        .map((it) => `<option value="${it.id}"${it.id === curFont ? ' selected' : ''}>${it.label}</option>`)
        .join('');
  bar.innerHTML = `
    <span class="recompose-tag" title="改这些项免 AI、即时重合成">⚡ 即时调整</span>
    <select class="rc-layout" title="布局">${layoutOpts}</select>
    <select class="rc-text-style" title="文字样式">${optList(window._TEXT_STYLES, m.text_style_id)}</select>
    <select class="rc-font" title="字体">${fontOpts}</select>
    <select class="rc-model-spec" title="模特摆位">${modelSpecOpts}</select>
    <select class="rc-frame-style" title="边框样式">${optList(window._FRAME_STYLES, m.frame_style_id)}</select>
    <select class="rc-model" title="模特显隐">
      <option value="">模特(默认)</option>
      <option value="on">显示模特</option>
      <option value="off">隐藏模特</option>
    </select>`;
  card.appendChild(bar);
  bar.querySelectorAll('select').forEach((sel) => {
    sel.addEventListener('change', () => recomposeCard(bar, card));
  });
}

/** 改结果卡免 AI 下拉 → 调 /api/recompose 原位重合成，刷新该卡图片。 */
async function recomposeCard(bar, card) {
  const rel = bar.dataset.rel;
  const pid = bar.dataset.pid;
  const get = (cls) => bar.querySelector(cls)?.value || '';
  // 模特摆位：选「自定义(拖拽)」→ 发空 model_spec，让后端回落 meta.model_box（保住拖拽框）；
  // 选真预设 → 发预设 id，后端会清掉自定义框、回到预设位置。
  const rawSpec = get('.rc-model-spec');
  const modelSpec = rawSpec === '__custom__' ? '' : rawSpec;
  // 布局：选「自定义(拖拽)」→ 发空 layout，让后端回落 meta.app_box（保住拖拽框）；
  // 选真布局 → 发布局 id，后端会清掉自定义截图框、回到布局默认位置（与模特同构）。
  const rawLayout = get('.rc-layout');
  const layout = rawLayout === '__custom__' ? '' : rawLayout;
  card.classList.add('recomposing');
  try {
    const r = await fetch('/api/recompose', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        product_id: pid,
        rel_path: rel,
        layout: layout,
        text_style: get('.rc-text-style'),
        font_id: get('.rc-font'),
        model_spec: modelSpec,
        frame_style: get('.rc-frame-style'),
        show_model: get('.rc-model'),  // ''|on|off
      }),
    });
    const data = await safeJson(r);
    if (!r.ok || data.error) throw new Error(data.detail || data.error || '重合成失败');
    // 原位换图：给 img src 加 cache-buster 强制刷新。
    const img = card.querySelector('img');
    if (img) {
      const fresh = `/outputs/${rel}?t=${Date.now()}`;
      img.src = fresh;
      img.dataset.full = fresh;
    }
  } catch (err) {
    await showAlert('即时调整失败: ' + err.message);
  } finally {
    card.classList.remove('recomposing');
  }
}

/** 模特拖拽/缩放编辑器：弹层显示该图 + 可拖拽移动、四角缩放的模特框。
 *  初值/几何来自 GET /api/recompose/model_box（后端算）；保存走 /api/recompose 带 model_box。 */
async function openModelEditor(rel, pid, card) {
  const closeBusy = showOpenBusy('打开模特编辑器…');
  let info;
  try {
    const r = await fetch(`/api/recompose/model_box?product_id=${encodeURIComponent(pid)}&rel_path=${encodeURIComponent(rel)}`);
    info = await safeJson(r);
    if (!r.ok || info.error) throw new Error(info.detail || info.error || '读取失败');
  } catch (err) {
    closeBusy();
    await showAlert('打开模特编辑器失败: ' + err.message);
    return;
  }
  closeBusy();
  if (!info.has_model) {
    await showAlert('该图无模特图层，无法调整模特（可先在即时调整里显示模特或重试生成）');
    return;
  }
  if (!info.box) {
    await showAlert('无法定位模特框（缺背景图层），请用「重试」重新生成');
    return;
  }
  buildModelEditorModal(rel, pid, card, info);
}

function buildModelEditorModal(rel, pid, card, info) {
  // 当前框（占画布比），编辑中实时更新。
  let box = { ...info.box };
  // 模特图原始宽高比（用于缩放锁比例）。需先加载模特图拿到尺寸。
  const overlay = document.createElement('div');
  overlay.className = 'model-editor-overlay';
  overlay.innerHTML = `
    <div class="model-editor">
      <div class="me-head">
        <span>拖拽移动模特；用下方滑块或右下角手柄缩放（锁比例）</span>
        <button type="button" class="me-close" title="关闭">&times;</button>
      </div>
      <div class="me-stage">
        <img class="me-bg" src="/outputs/${rel}?t=${Date.now()}" alt="" />
        <div class="me-modelbox">
          <img class="me-model" src="/outputs/${info.model_rel}?t=${Date.now()}" alt="" />
          <span class="me-handle"></span>
        </div>
      </div>
      <div class="me-size">
        <label>大小</label>
        <input type="range" class="me-size-range" min="10" max="150" step="1" />
        <span class="me-size-val"></span>
      </div>
      <div class="me-swap">
        <span class="me-swap-label">换模特</span>
        <button type="button" class="ghost-btn small me-regen">🔄 重新生成模特</button>
        <button type="button" class="ghost-btn small me-upload">⬆ 上传参考图</button>
        <input type="file" class="me-upload-file" accept="image/png,image/jpeg,image/webp" hidden />
        <span class="me-swap-hint">按产品主题现生成；重生会回到预设位置</span>
      </div>
      <div class="me-foot">
        <button type="button" class="secondary me-cancel">取消</button>
        <button type="button" class="primary me-save">保存</button>
      </div>
    </div>`;
  document.body.appendChild(overlay);

  const stage = overlay.querySelector('.me-stage');
  const bg = overlay.querySelector('.me-bg');
  const mbox = overlay.querySelector('.me-modelbox');
  const handle = overlay.querySelector('.me-handle');
  const sizeRange = overlay.querySelector('.me-size-range');
  const sizeVal = overlay.querySelector('.me-size-val');

  const close = () => overlay.remove();
  overlay.querySelector('.me-close').onclick = close;
  overlay.querySelector('.me-cancel').onclick = close;
  overlay.addEventListener('mousedown', (e) => { if (e.target === overlay) close(); });

  // 用 stage 实际像素尺寸（= 背景图等比缩放后的可视尺寸）做比例↔px 换算。
  function stageRect() { return stage.getBoundingClientRect(); }
  // 把舞台锁到与后端 _normalize_canvas 完全一致的画布宽高比，背景图 cover 裁切。
  // 这样 box 的 *_frac（相对归一化画布）在两个轴上都精确映射到舞台像素，
  // 旧图宽高比≠当前画布时不再出现「编辑器里模特更高/更大、生成后变小」的漂移。
  const canvasW = info.canvas_w || 0;
  const canvasH = info.canvas_h || 0;
  if (canvasW > 0 && canvasH > 0) {
    stage.style.aspectRatio = `${canvasW} / ${canvasH}`;
    // 同步写入 --me-ar 供 CSS 高度 calc 使用（aspect-ratio 自身无法驱动 height 的 calc）。
    // 高度 = min(视口可用高, 86vw/ar)，保证弹窗在任意屏高下完整显示。
    stage.style.setProperty('--me-ar', String(canvasW / canvasH));
    bg.style.width = '100%';
    bg.style.height = '100%';
    bg.style.objectFit = 'cover';        // 复刻 _normalize_canvas 的 cover + 居中裁切
    bg.style.objectPosition = 'center';
  }
  function syncSizeUI() {
    // 滑块值 = w_frac 百分比；同步显示与滑块位置（拖手柄时也回写）。
    const pct = Math.round(box.w_frac * 100);
    if (sizeRange && String(sizeRange.value) !== String(pct)) sizeRange.value = pct;
    if (sizeVal) sizeVal.textContent = `${pct}%`;
  }
  function applyBox() {
    const sr = stageRect();
    mbox.style.left = `${box.x_frac * sr.width}px`;
    mbox.style.top = `${box.y_frac * sr.height}px`;
    mbox.style.width = `${box.w_frac * sr.width}px`;
    // 高 = 框宽 × 裁剪后人物宽高比（model_ar 由后端用「最终会贴入的裁剪人物」算出，
    // 与最终合成一致）。框内 me-model 用的也是同一裁剪预览图，object-fit:fill 不失真。
    const ar = (box.model_ar && box.model_ar > 0) ? box.model_ar : 2;
    mbox.style.height = `${box.w_frac * sr.width * ar}px`;
    syncSizeUI();
  }

  // 背景图加载完再定位（拿到 stage 尺寸）。
  if (bg.complete) applyBox(); else bg.onload = applyBox;
  window.addEventListener('resize', applyBox);

  // 尺寸滑块（确定性缩放，不受框溢出/手柄抓不到影响）。
  if (sizeRange) {
    sizeRange.addEventListener('input', () => {
      box.w_frac = Math.max(0.05, Math.min(1.5, Number(sizeRange.value) / 100));
      applyBox();
    });
  }

  // 拖拽移动
  let drag = null;
  mbox.addEventListener('mousedown', (e) => {
    if (e.target === handle) return;  // 缩放交给 handle
    e.preventDefault();
    const sr = stageRect();
    drag = { sx: e.clientX, sy: e.clientY, ox: box.x_frac, oy: box.y_frac, w: sr.width, h: sr.height };
  });
  // 四角缩放（右下角 handle，锁比例 → 只改 w_frac）
  let resize = null;
  handle.addEventListener('mousedown', (e) => {
    e.preventDefault();
    e.stopPropagation();
    const sr = stageRect();
    resize = { sx: e.clientX, ow: box.w_frac, w: sr.width };
  });
  function onMove(e) {
    if (drag) {
      box.x_frac = drag.ox + (e.clientX - drag.sx) / drag.w;
      box.y_frac = drag.oy + (e.clientY - drag.sy) / drag.h;
      applyBox();
    } else if (resize) {
      const dw = (e.clientX - resize.sx) / resize.w;
      box.w_frac = Math.max(0.05, Math.min(1.5, resize.ow + dw));
      applyBox();
    }
  }
  function onUp() { drag = null; resize = null; }
  document.addEventListener('mousemove', onMove);
  document.addEventListener('mouseup', onUp);

  // 换模特：AI 按产品主题现生成一张 → 抠图 → 覆盖模特图层 → 原位换图（异步 job）。
  // 「重新生成」用当前模特层作参考；「上传参考图」用上传文件作参考（仍走 AI 生成+抠图）。
  const regenBtn = overlay.querySelector('.me-regen');
  const uploadBtn = overlay.querySelector('.me-upload');
  const uploadFile = overlay.querySelector('.me-upload-file');

  function setSwapBusy(busy, label) {
    [regenBtn, uploadBtn].forEach((b) => { if (b) b.disabled = busy; });
    if (regenBtn) regenBtn.textContent = busy ? (label || '生成中…') : '🔄 重新生成模特';
  }

  // 换模特成功后刷新编辑器背景 + 外层卡片，并重拉 box 复位模特框（新人物）。
  async function refreshAfterSwap(rel, mtime) {
    const stamp = mtime || Date.now();
    bg.src = `/outputs/${rel}?t=${stamp}`;
    const cardImg = card.querySelector('img');
    if (cardImg) {
      const fresh = `/outputs/${rel}?t=${stamp}`;
      cardImg.src = fresh;
      cardImg.dataset.full = fresh;
    }
    // 重抽回预设位：把摆位下拉切回（去掉「自定义」选中态），显隐切「显示」。
    const specSel = card.querySelector('.rc-model-spec');
    if (specSel && specSel.value === '__custom__') {
      const presetOpt = [...specSel.options].find((o) => o.value !== '__custom__');
      if (presetOpt) specSel.value = presetOpt.value;
    }
    const modelSel = card.querySelector('.rc-model');
    if (modelSel) modelSel.value = 'on';
    // 重拉模特框几何 + 新裁剪预览，复位编辑器。
    try {
      const r = await fetch(`/api/recompose/model_box?product_id=${encodeURIComponent(pid)}&rel_path=${encodeURIComponent(rel)}`);
      const ni = await safeJson(r);
      if (r.ok && ni.box) {
        box = { ...ni.box };
        if (ni.model_rel) {
          overlay.querySelector('.me-model').src = `/outputs/${ni.model_rel}?t=${stamp}`;
        }
        applyBox();
      }
    } catch { /* 复位失败不致命，保留旧框 */ }
  }

  function pollSwapJob(jobId) {
    const timer = setInterval(async () => {
      let job;
      try {
        const r = await fetch(`/api/job/${jobId}`);
        job = await r.json();
      } catch {
        clearInterval(timer);
        setSwapBusy(false);
        return;
      }
      if (job.status === 'done' || job.status === 'error') {
        clearInterval(timer);
        setSwapBusy(false);
        if (job.status === 'error') {
          await showAlert('换模特失败: ' + (job.error || '未知'));
          return;
        }
        const res = (job.results && job.results[0]) || {};
        if (res.ok && res.rel_path) {
          await refreshAfterSwap(res.rel_path, res.mtime);
        } else {
          await showAlert('换模特失败: ' + (res.detail || res.error || '未知'));
        }
      }
    }, 2000);
  }

  async function submitRegen(file) {
    const model = selectedModelId();
    if (!model) { await showAlert('请先在顶部选择模型'); return; }
    setSwapBusy(true);
    try {
      const fd = new FormData();
      fd.append('product_id', pid);
      fd.append('rel_path', rel);
      fd.append('model', model);
      if (file) fd.append('ref', file);
      const r = await fetch('/api/recompose/model_regen', { method: 'POST', body: fd });
      const data = await safeJson(r);
      if (!r.ok || data.error) throw new Error(data.detail || data.error || '提交失败');
      pollSwapJob(data.job_id);
    } catch (err) {
      setSwapBusy(false);
      await showAlert('换模特失败: ' + err.message);
    }
  }

  if (regenBtn) regenBtn.onclick = () => submitRegen(null);
  if (uploadBtn) uploadBtn.onclick = () => uploadFile && uploadFile.click();
  if (uploadFile) {
    uploadFile.onchange = () => {
      const f = uploadFile.files && uploadFile.files[0];
      if (f) submitRegen(f);
      uploadFile.value = '';
    };
  }

  overlay.querySelector('.me-save').onclick = async () => {
    document.removeEventListener('mousemove', onMove);
    document.removeEventListener('mouseup', onUp);
    window.removeEventListener('resize', applyBox);
    card.classList.add('recomposing');
    const closeBusy = showEditorBusy(overlay.querySelector('.model-editor'), '保存中…');
    try {
      const r = await fetch('/api/recompose', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          product_id: pid, rel_path: rel,
          show_model: 'on',  // 调整模特即意味着显示
          model_box: { x_frac: box.x_frac, y_frac: box.y_frac, w_frac: box.w_frac },
        }),
      });
      const data = await safeJson(r);
      if (!r.ok || data.error) throw new Error(data.detail || data.error || '保存失败');
      const img = card.querySelector('img');
      if (img) {
        const fresh = `/outputs/${rel}?t=${Date.now()}`;
        img.src = fresh;
        img.dataset.full = fresh;
      }
      // 把该卡的「模特摆位」下拉切到「自定义」，否则下拉仍停在旧预设，
      // 下次改其它即时调整项会把预设值发回后端、清掉刚存的自定义框。
      const specSel = card.querySelector('.rc-model-spec');
      if (specSel) {
        if (![...specSel.options].some((o) => o.value === '__custom__')) {
          const opt = document.createElement('option');
          opt.value = '__custom__';
          opt.textContent = '自定义(拖拽)';
          specSel.insertBefore(opt, specSel.firstChild);
        }
        specSel.value = '__custom__';
      }
      // 模特显隐下拉同步到「显示」（保存即意味着显示模特）。
      const modelSel = card.querySelector('.rc-model');
      if (modelSel) modelSel.value = 'on';
      close();
    } catch (err) {
      await showAlert('保存模特位置失败: ' + err.message);
    } finally {
      closeBusy();
      card.classList.remove('recomposing');
    }
  };

  // 关闭时清理全局监听
  const origRemove = overlay.remove.bind(overlay);
  overlay.remove = () => {
    document.removeEventListener('mousemove', onMove);
    document.removeEventListener('mouseup', onUp);
    window.removeEventListener('resize', applyBox);
    origRemove();
  };
}

/** 截图拖拽/缩放编辑器：弹层显示该图 + 可拖拽移动、右下角缩放（锁比例）的截图框。
 *  初值/几何来自 GET /api/recompose/app_box（后端算）；保存走 /api/recompose 带 app_box。
 *  结构以 buildModelEditorModal 为蓝本，去掉模特特有的抠图预览/换模特逻辑，截图层直接显示。 */
async function openAppEditor(rel, pid, card) {
  const closeBusy = showOpenBusy('打开截图编辑器…');
  let info;
  let textPreview = null;
  try {
    // 并行拉「截图框几何」与「标题文字预览图」：后者把标题单独渲染成透明 PNG（真实样式），
    // 供编辑器所见即所得地拖拽（替代「✍ 文字」占位）。预览失败不阻断截图编辑，回落占位。
    const [r, rp] = await Promise.all([
      fetch(`/api/recompose/app_box?product_id=${encodeURIComponent(pid)}&rel_path=${encodeURIComponent(rel)}`),
      fetch(`/api/recompose/headline_preview?product_id=${encodeURIComponent(pid)}&rel_path=${encodeURIComponent(rel)}`).catch(() => null),
    ]);
    info = await safeJson(r);
    if (!r.ok || info.error) throw new Error(info.detail || info.error || '读取失败');
    if (rp && rp.ok) {
      try {
        const pj = await safeJson(rp);
        if (pj && pj.ok && pj.has_title) textPreview = pj;
      } catch { /* 预览解析失败 → 回落占位 */ }
    }
  } catch (err) {
    closeBusy();
    await showAlert('打开截图编辑器失败: ' + err.message);
    return;
  }
  closeBusy();
  if (!info.has_app) {
    await showAlert('该图无截图图层，无法调整截图');
    return;
  }
  if (!info.box) {
    await showAlert('无法定位截图框（缺背景图层），请用「重试」重新生成');
    return;
  }
  info.headline = textPreview;
  buildAppEditorModal(rel, pid, card, info);
}

function buildAppEditorModal(rel, pid, card, info) {
  // 当前框（占画布比 + 角度 angle，CSS 顺时针为正），编辑中实时更新。
  let box = { angle: 0, ...info.box };
  // 文字中心位置覆盖 {x_frac,y_frac}（相对整画布，与后端 text_pos / title_center 同坐标系）。
  // 初值取后端返回的 text_pos（缺省回落布局 title_center），编辑中实时更新，保存时与 app_box 一并下发。
  const tp = info.text_pos;
  let textPos = (tp && tp.x_frac != null && tp.y_frac != null)
    ? { x_frac: Number(tp.x_frac), y_frac: Number(tp.y_frac) }
    : { x_frac: 0.5, y_frac: 0.12 };
  const overlay = document.createElement('div');
  overlay.className = 'app-editor-overlay';
  overlay.innerHTML = `
    <div class="app-editor">
      <div class="ae-head">
        <span>拖拽截图框移动（吸附居中/贴边）；右下角缩放；顶部圆点旋转。✍ 文字标记可单独拖拽。保存同时套用截图与文字位置</span>
        <button type="button" class="ae-close" title="关闭">&times;</button>
      </div>
      <div class="ae-stage">
        <img class="ae-bg" src="/outputs/${rel}?t=${Date.now()}" alt="" />
        <span class="ae-guide ae-guide-v"></span>
        <span class="ae-guide ae-guide-h"></span>
        <span class="ae-guide ae-guide-top"></span>
        <span class="ae-guide ae-guide-bottom"></span>
        <span class="ae-guide ae-guide-textc"></span>
        <div class="ae-appbox">
          <img class="ae-app" src="/outputs/${info.app_rel}?t=${Date.now()}" alt="" />
          <span class="ae-rotate" title="拖拽旋转"></span>
          <span class="ae-handle"></span>
        </div>
        <div class="ae-text-marker" title="拖拽移动文字位置">✍ 文字</div>
      </div>
      <div class="ae-size">
        <label>大小</label>
        <input type="range" class="ae-size-range" min="10" max="150" step="1" />
        <span class="ae-size-val"></span>
      </div>
      <div class="ae-foot">
        <button type="button" class="secondary ae-cancel">取消</button>
        <button type="button" class="primary ae-save">保存</button>
      </div>
    </div>`;
  document.body.appendChild(overlay);

  const stage = overlay.querySelector('.ae-stage');
  const bg = overlay.querySelector('.ae-bg');
  const abox = overlay.querySelector('.ae-appbox');
  const handle = overlay.querySelector('.ae-handle');
  const rotateHandle = overlay.querySelector('.ae-rotate');
  const sizeRange = overlay.querySelector('.ae-size-range');
  const sizeVal = overlay.querySelector('.ae-size-val');
  const guideV = overlay.querySelector('.ae-guide-v');
  const guideH = overlay.querySelector('.ae-guide-h');
  const guideTop = overlay.querySelector('.ae-guide-top');
  const guideBottom = overlay.querySelector('.ae-guide-bottom');
  const guideTextc = overlay.querySelector('.ae-guide-textc');
  const textMarker = overlay.querySelector('.ae-text-marker');
  // 文字标记：优先用后端渲染的「真实带样式文字图」(headline preview) 做所见即所得，
  // 缺省（无标题/渲染失败/接口未返回）回落真实标题文本占位，最次回落「✍ 文字」。
  // preview = {data_url, w_frac, h_frac, dx_frac, dy_frac}：data_url 是裁到文字外接框的
  // 透明 PNG，w/h_frac 为其占画布比例，dx/dy_frac 为「裁切图中心」相对「文字几何中心」的偏移。
  const textPreview = (info.headline && info.headline.has_title) ? info.headline : null;
  if (textMarker) {
    if (textPreview) {
      textMarker.classList.add('is-image');
      textMarker.innerHTML = `<img class="ae-text-img" src="${textPreview.data_url}" alt="" draggable="false" />`;
    } else {
      const t = (info.title || '').trim();
      textMarker.textContent = t || '✍ 文字';
    }
  }

  const close = () => overlay.remove();
  overlay.querySelector('.ae-close').onclick = close;
  overlay.querySelector('.ae-cancel').onclick = close;
  overlay.addEventListener('mousedown', (e) => { if (e.target === overlay) close(); });

  // 用 stage 实际像素尺寸做比例↔px 换算；舞台锁画布宽高比、背景图 cover 裁切，
  // 与后端 _normalize_canvas 一致（照搬模特编辑器 L1177-1188）。
  function stageRect() { return stage.getBoundingClientRect(); }
  const canvasW = info.canvas_w || 0;
  const canvasH = info.canvas_h || 0;
  if (canvasW > 0 && canvasH > 0) {
    stage.style.aspectRatio = `${canvasW} / ${canvasH}`;
    stage.style.setProperty('--ae-ar', String(canvasW / canvasH));
    bg.style.width = '100%';
    bg.style.height = '100%';
    bg.style.objectFit = 'cover';
    bg.style.objectPosition = 'center';
  }
  function syncSizeUI() {
    const pct = Math.round(box.w_frac * 100);
    if (sizeRange && String(sizeRange.value) !== String(pct)) sizeRange.value = pct;
    if (sizeVal) sizeVal.textContent = `${pct}%`;
  }
  function applyBox() {
    const sr = stageRect();
    abox.style.left = `${box.x_frac * sr.width}px`;
    abox.style.top = `${box.y_frac * sr.height}px`;
    abox.style.width = `${box.w_frac * sr.width}px`;
    // 框高 = 框宽 × 截图宽高比（app_ar 由后端按 __app.png 原始宽高比算出），
    // 框内 ae-app 用 object-fit:fill 贴截图，与最终合成 _composite_app_layer 一致、不变形。
    const ar = (box.app_ar && box.app_ar > 0) ? box.app_ar : 2;
    abox.style.height = `${box.w_frac * sr.width * ar}px`;
    // 旋转绕框中心（CSS 顺时针为正，与后端取负对齐）。
    abox.style.transform = `rotate(${box.angle || 0}deg)`;
    syncSizeUI();
  }
  // 文字标记锚点为中心（CSS translate(-50%,-50%)）。textPos 是文字块几何中心，
  // 与后端 text_pos_to_xy / 布局 title_center 同坐标系（plan 22 统一为中心点语义）。
  // 所见即所得模式（preview.has_title）下，标记是真实文字图：其图心 = 几何中心 +
  // 裁切偏移（dx/dy_frac，因 bbox 裁切后图心未必落在几何中心），故标记定位到
  // textPos + 偏移，并按 w/h_frac 还原像素尺寸；占位模式（无文字图）退回纯中心定位。
  function applyMarker() {
    if (!textMarker) return;
    const sr = stageRect();
    let cx = textPos.x_frac;
    let cy = textPos.y_frac;
    if (textPreview && textPreview.has_title) {
      cx += (textPreview.dx_frac || 0);
      cy += (textPreview.dy_frac || 0);
      textMarker.style.width = `${(textPreview.w_frac || 0) * sr.width}px`;
      textMarker.style.height = `${(textPreview.h_frac || 0) * sr.height}px`;
    }
    textMarker.style.left = `${cx * sr.width}px`;
    textMarker.style.top = `${cy * sr.height}px`;
  }
  function applyAll() { applyBox(); applyMarker(); }

  // 背景图加载完再定位（拿到 stage 尺寸）。
  if (bg.complete) applyAll(); else bg.onload = applyAll;
  window.addEventListener('resize', applyAll);

  // 尺寸滑块（确定性缩放）。
  if (sizeRange) {
    sizeRange.addEventListener('input', () => {
      box.w_frac = Math.max(0.05, Math.min(1.5, Number(sizeRange.value) / 100));
      applyBox();
    });
  }

  // 拖拽移动（带吸附）
  let drag = null;
  abox.addEventListener('mousedown', (e) => {
    if (e.target === handle || e.target === rotateHandle) return;  // 缩放/旋转交给各自手柄
    e.preventDefault();
    const sr = stageRect();
    drag = { sx: e.clientX, sy: e.clientY, ox: box.x_frac, oy: box.y_frac, w: sr.width, h: sr.height };
  });
  // 右下角 handle 缩放（锁比例 → 只改 w_frac）
  let resize = null;
  handle.addEventListener('mousedown', (e) => {
    e.preventDefault();
    e.stopPropagation();
    const sr = stageRect();
    resize = { sx: e.clientX, ow: box.w_frac, w: sr.width };
  });
  // 顶部圆点旋转（绕框中心，CSS 顺时针为正）
  let rotate = null;
  rotateHandle.addEventListener('mousedown', (e) => {
    e.preventDefault();
    e.stopPropagation();
    const br = abox.getBoundingClientRect();
    const cx = br.left + br.width / 2;
    const cy = br.top + br.height / 2;
    const startAngle = Math.atan2(e.clientY - cy, e.clientX - cx) * 180 / Math.PI;
    rotate = { cx, cy, startAngle, oa: box.angle || 0 };
  });
  // ✍ 文字标记单独拖拽（仅移动；与截图框互不影响，各维护自己的 *_frac）
  let textDrag = null;
  if (textMarker) {
    textMarker.addEventListener('mousedown', (e) => {
      e.preventDefault();
      e.stopPropagation();
      const sr = stageRect();
      textDrag = { sx: e.clientX, sy: e.clientY, ox: textPos.x_frac, oy: textPos.y_frac, w: sr.width, h: sr.height };
    });
  }

  // —— 吸附：拖拽时把框（未旋转几何）的中心/上下边贴到画布中线/上下边 ——
  const SNAP_PX = 8;  // 吸附阈值（舞台像素）
  function hideGuides() {
    [guideV, guideH, guideTop, guideBottom, guideTextc].forEach((g) => g.classList.remove('show'));
  }
  function applySnap(sr) {
    hideGuides();
    const w = box.w_frac * sr.width;
    const ar = (box.app_ar && box.app_ar > 0) ? box.app_ar : 2;
    const h = w * ar;
    let left = box.x_frac * sr.width;
    let top = box.y_frac * sr.height;
    // 水平居中：框中心贴画布竖直中线。
    if (Math.abs(left + w / 2 - sr.width / 2) <= SNAP_PX) {
      left = sr.width / 2 - w / 2;
      guideV.classList.add('show');
    }
    // 垂直居中：框中心贴画布水平中线。
    if (Math.abs(top + h / 2 - sr.height / 2) <= SNAP_PX) {
      top = sr.height / 2 - h / 2;
      guideH.classList.add('show');
    }
    // 贴顶。
    if (Math.abs(top) <= SNAP_PX) {
      top = 0;
      guideTop.classList.add('show');
    }
    // 贴底。
    if (Math.abs(top + h - sr.height) <= SNAP_PX) {
      top = sr.height - h;
      guideBottom.classList.add('show');
    }
    box.x_frac = left / sr.width;
    box.y_frac = top / sr.height;
  }

  function onMove(e) {
    if (drag) {
      box.x_frac = drag.ox + (e.clientX - drag.sx) / drag.w;
      box.y_frac = drag.oy + (e.clientY - drag.sy) / drag.h;
      applySnap(stageRect());
      applyBox();
    } else if (resize) {
      const dw = (e.clientX - resize.sx) / resize.w;
      box.w_frac = Math.max(0.05, Math.min(1.5, resize.ow + dw));
      applyBox();
    } else if (rotate) {
      const cur = Math.atan2(e.clientY - rotate.cy, e.clientX - rotate.cx) * 180 / Math.PI;
      let a = rotate.oa + (cur - rotate.startAngle);
      a = ((a % 360) + 360) % 360;   // 归一化 0-360
      if (a > 180) a -= 360;          // 落到 -180..180，存储更直观
      box.angle = Math.round(a);
      applyBox();
    } else if (textDrag) {
      const sr = stageRect();
      let left = (textDrag.ox + (e.clientX - textDrag.sx) / textDrag.w) * sr.width;
      let top = (textDrag.oy + (e.clientY - textDrag.sy) / textDrag.h) * sr.height;
      hideGuides();
      // 水平居中吸附：文字中心贴画布竖直中线。
      if (Math.abs(left - sr.width / 2) <= SNAP_PX) {
        left = sr.width / 2;
        guideV.classList.add('show');
      }
      // 垂直吸附：文字中心贴「截图框外空白区」的竖直中心。
      // 截图框（未旋转几何）上下各留一条空白带，各取其竖直中心做吸附目标，取较近者。
      const bw = box.w_frac * sr.width;
      const bar = (box.app_ar && box.app_ar > 0) ? box.app_ar : 2;
      const bh = bw * bar;
      const boxTop = box.y_frac * sr.height;
      const boxBottom = boxTop + bh;
      const bandCenters = [];
      if (boxTop > 1) bandCenters.push(boxTop / 2);                       // 上方空白带中心
      if (boxBottom < sr.height - 1) bandCenters.push((boxBottom + sr.height) / 2);  // 下方空白带中心
      let bestY = null;
      let bestD = SNAP_PX;
      bandCenters.forEach((cy) => {
        const d = Math.abs(top - cy);
        if (d <= bestD) { bestD = d; bestY = cy; }
      });
      if (bestY !== null) {
        top = bestY;
        guideTextc.style.top = `${bestY}px`;
        guideTextc.classList.add('show');
      }
      textPos.x_frac = Math.max(0, Math.min(1, left / sr.width));
      textPos.y_frac = Math.max(0, Math.min(1, top / sr.height));
      applyMarker();
    }
  }
  function onUp() { drag = null; resize = null; rotate = null; textDrag = null; hideGuides(); }
  document.addEventListener('mousemove', onMove);
  document.addEventListener('mouseup', onUp);

  overlay.querySelector('.ae-save').onclick = async () => {
    document.removeEventListener('mousemove', onMove);
    document.removeEventListener('mouseup', onUp);
    window.removeEventListener('resize', applyAll);
    card.classList.add('recomposing');
    const closeBusy = showEditorBusy(overlay.querySelector('.app-editor'), '保存中…');
    const savedBox = { x_frac: box.x_frac, y_frac: box.y_frac, w_frac: box.w_frac, angle: box.angle || 0 };
    // 一次保存同时套用截图框 + 文字位置（text_pos 与 app_box 同坐标系，均会被显式选布局清掉，
    // 故下面把 .rc-layout 切到「自定义(拖拽)」防覆盖被清）。
    const savedTextPos = { x_frac: textPos.x_frac, y_frac: textPos.y_frac };
    try {
      const r = await fetch('/api/recompose', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ product_id: pid, rel_path: rel, app_box: savedBox, text_pos: savedTextPos }),
      });
      const data = await safeJson(r);
      if (!r.ok || data.error) throw new Error(data.detail || data.error || '保存失败');
      const img = card.querySelector('img');
      if (img) {
        const fresh = `/outputs/${rel}?t=${Date.now()}`;
        img.src = fresh;
        img.dataset.full = fresh;
      }
      // 把该卡的「布局」下拉切到「自定义」，否则下拉仍停在旧布局，
      // 下次改其它即时调整项会把布局 id 发回后端、清掉刚存的自定义截图框（与模特同构）。
      const layoutSel = card.querySelector('.rc-layout');
      if (layoutSel) {
        if (![...layoutSel.options].some((o) => o.value === '__custom__')) {
          const opt = document.createElement('option');
          opt.value = '__custom__';
          opt.textContent = '自定义(拖拽)';
          layoutSel.insertBefore(opt, layoutSel.firstChild);
        }
        layoutSel.value = '__custom__';
      }
      close();
      // 保存成功后弹「套用到其他图」二级面板。
      openAppApplyPanel(rel, pid, savedBox, card);
    } catch (err) {
      await showAlert('保存截图位置失败: ' + err.message);
    } finally {
      closeBusy();
      card.classList.remove('recomposing');
    }
  };

  // 关闭时清理全局监听
  const origRemove = overlay.remove.bind(overlay);
  overlay.remove = () => {
    document.removeEventListener('mousemove', onMove);
    document.removeEventListener('mouseup', onUp);
    window.removeEventListener('resize', applyAll);
    origRemove();
  };
}

/** 保存截图框后弹「套用到其他图」二级面板：列出同产品其它已生成图的缩略图供勾选，
 *  一键 POST /api/recompose/app_box_apply 把同一个框（x/y/w_frac）应用过去（纯 PIL、零 AI、同步）。 */
function openAppApplyPanel(srcRel, pid, box, srcCard) {
  // 收集同产品、同批次、同方案的其它已生成结果卡：每张成功卡都挂了 .recompose-bar
  // （dataset.rel/pid/batch/variant）+ 卡内 img。排除源卡自身与失败/空槽卡（无 recompose-bar）。
  // 仅取与源卡同 batch + 同 variant 的图——套用截图位置只影响「同一套上架图」的 4 张，
  // 不波及同批其它方案，更不波及整个项目。
  const srcBar = srcCard && srcCard.querySelector('.recompose-bar');
  const srcBatch = (srcBar && srcBar.dataset.batch) || '';
  const srcVariant = (srcBar && srcBar.dataset.variant) || '';
  const items = [];
  document.querySelectorAll('.result-card .recompose-bar').forEach((bar) => {
    if ((bar.dataset.pid || '') !== pid) return;
    // 同批次才纳入候选；源卡批次缺失时退化为「不跨批」（只在同样缺失批次的卡间套用）。
    if ((bar.dataset.batch || '') !== srcBatch) return;
    // 同方案才纳入候选：一批多套时只在本套内套用。
    if ((bar.dataset.variant || '') !== srcVariant) return;
    const rel = bar.dataset.rel;
    if (!rel || rel === srcRel) return;
    const cardEl = bar.closest('.result-card');
    const img = cardEl && cardEl.querySelector('img');
    const thumbUrl = (img && (img.dataset.full || img.src)) || `/outputs/${rel}`;
    items.push({ rel, thumbUrl, card: cardEl });
  });

  if (!items.length) {
    // 同批次没有其它图可套用，直接结束（当前张已保存）。
    return;
  }

  const overlay = document.createElement('div');
  overlay.className = 'app-apply-overlay';
  const gridHtml = items.map((it, i) => `
    <label class="aa-item" title="${escapeHtml(it.rel)}">
      <input type="checkbox" class="aa-check" data-i="${i}" />
      <img src="${it.thumbUrl}" alt="" />
    </label>`).join('');
  overlay.innerHTML = `
    <div class="app-apply">
      <div class="aa-head">
        <span>把这张的截图位置/大小套用到其它图（勾选后点应用）</span>
        <button type="button" class="aa-close" title="关闭">&times;</button>
      </div>
      <div class="aa-grid">${gridHtml}</div>
      <div class="aa-foot">
        <button type="button" class="secondary aa-skip">跳过</button>
        <button type="button" class="primary aa-apply">应用到选中(0)</button>
      </div>
    </div>`;
  document.body.appendChild(overlay);

  const close = () => overlay.remove();
  overlay.querySelector('.aa-close').onclick = close;
  overlay.querySelector('.aa-skip').onclick = close;
  overlay.addEventListener('mousedown', (e) => { if (e.target === overlay) close(); });

  const applyBtn = overlay.querySelector('.aa-apply');
  const checks = [...overlay.querySelectorAll('.aa-check')];
  const selectedIdx = () => checks.filter((c) => c.checked).map((c) => Number(c.dataset.i));
  function syncCount() {
    if (!applyBtn.dataset.busy) applyBtn.textContent = `应用到选中(${selectedIdx().length})`;
  }
  checks.forEach((c) => c.addEventListener('change', syncCount));
  syncCount();

  applyBtn.onclick = async () => {
    const idx = selectedIdx();
    if (!idx.length) { await showAlert('请先勾选要套用的图'); return; }
    const targets = idx.map((i) => items[i]);
    applyBtn.dataset.busy = '1';
    applyBtn.disabled = true;
    applyBtn.textContent = '套用中…';
    try {
      const r = await fetch('/api/recompose/app_box_apply', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ product_id: pid, rel_paths: targets.map((t) => t.rel), app_box: box }),
      });
      const data = await safeJson(r);
      if (!r.ok || data.error) throw new Error(data.detail || data.error || '套用失败');
      const results = data.results || [];
      const failed = [];
      results.forEach((res) => {
        const it = targets.find((t) => t.rel === res.rel_path);
        if (res.ok) {
          if (it && it.card) {
            const img = it.card.querySelector('img');
            if (img) {
              const fresh = `/outputs/${res.rel_path}?t=${res.mtime || Date.now()}`;
              img.src = fresh;
              img.dataset.full = fresh;
            }
            // 同步把目标卡的布局下拉切到「自定义(拖拽)」，避免其后续即时调整清掉刚套上的框。
            const layoutSel = it.card.querySelector('.rc-layout');
            if (layoutSel) {
              if (![...layoutSel.options].some((o) => o.value === '__custom__')) {
                const opt = document.createElement('option');
                opt.value = '__custom__';
                opt.textContent = '自定义(拖拽)';
                layoutSel.insertBefore(opt, layoutSel.firstChild);
              }
              layoutSel.value = '__custom__';
            }
          }
        } else {
          failed.push(`${res.rel_path}: ${res.error || '失败'}`);
        }
      });
      close();
      if (failed.length) await showAlert('部分图套用失败:\n' + failed.join('\n'));
    } catch (err) {
      applyBtn.dataset.busy = '';
      applyBtn.disabled = false;
      syncCount();
      await showAlert('套用失败: ' + err.message);
    }
  };
}

/** 贴纸编辑器：弹层显示该图 + 多个可拖拽/缩放/删除的贴纸框 + 新增按钮（同步生成）。
 *  初值来自 GET /api/recompose/stickers；保存走 /api/recompose 带 stickers_array。 */
async function openStickerEditor(rel, pid, card) {
  const closeBusy = showOpenBusy('打开贴纸编辑器…');
  let info;
  try {
    const r = await fetch(`/api/recompose/stickers?product_id=${encodeURIComponent(pid)}&rel_path=${encodeURIComponent(rel)}`);
    info = await safeJson(r);
    if (!r.ok || info.error) throw new Error(info.detail || info.error || '读取失败');
  } catch (err) {
    closeBusy();
    await showAlert('打开贴纸编辑器失败: ' + err.message);
    return;
  }
  closeBusy();
  buildStickerEditorModal(rel, pid, card, info);
}

function buildStickerEditorModal(rel, pid, card, info) {
  // 当前贴纸列表（每条 {index,subject,label,x_frac,y_frac,w_frac,angle,sticker_ar,sticker_rel}），编辑中实时更新。
  let stickers = (info.stickers || []).map((s) => ({ angle: 0, ...s }));
  const suggestions = info.theme_suggestions || [];  // [{subject,label}]
  const canvasW = info.canvas_w || 0;
  const canvasH = info.canvas_h || 0;

  const overlay = document.createElement('div');
  overlay.className = 'sticker-editor-overlay';
  const showStickers = info.show_stickers !== false;  // 当前是否展示贴纸（缺省 true）
  // 主题快捷标签：一键把主体填进输入框（点了直接生成）。
  const chipHtml = suggestions
    .map((s, i) => `<button type="button" class="se-chip" data-i="${i}" title="${escapeHtml(s.subject)}">${escapeHtml(s.label || s.subject)}</button>`)
    .join('');
  overlay.innerHTML = `
    <div class="sticker-editor">
      <div class="se-head">
        <span>拖拽移动；右下角缩放；顶部圆点旋转；× 删除；下方输入主体 + 新增（生成需几秒）</span>
        <label class="se-toggle" title="关闭后该图不展示任何贴纸">
          <input type="checkbox" class="se-show-stickers" ${showStickers ? 'checked' : ''} />
          展示贴纸
        </label>
        <button type="button" class="se-close" title="关闭">&times;</button>
      </div>
      <div class="se-stage"><img class="se-bg" src="/outputs/${rel}?t=${Date.now()}" alt="" /></div>
      <div class="se-add">
        <label>新增贴纸</label>
        <input type="text" class="se-subject" placeholder="输入 emoji 主体，如「蜥蜴」或 a cute lizard" maxlength="120" />
        <button type="button" class="secondary se-add-btn">+ 生成并添加</button>
        <button type="button" class="secondary se-upload-btn">⬆ 上传本地贴纸</button>
        <input type="file" class="se-upload-input" accept="image/png,image/jpeg,image/webp" hidden />
        <span class="se-add-status"></span>
      </div>
      ${suggestions.length ? `<div class="se-chips"><span class="se-chips-label">主题推荐</span>${chipHtml}</div>` : ''}
      <div class="se-foot">
        <button type="button" class="secondary se-cancel">取消</button>
        <button type="button" class="primary se-save">保存</button>
      </div>
    </div>`;
  document.body.appendChild(overlay);

  const stage = overlay.querySelector('.se-stage');
  const bg = overlay.querySelector('.se-bg');
  const subjectInput = overlay.querySelector('.se-subject');
  if (canvasW > 0 && canvasH > 0) {
    stage.style.aspectRatio = `${canvasW} / ${canvasH}`;
    stage.style.setProperty('--se-ar', String(canvasW / canvasH));
    bg.style.width = '100%';
    bg.style.height = '100%';
    bg.style.objectFit = 'cover';
    bg.style.objectPosition = 'center';
  }

  const close = () => overlay.remove();
  overlay.querySelector('.se-close').onclick = close;
  overlay.querySelector('.se-cancel').onclick = close;
  overlay.addEventListener('mousedown', (e) => { if (e.target === overlay) close(); });

  // 展示贴纸开关：关闭时舞台变暗 + 禁用新增/上传（直观提示「这些贴纸不会出现」）。
  const showToggle = overlay.querySelector('.se-show-stickers');
  const syncShowState = () => {
    const on = showToggle.checked;
    stage.classList.toggle('se-stickers-hidden', !on);
    overlay.querySelectorAll('.se-add button, .se-add input, .se-chip')
      .forEach((el) => { el.disabled = !on; });
  };
  showToggle.addEventListener('change', syncShowState);
  syncShowState();

  // 主题快捷标签：点了把 subject 填进输入框（保留 label 供保存）。
  let pendingLabel = '';
  overlay.querySelectorAll('.se-chip').forEach((chip) => {
    chip.addEventListener('click', () => {
      const s = suggestions[Number(chip.dataset.i)];
      if (!s) return;
      subjectInput.value = s.subject;
      pendingLabel = s.label || '';
      subjectInput.focus();
    });
  });
  subjectInput.addEventListener('input', () => { pendingLabel = ''; });

  function stageRect() { return stage.getBoundingClientRect(); }

  // —— 渲染所有贴纸框 ——
  let drag = null;   // {idx, sx, sy, ox, oy, w, h}
  let resize = null; // {idx, sx, ow, w}
  let rotate = null; // {idx, cx, cy, startAngle, ox}

  function renderStickers() {
    stage.querySelectorAll('.se-stickerbox').forEach((el) => el.remove());
    const sr = stageRect();
    stickers.forEach((s, i) => {
      const boxEl = document.createElement('div');
      boxEl.className = 'se-stickerbox';
      boxEl.dataset.i = String(i);
      const ar = (s.sticker_ar && s.sticker_ar > 0) ? s.sticker_ar : 1;
      boxEl.style.left = `${s.x_frac * sr.width}px`;
      boxEl.style.top = `${s.y_frac * sr.height}px`;
      boxEl.style.width = `${s.w_frac * sr.width}px`;
      boxEl.style.height = `${s.w_frac * sr.width * ar}px`;
      boxEl.style.transform = `rotate(${s.angle || 0}deg)`;
      boxEl.innerHTML = `
        <img class="se-sticker" src="/outputs/${s.sticker_rel}?t=${Date.now()}" alt="" />
        <span class="se-rotate" title="拖拽旋转"></span>
        <span class="se-handle"></span>
        <button type="button" class="se-del" title="删除">&times;</button>`;
      stage.appendChild(boxEl);

      const handle = boxEl.querySelector('.se-handle');
      const rot = boxEl.querySelector('.se-rotate');
      const del = boxEl.querySelector('.se-del');
      boxEl.addEventListener('mousedown', (e) => {
        if (e.target === handle || e.target === del || e.target === rot) return;
        e.preventDefault();
        const r2 = stageRect();
        drag = { idx: i, sx: e.clientX, sy: e.clientY, ox: s.x_frac, oy: s.y_frac, w: r2.width, h: r2.height };
      });
      handle.addEventListener('mousedown', (e) => {
        e.preventDefault(); e.stopPropagation();
        const r2 = stageRect();
        resize = { idx: i, sx: e.clientX, ow: s.w_frac, w: r2.width };
      });
      rot.addEventListener('mousedown', (e) => {
        e.preventDefault(); e.stopPropagation();
        // 绕框中心旋转：记录中心点（视口坐标）与按下时的指针角度。
        const br = boxEl.getBoundingClientRect();
        const cx = br.left + br.width / 2;
        const cy = br.top + br.height / 2;
        const startAngle = Math.atan2(e.clientY - cy, e.clientX - cx) * 180 / Math.PI;
        rotate = { idx: i, cx, cy, startAngle, ox: s.angle || 0 };
      });
      del.addEventListener('click', (e) => {
        e.preventDefault(); e.stopPropagation();
        // 仅从本地列表移除；保存时未列出的 index 后端会删除图层。
        stickers.splice(i, 1);
        renderStickers();
      });
    });
  }

  function onMove(e) {
    if (drag) {
      const s = stickers[drag.idx];
      if (!s) return;
      s.x_frac = drag.ox + (e.clientX - drag.sx) / drag.w;
      s.y_frac = drag.oy + (e.clientY - drag.sy) / drag.h;
      placeBox(drag.idx);
    } else if (resize) {
      const s = stickers[resize.idx];
      if (!s) return;
      const dw = (e.clientX - resize.sx) / resize.w;
      s.w_frac = Math.max(0.03, Math.min(0.8, resize.ow + dw));
      placeBox(resize.idx);
    } else if (rotate) {
      const s = stickers[rotate.idx];
      if (!s) return;
      const cur = Math.atan2(e.clientY - rotate.cy, e.clientX - rotate.cx) * 180 / Math.PI;
      let a = rotate.ox + (cur - rotate.startAngle);
      a = ((a % 360) + 360) % 360;          // 归一化 0-360
      if (a > 180) a -= 360;                // 落到 -180..180，存储更直观
      s.angle = Math.round(a);
      placeBox(rotate.idx);
    }
  }
  function onUp() { drag = null; resize = null; rotate = null; }
  document.addEventListener('mousemove', onMove);
  document.addEventListener('mouseup', onUp);

  function placeBox(i) {
    const boxEl = stage.querySelector(`.se-stickerbox[data-i="${i}"]`);
    const s = stickers[i];
    if (!boxEl || !s) return;
    const sr = stageRect();
    const ar = (s.sticker_ar && s.sticker_ar > 0) ? s.sticker_ar : 1;
    boxEl.style.left = `${s.x_frac * sr.width}px`;
    boxEl.style.top = `${s.y_frac * sr.height}px`;
    boxEl.style.width = `${s.w_frac * sr.width}px`;
    boxEl.style.height = `${s.w_frac * sr.width * ar}px`;
    boxEl.style.transform = `rotate(${s.angle || 0}deg)`;
  }

  if (bg.complete) renderStickers(); else bg.onload = renderStickers;
  window.addEventListener('resize', renderStickers);

  // —— 新增贴纸（自由主体，同步生成，带 loading）——
  const addBtn = overlay.querySelector('.se-add-btn');
  const addStatus = overlay.querySelector('.se-add-status');
  addBtn.addEventListener('click', async () => {
    const subject = subjectInput.value.trim();
    if (!subject) { subjectInput.focus(); return; }
    const label = pendingLabel || subject;
    addBtn.disabled = true;
    addStatus.textContent = '生成中…';
    try {
      const r = await fetch('/api/recompose/stickers/add', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ product_id: pid, rel_path: rel, subject, label }),
      });
      const data = await safeJson(r);
      if (!r.ok || data.error) throw new Error(data.detail || data.error || '生成失败');
      stickers.push({ angle: 0, ...data.sticker });
      renderStickers();
      // 新增后图已被后端重画，刷新底图。
      bg.src = `/outputs/${rel}?t=${Date.now()}`;
      addStatus.textContent = '已添加';
      subjectInput.value = '';
      pendingLabel = '';
      setTimeout(() => { addStatus.textContent = ''; }, 1500);
    } catch (err) {
      addStatus.textContent = '';
      await showAlert('新增贴纸失败: ' + err.message);
    } finally {
      addBtn.disabled = false;
    }
  });

  // —— 上传本地贴纸（不抠图，原样贴入，同步重画）——
  const uploadBtn = overlay.querySelector('.se-upload-btn');
  const uploadInput = overlay.querySelector('.se-upload-input');
  uploadBtn.addEventListener('click', () => uploadInput.click());
  uploadInput.addEventListener('change', async () => {
    const file = uploadInput.files && uploadInput.files[0];
    if (!file) return;
    uploadBtn.disabled = true;
    addBtn.disabled = true;
    addStatus.textContent = '上传中…';
    try {
      const fd = new FormData();
      fd.append('product_id', pid);
      fd.append('rel_path', rel);
      fd.append('sticker', file);
      fd.append('label', file.name.replace(/\.[^.]+$/, '').slice(0, 24) || '本地贴纸');
      const r = await fetch('/api/recompose/stickers/upload', { method: 'POST', body: fd });
      const data = await safeJson(r);
      if (!r.ok || data.error) throw new Error(data.detail || data.error || '上传失败');
      stickers.push({ angle: 0, ...data.sticker });
      renderStickers();
      bg.src = `/outputs/${rel}?t=${Date.now()}`;
      addStatus.textContent = '已添加';
      setTimeout(() => { addStatus.textContent = ''; }, 1500);
    } catch (err) {
      addStatus.textContent = '';
      await showAlert('上传贴纸失败: ' + err.message);
    } finally {
      uploadInput.value = '';
      uploadBtn.disabled = false;
      addBtn.disabled = false;
    }
  });

  // —— 保存（位置/角度批量 + 删除）——
  overlay.querySelector('.se-save').onclick = async () => {
    card.classList.add('recomposing');
    const closeBusy = showEditorBusy(overlay.querySelector('.sticker-editor'), '保存中…');
    try {
      const arr = stickers.map((s) => ({
        index: s.index, subject: s.subject, label: s.label,
        x_frac: s.x_frac, y_frac: s.y_frac, w_frac: s.w_frac, angle: s.angle || 0,
      }));
      const showOn = overlay.querySelector('.se-show-stickers').checked;
      const r = await fetch('/api/recompose', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          product_id: pid, rel_path: rel,
          stickers: showOn ? 'on' : 'off', stickers_array: arr,
        }),
      });
      const data = await safeJson(r);
      if (!r.ok || data.error) throw new Error(data.detail || data.error || '保存失败');
      const img = card.querySelector('img');
      if (img) {
        const fresh = `/outputs/${rel}?t=${Date.now()}`;
        img.src = fresh;
        img.dataset.full = fresh;
      }
      close();
    } catch (err) {
      await showAlert('保存贴纸失败: ' + err.message);
    } finally {
      closeBusy();
      card.classList.remove('recomposing');
    }
  };

  // 关闭时清理全局监听。
  const origRemove = overlay.remove.bind(overlay);
  overlay.remove = () => {
    document.removeEventListener('mousemove', onMove);
    document.removeEventListener('mouseup', onUp);
    window.removeEventListener('resize', renderStickers);
    origRemove();
  };
}

function createResultCard(res) {
  const card = document.createElement('div');
  const pid = activeProduct()?.id || currentProjectId || '';

  if (res.ok) {
    // 原位替换（recompose / bg_regen 重生背景）后 rel_path 不变，浏览器会命中缓存
    // 返回旧图。用 mtime 做 cache-buster：文件变了 mtime 才变 → 强制刷新且不浪费缓存。
    // 新生成图无 mtime 时回退 Date.now()（文件名含唯一 batch 戳，本就不会撞缓存）。
    const url = `/outputs/${res.rel_path}?t=${res.mtime || Date.now()}`;
    const ms = modelShort(res.model);
    // 溯源徽标：级别（几级图）+ 实际模特模式。生成路径 res 顶层带这两字段，
    // 画廊卡在 recompose_meta（源自 meta.json）。二者回落，缺则不显示。
    const gradeId = res.grade_id ?? res.recompose_meta?.grade_id ?? null;
    const strat = res.person_strategy || res.recompose_meta?.person_strategy || '';
    const gradeText = (gradeId !== null && gradeId !== '') ? ` · ${gradeId}级` : '';
    const stratText = strat ? ` · ${personStrategyLabel(strat)}` : '';
    const meta = `图${res.page_index ?? '-'} · 方案${res.variant ?? '-'}${ms ? ' · ' + ms : ''}${gradeText}${stratText}`;
    // 屏内换人当前态：画廊卡在 recompose_meta.person_mode，retry 返回的新 res 在顶层。
    const personMode = res.person_mode || res.recompose_meta?.person_mode || '';
    // AI 模特失败·库存回退：画廊卡在 recompose_meta（源自 meta.json），
    // recompose 后新 res 在顶层。二者兜底。为 true 时叠角标 + 单张重生按钮。
    const aiFallback = !!(res.model_ai_fallback ?? res.recompose_meta?.model_ai_fallback);
    const fallbackBadge = aiFallback
      ? '<span class="rc-fallback-badge">⚠ AI模特失败·库存图</span>'
      : '';
    const fallbackBtn = aiFallback
      ? '<button class="rc-fallback-regen" type="button" title="用当前所选模型重新生成 AI 模特">🔄 重生AI模特</button>'
      : '';
    card.className = 'result-card';
    card.innerHTML = `
      <button class="del-btn" title="删除" data-rel="${res.rel_path}">&times;</button>
      ${fallbackBadge}
      <img src="${url}" data-full="${url}" alt="" />
      <div class="rc-body">
        <span class="rc-meta">${meta}</span>
        <div class="rc-actions">
          <button class="retry-btn" type="button" title="重试（使用顶部当前所选模型）"
            data-rel="${res.rel_path}"
            data-page="${res.page_index ?? ''}"
            data-variant="${res.variant ?? ''}"
            data-batch="${res.batch ?? ''}">重试</button>
          ${fallbackBtn}
          <label class="rc-replace-label" title="屏内换人：改这项会按当前模型重新生成整张图">👤 图内换人
            <select class="rc-screen-replace">
              <option value="">自动</option>
              <option value="on"${personMode === 'replace' ? ' selected' : ''}>开</option>
              <option value="off"${personMode === 'overlay' ? ' selected' : ''}>关</option>
            </select>
          </label>
          <button class="model-edit-btn" type="button" title="拖拽移动/缩放模特">🎯 调整模特</button>
          <button class="app-edit-btn" type="button" title="拖拽移动/缩放截图">🖼 调整截图</button>
          <button class="sticker-edit-btn" type="button" title="拖拽/缩放/增删贴纸">🎨 调整贴纸</button>
          <a class="dl" href="${url}" download>下载</a>
        </div>
      </div>`;
    attachRecomposeBar(card, res);
    // 「图内换人」三态：切换即按当前模型整张重生（含 AI，异步）。先确认再跑，
    // 避免误触发耗时生成；取消则回滚到原值。
    const srSel = card.querySelector('.rc-screen-replace');
    if (srSel) {
      let prevSr = srSel.value;
      srSel.addEventListener('click', (e) => e.stopPropagation());
      srSel.addEventListener('change', async () => {
        const labelMap = { on: '强制开启', off: '强制关闭', '': '自动' };
        const ok = await showConfirm(
          `图内换人将设为「${labelMap[srSel.value]}」并按当前模型重新生成整张图，耗时较长，确定继续？`,
        );
        if (!ok) {
          srSel.value = prevSr;
          return;
        }
        prevSr = srSel.value;
        await runRetry(card);
      });
    }
    const meBtn = card.querySelector('.model-edit-btn');
    if (meBtn) {
      meBtn.addEventListener('click', () =>
        openModelEditor(res.rel_path, pid, card));
    }
    const aeBtn = card.querySelector('.app-edit-btn');
    if (aeBtn) {
      aeBtn.addEventListener('click', () =>
        openAppEditor(res.rel_path, pid, card));
    }
    const stBtn = card.querySelector('.sticker-edit-btn');
    if (stBtn) {
      stBtn.addEventListener('click', () =>
        openStickerEditor(res.rel_path, pid, card));
    }
    const fbBtn = card.querySelector('.rc-fallback-regen');
    if (fbBtn) {
      // 存 res 引用，供 108 批量重生复用同一入口。
      card._fallbackRes = res;
      fbBtn.addEventListener('click', () => regenModelInplace(card, res));
    }
    return card;
  }

  const blocked = !!res.blocked;
  const label = blocked ? '被安全过滤拦截' : '生成失败';
  const tag = blocked
    ? '<span class="fail-tag blocked">安全拦截</span>'
    : '<span class="fail-tag">失败</span>';
  const code = failCodeLabel(res);
  const codeHtml = code
    ? `<div class="fail-code">${escapeHtml(code)}</div>`
    : '';
  const detailText = (res.detail || '').trim();
  const detailHtml = detailText
    ? `<div class="fail-detail-full" title="${escapeHtml(detailText)}">${escapeHtml(detailText.slice(0, 280))}${detailText.length > 280 ? '…' : ''}</div>`
    : '';
  const relAttr = res.rel_path
    ? res.rel_path
    : `${pid}/_failed_p${res.page_index}_v${res.variant}.png`;
  card.className = 'result-card failed';
  card.innerHTML = `
    <div class="fail-body">
      ${tag}
      <div class="fail-meta">图${res.page_index ?? '-'} · 方案${res.variant ?? '-'}</div>
      ${codeHtml}
      <div class="fail-title">${label}</div>
      <div class="fail-reason">${escapeHtml((res.error || '未知原因').slice(0, 200))}</div>
      ${detailHtml}
      <button class="retry-btn fail-retry" type="button" title="重试（使用顶部当前所选模型）"
        data-rel="${relAttr}"
        data-page="${res.page_index ?? ''}"
        data-variant="${res.variant ?? ''}"
        data-batch="${res.batch ?? ''}">重试</button>
    </div>`;
  return card;
}

// 单张原位重生 AI 模特：复用 /api/recompose/model_regen（不带 ref 文件 → 后端用
// 现有模特层作参考），轮询 job；成功后用 mtime 原位刷新该卡 img、移除回退角标、
// 复位摆位/显隐下拉。与模特编辑器 refreshAfterSwap 同构。
// 单张原位重生 AI 模特。返回 Promise，resolve 为 true（成功）/ false（失败），
// 供 108 批量入口 await 并控制并发。opts.silent=true 时不弹失败提示（批量下由汇总处理）。
async function regenModelInplace(card, res, opts = {}) {
  const silent = !!opts.silent;
  const pid = activeProduct()?.id || currentProjectId || '';
  const rel = res.rel_path;
  const model = selectedModelId();
  if (!model) { if (!silent) await showAlert('请先在顶部选择模型'); return false; }
  if (!pid || !rel) { if (!silent) await showAlert('缺少产品或图片信息'); return false; }
  const btn = card.querySelector('.rc-fallback-regen');
  const setBusy = (busy) => {
    if (btn) {
      btn.disabled = busy;
      btn.textContent = busy ? '生成中…' : '🔄 重生AI模特';
    }
  };

  function finishSwap(rel2, mtime) {
    const stamp = mtime || Date.now();
    const fresh = `/outputs/${rel2}?t=${stamp}`;
    const cardImg = card.querySelector('img');
    if (cardImg) {
      cardImg.src = fresh;
      cardImg.dataset.full = fresh;
    }
    // AI 模特已成功生成 → 移除回退角标与本按钮。
    const badge = card.querySelector('.rc-fallback-badge');
    if (badge) badge.remove();
    if (btn) btn.remove();
    // 复位摆位下拉（去掉自定义选中态）、显隐切「显示」，与 refreshAfterSwap 同构。
    const specSel = card.querySelector('.rc-model-spec');
    if (specSel && specSel.value === '__custom__') {
      const presetOpt = [...specSel.options].find((o) => o.value !== '__custom__');
      if (presetOpt) specSel.value = presetOpt.value;
    }
    const modelSel = card.querySelector('.rc-model');
    if (modelSel) modelSel.value = 'on';
  }

  function pollJob(jobId) {
    return new Promise((resolve) => {
      const timer = setInterval(async () => {
        let job;
        try {
          const r = await fetch(`/api/job/${jobId}`);
          job = await r.json();
        } catch {
          clearInterval(timer);
          setBusy(false);
          resolve(false);
          return;
        }
        if (job.status === 'done' || job.status === 'error') {
          clearInterval(timer);
          setBusy(false);
          if (job.status === 'error') {
            if (!silent) await showAlert('重生AI模特失败: ' + (job.error || '未知'));
            resolve(false);
            return;
          }
          const jr = (job.results && job.results[0]) || {};
          if (jr.ok && jr.rel_path) {
            finishSwap(jr.rel_path, jr.mtime);
            resolve(true);
          } else {
            if (!silent) await showAlert('重生AI模特失败: ' + (jr.detail || jr.error || '未知'));
            resolve(false);
          }
        }
      }, 2000);
    });
  }

  setBusy(true);
  try {
    const fd = new FormData();
    fd.append('product_id', pid);
    fd.append('rel_path', rel);
    fd.append('model', model);
    const r = await fetch('/api/recompose/model_regen', { method: 'POST', body: fd });
    const data = await safeJson(r);
    if (!r.ok || data.error) throw new Error(data.detail || data.error || '提交失败');
    return await pollJob(data.job_id);
  } catch (err) {
    setBusy(false);
    if (!silent) await showAlert('重生AI模特失败: ' + err.message);
    return false;
  }
}

function createEmptySlot(pageIndex, variant, batch) {
  const card = document.createElement('div');
  const pid = activeProduct()?.id || currentProjectId || '';
  const canRetry = pid && batch && batch !== '_unknown';
  const relAttr = canRetry
    ? `${pid}/_missing_p${pageIndex}_v${variant}.png`
    : '';
  const retryHtml = canRetry
    ? `<button class="retry-btn slot-retry" type="button" title="使用顶部当前所选模型生成此图"
         data-rel="${relAttr}"
         data-page="${pageIndex}"
         data-variant="${variant}"
         data-batch="${batch}">生成 / 重试</button>`
    : '';
  card.className = 'result-card result-slot-empty';
  card.innerHTML = `
    <div class="slot-empty-body">
      <span class="rc-meta">图${pageIndex} · 方案${variant}</span>
      <span class="slot-empty-label">未生成</span>
      ${retryHtml}
    </div>`;
  return card;
}

// 在途图位的 loading 占位格：某图位正被 retry/generate 覆盖生成中时替换真图/空格显示。
// 视觉上表达「这一格正在生成」，无任何可点按钮（防重复触发），任务终态后自然被真图取代。
function createLoadingSlot(pageIndex, variant) {
  const card = document.createElement('div');
  card.className = 'result-card result-slot-busy';
  card.innerHTML = `
    <div class="slot-busy-body">
      <div class="spinner"></div>
      <span class="rc-meta">图${pageIndex ?? '-'} · 方案${variant ?? '-'}</span>
      <span class="slot-busy-label">生成中…</span>
    </div>`;
  return card;
}

// 把已渲染的结果卡标记为「在途」：置灰禁用其重试/换人/换图/换背景/贴纸等按钮，
// 叠一层 loading 遮罩，防止对正在被任务覆盖的图位重复触发生成。
function markCardBusy(card) {
  card.classList.add('slot-busy-overlay');
  card.querySelectorAll(
    '.retry-btn, .rc-fallback-regen, .model-edit-btn, .app-edit-btn, .sticker-edit-btn, .rc-screen-replace'
  ).forEach((btn) => { btn.disabled = true; });
}

// ---------- 生成 ----------
async function startGenerate(variants, btn) {
  const prod = activeProduct();
  let pid = prod?.id || currentProjectId;
  if (!pid && mode !== 'upload') {
    await showAlert('请先选择产品');
    return;
  }

  btn.disabled = true;
  const origText = btn.textContent;
  btn.textContent = '⏳ 生成中…';
  $('#progress-wrap').classList.remove('hidden');
  currentFailures = [];

  try {
    if (mode === 'upload') {
      btn.textContent = '⏳ 保存中…';
      await saveProject();
      btn.textContent = '⏳ 生成中…';
    }

    const finalPid = activeProduct()?.id || currentProjectId;
    if (!finalPid) throw new Error('无法确定项目 ID');

    const pageCount = uploadProject?.pages?.length || 4;
    updateProgress(0, pageCount * variants);

    const resp = await fetch('/api/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        product_id: finalPid,
        variants,
        model: selectedModelId(),
        color_family: selectedColorFamily(),
        layout: selectedLayout(),
        text_style: selectedTextStyle(),
        font_id: selectedFont(),
        model_spec: selectedModelSpec(),
        model_backend: selectedModelBackend(),
        bg_prompt: selectedBgPrompt(),
        background_source: selectedBgSource(),
        frame_style: selectedFrameStyle(),
        page_overrides: mode === 'upload' ? collectPageOverrides() : {},
      }),
    });
    const data = await resp.json();
    if (data.error) throw new Error(data.error);
    // 记下 job id 并启动任务中心轮询：页面内进度条仍是即时主视图，但刷新后
    // 闭包里的 job_id 会丢，靠任务中心从 localStorage 恢复跟踪、续看进度。
    trackJob(data.job_id);
    // 页面内进度条仍为主视图，额外弹非阻塞 toast 提示可去任务页看进度，不自动切 Tab。
    showTaskToast('已提交生成任务', { jobId: data.job_id });
    pollJob(data.job_id, btn, origText);
  } catch (e) {
    await showAlert('生成请求失败: ' + e.message);
    btn.disabled = false;
    btn.textContent = origText;
    $('#progress-wrap').classList.add('hidden');
  }
}

$('#gen-btn').addEventListener('click', () => {
  startGenerate(parseInt($('#variants').value, 10), $('#gen-btn'));
});

// ---------- 模型对比生成 ----------
function modelLabel(id) {
  const m = allModels.find((x) => x.id === id);
  return m ? m.label : (id || '未知模型');
}

async function startCompare(btn) {
  const prod = activeProduct();
  let pid = prod?.id || currentProjectId;
  if (!pid && mode !== 'upload') {
    await showAlert('请先选择产品');
    return;
  }

  btn.disabled = true;
  const origText = btn.textContent;
  btn.textContent = '⏳ 对比生成中…';
  $('#progress-wrap').classList.remove('hidden');
  updateProgress(0, 0);

  try {
    // 上传模式需先保存项目拿到 pid
    if (mode === 'upload') {
      btn.textContent = '⏳ 保存中…';
      await saveProject();
      pid = activeProduct()?.id || currentProjectId;
      btn.textContent = '⏳ 对比生成中…';
    }
    if (!pid) throw new Error('无法确定项目 ID');

    const resp = await fetch('/api/compare', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ product_id: pid }),
    });
    const data = await safeJson(resp);
    if (!resp.ok || data.error) throw new Error(data.error || '对比请求失败');

    // 展示对比区
    $('#compare-wrap').classList.remove('hidden');
    $('#compare-results').innerHTML = '<p class="hint">正在并发调用各模型生成，请稍候…</p>';
    pollCompareJob(data.job_id, btn, origText);
  } catch (e) {
    await showAlert('模型对比生成失败: ' + e.message);
    btn.disabled = false;
    btn.textContent = origText;
    $('#progress-wrap').classList.add('hidden');
  }
}

function pollCompareJob(jobId, btn, origText) {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(async () => {
    try {
      const r = await fetch(`/api/job/${jobId}`);
      const job = await safeJson(r);
      if (job.error && !job.status) throw new Error(job.error);

      updateProgress(job.done, job.total || job.done);
      renderCompareResults(job);

      if (job.status === 'done' || job.status === 'error') {
        clearInterval(pollTimer);
        pollTimer = null;
        btn.disabled = false;
        btn.textContent = origText;
        $('#progress-wrap').classList.add('hidden');
        if (job.status === 'error') {
          await showAlert('对比任务出错: ' + (job.error || '未知'));
        }
      }
    } catch (e) {
      clearInterval(pollTimer);
      pollTimer = null;
      btn.disabled = false;
      btn.textContent = origText;
      await showAlert('对比任务轮询失败: ' + e.message);
    }
  }, 2000);
}

function renderCompareResults(job) {
  const wrap = $('#compare-results');
  const results = job.results || [];
  const models = job.models || [];
  if (!results.length) return;

  // 按模型分组
  const byModel = {};
  models.forEach((m) => { byModel[m] = []; });
  results.forEach((res) => {
    const m = res.model || 'unknown';
    if (!byModel[m]) byModel[m] = [];
    byModel[m].push(res);
  });

  wrap.innerHTML = '';
  // 按 config 中模型顺序展示
  const order = models.length ? models : Object.keys(byModel);
  order.forEach((m) => {
    const group = (byModel[m] || []).slice()
      .sort((a, b) => (a.page_index || 0) - (b.page_index || 0));
    const okCount = group.filter((x) => x.ok).length;

    const groupEl = document.createElement('div');
    groupEl.className = 'cmp-group';
    const grid = group.map((res) => {
      if (res.ok) {
        const url = `/outputs/${res.rel_path}`;
        return `
          <div class="cmp-card">
            <img src="${url}" data-full="${url}" alt="" />
            <div class="rc-body">
              <span class="rc-meta">图${res.page_index ?? '-'}</span>
              <a class="dl" href="${url}" download>下载</a>
            </div>
          </div>`;
      }
      return `
        <div class="cmp-card failed">
          <div class="fail-body">
            <span class="fail-tag${res.blocked ? ' blocked' : ''}">${res.blocked ? '安全拦截' : '失败'}</span>
            <div class="fail-meta">图${res.page_index ?? '-'}</div>
            <div class="fail-reason">${escapeHtml((res.error || '未知原因').slice(0, 120))}</div>
          </div>
        </div>`;
    }).join('');

    groupEl.innerHTML = `
      <div class="cmp-group-head">
        <span class="cmp-badge">${escapeHtml(modelLabel(m))}</span>
        <span class="rc-meta">${okCount}/${group.length} 成功</span>
      </div>
      <div class="cmp-group-grid">${grid}</div>`;
    wrap.appendChild(groupEl);
  });

  bindLightbox();
}

$('#compare-btn')?.addEventListener('click', () => startCompare($('#compare-btn')));
$('#compare-clear-btn')?.addEventListener('click', () => {
  $('#compare-wrap').classList.add('hidden');
  $('#compare-results').innerHTML = '';
});

function updateProgress(done, total) {
  const pct = total ? Math.round((done / total) * 100) : 0;
  $('#progress-fill').style.width = pct + '%';
  $('#progress-text').textContent = `${done} / ${total} 完成`;
}

function pollJob(jobId, btn, origText) {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(async () => {
    try {
      const r = await fetch(`/api/job/${jobId}`);
      const job = await r.json();
      if (job.error && !job.status) throw new Error(job.error);

      updateProgress(job.done, job.total || job.done);

      // 收集本批次中失败（被安全过滤拦截 / 无图返回）的结果，叠加到画廊。
      // 附上本次任务的批次号，使失败卡与同批成功图归到一起、按图序对齐。
      currentFailures = (job.results || [])
        .filter((res) => res && res.ok === false)
        .map((res) => ({
          ...res,
          batch: res.batch || res.batch_stamp || job.batch_stamp,
        }));
      if (job.done > 0) loadGallery();

      if (job.status === 'done' || job.status === 'error') {
        clearInterval(pollTimer);
        pollTimer = null;
        btn.disabled = false;
        btn.textContent = origText;
        $('#progress-wrap').classList.add('hidden');
        loadGallery();

        const failed = currentFailures.length;
        if (job.status === 'error' && failed === 0) {
          await showAlert('任务出错: ' + (job.error || '未知'));
        } else if (failed > 0) {
          const blocked = currentFailures.filter((f) => f.blocked).length;
          let msg = `本次有 ${failed} 张未生成`;
          if (blocked > 0) {
            msg += `，其中 ${blocked} 张被 Google 安全过滤拦截。\n`
                 + '可调整标题/截图内容，或点对应卡片的「重试」。';
          } else {
            msg += '，可点对应卡片的「重试」再试一次。';
          }
          await showAlert(msg);
        }
      }
    } catch {
      clearInterval(pollTimer);
      pollTimer = null;
      btn.disabled = false;
      btn.textContent = origText;
    }
  }, 2000);
}

function hasSavedImages(results) {
  return (results || []).length > 0;
}

/** 上传区 / 示例区已展示原图时不再在画廊重复一行 */
function gallerySourceRowRedundant() {
  return document.querySelectorAll('#slots .slot-thumb img').length > 0;
}

/** 画廊顶部原图对照行（与下方生成结果按图1~4列对齐） */
function buildSourceRow() {
  if (gallerySourceRowRedundant()) return null;

  const prod = activeProduct();
  const pid = prod?.id || currentProjectId;
  if (!pid || !prod?.pages?.length) return null;

  const cells = [...prod.pages]
    .sort((a, b) => (a.index || 0) - (b.index || 0))
    .map((pg) => {
      const url = pg.file ? uploadSrcUrl(pid, pg.file) : null;
      return { index: pg.index, url, title: pg.title || '' };
    })
    .filter((c) => c.url);

  if (!cells.length) return null;

  const rowEl = document.createElement('div');
  rowEl.className = 'result-row result-row-source';

  const headerEl = document.createElement('div');
  headerEl.className = 'result-row-header';
  const infoEl = document.createElement('div');
  infoEl.className = 'result-row-info';
  const labelEl = document.createElement('span');
  labelEl.className = 'result-row-time';
  labelEl.textContent = mode === 'upload' ? '上传原图' : '页面素材';
  infoEl.appendChild(labelEl);
  const hintEl = document.createElement('span');
  hintEl.className = 'result-row-variant';
  hintEl.textContent = '对照';
  infoEl.appendChild(hintEl);
  headerEl.appendChild(infoEl);
  rowEl.appendChild(headerEl);

  const grid = document.createElement('div');
  grid.className = 'results-row-grid';
  cells.forEach((cell) => {
    const card = document.createElement('div');
    card.className = 'result-card result-card-source';
    const titleHtml = cell.title
      ? `<div class="rc-title">${escapeHtml(cell.title)}</div>`
      : '';
    card.innerHTML = `
      <img src="${cell.url}" data-full="${cell.url}" alt="原图${cell.index}" />
      <div class="rc-body">
        <span class="rc-meta">图${cell.index} · 原图</span>
        ${titleHtml}
      </div>`;
    grid.appendChild(card);
  });
  rowEl.appendChild(grid);
  return rowEl;
}

// 预铺「整套在途」loading 行：占用集 jobGroups 里 batch_stamp 尚未回填的在途套（图还没落盘），
// 属当前产品且画廊里还没有对应 (variant) 行时，补一整行 loading 空格表达「这套正在生成」。
// 依赖轮询里的 running/queued 过滤：任务终态即离开 jobGroups，重渲时 loading 行自然消失（防幽灵）。
// 返回是否铺了至少一行，供无落盘图时决定结果头是否显示。
function prependPendingSetRows(el, renderPid, existingRows) {
  if (!renderPid) return false;
  const groups = (busySlots.jobGroups || []).filter((g) => g.product_id === renderPid);
  if (!groups.length) return false;

  // 已有落盘行的 variant 集合：整套在途一旦有图落盘就会带真实 batch 进 existingRows，
  // 那时不再重复铺 loading 空行（真图/单格 loading 已由主循环处理）。
  const shownVariants = new Set(
    (existingRows || [])
      .filter((r) => r.batch && r.batch !== '_unknown' && !String(r.batch).startsWith('_mtime_'))
      .map((r) => r.variant)
  );

  const pages = activeProduct()?.pages || [];
  const pageIndexes = pages.map((p) => p.index).sort((a, b) => a - b);
  // 无产品页信息时回落用该套自身记录的页集合。
  const fallbackPages = (g) => [...g.pages].sort((a, b) => a - b);

  // 插入位置：源图行之后、其它结果行之前（在途套始终排在最上）。
  const anchor = [...el.querySelectorAll('.result-row')].find(
    (r) => !r.classList.contains('result-row-source')
  );

  let rendered = false;
  // variant 大的在前（与结果行倒序观感一致）。
  groups.sort((a, b) => (b.variant || 0) - (a.variant || 0));
  for (const g of groups) {
    if (shownVariants.has(g.variant)) continue;

    const rowEl = document.createElement('div');
    rowEl.className = 'result-row result-row-pending';

    const headerEl = document.createElement('div');
    headerEl.className = 'result-row-header';
    const infoEl = document.createElement('div');
    infoEl.className = 'result-row-info';
    const timeEl = document.createElement('span');
    timeEl.className = 'result-row-time';
    timeEl.textContent = '⏳ 生成中';
    infoEl.appendChild(timeEl);
    const variantEl = document.createElement('span');
    variantEl.className = 'result-row-variant';
    variantEl.textContent = `方案 ${g.variant}`;
    infoEl.appendChild(variantEl);
    headerEl.appendChild(infoEl);
    rowEl.appendChild(headerEl);

    const grid = document.createElement('div');
    grid.className = 'results-row-grid';
    const cols = pageIndexes.length ? pageIndexes : fallbackPages(g);
    cols.forEach((pidx) => grid.appendChild(createLoadingSlot(pidx, g.variant)));
    rowEl.appendChild(grid);

    if (anchor) el.insertBefore(rowEl, anchor);
    else el.appendChild(rowEl);
    rendered = true;
  }
  return rendered;
}

function renderResults(results) {
  const el = $('#results');
  el.innerHTML = '';
  // 当前画廊所属产品 id：占用集比对（busyKey 前置 pid）与整套在途预铺都要用。
  const renderPid = activeProduct()?.id || currentProjectId || '';
  // 每次重渲完整画廊都清空待选态，避免残留启用确认按钮；并恢复确认按钮可见（完成态曾隐藏）。
  pendingRowSelection = null;
  const _cb = $('#confirm-selection-btn');
  if (_cb) _cb.style.display = '';
  updateConfirmSelectionBtn();
  const sourceRow = buildSourceRow();
  if (sourceRow) el.appendChild(sourceRow);

  if (!hasSavedImages(results)) {
    // 尚无落盘图，但当前产品可能有「整套在途」任务（图还没落盘）→ 也要铺 loading 行。
    const pendingRows = prependPendingSetRows(el, renderPid, []);
    $('#results-head').style.display = (sourceRow || pendingRows) ? 'flex' : 'none';
    if (sourceRow) bindLightbox();
    return;
  }
  $('#results-head').style.display = 'flex';

  const rows = buildResultRows(results);
  rows.forEach((row, rowIdx) => {
    const rowEl = document.createElement('div');
    rowEl.className = 'result-row';

    // 创建行头部
    const headerEl = document.createElement('div');
    headerEl.className = 'result-row-header';

    const infoEl = document.createElement('div');
    infoEl.className = 'result-row-info';

    // 序号标记：该 App 当前所有套按顺序 1..N，供 UI 与研发对数量。
    const seqEl = document.createElement('span');
    seqEl.className = 'result-row-seq';
    seqEl.textContent = `#${rowIdx + 1}`;
    infoEl.appendChild(seqEl);

    const timeEl = document.createElement('span');
    timeEl.className = 'result-row-time';
    timeEl.textContent = formatBatchName(row.batch);
    infoEl.appendChild(timeEl);

    const variantEl = document.createElement('span');
    variantEl.className = 'result-row-variant';
    variantEl.textContent = `方案 ${row.variant}`;
    infoEl.appendChild(variantEl);

    headerEl.appendChild(infoEl);

    // 行级操作按钮
    const actionsEl = document.createElement('div');
    actionsEl.className = 'result-row-actions';

    // 「选为提审」按钮：点击高亮本行并激活顶部确认按钮。
    // 历史/未知批次（无规范批次号）无法通过后端存在性校验，故不提供选套入口。
    const selectable = row.batch && row.batch !== '_unknown' && !row.batch.startsWith('_mtime_');
    if (selectable) {
      const pickBtn = document.createElement('button');
      pickBtn.className = 'pick-selection-btn';
      pickBtn.textContent = '☑ 选为提审';
      pickBtn.onclick = () => {
        const already = pendingRowSelection
          && pendingRowSelection.batch === row.batch
          && pendingRowSelection.variant === row.variant;
        // 取消所有行高亮
        el.querySelectorAll('.result-row.row-selected').forEach((r) => r.classList.remove('row-selected'));
        el.querySelectorAll('.pick-selection-btn').forEach((b) => { b.textContent = '☑ 选为提审'; });
        if (already) {
          pendingRowSelection = null;
        } else {
          pendingRowSelection = { batch: row.batch, variant: row.variant };
          rowEl.classList.add('row-selected');
          pickBtn.textContent = '☑ 已选';
        }
        updateConfirmSelectionBtn();
      };
      // 放到「方案 n」右边（信息组末尾），作为该行醒目的主操作。
      infoEl.appendChild(pickBtn);
    }

    const downloadBtn = document.createElement('button');
    downloadBtn.className = 'ghost-btn small';
    downloadBtn.textContent = '⬇ 打包下载';
    downloadBtn.onclick = () => {
      const prod = activeProduct();
      const pid = prod?.id || currentProjectId;
      if (!pid) return;
      // 只下载本行这一套（同 batch + 同 variant）的 4 张，不含同批其它方案。
      window.location.href = `/api/download_zip?product_id=${encodeURIComponent(pid)}`
        + `&batch_stamp=${encodeURIComponent(row.batch)}`
        + `&variant=${encodeURIComponent(row.variant)}`;
    };

    const clearBtn = document.createElement('button');
    clearBtn.className = 'ghost-btn small';
    clearBtn.textContent = '🗑 清空';
    clearBtn.onclick = async () => {
      const prod = activeProduct();
      const pid = prod?.id || currentProjectId;
      if (!pid) return;
      const label = (prod?.name || '当前项目').split('--')[0].trim();
      const timeStr = formatBatchName(row.batch);
      if (!(await showConfirm(`确定清空「${label}」在批次【${timeStr} (方案 ${row.variant})】的生成图与失败记录吗？`))) return;
      try {
        const r = await fetch('/api/clear', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          // 只清本行这一套（同 batch + 同 variant），不含同批其它方案。
          body: JSON.stringify({ product_id: pid, batch_stamp: row.batch, variant: row.variant }),
        });
        const data = await r.json();
        if (data.error) throw new Error(data.error);
        currentFailures = currentFailures.filter(
          f => !((f.batch || f.batch_stamp) === row.batch && f.variant === row.variant));
        await loadGallery();
      } catch (err) {
        await showAlert('清空失败: ' + err.message);
      }
    };

    actionsEl.appendChild(downloadBtn);
    actionsEl.appendChild(clearBtn);
    attachRowBgControls(actionsEl, row);
    headerEl.appendChild(actionsEl);

    rowEl.appendChild(headerEl);

    const grid = document.createElement('div');
    grid.className = 'results-row-grid';

    row.cells.forEach((cell, idx) => {
      const pageIndex = row.pageIndexes[idx];
      // 该格是否正被某任务生成中：用 (pid, batch, variant, page) 查在途占用集。
      const busy = renderPid && busySlots.slotSet
        && busySlots.slotSet.has(busyKey(renderPid, row.batch, row.variant, pageIndex));
      if (cell) {
        const card = createResultCard(cell);
        if (busy) markCardBusy(card);            // 原位重试/覆盖中：盖 loading、禁重试/换人
        grid.appendChild(card);
      } else if (busy) {
        // 空格且在途（整套或单格首次生成）：直接铺 loading 占位，不给重试入口防重复点。
        grid.appendChild(createLoadingSlot(pageIndex, row.variant));
      } else {
        grid.appendChild(createEmptySlot(pageIndex, row.variant, row.batch));
      }
    });

    rowEl.appendChild(grid);
    el.appendChild(rowEl);
  });

  // 预铺「整套在途」loading 行：batch_stamp 尚未回填（图还没落盘）、当前项目名下的在途套，
  // 若画廊里还没有对应行，则补一整行 loading 空格，直观表达「这套正在生成」。
  prependPendingSetRows(el, renderPid, rows);

  bindDelete();
  bindRetry();
  bindLightbox();
  updateRegenFallbackBtn();
}

// 统计当前画廊中回退卡数量：0 隐藏批量按钮，>0 显示并带计数。
function updateRegenFallbackBtn() {
  const btn = $('#regen-fallback-btn');
  if (!btn) return;
  const cards = document.querySelectorAll('#results .result-card .rc-fallback-regen');
  const n = cards.length;
  if (n > 0) {
    btn.hidden = false;
    btn.disabled = false;
    btn.textContent = `🔄 重新生成 AI 模特 (${n})`;
  } else {
    btn.hidden = true;
  }
}

// 批量重生：以有限并发（2）遍历所有回退卡，复用单张 regenModelInplace。
async function regenAllFallback() {
  const btn = $('#regen-fallback-btn');
  const cards = [...document.querySelectorAll('#results .result-card')]
    .filter((c) => c.querySelector('.rc-fallback-regen') && c._fallbackRes);
  const n = cards.length;
  if (!n) return;
  if (!selectedModelId()) { await showAlert('请先在顶部选择模型'); return; }
  if (!(await showConfirm(`将逐张重新生成当前项目 ${n} 张 AI 模特失败的回退图，耗时较长，确定继续？`))) return;

  if (btn) { btn.disabled = true; btn.textContent = `🔄 重新生成中 (0/${n})…`; }
  let done = 0;
  let okCount = 0;
  let failCount = 0;
  const CONCURRENCY = 2;
  const queue = cards.slice();

  async function worker() {
    while (queue.length) {
      const card = queue.shift();
      const ok = await regenModelInplace(card, card._fallbackRes, { silent: true });
      if (ok) okCount += 1; else failCount += 1;
      done += 1;
      if (btn) btn.textContent = `🔄 重新生成中 (${done}/${n})…`;
    }
  }

  await Promise.all(Array.from({ length: Math.min(CONCURRENCY, n) }, worker));

  // 兜底重渲，确保角标 / 计数刷新。
  await loadGallery();
  if (failCount > 0) {
    await showAlert(`批量重生完成：成功 ${okCount} 张，失败 ${failCount} 张。可对失败卡单独重试。`);
  }
}

function initRegenFallbackBtn() {
  const btn = $('#regen-fallback-btn');
  if (btn) btn.addEventListener('click', regenAllFallback);
}

// 完成态视图：替换 #results 内容。顶部横幅 + 仅渲染选中那套五图（只读、无选图按钮）
// + 底部低调「重新选择」入口（撤销需二次确认）。
function renderSelectionDone(pid, selection, results) {
  const el = $('#results');
  el.innerHTML = '';
  pendingRowSelection = null;
  updateConfirmSelectionBtn();
  // 完成态下顶部确认按钮无意义，隐藏；展示 results-head 仅为容纳源信息，故直接显示横幅区。
  $('#results-head').style.display = 'flex';
  const confirmBtn = $('#confirm-selection-btn');
  if (confirmBtn) confirmBtn.style.display = 'none';
  // 完成态下批量重生入口无意义，隐藏。
  const regenBtn = $('#regen-fallback-btn');
  if (regenBtn) regenBtn.hidden = true;

  const appName = (activeProduct()?.name || '当前 App').split('--')[0].trim();

  // 找出所有套里第几套是选中套（供横幅显示 N），并定位其行数据。
  const rows = buildResultRows(results);
  let seq = 0;
  let chosen = null;
  rows.forEach((row, idx) => {
    if (String(row.batch) === String(selection.batch) && Number(row.variant) === Number(selection.variant)) {
      seq = idx + 1;
      chosen = row;
    }
  });

  // 顶部横幅
  const banner = document.createElement('div');
  banner.className = 'selection-done-banner';
  const badge = reviewBadgeHtml(selection.review);
  banner.innerHTML = `✅ 任务完成 —— 已选定第 ${seq || '?'} 套作为「${escapeHtml(appName)}」的提审五图`
    + (badge ? ` ${badge}` : '');
  el.appendChild(banner);

  if (chosen) {
    const rowEl = document.createElement('div');
    rowEl.className = 'result-row';

    const headerEl = document.createElement('div');
    headerEl.className = 'result-row-header';
    const infoEl = document.createElement('div');
    infoEl.className = 'result-row-info';
    const seqEl = document.createElement('span');
    seqEl.className = 'result-row-seq';
    seqEl.textContent = `#${seq}`;
    infoEl.appendChild(seqEl);
    const timeEl = document.createElement('span');
    timeEl.className = 'result-row-time';
    timeEl.textContent = formatBatchName(chosen.batch);
    infoEl.appendChild(timeEl);
    const variantEl = document.createElement('span');
    variantEl.className = 'result-row-variant';
    variantEl.textContent = `方案 ${chosen.variant}`;
    infoEl.appendChild(variantEl);
    headerEl.appendChild(infoEl);

    // 完成态仍保留「打包下载」入口，便于直接取图。
    const actionsEl = document.createElement('div');
    actionsEl.className = 'result-row-actions';
    const downloadBtn = document.createElement('button');
    downloadBtn.className = 'ghost-btn small';
    downloadBtn.textContent = '⬇ 打包下载';
    downloadBtn.onclick = () => {
      window.location.href = `/api/download_zip?product_id=${encodeURIComponent(pid)}`
        + `&batch_stamp=${encodeURIComponent(chosen.batch)}`
        + `&variant=${encodeURIComponent(chosen.variant)}`;
    };
    actionsEl.appendChild(downloadBtn);
    headerEl.appendChild(actionsEl);
    rowEl.appendChild(headerEl);

    const grid = document.createElement('div');
    grid.className = 'results-row-grid';
    chosen.cells.forEach((cell, idx) => {
      const pageIndex = chosen.pageIndexes[idx];
      if (cell) {
        grid.appendChild(createResultCard(cell));
      } else {
        grid.appendChild(createEmptySlot(pageIndex, chosen.variant, chosen.batch));
      }
    });
    rowEl.appendChild(grid);
    el.appendChild(rowEl);
  } else {
    // 选中套在当前画廊里找不到（图被清空等）——退化提示，仍提供重新选择入口。
    const note = document.createElement('div');
    note.className = 'selection-done-note';
    note.textContent = '未找到已选定套件对应的图片（可能已被清空）。可重新选择。';
    el.appendChild(note);
  }

  // 底部低调「重新选择」入口
  const redo = document.createElement('div');
  redo.className = 'selection-redo-wrap';
  const redoBtn = document.createElement('button');
  redoBtn.className = 'ghost-btn small selection-redo-btn';
  redoBtn.textContent = '↩ 重新选择';
  redoBtn.onclick = async () => {
    if (!(await showConfirm('确定要撤销已选定的提审套件吗？', '重新选择'))) return;
    try {
      const r = await fetch('/api/selection/clear', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ product_id: pid }),
      });
      const data = await safeJson(r);
      if (!r.ok || !data.ok) throw new Error(data.detail || data.error || '撤销失败');
      if (confirmBtn) {
        confirmBtn.style.display = '';
        pendingRowSelection = null;   // 尚未重新点选，按钮应禁用
        updateConfirmSelectionBtn();  // 恢复文案「✅ 确认提审所选套」并置灰
      }
      await loadProjects();  // 刷新左侧 ✅ 与日期组进度
      await loadGallery();   // 恢复完整画廊
    } catch (err) {
      await showAlert('重新选择失败: ' + err.message);
    }
  };
  redo.appendChild(redoBtn);
  el.appendChild(redo);

  bindLightbox();
}

function updateResultCard(card, res) {
  const img = card.querySelector('img');
  // 失败卡重试成功后没有 <img> 可更新，直接从失败列表移除并刷新画廊
  if (!img) {
    currentFailures = currentFailures.filter(
      (f) => !(f.page_index === res.page_index && f.variant === res.variant)
    );
    loadGallery();
    return;
  }
  const baseUrl = `/outputs/${res.rel_path}`;
  const url = `${baseUrl}?t=${Date.now()}`;
  img.src = url;
  img.dataset.full = url;
  const delBtn = card.querySelector('.del-btn');
  if (delBtn) delBtn.dataset.rel = res.rel_path;
  const retryBtn = card.querySelector('.retry-btn');
  if (retryBtn) retryBtn.dataset.rel = res.rel_path;
  const dl = card.querySelector('.dl');
  if (dl) dl.href = baseUrl;
  // 同步「图内换人」下拉到实际生效态：强制开但 VLM 未定位到大图时后端会回退
  // overlay，这里让下拉反映真实结果，避免显示与产图不符。
  const srSel = card.querySelector('.rc-screen-replace');
  if (srSel && res.person_mode) {
    srSel.value = res.person_mode === 'replace' ? 'on' : 'off';
  }
  const meta = card.querySelector('.rc-meta');
  if (meta) {
    const ms = modelShort(res.model);
    meta.textContent = `图${res.page_index ?? '-'} · 方案${res.variant ?? '-'}${ms ? ` · ${ms}` : ''}`;
  }
}

function bindRetry() {
  document.querySelectorAll('.retry-btn').forEach((btn) => {
    btn.onclick = (e) => {
      e.stopPropagation();
      runRetry(btn.closest('.result-card'));
    };
  });
}

/** 结果卡整张重生（走 /api/retry，含 AI）。重试按钮与「图内换人」下拉共用。
 *  从卡内 .retry-btn 读图序/方案/批次；屏内换人三态从卡内下拉读并合并进该页 override。 */
async function runRetry(card) {
  if (!card) return;
  const btn = card.querySelector('.retry-btn');
  if (!btn) return;
  const prod = activeProduct();
  const pid = prod?.id || currentProjectId;
  if (!pid) {
    await showAlert('请先选择项目或产品');
    return;
  }

  const pageIndex = parseInt(btn.dataset.page, 10);
  const variant = parseInt(btn.dataset.variant, 10);
  if (!pageIndex || !variant) {
    await showAlert('无法识别图序或方案号');
    return;
  }

  const modelId = selectedModelId();
  if (!modelId) {
    await showAlert('请先在顶部选择要使用的模型');
    return;
  }

  // 该页 override：上传槽位（可能为空）+ 本卡「图内换人」三态合并。
  // 结果页（含示例产品）通常无上传槽位，collectPageOverride 返回 null，此时
  // 仅靠卡内下拉值即可单独驱动屏内换人。
  const ov = collectPageOverride(pageIndex) || {};
  const sr = card.querySelector('.rc-screen-replace')?.value || '';
  if (sr) ov.screen_replace = sr;  // on/off 才发，空=自动（不覆盖启发式）
  const pageOverride = Object.keys(ov).length ? ov : null;

  btn.disabled = true;
  card.classList.add('retrying');

  try {
    const r = await fetch('/api/retry', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        product_id: pid,
        rel_path: btn.dataset.rel,
        page_index: pageIndex,
        variant,
        model: modelId,
        color_family: selectedColorFamily(),
        layout: selectedLayout(),
        text_style: selectedTextStyle(),
        font_id: selectedFont(),
        model_spec: selectedModelSpec(),
        model_backend: selectedModelBackend(),
        bg_prompt: selectedBgPrompt(),
        background_source: selectedBgSource(),
        frame_style: selectedFrameStyle(),
        batch_stamp: btn.dataset.batch || '',
        // 仅发该页 override（重试时只与原图同参），键为字符串页号。
        page_overrides: { [String(pageIndex)]: pageOverride },
      }),
    });
    const data = await safeJson(r);
    if (!r.ok || data.error) throw new Error(data.error || '重试请求失败');
    await pollRetryJob(data.job_id, card);
  } catch (err) {
    await showAlert('重试失败: ' + err.message);
    loadGallery();
  } finally {
    btn.disabled = false;
    card.classList.remove('retrying');
  }
}

async function pollRetryJob(jobId, card) {
  while (true) {
    await new Promise((resolve) => setTimeout(resolve, 2000));
    const r = await fetch(`/api/job/${jobId}`);
    const job = await safeJson(r);
    if (job.error && !job.status) throw new Error(job.error);

    if (job.status === 'done') {
      const res = (job.results || [])[0];
      if (res?.ok) {
        if (!res.model && job.model) res.model = job.model;
        updateResultCard(card, res);
        bindLightbox();
      } else {
        throw new Error(res?.error || job.error || '生成失败');
      }
      return;
    }
    if (job.status === 'error') {
      throw new Error(job.error || '生成失败');
    }
  }
}

function bindDelete() {
  document.querySelectorAll('.del-btn').forEach((btn) => {
    btn.onclick = async (e) => {
      e.stopPropagation();
      const rel = btn.dataset.rel;
      if (!(await showConfirm('确定删除这张图片？'))) return;
      try {
        const r = await fetch('/api/delete', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ rel_path: rel }),
        });
        const data = await r.json();
        if (data.error) throw new Error(data.error);
        btn.closest('.result-card').remove();
        await loadGallery();
      } catch (err) {
        await showAlert('删除失败: ' + err.message);
      }
    };
  });
}

$('#clear-btn')?.addEventListener('click', async () => {
  const prod = activeProduct();
  const pid = prod?.id || currentProjectId;
  if (!pid) return;
  const label = (prod?.name || '当前项目').split('--')[0].trim();
  if (!(await showConfirm(`确定清空「${label}」的全部生成图？`))) return;
  try {
    const r = await fetch('/api/clear', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ product_id: pid }),
    });
    const data = await r.json();
    if (data.error) throw new Error(data.error);
    currentFailures = [];
    await loadGallery();
  } catch (err) {
    await showAlert('清空失败: ' + err.message);
  }
});

$('#zip-btn')?.addEventListener('click', async () => {
  const prod = activeProduct();
  const pid = prod?.id || currentProjectId;
  if (!pid) {
    await showAlert('请先选择项目或产品');
    return;
  }
  window.location.href = `/api/download_zip?product_id=${encodeURIComponent(pid)}`;
});

// ---------- 大图预览（支持左右切换）----------
let lbList = [];   // 当前可预览的图片 URL 列表
let lbIndex = 0;   // 当前预览索引

function openLightbox(list, index) {
  lbList = list;
  lbIndex = index;
  showLightbox();
  $('#lightbox').classList.remove('hidden');
}

function showLightbox() {
  if (!lbList.length) return;
  // 索引循环
  lbIndex = (lbIndex + lbList.length) % lbList.length;
  $('#lightbox-img').src = lbList[lbIndex];
  // 只有一张时隐藏左右箭头
  const single = lbList.length <= 1;
  $('#lb-prev').classList.toggle('hidden', single);
  $('#lb-next').classList.toggle('hidden', single);
}

// 全局代理所有 [data-full] 元素的点击预览，精确定位逻辑容器并过滤隐藏元素，解决重试/动态更新缓存以及跨容器轮播的 Bug
document.addEventListener('click', (e) => {
  const img = e.target.closest('[data-full]');
  if (!img) return;

  // 根据 clicked 元素定位它所处的最近逻辑容器（生成图、或者模型对比组等），避免混淆
  const container = img.closest('.results-row-grid') ||
                    img.closest('#results') ||
                    img.closest('.cmp-group-grid') ||
                    img.closest('#compare-results') ||
                    document;

  // 仅在当前容器内寻找 data-full 元素，并过滤掉隐藏或宽度为 0 的无效元素
  const all = Array.from(container.querySelectorAll('[data-full]'))
    .filter((el) => el.offsetWidth > 0 || el.offsetHeight > 0);
    
  const list = all.map((el) => el.dataset.full);
  const idx = all.indexOf(img);
  openLightbox(list, idx < 0 ? 0 : idx);
});

function bindLightbox() {
  // 已通过上述全局事件代理实现，此处保留空函数以保证旧代码调用兼容
}

function closeLightbox() {
  $('#lightbox').classList.add('hidden');
}

$('#lightbox .close').addEventListener('click', closeLightbox);
$('#lb-prev').addEventListener('click', (e) => {
  e.stopPropagation();
  lbIndex -= 1;
  showLightbox();
});
$('#lb-next').addEventListener('click', (e) => {
  e.stopPropagation();
  lbIndex += 1;
  showLightbox();
});
$('#lightbox').addEventListener('click', (e) => {
  if (e.target.id === 'lightbox') closeLightbox();
});
// 键盘：ESC 关闭，左右方向键切换
document.addEventListener('keydown', (e) => {
  if ($('#lightbox').classList.contains('hidden')) return;
  if (e.key === 'Escape') closeLightbox();
  else if (e.key === 'ArrowLeft') { lbIndex -= 1; showLightbox(); }
  else if (e.key === 'ArrowRight') { lbIndex += 1; showLightbox(); }
});

// 背景来源切换：联动「整项目兜底背景」入口的显隐。
document.querySelectorAll('.bg-source-select').forEach((sel) => {
  sel.addEventListener('change', syncBgSourceUI);
});

// ---------- 批量导入 / 托管生成 ----------
let batchFiles = [];               // 母文件夹选中的全部 File（含子目录）
let batchSelected = new Set();     // 已勾选待生成的 project_id
let tasksPollTimer = null;         // 任务中心统一轮询定时器（轮询 /api/batch_jobs）
// 正在生成中的占用集（plan 05 结果卡防重复占位消费）：
//   slotSet  —— 已分配批次号的在途图位 key 集合（key=busyKey，命中即显 loading + 禁按钮）
//   jobGroups —— batch_stamp 尚未分配的「整套在途」组（图未落盘，预铺整套 loading 空行）
let busySlots = { slotSet: new Set(), jobGroups: [] };
let batchCooldownTimer = null;     // 批量生成按钮冷却倒计时定时器
let batchJobIds = [];              // 本会话发起/跟踪中的批量任务 id（持久化以便刷新恢复）

/** 把选中的 File 列表映射成相对路径清单（与 files 同序同长度）。 */
function batchRelPaths() {
  return batchFiles.map((f) => f.webkitRelativePath || f.name);
}

function initBatch() {
  const folderInput = $('#batch-folder-input');
  if (folderInput) {
    folderInput.addEventListener('change', () => {
      batchFiles = Array.from(folderInput.files || []);
      $('#batch-import-btn').disabled = true; // 需重新预览后才允许导入
      $('#batch-preview-table').style.display = 'none';
      $('#batch-preview-body').innerHTML = '';
    });
  }

  $('#batch-preview-btn')?.addEventListener('click', batchPreview);
  $('#batch-import-btn')?.addEventListener('click', batchImport);
  $('#batch-generate-btn')?.addEventListener('click', batchGenerate);

  // 空白态介绍的两个入口：复用「新建」「批量导入」行为
  $('#welcome-new')?.addEventListener('click', () => $('#new-project')?.click());
  $('#welcome-import')?.addEventListener('click', openBatchModal);

  // 批量导入弹窗开关
  $('#batch-import-open')?.addEventListener('click', openBatchModal);
  $('#batch-modal-close')?.addEventListener('click', closeBatchModal);
  $('#batch-modal')?.addEventListener('click', (e) => {
    if (e.target === $('#batch-modal')) closeBatchModal(); // 点遮罩关闭
  });

  // 多选模式开关
  $('#multi-mode-toggle')?.addEventListener('change', (e) => {
    setMultiMode(e.target.checked);
  });
  $('#batch-select-all')?.addEventListener('click', () => batchToggleAll(true));
  $('#batch-select-none')?.addEventListener('click', () => batchToggleAll(false));

  // 恢复本地记录的任务 id；若有任务则启动统一轮询（含徽标刷新）
  loadBatchJobIds();
  if (batchJobIds.length) startTasksPolling();
}

/** 打开批量导入弹窗。 */
function openBatchModal() {
  $('#batch-modal')?.classList.remove('hidden');
}

/** 关闭批量导入弹窗，并清掉本批暂存。 */
function closeBatchModal() {
  $('#batch-modal')?.classList.add('hidden');
}

async function batchPreview() {
  if (!batchFiles.length) {
    await showAlert('请先选择母文件夹');
    return;
  }
  const btn = $('#batch-preview-btn');
  btn.disabled = true;
  try {
    const r = await fetch('/api/batch_preview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        rel_paths: batchRelPaths(),
        titles_text: $('#batch-titles-text').value || '',
      }),
    });
    const data = await safeJson(r);
    if (!r.ok || data.error) throw new Error(data.error || '预览失败');
    renderBatchPreview(data);
  } catch (e) {
    await showAlert('解析预览失败: ' + e.message);
  } finally {
    btn.disabled = false;
  }
}

function renderBatchPreview(data) {
  const tbody = $('#batch-preview-body');
  const projects = data.projects || [];
  tbody.innerHTML = '';
  const mark = (b) => (b ? '✓' : '—');
  projects.forEach((p) => {
    const tr = document.createElement('tr');
    if (!p.matched_titles) tr.className = 'batch-row-warn';
    tr.innerHTML = `
      <td>${escapeHtml(p.name)}</td>
      <td>${Number(p.screenshot_count) || 0}</td>
      <td>${mark(p.matched_titles)}</td>
      <td>${mark(p.has_background)}</td>`;
    tbody.appendChild(tr);
  });
  $('#batch-preview-table').style.display = projects.length ? '' : 'none';

  const ul = $('#batch-warnings');
  ul.innerHTML = '';
  (data.warnings || []).forEach((w) => {
    const li = document.createElement('li');
    li.textContent = w;
    ul.appendChild(li);
  });

  $('#batch-import-btn').disabled = !projects.length;
}

async function batchImport() {
  if (!batchFiles.length) {
    await showAlert('请先选择母文件夹并解析预览');
    return;
  }
  const btn = $('#batch-import-btn');
  const orig = btn.textContent;
  btn.disabled = true;
  btn.textContent = '⏳ 导入中…';
  try {
    const relPaths = batchRelPaths();
    const fd = new FormData();
    fd.append('titles_text', $('#batch-titles-text').value || '');
    fd.append('rel_paths', JSON.stringify(relPaths));
    // files 必须与 rel_paths 同序同长度（后端 zip 校验）。不手动设 Content-Type。
    batchFiles.forEach((f) => fd.append('files', f));

    const r = await fetch('/api/batch_import', { method: 'POST', body: fd });
    const data = await safeJson(r);
    if (!r.ok || data.error) throw new Error(data.error || '导入失败');

    const n = (data.projects || []).length;
    const warnings = data.warnings || [];
    // 导入成功后清空本批暂存，关闭弹窗，刷新左侧统一项目列表。
    batchFiles = [];
    const folderInput = $('#batch-folder-input');
    if (folderInput) folderInput.value = '';
    $('#batch-titles-text').value = '';
    $('#batch-preview-table').style.display = 'none';
    $('#batch-preview-body').innerHTML = '';
    $('#batch-warnings').innerHTML = '';
    btn.textContent = orig;
    btn.disabled = true;
    closeBatchModal();
    await loadProjects();
    let msg = `成功导入 ${n} 个项目`;
    if (warnings.length) msg += `\n注意：\n` + warnings.join('\n');
    await showAlert(msg);
    return;
  } catch (e) {
    await showAlert('导入项目失败: ' + e.message);
  }
  btn.disabled = false;
  btn.textContent = orig;
}

// 多选模式开关：开启时项目列表显示复选框 + 全选/反选 + 批量生成按钮。
function setMultiMode(on) {
  multiMode = on;
  $('#multi-actions')?.classList.toggle('hidden', !on);
  const genBtn = $('#batch-generate-btn');
  if (genBtn) genBtn.classList.toggle('hidden', !on);
  if (!on) batchSelected.clear();
  renderProjectList(lastProjects);
  updateBatchGenerateBtn();
}

function batchToggleAll(on) {
  lastProjects.forEach((p) => {
    if (on) batchSelected.add(p.id);
    else batchSelected.delete(p.id);
  });
  renderProjectList(lastProjects);
  updateBatchGenerateBtn();
}

function updateBatchGenerateBtn() {
  const btn = $('#batch-generate-btn');
  if (!btn) return;
  const n = batchSelected.size;
  btn.textContent = `🚀 批量生成选中 (${n})`;
  btn.disabled = n === 0;
}

const BATCH_JOBS_KEY = 'batchJobIds';   // localStorage：本会话跟踪中的任务 id 数组
const BATCH_COOLDOWN_SEC = 5;           // 批量生成按钮冷却秒数（防连点重复提交多套）

/** 从 localStorage 读出跟踪中的任务 id 数组（容错：解析失败则置空）。 */
function loadBatchJobIds() {
  try {
    const raw = localStorage.getItem(BATCH_JOBS_KEY);
    const arr = raw ? JSON.parse(raw) : [];
    batchJobIds = Array.isArray(arr) ? arr : [];
  } catch {
    batchJobIds = [];
  }
}

/** 持久化跟踪中的任务 id 数组。 */
function saveBatchJobIds() {
  try { localStorage.setItem(BATCH_JOBS_KEY, JSON.stringify(batchJobIds)); } catch {}
}

/**
 * 把一个任务 id 纳入跟踪并启动统一轮询。单产品与批量任务共用同一份跟踪列表，
 * 刷新/重开页面后都能从任务中心恢复进度（解决「一刷新任务状态没了」）。
 */
function trackJob(jobId) {
  if (!jobId) return;
  if (!batchJobIds.includes(jobId)) {
    batchJobIds.unshift(jobId);
    saveBatchJobIds();
  }
  startTasksPolling();
}

async function batchGenerate() {
  if (!batchSelected.size) return;
  const btn = $('#batch-generate-btn');
  const orig = btn.textContent;
  btn.disabled = true;
  btn.textContent = '⏳ 提交中…';
  try {
    const r = await fetch('/api/batch_generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        project_ids: [...batchSelected],
        variants: parseInt($('#variants')?.value || '1', 10) || 1,
        model: selectedModelId() || null,
        color_family: selectedColorFamily() || null,
        text_style: selectedTextStyle() || null,
        model_spec: selectedModelSpec() || null,
        model_backend: selectedModelBackend() || null,
        // 级别不下传：批量按「各项目产品画像的默认级别」出图（后端回落 meta.grade）。
        // 上传面板 controls 的「级别」下拉只服务单张生成，不覆盖批量所选项目各自默认级别。
        grade: null,
        // 边框样式不下传：不送即 forced 为空，后端 _pick_variant_styles 落 "auto"，
        // 由合成期按每张背景四周像素挑「和谐同系」框（取代旧的逐套随机）。
      }),
    });
    const data = await safeJson(r);
    if (!r.ok || data.error) throw new Error(data.error || '批量生成失败');

    // 记下 job id 并启动统一轮询：刷新/重开页面后任务中心可恢复跟踪。
    trackJob(data.batch_job_id);
    // 提交成功即关多选并清空勾选，避免「一直点、一直生成多套」。
    setMultiMode(false);
    const toggle = $('#multi-mode-toggle');
    if (toggle) toggle.checked = false;
    // 非阻塞 toast 替代旧的阻塞式 showAlert：提交即弹、可一键去任务页，不打断操作。
    showTaskToast('已提交批量生成任务', { jobId: data.batch_job_id });
    // 5 秒冷却：双保险，期间无法再次提交（即便用户立刻重开多选）。
    startBatchCooldown(BATCH_COOLDOWN_SEC);
  } catch (e) {
    await showAlert('批量生成失败: ' + e.message);
    btn.textContent = orig;
    updateBatchGenerateBtn();
  }
}

/**
 * 批量生成按钮冷却倒计时：禁用按钮并显示剩余秒数，结束后恢复正常态。
 * 多选关闭后按钮虽隐藏，但冷却保证即便重开多选也无法在窗口内连点。
 */
function startBatchCooldown(seconds) {
  const btn = $('#batch-generate-btn');
  if (!btn) return;
  if (batchCooldownTimer) clearInterval(batchCooldownTimer);
  let left = seconds;
  btn.disabled = true;
  btn.textContent = `⏳ 冷却中 ${left}s`;
  batchCooldownTimer = setInterval(() => {
    left -= 1;
    if (left <= 0) {
      clearInterval(batchCooldownTimer);
      batchCooldownTimer = null;
      updateBatchGenerateBtn();   // 恢复「批量生成选中 (n)」并按勾选数判定禁用
    } else {
      btn.textContent = `⏳ 冷却中 ${left}s`;
    }
  }, 1000);
}

// ---------- 任务中心 ----------

/**
 * 启动任务中心统一轮询：每 2s 拉一次 /api/batch_jobs，刷新徽标与（若弹窗打开）列表。
 * 所有任务进入终态后自动停止轮询。重复调用安全（先清旧定时器）。
 */
function startTasksPolling() {
  if (tasksPollTimer) clearInterval(tasksPollTimer);
  refreshTasks();
  tasksPollTimer = setInterval(refreshTasks, 2000);
}

/** 在途图位 key：product_id + batch + variant + page_index。
 *  与结果卡 failureKey（batch-variant-page，见约 1082 行）同规则，仅前置 pid 以跨产品去重。 */
function busyKey(productId, batch, variant, pageIndex) {
  return `${productId}-${batch}-${variant}-${pageIndex}`;
}

/**
 * 基于任务 jobs 计算「占用集」：仍在运行（running/queued）任务的 targets 图位。
 * 返回 { slotSet, jobGroups } 并写入模块级 busySlots，供 plan 05 结果卡防重复占位消费。
 *   - slotSet：batch_stamp 已回填（图位落盘就位）的在途 key 集合，渲染时命中即置 loading + 禁按钮。
 *   - jobGroups：batch_stamp 仍为 null（整套还没落盘）的在途套，按 job 归组预铺整套 loading 空行。
 * 始终计算，与任务 Tab 是否打开无关（依赖 04：轮询始终执行 computeBusySlots）。
 */
function computeBusySlots(jobs) {
  const slotSet = new Set();
  const jobGroups = [];
  for (const job of jobs) {
    const running = job.status === 'running' || job.status === 'queued';
    if (!running) continue;
    const targets = Array.isArray(job.targets) ? job.targets : [];
    // 本 job 里 batch_stamp 尚未分配的图位，按 (pid, variant, page) 归到「整套在途」组。
    const pendingByGroup = {};
    for (const t of targets) {
      if (!t || t.product_id == null) continue;
      if (t.batch_stamp == null) {
        const gkey = `${t.product_id}__v${t.variant}`;
        if (!pendingByGroup[gkey]) {
          pendingByGroup[gkey] = {
            job_id: job.id,
            product_id: t.product_id,
            variant: t.variant,
            pages: new Set(),
          };
        }
        pendingByGroup[gkey].pages.add(t.page_index);
      } else {
        slotSet.add(busyKey(t.product_id, t.batch_stamp, t.variant, t.page_index));
      }
    }
    for (const g of Object.values(pendingByGroup)) jobGroups.push(g);
  }
  busySlots = { slotSet, jobGroups };
  return busySlots;
}

/** 当前占用集的稳定签名（slotSet + jobGroups 归一化排序）：轮询间比对，变化才触发重渲。 */
function busySlotsSig() {
  const bs = busySlots || {};
  const slots = [...(bs.slotSet || [])].sort().join('|');
  const groups = (bs.jobGroups || [])
    .map((g) => `${g.product_id}__v${g.variant}:${[...g.pages].sort((a, b) => a - b).join(',')}`)
    .sort()
    .join('|');
  return `${slots}##${groups}`;
}

/** 拉取所有批量任务一次，更新徽标 + 列表；无运行中任务则停轮询。 */
let _tasksPrevRunning = 0;
let _busySlotsSig = '';            // 上一轮占用集签名，用于检测图位进出占用集触发重渲
async function refreshTasks() {
  try {
    const r = await fetch('/api/batch_jobs');
    const data = await safeJson(r);
    if (data.error && !data.jobs) throw new Error(data.error);
    const jobs = data.jobs || [];
    const running = Number(data.running) || 0;

    updateTaskBadge(running);

    // 始终计算「占用集」：正在生成中的图位（product_id + variant + page_index），
    // 供结果卡防重复占位消费（plan 05），与任务 Tab 是否打开无关。
    computeBusySlots(jobs);

    // 列表 DOM 仅在任务 Tab 激活（panel-tasks 未隐藏）时渲染，切走后不重复渲染。
    if (!$('#panel-tasks')?.classList.contains('hidden')) {
      renderTaskList(jobs);
    }

    // 占用集变化（图位进/出在途）→ 触发一次结果重渲：
    //   进：命中的格子换成 loading 占位、禁按钮；整套在途预铺 loading 空行。
    //   出：任务完成的格子从占用集消失，重渲把 loading 换回真图 / 恢复按钮。
    // 与下方「running 归零 → loadProjects」协调：这里只重渲当前项目画廊（不重复拉项目列表）。
    const sig = busySlotsSig();
    if (sig !== _busySlotsSig) {
      _busySlotsSig = sig;
      // 有真图落盘的完成场景由 loadGallery 拉最新画廊；纯占用态变化也复用它重渲。
      if (currentProjectId || activeProduct()) loadGallery();
    }

    // 有任务从「运行中」转为「全部完成」：刷新项目列表（新图已落盘）。
    if (_tasksPrevRunning > 0 && running === 0) {
      loadProjects();
    }
    _tasksPrevRunning = running;

    // 全部任务进入终态后停止轮询，避免空转。
    if (running === 0) {
      if (tasksPollTimer) { clearInterval(tasksPollTimer); tasksPollTimer = null; }
    }
  } catch {
    // 网络抖动忽略，下个周期再试；彻底失败则停轮询。
    if (tasksPollTimer) { clearInterval(tasksPollTimer); tasksPollTimer = null; }
  }
}

/** 更新「📋 任务」Tab 标题上的徽标：显示运行中任务数，0 时隐藏。 */
function updateTaskBadge(running) {
  const badge = $('#tab-tasks-badge');
  if (!badge) return;
  if (running > 0) {
    badge.textContent = String(running);
    badge.classList.remove('hidden');
  } else {
    badge.classList.add('hidden');
  }
}

/** 渲染任务中心列表：每个任务（单产品 / 批量）一张卡片，显示进度与子项状态。 */
function renderTaskList(jobs) {
  const box = $('#task-center-list');
  if (!box) return;
  // 事件委托：只在容器上绑一次，兼容每轮 innerHTML 重渲导致的按钮重建。
  if (!box.dataset.retryBound) {
    box.dataset.retryBound = '1';
    box.addEventListener('click', (e) => {
      const btn = e.target.closest('.task-retry-btn');
      if (!btn || !box.contains(btn)) return;
      const jobId = btn.getAttribute('data-retry-job');
      if (jobId) retryFailedSlots(jobId, btn);
    });
  }
  if (!jobs.length) {
    box.innerHTML = '<div class="task-center-empty">暂无生成任务。</div>';
    return;
  }
  box.innerHTML = jobs.map(renderTaskCard).join('');
}

/**
 * 一键重试某任务的所有失败图位：POST /api/task/<jobId>/retry_failed（plan 03）。
 * 成功后按返回结构（job_id 或 job_ids）逐个 trackJob 跟踪，并弹 toast；
 * 无失败图位/任务不存在等 4xx → toast 报错，不新建空任务。
 */
async function retryFailedSlots(jobId, btn) {
  if (btn) { btn.disabled = true; btn.textContent = '⏳ 提交中…'; }
  try {
    const r = await fetch(`/api/task/${encodeURIComponent(jobId)}/retry_failed`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
    });
    const data = await safeJson(r);
    if (!r.ok || data.error) throw new Error(data.error || '重试失败');
    // 03 返回 { job_ids: [...], job_id: job_ids[0] }：逐个跟踪、启动轮询。
    const ids = Array.isArray(data.job_ids) && data.job_ids.length
      ? data.job_ids
      : (data.job_id ? [data.job_id] : []);
    ids.forEach((id) => trackJob(id));
    const n = ids.length;
    showTaskToast(n > 1 ? `已提交 ${n} 个重试任务` : '已提交重试任务', { jobId: ids[0] });
  } catch (e) {
    showTaskToast('重试失败：' + e.message);
    // 失败恢复按钮，让用户可再次尝试；成功则下一轮重渲自然更新卡片。
    if (btn) { btn.disabled = false; btn.textContent = '🔁 重试失败图'; }
  }
}

/**
 * 渲染单个任务卡片。单产品（kind=single）与批量（kind=batch）共用统一 schema：
 * total/done 为图片级总进度，items 为子项清单（单产品按方案、批量按项目），
 * current 为当前子项。前端只读这套标准字段，不关心底层串行/并发。
 */
function renderTaskCard(job) {
  const running = job.status === 'running' || job.status === 'queued';
  const statusCls = running ? 'run' : (job.status === 'error' ? 'err' : 'ok');
  const statusText = running
    ? (job.status === 'queued' ? '排队中' : '进行中')
    : (job.status === 'error' ? '出错' : '已完成');

  const isBatch = job.kind === 'batch';
  const kindLabel = isBatch ? '批量' : '单产品';
  const items = Array.isArray(job.items) ? job.items : [];
  const totalI = Number(job.total) || 0;
  const doneI = Number(job.done) || 0;

  // 进度文字行：批量显示「项目 x/y」，单产品显示「方案 x/y」；都带当前子项。
  const doneItems = items.filter((it) => it.status === 'done' || it.status === 'error').length;
  const unit = isBatch ? '项目' : '方案';
  let line = items.length ? `${unit} ${doneItems}/${items.length}` : '';
  const cur = job.current;
  if (cur) {
    const seg = `当前「${escapeHtml(cur.name)}」图 ${Number(cur.done) || 0}/${Number(cur.total) || 0}`;
    line = line ? `${line} · ${seg}` : seg;
  }
  const bar = `<progress max="${totalI || 1}" value="${doneI}"></progress> <span class="batch-status-count">${doneI}/${totalI} 张</span>`;

  const icon = (s) => (s === 'done' ? '✓' : s === 'error' ? '✗' : '⏳');
  const rows = items.map((it) => {
    const cls = it.status === 'error' ? 'err' : (it.status === 'done' ? 'ok' : 'run');
    const detail = it.status === 'error'
      ? (it.error ? escapeHtml(it.error) : '失败')
      : `${Number(it.ok_count) || 0} 成${(it.fail_count ? ` / ${it.fail_count} 败` : '')}`;
    return `<li class="batch-proj ${cls}"><span>${icon(it.status)} ${escapeHtml(it.name || it.key || '')}</span><span class="batch-proj-detail">${detail}</span></li>`;
  }).join('');

  let tail = '';
  // 含失败图位：任一子项 error 或 fail_count>0，或整任务 status==="error"。
  // 终态才给「重试失败图」入口（运行中不重试，避免与在途图位冲突）。
  const failed = items.filter(
    (it) => it.status === 'error' || (it.fail_count || 0) > 0
  ).length;
  const hasFailed = !running && (failed > 0 || job.status === 'error');
  if (!running) {
    if (job.status === 'error') {
      tail = `<div class="batch-status-done err">任务出错：${escapeHtml(job.error || '未知')}</div>`;
    } else {
      const noun = isBatch ? '个项目' : '个方案';
      tail = `<div class="batch-status-done">完成：${doneItems}/${items.length} ${noun}`
           + (failed ? `，其中 ${failed} 个有失败。` : '。')
           + `</div>`;
    }
  }
  // 重试按钮走事件委托（renderTaskList 每轮重渲 innerHTML，直接绑定会丢）。
  const retryBtn = hasFailed
    ? `<div class="task-card-actions"><button type="button" class="task-retry-btn" data-retry-job="${escapeHtml(String(job.id || ''))}">🔁 重试失败图</button></div>`
    : '';

  return `<div class="task-card">`
    + `<div class="task-card-head">`
    + `<span class="task-card-title"><span class="task-kind">${kindLabel}</span> 任务 ${escapeHtml(String(job.id || '').slice(0, 6))} · ${formatTaskTime(job.created_at)}</span>`
    + `<span class="task-card-status ${statusCls}">${statusText}</span>`
    + `</div>`
    + (line ? `<div class="batch-status-line">${line}</div>` : '')
    + `<div class="batch-status-bar">${bar}</div>`
    + (rows ? `<ul class="batch-proj-list">${rows}</ul>` : '')
    + tail
    + retryBtn
    + `</div>`;
}

/** 把后端的秒级时间戳格式化为 HH:MM:SS。 */
function formatTaskTime(ts) {
  if (!ts) return '';
  const d = new Date(Number(ts) * 1000);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n) => String(n).padStart(2, '0');
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

// ---------- 上包 Tab：已选定包的展示 / 检索 / 批量下载 ----------

// 上包 Tab 当前勾选待下载的 product_id 集合。
let uploaderChecked = new Set();

// 根据勾选数量启用/禁用批量下载按钮，并更新计数。
function updateUploaderDownloadBtn() {
  const btn = $('#uploader-download-btn');
  if (!btn) return;
  const n = uploaderChecked.size;
  btn.disabled = n === 0;
  btn.textContent = n > 0 ? `📦 批量下载选中 (${n})` : '📦 批量下载选中';
}

// 构建一行 App 项：勾选框 + App 名 + 张数（可选路径列表，全局搜索时展示）。
function renderUploaderRow(app, paths) {
  const row = document.createElement('div');
  row.className = 'uploader-row';
  const checked = uploaderChecked.has(app.product_id);
  const countText = typeof app.count === 'number' ? `${app.count} 张` : '';
  const badge = reviewBadgeHtml(app.review);
  const pathsHtml = (paths && paths.length)
    ? `<div class="uploader-paths">${paths.map((p) => escapeHtml(p)).join('<br>')}</div>`
    : '';
  row.innerHTML = `
    <label class="uploader-check-label">
      <input type="checkbox" class="uploader-check" ${checked ? 'checked' : ''} />
      <span class="uploader-app-name">${escapeHtml(projectDisplayName(app.name || app.product_id, app.package_name))}</span>
      <span class="uploader-app-count">${countText}</span>
      ${badge}
    </label>
    ${pathsHtml}`;
  const cb = row.querySelector('.uploader-check');
  cb.addEventListener('change', () => {
    if (cb.checked) uploaderChecked.add(app.product_id);
    else uploaderChecked.delete(app.product_id);
    row.classList.toggle('checked', cb.checked);
    updateUploaderDownloadBtn();
  });
  row.classList.toggle('checked', checked);
  return row;
}

/**
 * 上包 Tab 的加载钩子（覆盖 plan 83 占位）。拉取 /api/uploader/list，
 * 按提审日期分组渲染，每组一个日期标题、组内每个 App 一行带勾选框。
 * 每次切到上包 Tab 时被调用。
 */
async function loadUploader() {
  const listEl = $('#uploader-list');
  if (!listEl) return;
  listEl.innerHTML = '<p class="hint">加载中…</p>';
  let data;
  try {
    const r = await fetch('/api/uploader/list');
    data = await r.json();
    if (!r.ok || !data.ok) throw new Error(data.error || '加载失败');
  } catch (err) {
    listEl.innerHTML = `<p class="hint">加载失败：${escapeHtml(err.message)}</p>`;
    return;
  }
  const groups = data.groups || [];
  // 剪枝：已不在列表里的勾选项移除。
  const liveIds = new Set();
  groups.forEach((g) => (g.apps || []).forEach((a) => a && a.product_id && liveIds.add(a.product_id)));
  uploaderChecked = new Set([...uploaderChecked].filter((id) => liveIds.has(id)));

  listEl.innerHTML = '';
  if (!groups.length) {
    listEl.innerHTML = '<p class="hint">暂无已选定的包。请先在「🎨 生成器」Tab 里选定一套图并确认。</p>';
    updateUploaderDownloadBtn();
    return;
  }
  groups.forEach((group) => {
    const groupEl = document.createElement('div');
    groupEl.className = 'uploader-date-group';
    const apps = group.apps || [];
    const header = document.createElement('div');
    header.className = 'uploader-date-header';
    header.innerHTML = `
      <span class="uploader-date-date">${escapeHtml(group.date || '未知日期')}</span>
      <span class="uploader-date-count">(${apps.length})</span>`;
    groupEl.appendChild(header);
    apps.forEach((app) => groupEl.appendChild(renderUploaderRow(app, null)));
    listEl.appendChild(groupEl);
  });
  updateUploaderDownloadBtn();
}

// 检索：调 /api/uploader/search?q=，命中项平铺展示（附文件路径）；q 为空恢复完整分组列表。
async function searchUploader() {
  const input = $('#uploader-search');
  const listEl = $('#uploader-list');
  if (!input || !listEl) return;
  const q = input.value.trim();
  if (!q) {
    await loadUploader();
    return;
  }
  listEl.innerHTML = '<p class="hint">检索中…</p>';
  let data;
  try {
    const r = await fetch(`/api/uploader/search?q=${encodeURIComponent(q)}`);
    data = await r.json();
    if (!r.ok || !data.ok) throw new Error(data.error || '检索失败');
  } catch (err) {
    listEl.innerHTML = `<p class="hint">检索失败：${escapeHtml(err.message)}</p>`;
    return;
  }
  const results = data.results || [];
  // 剪枝勾选项到命中集合外仍保留（跨检索保持勾选），仅按结果渲染。
  listEl.innerHTML = '';
  if (!results.length) {
    listEl.innerHTML = `<p class="hint">没有匹配「${escapeHtml(q)}」的已选定包。</p>`;
    updateUploaderDownloadBtn();
    return;
  }
  const wrap = document.createElement('div');
  wrap.className = 'uploader-date-group';
  results.forEach((res) => {
    const app = {
      product_id: res.product_id,
      name: res.name,
      count: (res.paths || []).length,
    };
    wrap.appendChild(renderUploaderRow(app, res.paths || []));
  });
  listEl.appendChild(wrap);
  updateUploaderDownloadBtn();
}

// 批量下载：收集勾选的 product_id，POST /api/uploader/download，用 blob 触发浏览器下载 zip。
async function downloadUploaderSelected() {
  const btn = $('#uploader-download-btn');
  const ids = [...uploaderChecked];
  if (!ids.length) {
    await showAlert('请先勾选至少一个 App。');
    return;
  }
  const prevText = btn ? btn.textContent : '';
  if (btn) { btn.disabled = true; btn.textContent = '打包中…'; }
  try {
    const r = await fetch('/api/uploader/download', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ product_ids: ids }),
    });
    if (!r.ok) {
      let msg = '下载失败';
      try { const e = await r.json(); msg = e.error || msg; } catch {}
      await showAlert(msg);
      return;
    }
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'uploader_selected.zip';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  } catch (err) {
    await showAlert('请求失败: ' + err.message);
  } finally {
    if (btn) { btn.textContent = prevText; }
    updateUploaderDownloadBtn();
  }
}

// 同步过审状态：POST /api/review/sync，完成后回显统计并刷新当前列表（徽标更新）。
async function syncReview() {
  const btn = $('#review-sync-btn');
  const prevText = btn ? btn.textContent : '';
  if (btn) { btn.disabled = true; btn.textContent = '同步中…'; }
  try {
    const r = await fetch('/api/review/sync', { method: 'POST' });
    const data = await safeJson(r);
    if (!r.ok || !data.ok) throw new Error(data.detail || data.error || '同步失败');
    const updated = Number(data.updated || 0);
    const unknown = data.unknown_raw || [];
    let msg = `已同步过审状态，更新 ${updated} 个包。`;
    if (unknown.length) {
      msg += `\n有 ${unknown.length} 个未识别的状态文案，建议回来补映射：\n`
        + unknown.slice(0, 10).map((s) => `· ${s}`).join('\n');
    }
    await showAlert(msg, '同步完成');
  } catch (err) {
    await showAlert('同步失败: ' + (err.message || String(err)));
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = prevText; }
    // 刷新当前列表让徽标更新（检索态则重跑检索，否则重拉完整分组）。
    const searchInput = $('#uploader-search');
    if (searchInput && searchInput.value.trim()) await searchUploader();
    else await loadUploader();
  }
}

// 绑定上包 Tab 的检索/下载交互（init 时调用一次）。
function initUploader() {
  const searchBtn = $('#uploader-search-btn');
  const searchInput = $('#uploader-search');
  const downloadBtn = $('#uploader-download-btn');
  const syncBtn = $('#review-sync-btn');
  if (searchBtn) searchBtn.addEventListener('click', searchUploader);
  if (searchInput) {
    searchInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') { e.preventDefault(); searchUploader(); }
    });
    // 清空输入即恢复完整列表。
    searchInput.addEventListener('input', () => {
      if (!searchInput.value.trim()) loadUploader();
    });
  }
  if (downloadBtn) downloadBtn.addEventListener('click', downloadUploaderSelected);
  if (syncBtn) syncBtn.addEventListener('click', syncReview);
}

function initTabs() {
  const tabGen = $('#tab-generator');
  const tabUp = $('#tab-uploader');
  const tabTasks = $('#tab-tasks');
  const panelGen = $('#panel-generator');
  const panelUp = $('#panel-uploader');
  const panelTasks = $('#panel-tasks');
  if (!tabGen || !tabUp || !panelGen || !panelUp) return;

  function activate(which) {
    panelGen.classList.toggle('hidden', which !== 'generator');
    panelUp.classList.toggle('hidden', which !== 'uploader');
    if (panelTasks) panelTasks.classList.toggle('hidden', which !== 'tasks');
    tabGen.classList.toggle('active', which === 'generator');
    tabUp.classList.toggle('active', which === 'uploader');
    if (tabTasks) tabTasks.classList.toggle('active', which === 'tasks');
    if (which === 'uploader') loadUploader();
    if (which === 'tasks') refreshTasks();  // 切到任务 Tab 立即刷一次列表
  }

  tabGen.addEventListener('click', () => activate('generator'));
  tabUp.addEventListener('click', () => activate('uploader'));
  if (tabTasks) tabTasks.addEventListener('click', () => activate('tasks'));

  // 暴露给模块级：toast「去任务页」按钮等外部调用方切 Tab 用。
  activateTab = activate;
}

// initTabs 内 activate 的模块级句柄（初始为空，initTabs 执行后赋值）。
// 供 showTaskToast 的「去任务页」按钮复用，避免重复实现切 Tab 逻辑。
let activateTab = null;

// ---------- 初始化 ----------
initTabs();
initUploader();
initConfirmSelectionBtn();
initRegenFallbackBtn();
initSlots();
loadLayouts();
loadTextStyles();
loadFonts();
loadModelSpecs();
loadFrameStyles();
loadModelBackends();
loadGrades();
loadBgPrompts();
initBgPromptInfer();
loadProjects();
initBatch();
syncBgSourceUI();

