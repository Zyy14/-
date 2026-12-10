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
let collageTemplates = [];
let collagePreviewIndex = 0;
let collagePreviewReturnFocus = null;
// 模板下拉里的「随机」哨兵值：选中后不下传具体 template_id/source_pages，
// 由后端按每个项目自身截图数各自挑一个可用模板（见 selectedCollageConfig）。
const RANDOM_TEMPLATE_VALUE = '__random__';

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

/** Logo 二次优化输入：返回修改要求；空串表示执行默认精修，null 表示取消。 */
function showLogoRefinePrompt(variant, originalPrompt = '') {
  return new Promise((resolve) => {
    const overlay = document.createElement('div');
    overlay.className = 'custom-modal-overlay';
    overlay.innerHTML = `
      <div class="custom-modal-box logo-refine-modal">
        <div class="custom-modal-title">优化方案 v${Number(variant)}</div>
        <div class="custom-modal-content logo-refine-content">
          ${originalPrompt ? `<details><summary>查看原始 Prompt</summary><pre>${escapeHtml(originalPrompt)}</pre></details>` : ''}
          <label>
            <span>本次修改要求</span>
            <textarea class="logo-refine-input" rows="5" maxlength="2000" placeholder="留空则自动优化细节、配色与完成度"></textarea>
          </label>
        </div>
        <div class="custom-modal-actions">
          <button class="secondary custom-modal-cancel" type="button">取消</button>
          <button class="primary custom-modal-ok" type="button">开始优化</button>
        </div>
      </div>`;
    document.body.appendChild(overlay);
    overlay.offsetHeight;
    overlay.classList.add('show');
    const input = overlay.querySelector('.logo-refine-input');
    const close = (value) => {
      overlay.classList.remove('show');
      overlay.style.pointerEvents = 'none';
      setTimeout(() => { overlay.remove(); resolve(value); }, 200);
    };
    overlay.querySelector('.custom-modal-cancel').addEventListener('click', () => close(null));
    overlay.querySelector('.custom-modal-ok').addEventListener('click', () => close(input.value.trim()));
    overlay.addEventListener('click', (e) => { if (e.target === overlay) close(null); });
    input.focus();
  });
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
  const head = '<option value="" selected>随机（默认）</option>';
  document.querySelectorAll('.layout-select').forEach((sel) => {
    sel.innerHTML = head + items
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
  const head = '<option value="" selected>随机（默认）</option>';
  document.querySelectorAll('.text-style-select').forEach((sel) => {
    sel.innerHTML = head + items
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

/**
 * AI 艺术字标题：往高级设置面板注入「开关 + 风格下拉」，并拉取风格库填充下拉。
 * 开关默认开 → 生成请求带 headline_mode=ai_artword（整批恒 AI 艺术字，普通标题不参与
 * 随机）；取消勾选带 headline_mode=pil（后端纯 PIL 渲染标题，全批统一普通标题）。
 * 风格下拉选「随机」→ 逐套随机风格；选具体风格→全套沿用。
 * AI 任一环硬失败时后端自行回退 PIL。控件用 JS 注入：与 title_styles 一起懒加载，风格库为空时整块不渲染。
 */
async function loadTitleStyles() {
  let items = [];
  try {
    const r = await fetch('/api/title_styles');
    const data = await r.json();
    items = data.title_styles || [];
  } catch {
    items = [];
  }
  window._TITLE_STYLES = items;
  if (!items.length) return;  // 风格库不可用：不注入控件，恒走 pil

  document.querySelectorAll('.controls-advanced .controls').forEach((box) => {
    if (box.querySelector('.headline-mode-toggle')) return;  // 幂等：不重复注入
    const panel = box.querySelector('[data-panel]')?.dataset.panel || 'upload';
    const wrap = document.createElement('label');
    wrap.className = 'headline-ai-label';
    wrap.innerHTML = `
      <span class="headline-ai-head">
        <input type="checkbox" class="headline-mode-toggle" data-panel="${panel}" checked />
        AI 艺术字标题（参与随机）
      </span>
      <select class="title-style-select" data-panel="${panel}"></select>`;
    // 放在「方案数」/动作按钮之前，紧跟其它样式维度下拉。
    const anchor = box.querySelector('.controls-actions');
    if (anchor) box.insertBefore(wrap, anchor);
    else box.appendChild(wrap);
  });

  document.querySelectorAll('.title-style-select').forEach((sel) => {
    // 首项「🎲 随机」(value=空)：命中 AI 艺术字的套逐套随机风格；选具体风格则命中的套全套沿用。
    sel.innerHTML = '<option value="">🎲 随机风格</option>' + items
      .map((it) => `<option value="${it.id}">${it.label}</option>`)
      .join('');
  });
  // 开关联动：关→风格下拉禁用（视觉上表明不生效），开→可选。
  document.querySelectorAll('.headline-mode-toggle').forEach((cb) => {
    cb.addEventListener('change', () => {
      const sel = cb.closest('.headline-ai-label')?.querySelector('.title-style-select');
      if (sel) sel.disabled = !cb.checked;
    });
  });
}

/** 生成请求用的标题模式：开关开（默认勾选）→'ai_artword'，取消勾选→'pil'（纯 PIL）。 */
function selectedHeadlineMode() {
  const panel = 'upload';
  const el = document.querySelector(`.headline-mode-toggle[data-panel="${panel}"]`);
  return el?.checked ? 'ai_artword' : 'pil';
}

/**
 * 所选艺术字风格 id。开关关 / 控件未注入 / 选了「🎲 随机风格」→ 返回空串：后端
 * 据此逐套随机风格（命中 AI 艺术字的套各挑一个）。选了具体风格 → 返回该 id，全套沿用。
 */
function selectedTitleStyle() {
  if (selectedHeadlineMode() !== 'ai_artword') return '';
  const panel = 'upload';
  const el = document.querySelector(`.title-style-select[data-panel="${panel}"]`);
  return el?.value || '';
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
  // 首项「默认」(空串)：model_spec 不参与逐套随机，空 → 后端 get_model_spec 回退
  // 固定默认预设（非随机）。故措辞用「默认」而非「随机」，如实反映行为。
  const head = '<option value="" selected>默认</option>';
  document.querySelectorAll('.model-spec-select').forEach((sel) => {
    sel.innerHTML = head + items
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
  // 首项「默认」(空串)：model_backend 不参与逐套随机，空 → 后端回退固定默认后端。
  const head = '<option value="" selected>默认</option>';
  document.querySelectorAll('.model-backend-select').forEach((sel) => {
    sel.innerHTML = head + items
      .map((it) => `<option value="${it.id}">${it.label}</option>`)
      .join('');
  });
}

/** 拉取人像策略级别池，填充项目设置的「默认级别」下拉。缺省选 8 级（现状）。 */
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
  document.querySelectorAll('.project-grade-select').forEach((sel) => {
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
  const head = '<option value="">随机（默认）</option>';
  document.querySelectorAll('.bg-prompt-select').forEach((sel) => {
    const prev = sel.value;
    sel.innerHTML = head + items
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

function selectedGenerationEngine() {
  return document.querySelector('#generation-engine-toggle [data-engine="collage"].active')
    ? 'collage'
    : 'standard';
}

function selectedCollageConfig() {
  const templateId = $('#collage-template-select')?.value || '';
  if (templateId === RANDOM_TEMPLATE_VALUE) {
    return { random: true, options: {} };
  }
  return {
    template_id: templateId,
    source_pages: [...document.querySelectorAll('#collage-source-pages select')]
      .map((select) => Number(select.value)),
    options: {},
  };
}

function setCollageConfigError(message = '') {
  const error = $('#collage-config-error');
  if (!error) return;
  error.textContent = message;
  error.classList.toggle('hidden', !message);
}

function renderCollageSourcePages() {
  const container = $('#collage-source-pages');
  const templateId = $('#collage-template-select')?.value;
  const template = collageTemplates.find((item) => item.id === templateId);
  if (!container) return;
  const previous = [...container.querySelectorAll('select')].map((select) => select.value);
  container.innerHTML = '';
  if (templateId === RANDOM_TEMPLATE_VALUE) {
    const hint = document.createElement('p');
    hint.className = 'hint';
    hint.textContent = '将按每个项目自身的截图数量，各自随机挑一个合适的模板生成，无需指定素材位。';
    container.appendChild(hint);
    return;
  }
  if (!template) return;

  const pages = (uploadProject?.pages || []).slice().sort((a, b) => a.index - b.index);
  const designer = template.engine === 'designer_ai';
  const slotCount = designer ? Math.min(template.need, pages.length) : template.need;
  if (designer && pages.length > 0 && pages.length < template.need) {
    const hint = document.createElement('p');
    hint.className = 'hint';
    hint.textContent = '截图少于模板素材位时，会按所选顺序循环使用，例如 1、2、1、2。';
    container.appendChild(hint);
  }
  for (let slot = 0; slot < slotCount; slot += 1) {
    const label = document.createElement('label');
    label.textContent = `素材 ${slot + 1}`;
    const select = document.createElement('select');
    select.dataset.collageSourceSlot = String(slot);
    pages.forEach((page) => {
      const option = document.createElement('option');
      option.value = String(page.index);
      option.textContent = `图 ${page.index}${page.title ? ` · ${page.title}` : ''}`;
      select.appendChild(option);
    });
    const wanted = previous[slot] || String(slot + 1);
    if ([...select.options].some((option) => option.value === wanted)) select.value = wanted;
    select.addEventListener('change', () => setCollageConfigError(''));
    label.appendChild(select);
    container.appendChild(label);
  }
}

function selectedCollageTemplate() {
  return collageTemplates.find((item) => item.id === $('#collage-template-select')?.value) || null;
}

function renderCollageTemplatePreview() {
  const isRandom = $('#collage-template-select')?.value === RANDOM_TEMPLATE_VALUE;
  const template = selectedCollageTemplate();
  const previews = template?.preview_images || [];
  const current = window.CollageContract.previewState(previews, 0).current;
  const image = $('#collage-preview-thumb-image');
  const empty = $('#collage-preview-thumb-empty');
  $('#collage-preview-template-label').textContent = isRandom
    ? '🎲 随机（按项目自动挑选）'
    : template?.label || '选择模板后查看效果';
  $('#collage-preview-image-count').textContent = isRandom ? '效果随所选模板而定' : `${previews.length} 张参考图`;
  $('#collage-preview-trigger').disabled = !current;
  image.classList.toggle('hidden', !current);
  empty.classList.toggle('hidden', Boolean(current));
  image.src = current?.url || '';
}

function showCollageTemplatePreviewImage(index) {
  const template = selectedCollageTemplate();
  const state = window.CollageContract.previewState(template?.preview_images || [], index);
  if (!state.current) return;
  collagePreviewIndex = state.index;
  const image = $('#collage-preview-image');
  image.classList.remove('hidden');
  $('#collage-preview-error').classList.add('hidden');
  image.alt = state.current.label || template.label;
  image.src = state.current.url;
  $('#collage-preview-caption').textContent = state.current.label || template.label;
  $('#collage-preview-count').textContent = `${state.index + 1} / ${state.total}`;
  $('#collage-preview-prev').classList.toggle('hidden', !state.hasNavigation);
  $('#collage-preview-next').classList.toggle('hidden', !state.hasNavigation);
}

function openCollageTemplatePreview(index = 0) {
  const template = selectedCollageTemplate();
  if (!template?.preview_images?.length) return;
  collagePreviewReturnFocus = document.activeElement;
  $('#collage-preview-title').textContent = template.label;
  $('#collage-template-preview').classList.remove('hidden');
  showCollageTemplatePreviewImage(index);
  $('#collage-preview-close').focus();
}

function closeCollageTemplatePreview() {
  $('#collage-template-preview').classList.add('hidden');
  $('#collage-preview-image').src = '';
  collagePreviewReturnFocus?.focus?.();
  collagePreviewReturnFocus = null;
}

async function loadCollageTemplates() {
  const select = $('#collage-template-select');
  if (!select) return;
  try {
    const response = await fetch('/api/collage/templates');
    const data = await safeJson(response);
    if (!response.ok || !Array.isArray(data.templates)) throw new Error(data.error || '模板目录加载失败');
    collageTemplates = data.templates;
    const randomOption = `<option value="${RANDOM_TEMPLATE_VALUE}">🎲 随机（按项目自动挑选）</option>`;
    select.innerHTML = collageTemplates.length
      ? randomOption + collageTemplates.map((item) => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.label)}（${item.need} 张图）</option>`).join('')
      : '<option value="">没有可用模板</option>';
    select.disabled = !collageTemplates.length;
    renderCollageSourcePages();
    renderCollageTemplatePreview();
  } catch (error) {
    collageTemplates = [];
    select.innerHTML = '<option value="">模板加载失败</option>';
    select.disabled = true;
    renderCollageTemplatePreview();
    setCollageConfigError(error.message || '模板目录加载失败');
  }
}

function setGenerationEngine(engine) {
  const collage = engine === 'collage';
  $('#upload-panel')?.classList.toggle('collage-mode', collage);
  $('#collage-generation-settings')?.classList.toggle('hidden', !collage);
  document.querySelectorAll('#generation-engine-toggle [data-engine]').forEach((button) => {
    const selected = button.dataset.engine === (collage ? 'collage' : 'standard');
    button.classList.toggle('active', selected);
    button.setAttribute('aria-pressed', String(selected));
  });
  const generateButton = $('#gen-random-btn');
  if (generateButton) generateButton.textContent = collage ? '🚀 按模板生成' : '🚀 生成商店图';
  setCollageConfigError('');
}

function validateSelectedCollageConfig() {
  const config = selectedCollageConfig();
  return window.CollageContract.validateConfig(collageTemplates, config);
}

async function validateCollageProjects(projectIds) {
  const configError = validateSelectedCollageConfig();
  if (configError) {
    setCollageConfigError(configError);
    return false;
  }
  const config = selectedCollageConfig();
  // 随机模板：每个项目各自截图数不同，前端无法预判会分到哪个模板，
  // 交由提交时逐项目单独校验（见 batchGenerateWithRandomTemplates）。
  if (config.random || selectedCollageTemplate()?.engine === 'designer_ai') return true;
  const incompatible = [];
  for (const projectId of projectIds) {
    let project = uploadProject?.id === projectId ? uploadProject : null;
    if (!project) {
      const response = await fetch(`/api/project/${encodeURIComponent(projectId)}`);
      project = await safeJson(response);
    }
    const pages = new Map((project?.pages || []).map((page) => [Number(page.index), page]));
    if (config.source_pages.some((page) => !pages.get(page)?.screenshot && !pages.get(page)?.file)) {
      incompatible.push(projectId);
    }
  }
  if (incompatible.length) {
    setCollageConfigError(`以下项目不满足模板截图要求：${incompatible.join('、')}`);
    return false;
  }
  return true;
}

function collageRequestPayload(payload) {
  return window.CollageContract.requestPayload(payload, selectedCollageConfig());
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

/** 一键生成标题：据 App 描述 + 项目截图生成英文标题，回填各页标题框（后端已落盘）。
 *  复用飞书导入同款 slogan 生成链路（POST /api/project/<pid>/slogans）。 */
async function genTitles() {
  if (!currentProjectId) {
    showModal('alert', '提示', '请先保存项目（含截图）再生成标题。');
    return;
  }
  const btn = $('#gen-titles-btn');
  if (btn) { btn.disabled = true; btn.textContent = '生成中…'; }
  try {
    const r = await fetch(`/api/project/${currentProjectId}/slogans`, { method: 'POST' });
    const data = await r.json();
    if (!r.ok || !data.ok) throw new Error(data.error || '生成失败');
    (data.pages || []).forEach((p) => {
      const inp = $(`input.slot-title[data-idx="${p.index}"]`);
      if (inp) inp.value = p.title || '';
    });
  } catch (e) {
    showModal('alert', '标题生成失败', e.message || String(e));
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '✨ 一键生成标题'; }
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const btn = $('#profile-regen');
  if (btn) btn.addEventListener('click', regenProfile);
  // 一键生成标题：据描述+截图生成 slogan 回填标题框。
  const gt = $('#gen-titles-btn');
  if (gt) gt.addEventListener('click', genTitles);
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
  // 手动保存项目信息（名称/包名/App 描述/各页标题），无需点生成即落盘。
  const saveBtn = $('#save-project-btn');
  if (saveBtn) saveBtn.addEventListener('click', saveProjectInfo);
});

/** 「💾 保存信息」按钮：显式保存项目名称/描述/标题等（走 saveProject → /api/upload），
 *  避免必须点生成才落盘。包名与级别已各自即时持久化，这里为兜底一并再存一次。 */
async function saveProjectInfo() {
  const btn = $('#save-project-btn');
  const name = ($('#proj-name')?.value || '').trim();
  if (!name) {
    showModal('alert', '提示', '请先填写项目名称再保存。');
    return;
  }
  const orig = btn ? btn.textContent : '';
  if (btn) { btn.disabled = true; btn.textContent = '⏳ 保存中…'; }
  try {
    // 包名与描述若未触发各自的失焦保存，saveProject 会一并带上，确保不丢。
    await saveProject();
    if (btn) { btn.textContent = '✅ 已保存'; }
    showTaskToast('项目信息已保存');
  } catch (e) {
    showModal('alert', '保存失败', e.message || String(e));
    if (btn) btn.textContent = orig;
  } finally {
    if (btn) {
      btn.disabled = false;
      // 1.5s 后恢复原文案（保留短暂的「已保存」反馈）。
      setTimeout(() => { if (btn) btn.textContent = orig; }, 1500);
    }
  }
}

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
 * status → 视觉：approved 绿已过审 · rejected 红未过审 · pending 浅灰待出结果。
 * returned 为真时再加一枚「被打回」。旧的审核中 / 已结束 / 下架仍能显示。
 */
function reviewBadgeHtml(review) {
  if (!review || !review.status) return '';
  const map = {
    approved: '✓ 已过审',
    rejected: '未过审',
    reviewing: '审核中',
    closed: '已结束',
    delisted: '已下架',
    pending: '待出结果',
  };
  const status = String(review.status);
  const label = map[status] || status;
  let html = `<span class="review-badge review-${escapeHtml(status)}">${escapeHtml(label)}</span>`;
  if (review.returned) {
    html += '<span class="review-badge review-returned">被打回</span>';
  }
  return html;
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
    // 带上描述/级别/包名/画像，避免 selectProject(false) 重填表单时把这些字段清空。
    description: data.project.description,
    theme: data.project.theme,
    grade: data.project.grade,
    package_name: data.project.package_name,
    profile: data.project.profile,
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
    (data.groups || []).forEach((g) => (g.apps || []).forEach((a) => {
      // 上包接口同时包含 Logo-only 项目；生成器的「已完成」只代表商店图套件已确认。
      if (a && a.product_id && a.store_confirmed) ids.add(a.product_id);
    }));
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
  if (fetchDetail) {
    try {
      const r = await fetch(`/api/project/${pid}`);
      const proj = await r.json();
      if (proj.error) throw new Error(proj.error);
      fillUploadForm(proj);
      uploadProject = { id: proj.id, name: proj.name, pages: proj.pages };
      renderCollageSourcePages();
    } catch (e) {
      await showAlert('加载项目失败: ' + e.message);
      return;
    }
  } else if (uploadProject && uploadProject.id === pid) {
    fillUploadForm(uploadProject);
    renderCollageSourcePages();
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
  renderCollageSourcePages();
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
    const { engine, batch, variant } = pendingRowSelection;
    btn.disabled = true;
    const orig = btn.textContent;
    btn.textContent = '确认中…';
    try {
      const r = await fetch('/api/selection/confirm', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          product_id: pid,
          batch,
          variant,
          ...(engine === 'collage' ? { engine: "collage" } : {}),
        }),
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
      engine: it.engine || 'standard',
      position: it.position,
      artifact_count: it.artifact_count,
      template_id: it.template_id,
      template_label: it.template_label,
      warnings: it.warnings || [],
      capabilities: it.capabilities || {},
      model: null,
      recompose_meta: it.recompose_meta || {},
    }));
    const toFailureCard = (f) => ({
      ok: false,
      page_index: f.page_index,
      variant: f.variant,
      batch: f.batch || f.batch_stamp,
      batch_stamp: f.batch_stamp || f.batch,
      engine: f.engine || 'standard',
      error: f.error,
      detail: f.detail,
      reason: f.reason,
      blocked: !!f.blocked,
      model: f.model,
    });
    const failureKey = (f) =>
      `${f.engine || 'standard'}-${f.batch || f.batch_stamp}-${f.variant}-${f.page_index}`;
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
    const key = `${it.engine || 'standard'}:${it.batch || '\uffff'}`;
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
    if ((it.engine || 'standard') !== 'standard') continue;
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
      rows.push({ batch, variant: v, engine: 'standard', cells, pageIndexes });
    }
  }
  return rows;
}

function buildCollageResultRows(items) {
  return window.CollageContract.resultRows(items);
}

function buildGalleryRows(items) {
  return buildResultRows(items).concat(buildCollageResultRows(items))
    .sort((a, b) => (a.batch < b.batch ? 1 : a.batch > b.batch ? -1 : a.variant - b.variant));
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
  // 标题类型下拉：首项「普通标题」(value=pil) + 各艺术字风格(value=风格 id)。
  // 初值：meta.headline_mode==ai_artword → 选中 m.title_style_id（缺省选第一项艺术字）；
  // 否则选普通标题。切「普通标题」走即时 PIL recompose；切艺术字风格须现调 AI，走异步 job。
  // 风格库(window._TITLE_STYLES 由 loadTitleStyles 拉)为空时只有「普通标题」一项。
  const isAiHeadline = (m.headline_mode || '') === 'ai_artword';
  const curTitleStyle = isAiHeadline ? (m.title_style_id || '') : '';
  const headlineOpts = `<option value="pil"${isAiHeadline ? '' : ' selected'}>普通标题</option>`
    + (window._TITLE_STYLES || [])
        .map((it) => `<option value="${it.id}"${it.id === curTitleStyle ? ' selected' : ''}>艺术字·${it.label}</option>`)
        .join('');
  bar.innerHTML = `
    <span class="recompose-tag" title="改这些项免 AI、即时重合成">⚡ 即时调整</span>
    <select class="rc-layout" title="布局">${layoutOpts}</select>
    <select class="rc-headline" title="标题类型（切艺术字风格需现调 AI）">${headlineOpts}</select>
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
    if (sel.classList.contains('rc-headline')) {
      // 标题类型单独路由：「普通标题」(pil) 走即时 recompose；艺术字风格 id 须现调 AI，
      // 走异步 job（recomposeCard 里也会带 headline_mode:'pil' 只在选普通时）。
      sel.addEventListener('change', () => {
        const v = sel.value;
        if (v === 'pil') recomposeCard(bar, card);
        else submitHeadlineRegen(bar, card, v);
      });
      return;
    }
    sel.addEventListener('change', () => recomposeCard(bar, card));
  });
}

/** 结果页「换成 AI 艺术字标题 / 换风格」：现调 AI 生成一张（异步 job）→ 轮询 → 原位换图。
 *  与 recomposeCard（即时 PIL）分工：本函数专管须现调 AI 的方向。 */
async function submitHeadlineRegen(bar, card, styleId) {
  const rel = bar.dataset.rel;
  const pid = bar.dataset.pid;
  const model = (typeof selectedModelId === 'function') ? selectedModelId() : '';
  if (!model) {
    await showAlert('请先在顶部选择模型');
    // 复位下拉到当前 meta 状态（避免停在未生效的风格上）。
    const sel = bar.querySelector('.rc-headline');
    if (sel) sel.value = 'pil';
    return;
  }
  card.classList.add('recomposing');
  try {
    const r = await fetch('/api/recompose/headline_regen', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        product_id: pid, rel_path: rel,
        title_style: styleId, model: model,
      }),
    });
    const data = await safeJson(r);
    if (!r.ok || data.error) throw new Error(data.detail || data.error || '提交失败');
    pollHeadlineRegenJob(data.job_id, bar, card);
  } catch (err) {
    card.classList.remove('recomposing');
    await showAlert('艺术字标题生成失败: ' + err.message);
  }
}

/** 轮询艺术字标题生成 job；done 后原位刷新该卡图片（cache-buster），失败复位下拉。 */
function pollHeadlineRegenJob(jobId, bar, card) {
  const timer = setInterval(async () => {
    let job;
    try {
      const r = await fetch(`/api/job/${jobId}`);
      job = await r.json();
    } catch {
      clearInterval(timer);
      card.classList.remove('recomposing');
      return;
    }
    if (job.status !== 'done' && job.status !== 'error') return;
    clearInterval(timer);
    card.classList.remove('recomposing');
    if (job.status === 'error') {
      await showAlert('艺术字标题生成失败: ' + (job.error || '未知'));
      const sel = bar.querySelector('.rc-headline');
      if (sel) sel.value = 'pil';
      return;
    }
    const res = (job.results && job.results[0]) || {};
    if (res.ok && res.rel_path) {
      const stamp = res.mtime || Date.now();
      const img = card.querySelector('img');
      if (img) {
        const fresh = `/outputs/${res.rel_path}?t=${stamp}`;
        img.src = fresh;
        img.dataset.full = fresh;
      }
    } else {
      await showAlert('艺术字标题生成失败: ' + (res.detail || res.error || '未知'));
      const sel = bar.querySelector('.rc-headline');
      if (sel) sel.value = 'pil';
    }
  }, 2000);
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
  // 标题类型：选「普通标题」(pil) → 带 headline_mode:'pil'，让后端把艺术字图转回普通 PIL
  // 标题并持久化；选了艺术字风格（走 job，不经此函数）或库为空 → 不带该键，
  // 后端读 meta 保持现状（艺术字图照常重贴图层、普通图照常 PIL）。
  const headlineMode = get('.rc-headline') === 'pil' ? 'pil' : '';
  card.classList.add('recomposing');
  try {
    const r = await fetch('/api/recompose', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        product_id: pid,
        rel_path: rel,
        layout: layout,
        headline_mode: headlineMode,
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

function createCollageResultCard(res) {
  const card = document.createElement('div');
  const url = `/outputs/${res.rel_path}?t=${res.mtime || Date.now()}`;
  card.className = 'result-card collage-result-card';
  const image = document.createElement('img');
  image.src = url;
  image.dataset.full = url;
  image.alt = `模板成图 ${res.position || ''}`;
  const body = document.createElement('div');
  body.className = 'rc-body';
  const meta = document.createElement('span');
  meta.className = 'rc-meta';
  meta.textContent = `成图 ${res.position || '-'} · 方案${res.variant ?? '-'}`;
  const actions = document.createElement('div');
  actions.className = 'rc-actions';
  const download = document.createElement('a');
  download.className = 'dl';
  download.href = url;
  download.download = '';
  download.textContent = '下载';
  actions.appendChild(download);
  if (res.capabilities && res.capabilities.artifact_retry) {
    const retry = document.createElement('button');
    retry.type = 'button';
    retry.className = 'ghost-btn small designer-page-retry';
    retry.textContent = '重试';
    retry.onclick = (event) => {
      event.stopPropagation();
      retryDesignerPage(res, retry);
    };
    actions.appendChild(retry);
  }
  body.append(meta, actions);
  card.append(image, body);
  return card;
}

async function retryDesignerPage(res, button) {
  const pid = activeProduct()?.id || currentProjectId;
  if (!pid) return;
  button.disabled = true;
  const original = button.textContent;
  button.textContent = '重试中…';
  try {
    const response = await fetch('/api/collage/retry_page', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        product_id: pid,
        batch: res.batch,
        variant: res.variant,
        position: res.position,
      }),
    });
    const data = await safeJson(response);
    if (!response.ok || data.error) throw new Error(data.detail || data.error || '重试失败');
    trackJob(data.job_id);
    showTaskToast('已提交单张重试', { jobId: data.job_id });
  } catch (error) {
    button.disabled = false;
    button.textContent = original;
    await showAlert('单张重试失败: ' + error.message);
  }
}

async function rerunCollageSet(row, button) {
  const pid = activeProduct()?.id || currentProjectId;
  if (!pid) return;
  button.disabled = true;
  const original = button.textContent;
  button.textContent = '重新生成中…';
  try {
    const response = await fetch('/api/collage/rerun', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        product_id: pid, batch: row.batch, variant: row.variant, use_snapshot: true,
      }),
    });
    const data = await safeJson(response);
    if (!response.ok || data.error) throw new Error(data.detail || data.error || '重新生成失败');
    trackJob(data.job_id);
    showTaskToast('已提交模板整套重跑', { jobId: data.job_id });
  } catch (error) {
    button.disabled = false;
    button.textContent = original;
    await showAlert('模板重新生成失败: ' + error.message);
  }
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

function createCollageWarningTrigger(warnings) {
  return window.CollageContract.createWarningTrigger(document, warnings, (details) => {
    showAlert(details.map((detail, index) => `${index + 1}. ${detail}`).join('\n\n'), '模板生成问题');
  });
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

    if (selectedGenerationEngine() === 'collage' && !(await validateCollageProjects([finalPid]))) {
      throw new Error('不满足模板截图要求');
    }

    const pageCount = uploadProject?.pages?.length || 4;
    updateProgress(0, pageCount * variants);

    const standardPayload = {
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
      // 标题维度：开关关时恒下传 'pil'（与后端缺省归一一致，行为零漂移）。
      headline_mode: selectedHeadlineMode(),
      title_style: selectedTitleStyle(),
      page_overrides: mode === 'upload' ? collectPageOverrides() : {},
    };

    const resp = await fetch('/api/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(selectedGenerationEngine() === 'collage'
        ? collageRequestPayload(standardPayload)
        : standardPayload),
    });
    const data = await resp.json();
    if (data.incompatible?.length) {
      setCollageConfigError(`以下项目不满足模板截图要求：${data.incompatible.join('、')}`);
      throw new Error('不满足模板截图要求');
    }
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

$('#gen-btn')?.addEventListener('click', () => {
  startGenerate(parseInt($('#variants').value, 10), $('#gen-btn'));
});

// 新「生成商店图」：走批量生成接口，菜单各项全部随机（不下传任何样式维度，
// 由后端 _run_batch_job 逐套随机 layout/文字样式/字体/边框/背景描述/配色）。
// 复用单项目上下文：先保存当前项目拿到 pid，再以 project_ids=[pid] 提交批量任务。
async function generateRandom(btn) {
  btn.disabled = true;
  const origText = btn.textContent;
  btn.textContent = '⏳ 保存中…';
  try {
    if (mode === 'upload') {
      await saveProject();
    }
    const pid = activeProduct()?.id || currentProjectId;
    if (!pid) throw new Error('无法确定项目 ID');

    if (selectedGenerationEngine() === 'collage' && !(await validateCollageProjects([pid]))) {
      throw new Error('不满足模板截图要求');
    }

    btn.textContent = '⏳ 提交中…';
    const variants = parseInt($('#variants')?.value || '1', 10) || 1;
    // 逐维度随机：读高级设置各下拉。空串（「随机 / 默认」首项）→ 传 null 让后端
    // 该维度随机 / 回落默认；选了具体值 → 下传，后端全套沿用固定该维度。
    // helper 里 selectedColorFamily 空时返回 'auto'（即随机），故 'auto' 也归一为 null。
    const cf = selectedColorFamily();
    const standardPayload = {
      project_ids: [pid],
      variants,
      model: null,
      color_family: cf === 'auto' ? null : cf,
      layout: selectedLayout() || null,
      text_style: selectedTextStyle() || null,
      font_id: selectedFont() || null,
      model_spec: selectedModelSpec() || null,
      model_backend: selectedModelBackend() || null,
      frame_style: selectedFrameStyle() || null,
      bg_prompt: selectedBgPrompt() || null,
      // 标题维度：与单项目路径同款，开关关时 'pil'（后端也按缺省归一 pil）。
      headline_mode: selectedHeadlineMode(),
      title_style: selectedTitleStyle() || null,
      // 级别不下传：统一按项目产品画像的「默认级别」出图（后端 grade=null 回落 meta.grade）。
      // 高级设置已去掉级别下拉，与批量路径保持一致，避免单项目临时改级别造成不统一。
      grade: null,
    };
    const r = await fetch('/api/batch_generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(selectedGenerationEngine() === 'collage'
        ? collageRequestPayload(standardPayload)
        : standardPayload),
    });
    const data = await safeJson(r);
    if (data.incompatible?.length) {
      setCollageConfigError(`以下项目不满足模板截图要求：${data.incompatible.join('、')}`);
      throw new Error('不满足模板截图要求');
    }
    if (!r.ok || data.error) throw new Error(data.error || '生成失败');

    // 乐观预铺占位：不等 2 秒轮询，提交成功即往 busySlots.jobGroups 注入本项目的在途套，
    // 立刻重渲当前项目画廊 → 画廊顶部立即出现整套「⏳ 生成中」loading 行。随后 trackJob
    // 启动轮询，computeBusySlots 会用真实 job.targets 重算出同样的组（签名一致，不闪烁）。
    seedPendingSetRows(pid, variants, selectedGenerationEngine());

    // 记下 job id 并启动任务中心统一轮询：刷新/重开页面后可恢复跟踪；
    // 项目级完成即刷当前项目画廊（refreshTasks 内已处理）。
    trackJob(data.batch_job_id);
    showTaskToast('已提交生成任务', { jobId: data.batch_job_id });
  } catch (e) {
    await showAlert('生成请求失败: ' + e.message);
  } finally {
    btn.disabled = false;
    btn.textContent = origText;
  }
}

$('#gen-random-btn')?.addEventListener('click', () => generateRandom($('#gen-random-btn')));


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

// 预铺「整套在途」loading 行：占用集 jobGroups 里的在途套（图还没落盘），属当前产品、
// 且画廊里还没有该套对应批次行时，补一整行 loading 空格表达「这套正在生成」。
// 依赖轮询里的 running/queued 过滤：任务终态即离开 jobGroups，重渲时 loading 行自然消失（防幽灵）。
// 返回是否铺了至少一行，供无落盘图时决定结果头是否显示。
function prependPendingSetRows(el, renderPid, existingRows) {
  if (!renderPid) return false;
  const groups = (busySlots.jobGroups || []).filter((g) => g.product_id === renderPid);
  if (!groups.length) return false;

  // 已落盘的批次集合（batch_stamp）：某套一旦有图落盘就带真实 batch 进 existingRows，
  // 那时该批次已由主循环渲染（真图 + 单格 loading），不再重复铺整套 loading 空行。
  // 关键：按 batch_stamp 而非 variant 去重——同项目同 variant 反复生成时，新批次的
  // stamp 与历史落盘行不同，才能正确显示新一套的占位（旧逻辑按 variant 一刀切会漏铺）。
  const shownBatches = new Set(
    (existingRows || [])
      .filter((r) => r.batch && r.batch !== '_unknown' && !String(r.batch).startsWith('_mtime_'))
      .map((r) => `${r.engine || 'standard'}:${r.batch}`)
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
    // 该套已有落盘行（batch 已回填且画廊已渲染）→ 跳过，交给主循环的单格 loading。
    if (g.batch_stamp != null && shownBatches.has(`${g.engine || 'standard'}:${g.batch_stamp}`)) continue;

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
    grid.className = window.CollageContract.resultGridClass(g.engine);
    if (g.engine === 'collage') {
      grid.appendChild(createLoadingSlot(null, g.variant));
      rowEl.appendChild(grid);
      if (anchor) el.insertBefore(rowEl, anchor);
      else el.appendChild(rowEl);
      rendered = true;
      continue;
    }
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

  const rows = buildGalleryRows(results);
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

    if (row.engine === 'collage') {
      const badge = document.createElement('span');
      badge.className = 'template-badge';
      badge.textContent = row.template_label || row.template_id || '模板生成';
      infoEl.appendChild(badge);
      if (row.warnings?.length) {
        infoEl.appendChild(createCollageWarningTrigger(row.warnings));
      }
    }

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
          && pendingRowSelection.engine === row.engine
          && pendingRowSelection.batch === row.batch
          && pendingRowSelection.variant === row.variant;
        // 取消所有行高亮
        el.querySelectorAll('.result-row.row-selected').forEach((r) => r.classList.remove('row-selected'));
        el.querySelectorAll('.pick-selection-btn').forEach((b) => { b.textContent = '☑ 选为提审'; });
        if (already) {
          pendingRowSelection = null;
        } else {
          pendingRowSelection = { engine: row.engine, batch: row.batch, variant: row.variant };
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
        + `&variant=${encodeURIComponent(row.variant)}`
        + (row.engine === 'collage' ? '&engine=collage' : '');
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
          body: JSON.stringify({
            product_id: pid,
            batch_stamp: row.batch,
            variant: row.variant,
            ...(row.engine === 'collage' ? { engine: "collage" } : {}),
          }),
        });
        const data = await r.json();
        if (data.error) throw new Error(data.error);
        currentFailures = currentFailures.filter(
          f => !((f.engine || 'standard') === row.engine
            && (f.batch || f.batch_stamp) === row.batch
            && f.variant === row.variant));
        await loadGallery();
      } catch (err) {
        await showAlert('清空失败: ' + err.message);
      }
    };

    actionsEl.appendChild(downloadBtn);
    actionsEl.appendChild(clearBtn);
    if (row.engine === 'collage' && row.capabilities?.set_rerun) {
      const rerunBtn = document.createElement('button');
      rerunBtn.className = 'ghost-btn small';
      rerunBtn.textContent = '🔄 整套重新生成';
      rerunBtn.onclick = () => rerunCollageSet(row, rerunBtn);
      actionsEl.appendChild(rerunBtn);
    }
    if (row.engine === 'standard') attachRowBgControls(actionsEl, row);
    headerEl.appendChild(actionsEl);

    rowEl.appendChild(headerEl);

    const grid = document.createElement('div');
    grid.className = window.CollageContract.resultGridClass(row.engine);

    if (row.engine === 'collage') {
      row.cells.forEach((cell) => grid.appendChild(createCollageResultCard(cell)));
      rowEl.appendChild(grid);
      el.appendChild(rowEl);
      return;
    }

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
  const rows = buildGalleryRows(results);
  let seq = 0;
  let chosen = null;
  rows.forEach((row, idx) => {
    if ((row.engine || 'standard') === (selection.engine || 'standard')
      && String(row.batch) === String(selection.batch)
      && Number(row.variant) === Number(selection.variant)) {
      seq = idx + 1;
      chosen = row;
    }
  });

  // 顶部横幅
  const banner = document.createElement('div');
  banner.className = 'selection-done-banner';
  const badge = reviewBadgeHtml(selection.review);
  const assetLabel = chosen?.engine === 'collage' ? '模板成图' : '提审五图';
  banner.innerHTML = `✅ 任务完成 —— 已选定第 ${seq || '?'} 套作为「${escapeHtml(appName)}」的${assetLabel}`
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
    if (chosen.engine === 'collage') {
      const badge = document.createElement('span');
      badge.className = 'template-badge';
      badge.textContent = chosen.template_label || chosen.template_id || '模板生成';
      infoEl.appendChild(badge);
      if (chosen.warnings?.length) {
        infoEl.appendChild(createCollageWarningTrigger(chosen.warnings));
      }
    }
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
        + `&variant=${encodeURIComponent(chosen.variant)}`
        + (chosen.engine === 'collage' ? '&engine=collage' : '');
    };
    actionsEl.appendChild(downloadBtn);
    headerEl.appendChild(actionsEl);
    rowEl.appendChild(headerEl);

    const grid = document.createElement('div');
    grid.className = window.CollageContract.resultGridClass(chosen.engine);
    if (chosen.engine === 'collage') {
      chosen.cells.forEach((cell) => grid.appendChild(createCollageResultCard(cell)));
      rowEl.appendChild(grid);
      el.appendChild(rowEl);
    } else {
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
    }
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

  // 根据 clicked 元素定位它所处的最近逻辑容器（生成图组等），避免混淆
  const container = img.closest('.results-row-grid') ||
                    img.closest('#results') ||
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
let batchGenerationMode = 'standard'; // 批量独立选择：标准生成或逐项目随机模板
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
  document.querySelectorAll('#batch-generation-mode [data-batch-engine]').forEach((button) => {
    button.addEventListener('click', () => setBatchGenerationMode(button.dataset.batchEngine));
  });

  // 空白态介绍的两个入口：复用「新建」「批量导入」行为
  $('#welcome-new')?.addEventListener('click', () => $('#new-project')?.click());
  $('#welcome-import')?.addEventListener('click', openBatchModal);

  // 飞书导入：手动触发 + 状态轮询（导入完成前按钮禁用）
  $('#feishu-import-btn')?.addEventListener('click', triggerFeishuImport);
  refreshFeishuImportState();  // 进页 / 刷新时恢复按钮状态（可能后台正跑）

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
  $('#batch-delete-btn')?.addEventListener('click', batchDelete);

  // 恢复本地记录的任务 id；若有任务则启动统一轮询（含徽标刷新）
  loadBatchJobIds();
  if (batchJobIds.length) startTasksPolling();
}

function initCollageGenerationMode() {
  document.querySelectorAll('#generation-engine-toggle [data-engine]').forEach((button) => {
    button.addEventListener('click', () => setGenerationEngine(button.dataset.engine));
  });
  $('#collage-template-select')?.addEventListener('change', () => {
    setCollageConfigError('');
    renderCollageSourcePages();
    renderCollageTemplatePreview();
  });
  $('#collage-preview-trigger')?.addEventListener('click', () => openCollageTemplatePreview());
  $('#collage-preview-close')?.addEventListener('click', closeCollageTemplatePreview);
  $('#collage-preview-prev')?.addEventListener('click', () => {
    showCollageTemplatePreviewImage(collagePreviewIndex - 1);
  });
  $('#collage-preview-next')?.addEventListener('click', () => {
    showCollageTemplatePreviewImage(collagePreviewIndex + 1);
  });
  $('#collage-template-preview')?.addEventListener('click', (event) => {
    if (event.target.id === 'collage-template-preview') closeCollageTemplatePreview();
  });
  $('#collage-preview-thumb-image')?.addEventListener('error', () => {
    $('#collage-preview-thumb-image').classList.add('hidden');
    $('#collage-preview-thumb-empty').classList.remove('hidden');
  });
  $('#collage-preview-image')?.addEventListener('error', () => {
    $('#collage-preview-image').classList.add('hidden');
    $('#collage-preview-error').classList.remove('hidden');
  });
  document.addEventListener('keydown', (event) => {
    if ($('#collage-template-preview')?.classList.contains('hidden')) return;
    if (event.key === 'Escape') closeCollageTemplatePreview();
    else if (event.key === 'ArrowLeft') showCollageTemplatePreviewImage(collagePreviewIndex - 1);
    else if (event.key === 'ArrowRight') showCollageTemplatePreviewImage(collagePreviewIndex + 1);
  });
  setGenerationEngine('standard');
  loadCollageTemplates();
}

/** 打开批量导入弹窗。 */
function openBatchModal() {
  $('#batch-modal')?.classList.remove('hidden');
}

/** 关闭批量导入弹窗，并清掉本批暂存。 */
function closeBatchModal() {
  $('#batch-modal')?.classList.add('hidden');
}

// ── 飞书导入 ────────────────────────────────────────────────────────────────
let feishuImportTimer = null;

/** 按后端状态设置飞书导入按钮的禁用/文案（running 时禁用并显示进行中）。 */
function setFeishuImportBusy(running) {
  const btn = $('#feishu-import-btn');
  if (btn) {
    btn.disabled = !!running;
    btn.textContent = running ? '⏳ 飞书导入中…' : '🪁 飞书导入';
  }
  const panel = $('#feishu-import-progress');
  if (panel && !running) panel.classList.add('hidden');  // 结束即收起进度条
}

const FEISHU_PHASE_LABEL = {
  reading: '读取飞书表格…',
  processing: '导入产品中…',
  generating: '触发批量生成…',
  done: '导入完成',
  error: '读取失败',
};

/** 把后端 progress 快照画成进度条。无 progress（刚起步）时显示占位「准备中」。 */
function renderFeishuProgress(progress) {
  const panel = $('#feishu-import-progress');
  if (!panel) return;
  panel.classList.remove('hidden');
  const phaseEl = $('#feishu-progress-phase');
  const countEl = $('#feishu-progress-count');
  const fillEl = $('#feishu-progress-fill');
  const lastEl = $('#feishu-progress-last');

  if (!progress) {
    if (phaseEl) phaseEl.textContent = '准备中…';
    if (countEl) countEl.textContent = '';
    if (fillEl) fillEl.style.width = '0%';
    if (lastEl) lastEl.textContent = '';
    return;
  }

  const { phase, total = 0, done = 0, new: nNew = 0, failed = 0,
          slogan_skipped: skipSlogan = 0, last = '' } = progress;
  if (phaseEl) phaseEl.textContent = FEISHU_PHASE_LABEL[phase] || '飞书导入中…';

  // 进度百分比：processing 按 done/total；reading 视作 0%；generating/done 视作 100%。
  let pct = 0;
  if (phase === 'processing') pct = total > 0 ? Math.round((done / total) * 100) : 0;
  else if (phase === 'generating' || phase === 'done') pct = 100;
  if (fillEl) fillEl.style.width = pct + '%';

  if (countEl) {
    countEl.textContent = total > 0 ? `${done}/${total}` : '';
  }
  if (lastEl) {
    const stats = `新建 ${nNew}　失败 ${failed}` + (skipSlogan ? `　空标题跳过 ${skipSlogan}` : '');
    lastEl.textContent = last ? `${last}　·　${stats}` : stats;
  }
}

/** 手动触发飞书导入：起流程后转入轮询；409（已在跑）也转入轮询。 */
async function triggerFeishuImport() {
  const btn = $('#feishu-import-btn');
  if (btn) btn.disabled = true;
  try {
    const r = await fetch('/api/feishu_import', { method: 'POST' });
    const data = await safeJson(r);
    if (!r.ok) {
      // 409：已有导入在跑——不弹错，直接接管轮询把按钮维持在「进行中」。
      if (r.status !== 409) {
        await showAlert(data.error || '触发飞书导入失败');
        setFeishuImportBusy(false);
        return;
      }
    }
    setFeishuImportBusy(true);
    renderFeishuProgress(null);  // 立即显示「准备中」占位，轮询会很快填真实进度
    showTaskToast('飞书导入已开始，完成后左侧项目列表会自动刷新。');
    pollFeishuImportState();
  } catch (e) {
    await showAlert(e.message || '触发飞书导入失败');
    setFeishuImportBusy(false);
  }
}

/** 拉一次状态并据此设置按钮；若在跑则启动轮询。进页时调用做状态恢复。 */
async function refreshFeishuImportState() {
  try {
    const r = await fetch('/api/feishu_import/status');
    const st = await safeJson(r);
    setFeishuImportBusy(st.running);
    if (st.running) {
      renderFeishuProgress(st.progress);
      pollFeishuImportState();
    }
  } catch {
    /* 状态查询失败静默：不影响其他功能，按钮保持默认可点。 */
  }
}

/** 轮询导入状态：running 结束后刷新项目列表并提示结果，单一定时器防叠加。 */
function pollFeishuImportState() {
  if (feishuImportTimer) return;  // 已在轮询，避免叠加多个计时器
  feishuImportTimer = setInterval(async () => {
    let st;
    try {
      const r = await fetch('/api/feishu_import/status');
      st = await safeJson(r);
    } catch {
      return;  // 单次查询失败，等下一轮
    }
    if (st.running) {
      renderFeishuProgress(st.progress);  // 每轮刷新进度条
      return;  // 仍在跑，继续等
    }
    clearInterval(feishuImportTimer);
    feishuImportTimer = null;
    setFeishuImportBusy(false);  // 收起进度条（汇总由下方 toast 展示）
    await loadProjects();  // 导入完成，刷新左侧项目列表
    if (st.error) {
      await showAlert('飞书导入失败：' + st.error);
    } else if (st.result) {
      const res = st.result;
      showTaskToast(
        `飞书导入完成：新建 ${res.new || 0}，跳过 ${res.skipped || 0}，失败 ${res.failed || 0}。`
      );
    }
  }, 3000);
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
  $('#batch-generation-mode')?.classList.toggle('hidden', !on);
  const genBtn = $('#batch-generate-btn');
  if (genBtn) genBtn.classList.toggle('hidden', !on);
  if (!on) {
    batchSelected.clear();
    setBatchGenerationMode('standard');
  }
  renderProjectList(lastProjects);
  updateBatchGenerateBtn();
}

function selectedBatchGenerationMode() {
  return batchGenerationMode;
}

function setBatchGenerationMode(mode) {
  batchGenerationMode = mode === 'random-collage' ? 'random-collage' : 'standard';
  document.querySelectorAll('#batch-generation-mode [data-batch-engine]').forEach((button) => {
    const selected = button.dataset.batchEngine === batchGenerationMode;
    button.classList.toggle('active', selected);
    button.setAttribute('aria-pressed', String(selected));
  });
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
  const n = batchSelected.size;
  const btn = $('#batch-generate-btn');
  if (btn) {
    const modeLabel = batchGenerationMode === 'random-collage' ? '随机模板' : '标准生成';
    btn.textContent = `🚀 ${modeLabel}选中 (${n})`;
    btn.disabled = n === 0;
  }
  const delBtn = $('#batch-delete-btn');
  if (delBtn) {
    delBtn.textContent = `🗑 删除选中 (${n})`;
    delBtn.disabled = n === 0;
  }
}

/**
 * 批量删除选中项目：不可逆，二次确认后调 /api/projects/batch_delete。
 * 成功后清空勾选、退出多选并刷新列表；当前打开的项目若被删则回到新建态。
 * 部分失败（后端 failed 非空）用 showAlert 提示未删成的项目。
 */
async function batchDelete() {
  const ids = [...batchSelected];
  if (!ids.length) return;
  if (!(await showConfirm(`确定要删除选中的 ${ids.length} 个项目吗？此操作不可恢复。`))) return;
  const btn = $('#batch-delete-btn');
  const orig = btn ? btn.textContent : '';
  if (btn) {
    btn.disabled = true;
    btn.textContent = '⏳ 删除中…';
  }
  try {
    const r = await fetch('/api/projects/batch_delete', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ project_ids: ids }),
    });
    const data = await safeJson(r);
    if (!r.ok || data.error) throw new Error(data.error || '批量删除失败');

    // 当前打开的项目被删 → 回到新建态。
    if (currentProjectId && ids.includes(currentProjectId)) {
      $('#new-project').click();
    }
    setMultiMode(false);
    const toggle = $('#multi-mode-toggle');
    if (toggle) toggle.checked = false;
    await loadProjects();

    const failed = data.failed || [];
    if (failed.length) {
      const names = failed.map((f) => (f && f.id) || f).join('、');
      await showAlert(`已删除 ${(data.deleted || []).length} 个，${failed.length} 个未删成：${names}`);
    }
  } catch (e) {
    await showAlert('批量删除失败: ' + e.message);
    if (btn) btn.textContent = orig;
    updateBatchGenerateBtn();
  }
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

/**
 * 随机模板批量生成：不同项目截图数可能不同，无法共用一个模板，因此逐个项目
 * 单独发起 /api/batch_generate（collage.random=true，后端各自挑一个可用模板）。
 * Promise.allSettled 隔离失败：某个项目截图不足不影响其它项目照常提交生成。
 */
async function submitRandomTemplateBatch(projectIds) {
  const basePayload = {
    variants: parseInt($('#variants')?.value || '1', 10) || 1,
    model: selectedModelId() || null,
    color_family: selectedColorFamily() || null,
    text_style: selectedTextStyle() || null,
    model_spec: selectedModelSpec() || null,
    model_backend: selectedModelBackend() || null,
    grade: null,
    engine: 'collage',
    collage: { random: true, options: {} },
  };
  const outcomes = await Promise.allSettled(projectIds.map(async (pid) => {
    const r = await fetch('/api/batch_generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...basePayload, project_ids: [pid] }),
    });
    const data = await safeJson(r);
    if (!r.ok || data.error) throw new Error(data.error || '提交失败');
    return data.batch_job_id;
  }));

  const succeeded = [];
  const failed = [];
  outcomes.forEach((outcome, index) => {
    if (outcome.status === 'fulfilled') {
      succeeded.push(outcome.value);
    } else {
      failed.push(`${projectIds[index]}：${outcome.reason?.message || '提交失败'}`);
    }
  });
  return { succeeded, failed };
}

async function batchGenerate() {
  if (!batchSelected.size) return;
  const btn = $('#batch-generate-btn');
  const orig = btn.textContent;
  btn.disabled = true;
  btn.textContent = '⏳ 提交中…';
  try {
    const projectIds = [...batchSelected];
    const batchMode = selectedBatchGenerationMode();

    if (batchMode === 'random-collage') {
      const { succeeded, failed } = await submitRandomTemplateBatch(projectIds);
      if (!succeeded.length) throw new Error(failed.join('；') || '随机模板批量生成全部提交失败');
      succeeded.forEach(trackJob);
      showTaskToast(
        `已提交 ${succeeded.length} 个随机模板批量生成任务${failed.length ? `，${failed.length} 个失败` : ''}`,
        { jobId: succeeded[0] },
      );
      if (failed.length) await showAlert(`以下项目未能提交：\n${failed.join('\n')}`);
    } else {
      const standardPayload = {
        project_ids: projectIds,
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
      };
      const r = await fetch('/api/batch_generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(standardPayload),
      });
      const data = await safeJson(r);
      if (!r.ok || data.error) throw new Error(data.error || '批量生成失败');

      // 记下 job id 并启动统一轮询：刷新/重开页面后任务中心可恢复跟踪。
      trackJob(data.batch_job_id);
      // 非阻塞 toast 替代旧的阻塞式 showAlert：提交即弹、可一键去任务页，不打断操作。
      showTaskToast('已提交批量生成任务', { jobId: data.batch_job_id });
    }

    // 提交成功即关多选并清空勾选，避免「一直点、一直生成多套」。
    setMultiMode(false);
    const toggle = $('#multi-mode-toggle');
    if (toggle) toggle.checked = false;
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
/** 乐观预铺：提交生成后不等轮询，立即往 busySlots.jobGroups 注入本项目 variants 套在途组，
 *  并重渲当前项目画廊，使整套「⏳ 生成中」loading 行即时出现。组的形状与 computeBusySlots
 *  产出一致（product_id + variant + pages），故下一轮真实 targets 重算后签名相同、不闪烁。
 *  仅当预铺项目 pid 正是当前画廊所属项目时才渲染（异项目提交不打扰当前视图）。 */
function seedPendingSetRows(pid, variants, engine = 'standard') {
  if (!pid) return;
  const renderPid = activeProduct()?.id || currentProjectId || '';
  if (renderPid !== pid) return;
  const pages = activeProduct()?.pages || [];
  const pageIdx = pages.map((p) => p.index);
  if (!pageIdx.length) return;   // 无页信息不铺（避免铺空行）
  busySlots = busySlots || { slotSet: new Set(), jobGroups: [] };
  if (!Array.isArray(busySlots.jobGroups)) busySlots.jobGroups = [];
  for (let v = 1; v <= (variants || 1); v++) {
    const exists = busySlots.jobGroups.some(
      (g) => g.product_id === pid && g.engine === engine && g.variant === v && g.batch_stamp == null
    );
    if (exists) continue;
    busySlots.jobGroups.push({
      job_id: null, product_id: pid, engine, variant: v, batch_stamp: null, pages: new Set(pageIdx),
    });
  }
  _busySlotsSig = busySlotsSig();   // 同步签名，避免下一轮轮询把「等价重算」误判为变化再渲一次
  loadGallery();
}

function computeBusySlots(jobs) {
  const slotSet = new Set();
  const jobGroups = [];
  for (const job of jobs) {
    const running = job.status === 'running' || job.status === 'queued';
    if (!running) continue;
    const targets = Array.isArray(job.targets) ? job.targets : [];
    // 本 job 的在途图位按 (pid, variant) 归「整套在途」组，供预铺整套 loading 行。
    // 关键：不再只收 batch_stamp==null 的图位——项目一开跑后端就把它的 batch_stamp 从 null
    // 回填成真实 stamp（图还没落盘），若只收 null 组，正在跑的项目会从 jobGroups 消失，而
    // slotSet 的单格 loading 又因画廊尚无该 batch 的落盘行无处附着 → 占位空窗。故所有在途
    // 图位都归组预铺；已有落盘行的套由 prependPendingSetRows 按 shownVariants 跳过防重复。
    const groupByKey = {};
    for (const t of targets) {
      if (!t || t.product_id == null) continue;
      // batch_stamp 已回填的图位仍进 slotSet：一旦该套有图落盘、画廊出现对应行，
      // 单格 loading 就能精确附着到「已落盘行里尚未就位的格子」。
      if (t.batch_stamp != null) {
        slotSet.add(busyKey(t.product_id, t.batch_stamp, t.variant, t.page_index));
      }
      // 归组键含 batch_stamp：同项目同 variant 但不同批次（反复生成）各自独立成组，
      // 使 prependPendingSetRows 能按「该套自己的 batch 是否已落盘」精确防重复，而不是
      // 一刀切按 variant 跳过（否则同 variant 再次生成永远看不到占位）。
      const engine = job.engine || 'standard';
      const gkey = `${engine}__${t.product_id}__v${t.variant}__${t.batch_stamp == null ? '_pending' : t.batch_stamp}`;
      if (!groupByKey[gkey]) {
        groupByKey[gkey] = {
          job_id: job.id,
          product_id: t.product_id,
          engine,
          variant: t.variant,
          batch_stamp: t.batch_stamp == null ? null : t.batch_stamp,
          pages: new Set(),
        };
      }
      groupByKey[gkey].pages.add(t.page_index);
    }
    for (const g of Object.values(groupByKey)) jobGroups.push(g);
  }
  busySlots = { slotSet, jobGroups };
  return busySlots;
}

/** 当前占用集的稳定签名（slotSet + jobGroups 归一化排序）：轮询间比对，变化才触发重渲。 */
function busySlotsSig() {
  const bs = busySlots || {};
  const slots = [...(bs.slotSet || [])].sort().join('|');
  const groups = (bs.jobGroups || [])
    .map((g) => `${g.engine || 'standard'}__${g.product_id}__v${g.variant}__${g.batch_stamp == null ? '_pending' : g.batch_stamp}:${[...g.pages].sort((a, b) => a - b).join(',')}`)
    .sort()
    .join('|');
  return `${slots}##${groups}`;
}

/** 拉取所有批量任务一次，更新徽标 + 列表；无运行中任务则停轮询。 */
let _tasksPrevRunning = 0;
let _busySlotsSig = '';            // 上一轮占用集签名，用于检测图位进出占用集触发重渲
let _prevItemStatus = {};          // 上一轮各子项状态快照，键 `jobId::pid` → status
let _itemStatusInited = false;     // 首轮只填充快照、不触发「刚完成」判定，避免误报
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

    // 项目级终态跃迁检测：某子项从非终态（queued/running/undefined）→ 终态
    // （done/error/skipped）即视为「有项目刚完成」，用于项目级即时刷新（不等整批）。
    const curItemStatus = {};
    let someProjectJustFinished = false;
    const isTerminal = (s) => s === 'done' || s === 'error' || s === 'skipped'
      || s === 'completed' || s === 'failed';
    for (const job of jobs) {
      const jid = String(job.id || '');
      const its = Array.isArray(job.items) ? job.items : [];
      for (const it of its) {
        const k = `${jid}::${it.key}`;
        curItemStatus[k] = it.status;
        if (_itemStatusInited && !isTerminal(_prevItemStatus[k]) && isTerminal(it.status)) {
          someProjectJustFinished = true;
        }
      }
    }
    _prevItemStatus = curItemStatus;
    _itemStatusInited = true;

    // 占用集变化（图位进/出在途）→ 触发一次结果重渲：
    //   进：命中的格子换成 loading 占位、禁按钮；整套在途预铺 loading 空行。
    //   出：任务完成的格子从占用集消失，重渲把 loading 换回真图 / 恢复按钮。
    // 与下方「项目级完成 / running 归零」协调：用 galleryDirty 合并，避免同一轮重复拉画廊。
    let galleryDirty = false;
    const sig = busySlotsSig();
    if (sig !== _busySlotsSig) {
      _busySlotsSig = sig;
      galleryDirty = true;
    }

    // 项目级完成即刷新：任一子项刚进入终态 → 立即刷左侧项目列表 + 当前项目画廊，
    // 不必等整批结束。
    if (someProjectJustFinished) {
      loadProjects();
      galleryDirty = true;
    }

    // 有任务从「运行中」转为「全部完成」：兜底再刷一次项目列表（整批收尾，确保最终一致）。
    if (_tasksPrevRunning > 0 && running === 0) {
      loadProjects();
      galleryDirty = true;
    }
    _tasksPrevRunning = running;

    // 本轮任一来源标记了画廊脏 → 只拉一次当前项目画廊（有真图落盘 / 占用态变化都复用它重渲）。
    if (galleryDirty && (currentProjectId || activeProduct())) {
      loadGallery();
    }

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
      const retry = e.target.closest('.task-retry-btn');
      if (retry && box.contains(retry)) {
        const jobId = retry.getAttribute('data-retry-job');
        if (jobId) retryFailedSlots(jobId, retry);
        return;
      }
      const pause = e.target.closest('.task-pause-btn');
      if (pause && box.contains(pause)) {
        const jobId = pause.getAttribute('data-pause-job');
        if (jobId) controlTask(jobId, 'pause', pause);
        return;
      }
      const cancel = e.target.closest('.task-cancel-btn');
      if (cancel && box.contains(cancel)) {
        const jobId = cancel.getAttribute('data-cancel-job');
        if (jobId) controlTask(jobId, 'cancel', cancel);
        return;
      }
      const del = e.target.closest('.task-delete-btn');
      if (del && box.contains(del)) {
        const jobId = del.getAttribute('data-delete-job');
        if (jobId) deleteTask(jobId, del);
        return;
      }
      const resume = e.target.closest('.task-resume-btn');
      if (resume && box.contains(resume)) {
        const jobId = resume.getAttribute('data-resume-job');
        if (jobId) resumeTask(jobId, resume);
        return;
      }
      const pauseItem = e.target.closest('.task-item-pause-btn');
      if (pauseItem && box.contains(pauseItem)) {
        const jobId = pauseItem.getAttribute('data-job');
        const pid = pauseItem.getAttribute('data-pid');
        if (jobId && pid) pauseItem_(jobId, pid, pauseItem);
        return;
      }
      const resumeItem = e.target.closest('.task-item-resume-btn');
      if (resumeItem && box.contains(resumeItem)) {
        const jobId = resumeItem.getAttribute('data-job');
        const pid = resumeItem.getAttribute('data-pid');
        if (jobId && pid) resumeItem_(jobId, pid, resumeItem);
      }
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
  const original = btn?.textContent || '🔁 重试失败图';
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
    if (btn) { btn.disabled = false; btn.textContent = original; }
  }
}

/**
 * 暂停 / 取消运行中的批量任务：POST /api/task/<jobId>/(pause|cancel)。
 * 都在当前项目跑完后才真正生效（项目边界），端点即时返回；按钮禁用并提示，
 * 后续状态靠 trackJob 轮询更新卡片。4xx → toast 报错并恢复按钮。
 */
async function controlTask(jobId, action, btn) {
  const isPause = action === 'pause';
  const origText = btn ? btn.textContent : '';
  if (btn) { btn.disabled = true; btn.textContent = isPause ? '⏸ 暂停中…' : '✕ 取消中…'; }
  try {
    const r = await fetch(`/api/task/${encodeURIComponent(jobId)}/${action}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
    });
    const data = await safeJson(r);
    if (!r.ok || data.error) throw new Error(data.error || '操作失败');
    showTaskToast(isPause ? '将在当前项目完成后暂停' : '将在当前项目完成后取消', { jobId });
    trackJob(jobId);  // 续看：轮询到 paused/canceled 终态后卡片自然更新。
  } catch (e) {
    showTaskToast((isPause ? '暂停失败：' : '取消失败：') + e.message);
    if (btn) { btn.disabled = false; btn.textContent = origText; }
  }
}

/**
 * 删除终态任务记录：POST /api/task/<jobId>/delete（只删记录、不删图）。
 * 成功后从 batchJobIds 移除并重渲；4xx（如运行中）→ toast 报错并恢复按钮。
 */
async function deleteTask(jobId, btn) {
  if (btn) { btn.disabled = true; btn.textContent = '🗑 删除中…'; }
  try {
    const r = await fetch(`/api/task/${encodeURIComponent(jobId)}/delete`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
    });
    const data = await safeJson(r);
    if (!r.ok || data.error) throw new Error(data.error || '删除失败');
    batchJobIds = batchJobIds.filter((id) => id !== jobId);
    saveBatchJobIds();
    refreshTasks();
  } catch (e) {
    showTaskToast('删除失败：' + e.message);
    if (btn) { btn.disabled = false; btn.textContent = '🗑 删除'; }
  }
}

/**
 * 续跑 paused/interrupted 的批量任务：POST /api/task/<jobId>/resume。
 * 后端从剩余（非 done）项目重起线程；成功后 trackJob 续看，状态回到进行中。
 * 4xx → toast 报错并恢复按钮。
 */
async function resumeTask(jobId, btn) {
  if (btn) { btn.disabled = true; btn.textContent = '▶ 续跑中…'; }
  try {
    const r = await fetch(`/api/task/${encodeURIComponent(jobId)}/resume`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
    });
    const data = await safeJson(r);
    if (!r.ok || data.error) throw new Error(data.error || '续跑失败');
    showTaskToast('已续跑，将从剩余项目继续生成', { jobId });
    trackJob(jobId);  // 续看：轮询回进行中 / 最终终态。
  } catch (e) {
    showTaskToast('续跑失败：' + e.message);
    if (btn) { btn.disabled = false; btn.textContent = '▶ 续跑'; }
  }
}

/**
 * 行级暂停某项目：POST /api/task/<jobId>/pause_item {pid}。
 * queued 项目立即置 paused（调度跳过它先跑别的）；正在跑的项目在其完成后不再重跑。
 * 成功后 trackJob 续看，卡片轮询到 paused 行。4xx → toast 报错并恢复按钮。
 */
async function pauseItem_(jobId, pid, btn) {
  if (btn) { btn.disabled = true; btn.textContent = '⏸ 暂停中…'; }
  try {
    const r = await fetch(`/api/task/${encodeURIComponent(jobId)}/pause_item`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pid }),
    });
    const data = await safeJson(r);
    if (!r.ok || data.error) throw new Error(data.error || '暂停失败');
    showTaskToast(data.message || '已暂停该项目', { jobId });
    trackJob(jobId);
  } catch (e) {
    showTaskToast('暂停失败：' + e.message);
    if (btn) { btn.disabled = false; btn.textContent = '⏸ 暂停'; }
  }
}

/**
 * 行级继续某项目：POST /api/task/<jobId>/resume_item {pid}。
 * paused 项目置回 queued 重新排队；任务已终态则后端重起线程只跑该项目。
 * 成功后 trackJob 续看。4xx → toast 报错并恢复按钮。
 */
async function resumeItem_(jobId, pid, btn) {
  if (btn) { btn.disabled = true; btn.textContent = '▶ 继续中…'; }
  try {
    const r = await fetch(`/api/task/${encodeURIComponent(jobId)}/resume_item`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pid }),
    });
    const data = await safeJson(r);
    if (!r.ok || data.error) throw new Error(data.error || '继续失败');
    showTaskToast('已继续该项目，将重新排队生成', { jobId });
    trackJob(jobId);
  } catch (e) {
    showTaskToast('继续失败：' + e.message);
    if (btn) { btn.disabled = false; btn.textContent = '▶ 继续'; }
  }
}

/**
 * 渲染单个任务卡片。单产品（kind=single）与批量（kind=batch）共用统一 schema：
 * total/done 为图片级总进度，items 为子项清单（单产品按方案、批量按项目），
 * current 为当前子项。前端只读这套标准字段，不关心底层串行/并发。
 */
function renderTaskCard(job) {
  const running = job.status === 'running' || job.status === 'queued';
  const statusCls = running ? 'run'
    : ((job.status === 'error' || job.status === 'interrupted' || job.status === 'canceled') ? 'err' : 'ok');
  const statusText = running
    ? (job.status === 'queued' ? '排队中' : '进行中')
    : (job.status === 'error' ? '出错'
       : (job.status === 'interrupted' ? '已中断'
       : (job.status === 'paused' ? '已暂停'
       : (job.status === 'canceled' ? '已取消' : '已完成'))));

  const isBatch = job.kind === 'batch';
  const isLogo = job.kind === 'logo';
  const isCollage = job.engine === 'collage';
  const kindLabel = isCollage ? '模板生成'
    : (isBatch ? '批量' : (isLogo ? 'Logo' : (job.kind === 'retry' ? '重试' : '单产品')));
  const items = Array.isArray(job.items) ? job.items : [];
  const totalI = Number(job.total) || 0;
  const doneI = Number(job.done) || 0;

  // 进度文字行：批量显示「项目 x/y」，单产品显示「方案 x/y」；都带当前子项。
  const doneItems = items.filter((it) =>
    it.status === 'done' || it.status === 'error'
    || it.status === 'completed' || it.status === 'failed'
  ).length;
  const unit = isBatch ? '项目' : '方案';
  let line = items.length ? `${unit} ${doneItems}/${items.length}` : '';
  const cur = job.current;
  if (cur) {
    const seg = `当前「${escapeHtml(cur.name)}」图 ${Number(cur.done) || 0}/${Number(cur.total) || 0}`;
    line = line ? `${line} · ${seg}` : seg;
  }
  const bar = `<progress max="${totalI || 1}" value="${doneI}"></progress> <span class="batch-status-count">${doneI}/${totalI} 张</span>`;

  const icon = (s) => ((s === 'done' || s === 'completed') ? '✓'
    : (s === 'error' || s === 'failed') ? '✗'
    : s === 'skipped' ? '⏭' : s === 'paused' ? '⏸' : '⏳');
  // 运行中/暂停的批量任务：项目行给「暂停 / 继续」小按钮。
  //  - queued/running（未完成、未暂停）行 → ⏸ 暂停（调度跳过它先跑别的；正在跑的等它跑完）；
  //  - paused 行 → ▶ 继续（置回 queued 重新排队；任务已终态则重起线程只跑它）。
  // done/error/skipped 行不给按钮（终态子项无暂停/继续意义）。
  const canControlItems = isBatch && (running || job.status === 'paused'
    || job.status === 'interrupted');
  const jid = escapeHtml(String(job.id || ''));
  const rows = items.map((it) => {
    const cls = (it.status === 'error' || it.status === 'failed') ? 'err'
      : ((it.status === 'done' || it.status === 'completed') ? 'ok'
      : (it.status === 'skipped' ? 'skip'
      : (it.status === 'paused' ? 'skip' : 'run')));
    let detail;
    if (it.status === 'skipped') {
      detail = '已跳过';
    } else if (it.status === 'paused') {
      detail = '已暂停';
    } else if (it.status === 'error' || it.status === 'failed') {
      const ed = (it.error_detail && typeof it.error_detail === 'object') ? it.error_detail : {};
      const stageNames = {
        logo_generation: 'Logo 生成', splash_generation: '启动图生成',
        prompt_generation: 'Prompt 生成', unknown: '未知阶段',
      };
      const statusNames = {
        success: '成功', failed: '失败', skipped: '已跳过', unknown: '未知',
      };
      const message = ed.message || it.error || '生成失败';
      const occurred = ed.occurred_at ? formatTaskDateTime(ed.occurred_at) : '未记录';
      const fields = isCollage ? [
        ['失败阶段', ed.stage || 'variant'],
        ['错误代码', ed.code || 'variant_failed'],
        ['可否重试', ed.retryable === true ? '可以' : '不可重试'],
      ] : [
        ['失败阶段', stageNames[ed.stage] || ed.stage || '未知阶段'],
        ['错误代码', ed.code || 'unknown_error'],
        ['Logo 状态', statusNames[ed.logo_status] || ed.logo_status || '未知'],
        ['启动图状态', statusNames[ed.splash_status] || ed.splash_status || '未知'],
        ['可否重试', ed.retryable === true ? '可以（需先处理失败原因）' : (ed.retryable === false ? '不建议' : '未知')],
        ['发生时间', occurred],
      ];
      if (ed.http_status) fields.push(['HTTP 状态', ed.http_status]);
      if (ed.provider_code) fields.push(['供应商代码', ed.provider_code]);
      if (ed.provider_error_type) fields.push(['供应商类型', ed.provider_error_type]);
      if (ed.provider_request_id) fields.push(['Request ID', ed.provider_request_id]);
      if (ed.remaining_quota !== undefined) fields.push(['剩余额度', ed.remaining_quota]);
      if (ed.theme) fields.push(['主题', ed.theme]);
      if (ed.mode) fields.push(['生成模式', ed.mode]);
      if (job.diagnostic_logs && (job.diagnostic_logs.stdout || job.diagnostic_logs.stderr)) {
        const logs = [job.diagnostic_logs.stdout, job.diagnostic_logs.stderr].filter(Boolean).join('、');
        fields.push(['诊断日志', `logo_jobs/${job.id}/${logs}`]);
      }
      detail = `<div class="task-error-summary">${escapeHtml(message)}</div>`
        + `<details class="task-error-details"><summary>查看详细原因</summary>`
        + `<dl>${fields.map(([label, value]) => `<div><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(String(value))}</dd></div>`).join('')}</dl>`
        + (ed.provider_message ? `<div class="task-error-advice"><strong>供应商说明：</strong>${escapeHtml(ed.provider_message)}</div>` : '')
        + (ed.diagnostic_note ? `<div class="task-error-note"><strong>证据边界：</strong>${escapeHtml(ed.diagnostic_note)}</div>` : '')
        + (ed.resolution_hint ? `<div class="task-error-advice"><strong>处理建议：</strong>${escapeHtml(ed.resolution_hint)}</div>` : '')
        + (isCollage && ed.retryable === true ? '<div class="task-error-advice">瞬时失败，可使用“重试失败方案”。</div>' : '')
        + (isCollage && ed.code === 'moderation_blocked' ? '<div class="task-error-advice">内容审核拦截属于确定性失败，不会自动重试。</div>' : '')
        + `<div class="task-error-raw"><strong>原始错误：</strong><pre>${escapeHtml(message)}</pre></div>`
        + `</details>`;
    } else {
      detail = `${Number(it.ok_count) || 0} 成${(it.fail_count ? ` / ${it.fail_count} 败` : '')}`;
    }
    const pidAttr = escapeHtml(String(it.key || ''));
    let ctrlBtn = '';
    if (canControlItems) {
      if (it.status === 'paused') {
        ctrlBtn = `<button type="button" class="task-item-btn resume task-item-resume-btn" data-job="${jid}" data-pid="${pidAttr}">▶ 继续</button>`;
      } else if (it.status !== 'done' && it.status !== 'error' && it.status !== 'skipped') {
        ctrlBtn = `<button type="button" class="task-item-btn task-item-pause-btn" data-job="${jid}" data-pid="${pidAttr}">⏸ 暂停</button>`;
      }
    }
    return `<li class="batch-proj ${cls}"><span>${icon(it.status)} ${escapeHtml(it.name || it.key || '')}</span><span class="batch-proj-detail">${detail}${ctrlBtn}</span></li>`;
  }).join('');

  let tail = '';
  // 含失败图位：任一子项 error 或 fail_count>0，或整任务 status==="error"。
  // 终态才给「重试失败图」入口（运行中不重试，避免与在途图位冲突）。
  const failed = items.filter(
    (it) => it.status === 'error' || it.status === 'failed' || (it.fail_count || 0) > 0
  ).length;
  const hasFailed = !running && (failed > 0 || job.status === 'error');
  if (!running) {
    if (job.status === 'error') {
      const summary = job.failure_summary;
      const codeText = summary && Array.isArray(summary.codes) && summary.codes.length
        ? `（错误代码：${summary.codes.map(escapeHtml).join('、')}）` : '';
      tail = `<div class="batch-status-done err">任务出错：${escapeHtml(job.error || '未知')}${codeText}</div>`;
    } else {
      const noun = isBatch ? '个项目' : '个方案';
      tail = `<div class="batch-status-done">完成：${doneItems}/${items.length} ${noun}`
           + (failed ? `，其中 ${failed} 个有失败。` : '。')
           + `</div>`;
    }
  }
  // 操作按钮走事件委托（renderTaskList 每轮重渲 innerHTML，直接绑定会丢）。
  const jobIdAttr = escapeHtml(String(job.id || ''));
  const actionBtns = [];
  if (hasFailed && !isLogo) {
    const retryLabel = isCollage ? '🔁 重试失败方案' : '🔁 重试失败图';
    actionBtns.push(`<button type="button" class="task-retry-btn" data-retry-job="${jobIdAttr}">${retryLabel}</button>`);
  }
  // 运行中的批量任务：可暂停/取消（都在当前项目跑完后生效，非立即）。
  // 单产品/retry 无项目边界，不给暂停/取消入口。
  if (running && isBatch) {
    actionBtns.push(`<button type="button" class="task-pause-btn" data-pause-job="${jobIdAttr}">⏸ 暂停</button>`);
    actionBtns.push(`<button type="button" class="task-cancel-btn" data-cancel-job="${jobIdAttr}">✕ 取消</button>`);
  }
  // 终态任务：可删除记录（不删图）。
  if (!running) {
    // paused/interrupted 且有未完成项目 → 可续跑（从剩余项目重起线程）。
    const hasUnfinished = items.some(
      (it) => it.status !== 'done' && it.status !== 'skipped'
    );
    if (isBatch && (job.status === 'paused' || job.status === 'interrupted') && hasUnfinished) {
      actionBtns.push(`<button type="button" class="task-resume-btn" data-resume-job="${jobIdAttr}">▶ 续跑</button>`);
    }
    actionBtns.push(`<button type="button" class="task-delete-btn" data-delete-job="${jobIdAttr}">🗑 删除</button>`);
  }
  const retryBtn = actionBtns.length
    ? `<div class="task-card-actions">${actionBtns.join('')}</div>`
    : '';

  return `<div class="task-card">`
    + `<div class="task-card-head">`
    + `<span class="task-card-title"><span class="task-kind">${kindLabel}</span> 任务 <code>${escapeHtml(String(job.id || ''))}</code>`
    + `<span class="task-card-time">创建 ${formatTaskDateTime(job.created_at)}`
    + (job.finished_at ? ` · 结束 ${formatTaskDateTime(job.finished_at)}` : '')
    + `</span></span>`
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

/** 格式化任务时间；兼容秒级时间戳和 bridge 的 ISO 8601 时间。 */
function formatTaskDateTime(ts) {
  if (!ts) return '未记录';
  const d = typeof ts === 'number' || /^\d+(\.\d+)?$/.test(String(ts))
    ? new Date(Number(ts) * 1000) : new Date(ts);
  if (Number.isNaN(d.getTime())) return String(ts);
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

// ---------- Logo Tab ----------
let logoProjects = [];           // 缓存的项目列表（从 API 拉取）
let logoChecked = new Set();     // 勾选的项目 ID 集合
let logoCurrentProject = null;   // 当前查看详情的单个项目 ID
let logoLastJobByPid = {};       // pid -> 最近一次 Logo 任务 job_id（供仅重试失败方案用）

/**
 * Logo Tab 加载钩子：拉取 /api/logo/projects，支持名称搜索与状态筛选。
 * 每次切到 Logo Tab 时被调用。
 */
async function loadLogoProjects() {
  const listEl = $('#logo-project-list');
  if (!listEl) return;
  listEl.innerHTML = '<li class="hint">加载中…</li>';

  const searchInput = $('#logo-search');
  const statusFilter = $('#logo-status-filter');
  const q = searchInput ? searchInput.value.trim() : '';
  const status = statusFilter ? statusFilter.value : '';

  let data;
  try {
    const params = new URLSearchParams();
    if (q) params.append('q', q);
    if (status) params.append('status', status);
    const url = `/api/logo/projects${params.toString() ? '?' + params.toString() : ''}`;
    const r = await fetch(url);
    data = await safeJson(r);
    if (!r.ok) throw new Error(data.error || '加载失败');
  } catch (err) {
    listEl.innerHTML = `<li class="hint">加载失败：${escapeHtml(err.message)}</li>`;
    return;
  }

  logoProjects = data.projects || [];

  // 剪枝：已不在列表里的勾选项移除
  const liveIds = new Set(logoProjects.map((p) => p.id));
  logoChecked = new Set([...logoChecked].filter((id) => liveIds.has(id)));

  listEl.innerHTML = '';
  if (!logoProjects.length) {
    listEl.innerHTML = '<li class="hint">无匹配项目。请先在「🎨 生成器」Tab 创建项目。</li>';
    updateLogoUI();
    return;
  }

  groupProjectsByDay(logoProjects).forEach((group) => {
    const groupLi = document.createElement('li');
    groupLi.className = 'logo-date-group';
    const header = document.createElement('button');
    header.type = 'button';
    header.className = 'logo-date-group-header';
    header.setAttribute('aria-expanded', 'true');
    header.innerHTML = `<span class="date-group-arrow">▾</span><span>${escapeHtml(group.date)}</span><span class="date-group-count">(${group.count})</span>`;
    const items = document.createElement('ul');
    items.className = 'logo-date-group-items';
    group.items.forEach((proj) => items.appendChild(renderLogoProjectRow(proj)));
    header.addEventListener('click', () => {
      const collapsed = groupLi.classList.toggle('collapsed');
      header.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
    });
    groupLi.append(header, items);
    listEl.appendChild(groupLi);
  });
  // 恢复当前查看项目的高亮
  if (logoCurrentProject) {
    const row = [...listEl.querySelectorAll('.logo-project-row')]
      .find((r) => r.dataset.pid === logoCurrentProject);
    if (row) row.classList.add('active');
  }
  updateLogoUI();
}

/** 渲染单个项目行：名称 + 状态徽标 + 勾选框 */
function renderLogoProjectRow(proj) {
  const li = document.createElement('li');
  li.className = 'logo-project-row';
  li.dataset.pid = proj.id;
  const checked = logoChecked.has(proj.id);

  let badge = '';
  if (proj.selected_variant) {
    badge = `<span class="logo-badge logo-badge-selected">已选 v${proj.selected_variant}</span>`;
  } else if (proj.has_logo) {
    badge = '<span class="logo-badge logo-badge-generated">已生成</span>';
  }

  li.innerHTML = `
    <label class="logo-check-label">
      <input class="logo-check" type="checkbox" ${checked ? 'checked' : ''} />
      <span class="logo-project-name">${escapeHtml(proj.name || proj.id)}</span>
      ${badge}
    </label>`;

  const cb = li.querySelector('.logo-check');
  cb.addEventListener('change', () => {
    if (cb.checked) logoChecked.add(proj.id);
    else logoChecked.delete(proj.id);
    li.classList.toggle('checked', cb.checked);
    updateLogoUI();
  });

  // 点击名称区（非 checkbox）→ 查看该项目详情
  const nameSpan = li.querySelector('.logo-project-name');
  nameSpan.addEventListener('click', (e) => {
    e.preventDefault();
    logoCurrentProject = proj.id;
    loadLogoDetail(proj.id);
    document.querySelectorAll('.logo-project-row').forEach((r) => r.classList.remove('active'));
    li.classList.add('active');
  });

  li.classList.toggle('checked', checked);
  return li;
}

/** 更新 Logo UI：选中计数、生成按钮状态 */
function updateLogoUI() {
  const countEl = $('#logo-select-count');
  const genBtn = $('#logo-generate-btn');
  const count = logoChecked.size;
  if (countEl) countEl.textContent = `已选 ${count}`;
  if (genBtn) {
    genBtn.disabled = count === 0;
    genBtn.textContent = `🎯 批量生成选中 (${count})`;
  }
  const delBtn = $('#logo-delete-btn');
  if (delBtn) {
    delBtn.disabled = count === 0;
    delBtn.textContent = `🗑 删除选中 (${count})`;
  }
}

async function logoBatchDelete() {
  const ids = [...logoChecked];
  if (!ids.length) return;
  if (!(await showConfirm(`确定要删除选中的 ${ids.length} 个项目吗？项目、商店图和 Logo 产物都会删除，此操作不可恢复。`))) return;
  const btn = $('#logo-delete-btn');
  if (btn) { btn.disabled = true; btn.textContent = '⏳ 删除中…'; }
  try {
    const r = await fetch('/api/projects/batch_delete', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ project_ids: ids }),
    });
    const data = await safeJson(r);
    if (!r.ok || data.error) throw new Error(data.error || '批量删除失败');
    if (logoCurrentProject && ids.includes(logoCurrentProject)) {
      logoCurrentProject = null;
      $('#logo-detail').innerHTML = '<p class="hint">选择单个项目查看已有方案。</p>';
    }
    logoChecked.clear();
    await loadLogoProjects();
    await loadProjects();
    const failed = data.failed || [];
    if (failed.length) await showAlert(`已删除 ${(data.deleted || []).length} 个，${failed.length} 个未删成。`);
  } catch (e) {
    await showAlert('批量删除失败：' + e.message);
    updateLogoUI();
  }
}

/** 加载单个项目的 Logo 详情：已有方案卡片 + 编辑入口 */
async function loadLogoDetail(pid) {
  const detailEl = $('#logo-detail');
  if (!detailEl) return;
  detailEl.innerHTML = '<p class="hint">加载中…</p>';

  let data;
  try {
    const r = await fetch(`/api/logo/project/${pid}`);
    data = await safeJson(r);
    if (!r.ok) throw new Error(data.error || '加载失败');
  } catch (err) {
    detailEl.innerHTML = `<p class="hint">加载失败：${escapeHtml(err.message)}</p>`;
    return;
  }

  const proj = data.project || {};
  const logo = data.logo || {};
  const versions = logo.versions || [];

  if (logo.retry_job_id) logoLastJobByPid[pid] = logo.retry_job_id;

  // 页面刷新后从失败版本元数据恢复最近任务，避免重试入口只存在于当前内存会话。
  const retryVersion = [...versions].reverse().find((v) =>
    (v.status === 'failed' || v.status === 'partial') && v.job_id
  );
  if (retryVersion) logoLastJobByPid[pid] = retryVersion.job_id;

  let html = `<div class="logo-detail-head">
    <h3>${escapeHtml(proj.name || pid)}</h3>
    <p class="hint">${escapeHtml(proj.description || '无描述')}</p>`;
  if (logo.requirement) {
    html += `<p class="hint"><strong>Logo 要求：</strong>${escapeHtml(logo.requirement)}</p>`;
  }
  if (logo.theme || logo.mode) {
    html += `<p class="hint"><strong>项目覆盖参数：</strong>`
      + `${logo.theme ? 'theme=' + escapeHtml(logo.theme) + ' ' : ''}`
      + `${logo.mode ? 'mode=' + escapeHtml(logo.mode) : ''}</p>`;
  }
  html += `<div class="logo-project-options">
    <h4>项目 Logo 设置</h4>
    <div class="logo-batch-fields">
      <label class="logo-field"><span>Logo 类型</span><select id="logo-project-theme">
        <option value="" ${!logo.theme ? 'selected' : ''}>跟随工作台</option>
        <option value="cartoon" ${logo.theme === 'cartoon' ? 'selected' : ''}>卡通图形</option>
        <option value="beauty" ${logo.theme === 'beauty' ? 'selected' : ''}>美妆质感</option>
        <option value="fruit" ${logo.theme === 'fruit' ? 'selected' : ''}>水果图形</option>
        <option value="word" ${logo.theme === 'word' ? 'selected' : ''}>文字标志</option>
      </select></label>
      <label class="logo-field"><span>生成模式</span><select id="logo-project-mode">
        <option value="" ${!logo.mode ? 'selected' : ''}>跟随工作台</option>
        <option value="direct" ${logo.mode === 'direct' ? 'selected' : ''}>直接生成</option>
        <option value="llm" ${logo.mode === 'llm' ? 'selected' : ''}>智能扩写</option>
        <option value="img2img" ${logo.mode === 'img2img' ? 'selected' : ''}>参考图生成</option>
      </select></label>
      <label class="logo-field"><span>App 名</span><select id="logo-project-include-name"><option value="" ${logo.include_name == null ? 'selected' : ''}>跟随工作台</option><option value="true" ${logo.include_name === true ? 'selected' : ''}>带名字</option><option value="false" ${logo.include_name === false ? 'selected' : ''}>不带名字</option></select></label>
      <label class="logo-field"><span>产品文档</span><select id="logo-project-include-description"><option value="" ${logo.include_product_description == null ? 'selected' : ''}>跟随工作台</option><option value="true" ${logo.include_product_description === true ? 'selected' : ''}>带产品文档</option><option value="false" ${logo.include_product_description === false ? 'selected' : ''}>不带文档</option></select></label>
    </div>
    <label class="logo-field logo-project-requirement"><span>Logo 要求 / 画像补充</span><textarea id="logo-project-requirement" rows="3" maxlength="2000">${escapeHtml(logo.requirement || '')}</textarea></label>
    <button class="secondary" id="logo-project-options-save" type="button">保存项目设置</button>
  </div>`;
  html += `</div>`;

  // 有可重试失败方案时展示「仅重试失败」入口
  const hasFailed = !!logo.retry_job_id
    || versions.some((v) => v.status === 'failed' || v.status === 'partial');
  const lastJob = logoLastJobByPid[pid];
  if (hasFailed && lastJob) {
    html += `<div class="logo-detail-actions">
      <button class="secondary logo-action-retry" data-pid="${pid}">🔁 仅重试失败方案</button>
    </div>`;
  }

  if (!versions.length) {
    html += '<p class="hint">尚未生成任何方案。勾选本项目后点「批量生成」。</p>';
  } else {
    html += '<div class="logo-variants">';
    versions.forEach((v) => { html += renderLogoVariantCard(pid, v, logo.selected_variant); });
    html += '</div>';
  }

  detailEl.innerHTML = html;
  bindLogoDetailActions(pid);
  const saveOptions = detailEl.querySelector('#logo-project-options-save');
  if (saveOptions) saveOptions.addEventListener('click', async () => {
    saveOptions.disabled = true;
    try {
      const r = await fetch(`/api/logo/project/${pid}/options`, { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({
        theme: detailEl.querySelector('#logo-project-theme').value || null,
        mode: detailEl.querySelector('#logo-project-mode').value || null,
        requirement: detailEl.querySelector('#logo-project-requirement').value,
        include_name: detailEl.querySelector('#logo-project-include-name').value === '' ? null : detailEl.querySelector('#logo-project-include-name').value === 'true',
        include_product_description: detailEl.querySelector('#logo-project-include-description').value === '' ? null : detailEl.querySelector('#logo-project-include-description').value === 'true',
      })});
      const data = await safeJson(r);
      if (!r.ok) throw new Error(data.error || '保存失败');
      await showAlert('项目 Logo 设置已保存');
    } catch (e) { await showAlert('保存失败：' + e.message); }
    finally { saveOptions.disabled = false; }
  });
}

/** 渲染单个方案卡片：icon + splash，支持选中/撤销/重试 */
function renderLogoVariantCard(pid, variant, selectedVariant) {
  const v = variant.variant;
  const isSelected = v === selectedVariant;
  const isFailed = variant.status === 'failed' || variant.status === 'partial';

  let badge = '';
  if (isSelected) badge = '<span class="logo-variant-badge logo-variant-selected">✓ 已选定</span>';
  else if (isFailed) badge = '<span class="logo-variant-badge logo-variant-failed">失败</span>';

  const logoImg = variant.logo_url
    ? `<figure class="logo-preview"><img class="logo-preview-image" src="/outputs/${variant.logo_url}" alt="Logo v${v}" data-full-src="/outputs/${variant.logo_url}" /><figcaption>Logo</figcaption></figure>`
    : '<figure class="logo-preview"><div class="logo-preview-placeholder">Logo 缺失</div><figcaption>Logo</figcaption></figure>';
  const splashImg = variant.splash_url
    ? `<figure class="logo-preview"><img class="logo-preview-image" src="/outputs/${variant.splash_url}" alt="Splash v${v}" data-full-src="/outputs/${variant.splash_url}" /><figcaption>启动图</figcaption></figure>`
    : '<figure class="logo-preview"><div class="logo-preview-placeholder">启动图缺失</div><figcaption>启动图</figcaption></figure>';

  let actions = '';
  if (isSelected) {
    actions += `<button class="secondary logo-action-deselect" data-pid="${pid}" data-variant="${v}" type="button">撤销选择</button>`;
    actions += `<button class="primary logo-action-download" data-pid="${pid}" data-variant="${v}" type="button">📦 下载</button>`;
  } else {
    // 有完整产物才允许选中
    const canSelect = variant.logo_url && variant.splash_url;
    actions += `<button class="primary logo-action-select" data-pid="${pid}" data-variant="${v}" type="button" ${canSelect ? '' : 'disabled title="产物不完整，无法选中"'}>选为方案</button>`;
  }
  if (variant.logo_url) {
    actions += `<button class="secondary logo-action-refine" data-pid="${pid}" data-variant="${v}" type="button">二次优化</button>`;
  }
  if (variant.error) {
    const errorText = typeof variant.error === 'object'
      ? (variant.error.message || variant.error.code || '生成失败')
      : String(variant.error);
    actions += `<span class="logo-variant-error" title="${escapeHtml(errorText)}">⚠ ${escapeHtml(errorText.slice(0, 40))}</span>`;
  }

  return `<div class="logo-variant-card${isSelected ? ' selected' : ''}">
    <div class="logo-variant-head">
      <span class="logo-variant-title">方案 v${v}${variant.source_variant ? ` · 基于 v${variant.source_variant} 优化` : ''}</span>
      ${badge}
    </div>
    <div class="logo-variant-previews">${logoImg}${splashImg}</div>
    <div class="logo-variant-actions">${actions}</div>
  </div>`;
}

/** 绑定详情区内的按钮事件（每次重渲后重新绑定） */
function bindLogoDetailActions(pid) {
  const detailEl = $('#logo-detail');
  if (!detailEl) return;

  detailEl.querySelectorAll('.logo-action-select').forEach((btn) => {
    btn.addEventListener('click', () => logoSelectVariant(btn.dataset.pid, Number(btn.dataset.variant), btn));
  });
  detailEl.querySelectorAll('.logo-action-deselect').forEach((btn) => {
    btn.addEventListener('click', () => logoClearSelection(btn.dataset.pid, btn));
  });
  detailEl.querySelectorAll('.logo-action-download').forEach((btn) => {
    btn.addEventListener('click', () => logoDownload(btn.dataset.pid, Number(btn.dataset.variant), btn));
  });
  detailEl.querySelectorAll('.logo-action-retry').forEach((btn) => {
    btn.addEventListener('click', () => logoRetryFailed(btn.dataset.pid, btn));
  });
  detailEl.querySelectorAll('.logo-action-refine').forEach((btn) => {
    const variant = Number(btn.dataset.variant);
    btn.addEventListener('click', () => logoRefineVariant(btn.dataset.pid, variant, btn));
  });
  detailEl.querySelectorAll('.logo-preview-image').forEach((img) => {
    img.addEventListener('click', () => showLogoImagePreview(img.dataset.fullSrc, img.alt));
  });
}

function showLogoImagePreview(src, alt) {
  const overlay = document.createElement('div');
  overlay.className = 'logo-image-preview-overlay';
  overlay.innerHTML = `<img src="${escapeHtml(src)}" alt="${escapeHtml(alt || 'Logo 预览')}" />`;
  document.body.appendChild(overlay);
  const close = () => overlay.remove();
  overlay.addEventListener('click', close);
  const onKey = (e) => { if (e.key === 'Escape') { close(); document.removeEventListener('keydown', onKey); } };
  document.addEventListener('keydown', onKey);
}

/** 当前结果作参考图进行二次优化，创建新版本并在任务结束后刷新方案区。 */
async function logoRefineVariant(pid, variant, btn) {
  const detail = await fetch(`/api/logo/project/${pid}`).then(safeJson).catch(() => ({}));
  const source = detail.logo?.versions?.find((v) => Number(v.variant) === variant) || {};
  const instruction = await showLogoRefinePrompt(variant, source.logo_prompt || '');
  if (instruction === null) return;

  const prev = btn.textContent;
  btn.disabled = true;
  btn.textContent = '提交中…';
  try {
    const r = await fetch(`/api/logo/project/${pid}/refine`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ variant, instruction }),
    });
    const data = await safeJson(r);
    if (!r.ok) throw new Error(data.error || '提交失败');
    logoLastJobByPid[pid] = data.job_id;
    trackJob(data.job_id);
    pollLogoRefineJob(pid, data.job_id);
    showTaskToast(`方案 v${variant} 的二次优化已提交。`, { jobId: data.job_id });
  } catch (err) {
    await showAlert('二次优化失败：' + err.message);
    btn.disabled = false;
    btn.textContent = prev;
  }
}

async function pollLogoRefineJob(pid, jobId) {
  for (;;) {
    await new Promise((resolve) => setTimeout(resolve, 1500));
    try {
      const r = await fetch(`/api/logo/job/${jobId}`);
      const job = await safeJson(r);
      if (!r.ok) return;
      if (job.status === 'done' || job.status === 'error' || job.status === 'canceled') {
        if (logoCurrentProject === pid) await loadLogoDetail(pid);
        await loadLogoProjects();
        return;
      }
    } catch (e) {
      return;
    }
  }
}

/** 选中某方案 */
async function logoSelectVariant(pid, variant, btn) {
  const prev = btn ? btn.textContent : '';
  if (btn) { btn.disabled = true; btn.textContent = '选择中…'; }
  try {
    const r = await fetch(`/api/logo/project/${pid}/select`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ variant }),
    });
    const data = await safeJson(r);
    if (!r.ok) throw new Error(data.error || '选择失败');
    await loadLogoDetail(pid);
    await loadLogoProjects();
  } catch (err) {
    await showAlert('选择失败：' + err.message);
    if (btn) { btn.disabled = false; btn.textContent = prev; }
  }
}

/** 撤销选择 */
async function logoClearSelection(pid, btn) {
  const prev = btn ? btn.textContent : '';
  if (btn) { btn.disabled = true; btn.textContent = '撤销中…'; }
  try {
    const r = await fetch(`/api/logo/project/${pid}/clear_selection`, { method: 'POST' });
    const data = await safeJson(r);
    if (!r.ok) throw new Error(data.error || '撤销失败');
    await loadLogoDetail(pid);
    await loadLogoProjects();
  } catch (err) {
    await showAlert('撤销失败：' + err.message);
    if (btn) { btn.disabled = false; btn.textContent = prev; }
  }
}

/** 下载单项目 Logo 素材包 */
async function logoDownload(pid, variant, btn) {
  const prev = btn ? btn.textContent : '';
  if (btn) { btn.disabled = true; btn.textContent = '打包中…'; }
  try {
    const r = await fetch(`/api/logo/project/${pid}/download?variant=${variant}`);
    if (!r.ok) {
      let msg = '下载失败';
      try { const e = await r.json(); msg = e.error || msg; } catch {}
      throw new Error(msg);
    }
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `Logo_${pid}_v${variant}.zip`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  } catch (err) {
    await showAlert('下载失败：' + err.message);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = prev; }
  }
}

/** 仅重试失败方案 */
async function logoRetryFailed(pid, btn) {
  const jobId = logoLastJobByPid[pid];
  if (!jobId) {
    await showAlert('没有可重试的任务记录。请重新批量生成。');
    return;
  }
  const prev = btn ? btn.textContent : '';
  if (btn) { btn.disabled = true; btn.textContent = '提交中…'; }
  try {
    const r = await fetch(`/api/logo/project/${pid}/retry`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ job_id: jobId }),
    });
    const data = await safeJson(r);
    if (!r.ok) throw new Error(data.error || '重试失败');
    logoLastJobByPid[pid] = data.job_id;
    trackJob(data.job_id);
    showTaskToast('已提交重试任务，可在任务页查看进度。', { jobId: data.job_id });
  } catch (err) {
    await showAlert('重试失败：' + err.message);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = prev; }
  }
}

/** 批量生成 Logo：提交后跳转任务提示 */
async function logoBatchGenerate() {
  const btn = $('#logo-generate-btn');
  const ids = [...logoChecked];
  if (!ids.length) { await showAlert('请先勾选至少一个项目。'); return; }

  const variants = Number($('#logo-variants')?.value) || 2;
  const theme = $('#logo-theme')?.value || 'cartoon';
  const mode = $('#logo-mode')?.value || 'direct';

  const body = { project_ids: ids, variants };
  body.theme = theme;
  body.mode = mode;
  body.include_name = $('#logo-include-name')?.checked !== false;
  body.include_product_description = $('#logo-include-description')?.checked !== false;

  const prev = btn ? btn.textContent : '';
  if (btn) { btn.disabled = true; btn.textContent = '提交中…'; }
  try {
    const r = await fetch('/api/logo/batch_generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const data = await safeJson(r);
    if (!r.ok) throw new Error(data.error || '提交失败');
    // 记录本次任务 job_id，供各项目仅重试失败方案
    ids.forEach((pid) => { logoLastJobByPid[pid] = data.job_id; });
    trackJob(data.job_id);
    showTaskToast(`已提交 Logo 生成任务（${ids.length} 个项目 × ${variants} 方案）。`, { jobId: data.job_id });
  } catch (err) {
    await showAlert('提交失败：' + err.message);
  } finally {
    if (btn) { btn.textContent = prev; }
    updateLogoUI();  // 恢复按钮文案/禁用态
  }
}

/** 绑定 Logo Tab 的搜索 / 筛选 / 全选 / 批量生成交互（init 时一次） */
function initLogo() {
  const searchInput = $('#logo-search');
  const statusFilter = $('#logo-status-filter');
  const selectAll = $('#logo-select-all');
  const selectNone = $('#logo-select-none');
  const genBtn = $('#logo-generate-btn');

  if (searchInput) {
    searchInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') { e.preventDefault(); loadLogoProjects(); }
    });
    searchInput.addEventListener('input', () => {
      if (!searchInput.value.trim()) loadLogoProjects();
    });
  }
  if (statusFilter) statusFilter.addEventListener('change', loadLogoProjects);
  if (selectAll) selectAll.addEventListener('click', () => {
    logoProjects.forEach((p) => logoChecked.add(p.id));
    loadLogoProjects();  // 重渲刷新勾选态
  });
  if (selectNone) selectNone.addEventListener('click', () => {
    logoChecked.clear();
    loadLogoProjects();
  });
  $('#logo-delete-btn')?.addEventListener('click', logoBatchDelete);
  if (genBtn) genBtn.addEventListener('click', logoBatchGenerate);

}

// ---------- 上包 Tab：已选定包的展示 / 检索 / 批量下载 ----------

// 上包 Tab 当前勾选待下载的 product_id 集合。
let uploaderChecked = new Set();

// 当前下载资产筛选：'store'（默认商店图）| 'logo' | 'all'。
let uploaderAsset = 'store';

// 最近一次拉取的 App 列表（按当前资产筛选决定哪些行可勾选 / 下载）。
// 用 product_id → app 映射，供切换筛选时判断该 App 在新筛选下是否仍可下载。
let uploaderAppsById = new Map();

// 某 App 在当前资产筛选下是否「有可下载素材」。
// - store：需 store_confirmed。
// - logo：需 logo_confirmed。
// - all：至少有一种已确认资产。
function uploaderAppDownloadable(app) {
  if (!app) return false;
  if (uploaderAsset === 'logo') return !!app.logo_confirmed;
  if (uploaderAsset === 'store') return !!app.store_confirmed;
  return !!app.store_confirmed || !!app.logo_confirmed;
}

// 根据勾选数量启用/禁用批量下载按钮，并更新计数（含当前资产类型标签）。
function updateUploaderDownloadBtn() {
  const btn = $('#uploader-download-btn');
  if (!btn) return;
  const n = [...uploaderChecked].filter((id) => uploaderAppDownloadable(uploaderAppsById.get(id))).length;
  const label = { store: '商店图', logo: 'Logo', all: '全部' }[uploaderAsset] || '';
  btn.disabled = n === 0;
  btn.textContent = n > 0 ? `📦 下载${label} (${n})` : `📦 下载${label}`;
}

// Logo 已确认徽标（上包页行内展示）。
function logoBadgeHtml(app) {
  if (!app || !app.logo_confirmed) return '';
  return '<span class="review-badge logo-badge">🎯 Logo 已确认</span>';
}

// 构建一行 App 项：勾选框 + App 名 + 张数（可选路径列表，全局搜索时展示）。
// 当前资产筛选为 logo 但该 App 未确认 Logo 时，该行禁用勾选并标灰（不可下载）。
function renderUploaderRow(app, paths) {
  const row = document.createElement('div');
  row.className = 'uploader-row';
  const downloadable = uploaderAppDownloadable(app);
  const checked = downloadable && uploaderChecked.has(app.product_id);
  let countText = '';
  if (uploaderAsset === 'logo') countText = app.logo_confirmed ? '1 套' : '';
  else if (uploaderAsset === 'all') {
    const total = (app.store_confirmed ? (Number(app.count) || 0) : 0) + (app.logo_confirmed ? 1 : 0);
    countText = total ? `${total} 套` : '';
  } else if (typeof app.count === 'number' && app.store_confirmed) countText = `${app.count} 张`;
  const badge = reviewBadgeHtml(app.review);
  const logoBadge = logoBadgeHtml(app);
  // logo 筛选下未确认 Logo 的 App 提示原因
  const naHint = (!downloadable && uploaderAsset === 'logo')
    ? '<span class="uploader-na-hint">（无已确认 Logo）</span>' : '';
  const pathsHtml = (paths && paths.length)
    ? `<div class="uploader-paths">${paths.map((p) => escapeHtml(p)).join('<br>')}</div>`
    : '';
  row.innerHTML = `
    <label class="uploader-check-label">
      <input type="checkbox" class="uploader-check" ${checked ? 'checked' : ''} ${downloadable ? '' : 'disabled'} />
      <span class="uploader-app-name">${escapeHtml(projectDisplayName(app.name || app.product_id, app.package_name))}</span>
      <span class="uploader-app-count">${countText}</span>
      ${badge}
      ${logoBadge}
      ${naHint}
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
  row.classList.toggle('disabled', !downloadable);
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
  // 剪枝：已不在列表里的勾选项移除。记录 App 映射供资产筛选判断。
  const liveIds = new Set();
  uploaderAppsById = new Map();
  groups.forEach((g) => (g.apps || []).forEach((a) => {
    if (a && a.product_id) { liveIds.add(a.product_id); uploaderAppsById.set(a.product_id, a); }
  }));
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
  // 记录命中 App 映射供资产筛选判断（检索态与完整列表共用一份）。
  uploaderAppsById = new Map();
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
      package_name: res.package_name,
      count: (res.paths || []).length,
      logo_confirmed: res.logo_confirmed,
      logo_variant: res.logo_variant,
      assets: res.assets,
    };
    uploaderAppsById.set(app.product_id, app);
    wrap.appendChild(renderUploaderRow(app, res.paths || []));
  });
  listEl.appendChild(wrap);
  updateUploaderDownloadBtn();
}

// 批量下载：收集勾选的 product_id，POST /api/uploader/download，用 blob 触发浏览器下载 zip。
// 按当前资产筛选（uploaderAsset）打包：logo 模式下过滤掉未确认 Logo 的勾选项，
// 避免把未确认 / 部分失败的 Logo 塞进包（后端也会兜底跳过）。
async function downloadUploaderSelected() {
  const btn = $('#uploader-download-btn');
  let ids = [...uploaderChecked];
  ids = ids.filter((id) => uploaderAppDownloadable(uploaderAppsById.get(id)));
  if (!ids.length) {
    await showAlert(uploaderAsset === 'logo'
      ? '勾选项中没有已确认 Logo 的 App。'
      : '请先勾选至少一个 App。');
    return;
  }
  const prevText = btn ? btn.textContent : '';
  if (btn) { btn.disabled = true; btn.textContent = '打包中…'; }
  try {
    const r = await fetch('/api/uploader/download', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ product_ids: ids, assets: uploaderAsset }),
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

  // 资产筛选（商店图 / Logo / 全部）：切换后重渲当前列表（禁用不可下载行）+ 更新按钮标签。
  document.querySelectorAll('.asset-filter-btn').forEach((b) => {
    b.addEventListener('click', () => {
      const asset = b.dataset.asset;
      if (!asset || asset === uploaderAsset) return;
      uploaderAsset = asset;
      document.querySelectorAll('.asset-filter-btn').forEach((x) => {
        x.classList.toggle('active', x.dataset.asset === asset);
      });
      // 重渲当前视图（检索态重跑检索，否则重拉完整分组）。
      if (searchInput && searchInput.value.trim()) searchUploader();
      else loadUploader();
    });
  });
}

function initTabs() {
  const tabGen = $('#tab-generator');
  const tabUp = $('#tab-uploader');
  const tabLogo = $('#tab-logo');
  const tabTasks = $('#tab-tasks');
  const tabReviewStats = $('#tab-review-stats');
  const tabUsageStats = $('#tab-usage-stats');
  const panelGen = $('#panel-generator');
  const panelUp = $('#panel-uploader');
  const panelLogo = $('#panel-logo');
  const panelTasks = $('#panel-tasks');
  const panelReviewStats = $('#panel-review-stats');
  const panelUsageStats = $('#panel-usage-stats');
  if (!tabGen || !tabUp || !panelGen || !panelUp) return;

  function activate(which) {
    panelGen.classList.toggle('hidden', which !== 'generator');
    panelUp.classList.toggle('hidden', which !== 'uploader');
    if (panelLogo) panelLogo.classList.toggle('hidden', which !== 'logo');
    if (panelTasks) panelTasks.classList.toggle('hidden', which !== 'tasks');
    if (panelReviewStats) panelReviewStats.classList.toggle('hidden', which !== 'review-stats');
    if (panelUsageStats) panelUsageStats.classList.toggle('hidden', which !== 'usage-stats');
    tabGen.classList.toggle('active', which === 'generator');
    tabUp.classList.toggle('active', which === 'uploader');
    if (tabLogo) tabLogo.classList.toggle('active', which === 'logo');
    if (tabTasks) tabTasks.classList.toggle('active', which === 'tasks');
    if (tabReviewStats) tabReviewStats.classList.toggle('active', which === 'review-stats');
    if (tabUsageStats) tabUsageStats.classList.toggle('active', which === 'usage-stats');
    if (which === 'uploader') loadUploader();
    if (which === 'logo') loadLogoProjects();
    if (which === 'tasks') refreshTasks();  // 切到任务 Tab 立即刷一次列表
    if (which === 'review-stats' && window.ReviewStats && typeof window.ReviewStats.onShow === 'function') {
      window.ReviewStats.onShow();
    }
    if (which === 'usage-stats' && window.UsageStats && typeof window.UsageStats.onShow === 'function') {
      window.UsageStats.onShow();
    }
  }

  tabGen.addEventListener('click', () => activate('generator'));
  tabUp.addEventListener('click', () => activate('uploader'));
  if (tabLogo) tabLogo.addEventListener('click', () => activate('logo'));
  if (tabTasks) tabTasks.addEventListener('click', () => activate('tasks'));
  if (tabReviewStats) tabReviewStats.addEventListener('click', () => activate('review-stats'));
  if (tabUsageStats) tabUsageStats.addEventListener('click', () => activate('usage-stats'));

  // 暴露给模块级：toast「去任务页」按钮等外部调用方切 Tab 用。
  activateTab = activate;
}

// initTabs 内 activate 的模块级句柄（初始为空，initTabs 执行后赋值）。
// 供 showTaskToast 的「去任务页」按钮复用，避免重复实现切 Tab 逻辑。
let activateTab = null;

// 项目栏收起 / 展开：切 .layout 的 sidebar-collapsed 类，展开按钮随之显隐。
// 收起状态存 localStorage，刷新后保持。
const SIDEBAR_COLLAPSED_KEY = 'sidebarCollapsed';
function initSidebarToggle() {
  const layout = document.querySelector('#panel-generator .layout');
  const collapseBtn = $('#sidebar-collapse');
  const expandBtn = $('#sidebar-expand');
  if (!layout || !collapseBtn || !expandBtn) return;
  function setCollapsed(on) {
    layout.classList.toggle('sidebar-collapsed', on);
    expandBtn.classList.toggle('hidden', !on);
    try { localStorage.setItem(SIDEBAR_COLLAPSED_KEY, on ? '1' : '0'); } catch (e) {}
  }
  collapseBtn.addEventListener('click', () => setCollapsed(true));
  expandBtn.addEventListener('click', () => setCollapsed(false));
  // 恢复上次的收起状态
  let saved = '0';
  try { saved = localStorage.getItem(SIDEBAR_COLLAPSED_KEY) || '0'; } catch (e) {}
  if (saved === '1') setCollapsed(true);
}

// 顶部"更多工具"下拉菜单：点按钮展开/收起，点面板外或按 Esc 收起。
function initToolsMenu() {
  const menu = $('#tools-menu');
  const btn = $('#tools-menu-btn');
  const panel = $('#tools-menu-panel');
  if (!menu || !btn || !panel) return;
  function setOpen(on) {
    panel.classList.toggle('hidden', !on);
    btn.setAttribute('aria-expanded', on ? 'true' : 'false');
  }
  btn.addEventListener('click', (e) => {
    e.stopPropagation();
    setOpen(panel.classList.contains('hidden'));
  });
  document.addEventListener('click', (e) => {
    if (!menu.contains(e.target)) setOpen(false);
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') setOpen(false);
  });
}

// ---------- 初始化 ----------
initTabs();
initSidebarToggle();
initToolsMenu();
initUploader();
initLogo();
initConfirmSelectionBtn();
initRegenFallbackBtn();
initSlots();
loadLayouts();
loadTextStyles();
loadFonts();
loadModelSpecs();
loadFrameStyles();
loadTitleStyles();
loadModelBackends();
loadGrades();
loadBgPrompts();
initBgPromptInfer();
loadProjects();
initBatch();
syncBgSourceUI();
initCollageGenerationMode();
