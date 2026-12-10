// App 商店图批量生成 —— 前端（上传项目 + 示例素材）
const products = window.PRODUCTS || [];
const allModels = window.MODELS || [];
let mode = 'upload';
let currentProjectId = null;
let uploadProject = null;
let exampleProduct = null;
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
  return mode === 'upload' ? uploadProject : exampleProduct;
}

function screenshotUrl(absPath) {
  return `/screenshot?path=${encodeURIComponent(absPath)}`;
}

function uploadSrcUrl(pid, fname) {
  return `/upload_src/${encodeURIComponent(pid)}/${encodeURIComponent(fname)}`;
}

/** 顶部「模型」下拉框当前选项（生成 / 重试均以此为准，不用卡片上历史模型） */
function selectedColorFamily() {
  const panel = mode === 'upload' ? 'upload' : 'example';
  const el = document.querySelector(`.color-family-select[data-panel="${panel}"]`);
  return el?.value || 'auto';
}

function selectedLayout() {
  const panel = mode === 'upload' ? 'upload' : 'example';
  const el = document.querySelector(`.layout-select[data-panel="${panel}"]`);
  return el?.value || '';
}

function selectedTextStyle() {
  const panel = mode === 'upload' ? 'upload' : 'example';
  const el = document.querySelector(`.text-style-select[data-panel="${panel}"]`);
  return el?.value || '';
}

function selectedModelSpec() {
  const panel = mode === 'upload' ? 'upload' : 'example';
  const el = document.querySelector(`.model-spec-select[data-panel="${panel}"]`);
  return el?.value || '';
}

function selectedModelBackend() {
  const panel = mode === 'upload' ? 'upload' : 'example';
  const el = document.querySelector(`.model-backend-select[data-panel="${panel}"]`);
  return el?.value || '';
}

function selectedBgSource() {
  const panel = mode === 'upload' ? 'upload' : 'example';
  const el = document.querySelector(`.bg-source-select[data-panel="${panel}"]`);
  return el?.value || 'ai';
}

function selectedBgPrompt() {
  const panel = mode === 'upload' ? 'upload' : 'example';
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
    items = [{ id: 'neon_pill', label: '默认霓虹胶囊' }];
  }
  window._TEXT_STYLES = items;  // 供结果卡 recompose 下拉同步取用
  document.querySelectorAll('.text-style-select').forEach((sel) => {
    sel.innerHTML = items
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

/** 拉取背景 prompt 池，填充两个面板的下拉框。第一项为默认（纯净渐变）。 */
async function loadBgPrompts() {
  let items = [];
  try {
    const r = await fetch('/api/bg_prompts');
    const data = await r.json();
    items = data.bg_prompts || [];
  } catch {
    items = [{ id: 'clean_gradient', label: '纯净渐变（默认）' }];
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

// ---------- Tab 切换 ----------
document.querySelectorAll('.tab').forEach((tab) => {
  tab.addEventListener('click', () => {
    const t = tab.dataset.tab;
    document.querySelectorAll('.tab').forEach((x) => x.classList.remove('active'));
    tab.classList.add('active');
    mode = t;
    $('#side-upload').classList.toggle('hidden', t !== 'upload');
    $('#side-examples').classList.toggle('hidden', t !== 'examples');
    $('#upload-panel').classList.toggle('hidden', t !== 'upload');
    $('#examples-panel').classList.toggle('hidden', t !== 'examples');
    if (t === 'upload') {
      $('#ex-empty').classList.toggle('hidden', true);
    }
    if (t === 'examples') {
      $('#ex-empty').classList.toggle('hidden', !!exampleProduct);
      $('#ex-detail').classList.toggle('hidden', !exampleProduct);
    }
    currentFailures = [];
    $('#compare-wrap')?.classList.add('hidden');
    const cmpRes = $('#compare-results');
    if (cmpRes) cmpRes.innerHTML = '';
    syncBgSourceUI();
    loadGallery();
  });
});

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
        <label>副标题
          <select class="slot-subtitle" data-idx="${i}">
            <option value="on" selected>开</option>
            <option value="off">关</option>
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
    theme: ($('#proj-theme')?.value || '').trim(),
    titles,
  };
}

function fillUploadForm(proj) {
  $('#up-title').textContent = proj.name;
  $('#proj-name').value = proj.name;
  if ($('#proj-theme')) $('#proj-theme').value = proj.theme || '';
  currentProjectId = proj.id;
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
    setSel('slot-subtitle', ov.subtitle, 'on');
    setSel('slot-model', ov.model_spec, '');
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
  const subtitle = get('slot-subtitle');
  const modelSpec = get('slot-model');
  const ov = {};
  if (headline === 'off') ov.headline = 'off';
  if (stickers === 'off') ov.stickers = 'off';
  if (corner && corner !== 'auto') ov.corner_model = corner;
  if (replace && replace !== 'auto') ov.screen_replace = replace;
  if (subtitle === 'off') ov.subtitle = 'off';
  if (modelSpec) ov.model_spec = modelSpec;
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
  const { name, titles, theme } = collectUploadForm();
  const fd = new FormData();
  fd.append('name', name);
  fd.append('titles', JSON.stringify(titles));
  fd.append('theme', theme);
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
    const r = await fetch('/api/projects');
    const data = await r.json();
    renderProjectList(data.projects || []);
  } catch {
    // 忽略
  }
}

// 最近一次拉到的项目列表（多选模式切换时无需重新请求即可重渲染）。
let lastProjects = [];

function renderProjectList(list) {
  lastProjects = list;
  const ul = $('#project-list');
  ul.innerHTML = '';
  // 剪枝：已不存在的项目从多选集合移除。
  const ids = new Set(list.map((p) => p.id));
  batchSelected = new Set([...batchSelected].filter((id) => ids.has(id)));

  list.forEach((p) => {
    const li = document.createElement('li');
    li.dataset.id = p.id;

    if (multiMode) {
      // 多选模式：复选框 + 项目名，点整行切换勾选，不打开编辑。
      li.className = 'product-item multi' + (batchSelected.has(p.id) ? ' checked' : '');
      li.innerHTML = `
        <input type="checkbox" class="batch-check" ${batchSelected.has(p.id) ? 'checked' : ''} />
        <div class="product-info">
          <div class="product-name">${escapeHtml(p.name)}</div>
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
      ul.appendChild(li);
      return;
    }

    // 普通模式：点开编辑 + 删除按钮。
    li.className = 'product-item' + (p.id === currentProjectId ? ' active' : '');
    li.innerHTML = `
      <div class="product-info">
        <div class="product-name">${escapeHtml(p.name)}</div>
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
    ul.appendChild(li);
  });
}

async function selectProject(pid, fetchDetail = true) {
  currentProjectId = pid;
  currentFailures = []; // 切换项目时清掉上一个项目遗留的失败卡
  document.querySelectorAll('#project-list .product-item').forEach((x) => {
    x.classList.toggle('active', x.dataset.id === pid);
  });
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
  // 确保处于上传模式并显示上传表单（新建可能在任意状态下被点击）
  mode = 'upload';
  $('#side-upload').classList.remove('hidden');
  $('#side-examples').classList.add('hidden');
  $('#upload-panel').classList.remove('hidden');
  $('#examples-panel').classList.add('hidden');
  document.querySelectorAll('.tab').forEach((t) => {
    t.classList.toggle('active', t.dataset.tab === 'upload');
  });

  currentProjectId = null;
  uploadProject = null;
  $('#up-title').textContent = '新建项目';
  $('#proj-name').value = '';
  if ($('#proj-theme')) $('#proj-theme').value = '';
  initSlots();
  document.querySelectorAll('#project-list .product-item').forEach((x) => x.classList.remove('active'));
  $('#results').innerHTML = '';
  $('#results-head').style.display = 'none';
  $('#progress-wrap').classList.add('hidden');

  // 给出明确反馈：滚动到表单并聚焦项目名称
  $('#upload-panel').scrollIntoView({ behavior: 'smooth', block: 'start' });
  $('#proj-name').focus();
});

// ---------- 示例素材 ----------
document.querySelectorAll('#side-examples .product-item').forEach((el) => {
  el.addEventListener('click', () => {
    document.querySelectorAll('#side-examples .product-item').forEach((x) => x.classList.remove('active'));
    el.classList.add('active');
    const id = el.dataset.id;
    exampleProduct = products.find((p) => p.id === id);
    currentFailures = []; // 切换产品时清掉上一个产品遗留的失败卡
    $('#compare-wrap')?.classList.add('hidden');
    const cmpRes = $('#compare-results');
    if (cmpRes) cmpRes.innerHTML = '';
    renderExampleDetail();
    loadGallery();
  });
});

function renderExampleDetail() {
  if (!exampleProduct) return;
  $('#ex-empty').classList.add('hidden');
  $('#ex-detail').classList.remove('hidden');
  $('#ex-detail-title').textContent = exampleProduct.name.split('--')[0].trim();

  const pagesEl = $('#ex-pages');
  pagesEl.innerHTML = '';
  exampleProduct.pages.forEach((pg) => {
    const card = document.createElement('div');
    card.className = 'page-card';
    const thumb = pg.screenshot
      ? `<img class="thumb" src="${screenshotUrl(pg.screenshot)}" data-full="${screenshotUrl(pg.screenshot)}" />`
      : `<div class="thumb"></div>`;
    card.innerHTML = `
      ${thumb}
      <div class="pc-body">
        <div class="pc-idx">图 ${pg.index} · ${pg.index <= 3 ? '女性' : '男性'}</div>
        <div class="pc-title">${escapeHtml(pg.title)}</div>
        <div class="pc-page">${escapeHtml(pg.page)}</div>
      </div>`;
    pagesEl.appendChild(card);
  });

  $('#results').innerHTML = '';
  $('#progress-wrap').classList.add('hidden');
  bindLightbox();
}

function escapeHtml(s) {
  return String(s || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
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
async function loadGallery() {
  const prod = activeProduct();
  const pid = prod?.id || currentProjectId;
  if (!pid) {
    $('#results').innerHTML = '';
    $('#results-head').style.display = 'none';
    return;
  }
  try {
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
    renderResults(mergeFailures(items, Object.values(failureBySlot)));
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
    if (!(await showConfirm('将用 AI 给本行 4 张重新生成同一张背景（耗时较长），确定？'))) return;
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
  const bar = document.createElement('div');
  bar.className = 'recompose-bar';
  bar.dataset.rel = res.rel_path;
  bar.dataset.pid = res.product_id || activeProduct()?.id || currentProjectId || '';
  // 模特三态：meta.show_model 缺省回退 force_corner_overlay；下拉默认项为「默认」(空)。
  // 背景相关项（背景描述/背景源/上传背景）已移到行头按钮，这里不再提供。
  bar.innerHTML = `
    <span class="recompose-tag" title="改这些项免 AI、即时重合成">⚡ 即时调整</span>
    <select class="rc-layout" title="布局">${optList(window._LAYOUTS, m.layout_id)}</select>
    <select class="rc-text-style" title="文字样式">${optList(window._TEXT_STYLES, m.text_style_id)}</select>
    <select class="rc-model-spec" title="模特摆位">${modelSpecOpts}</select>
    <select class="rc-subtitle" title="副标题">
      <option value="">副标题(默认)</option>
      <option value="on"${m.show_subtitle === true ? ' selected' : ''}>有副标题</option>
      <option value="off"${m.show_subtitle === false ? ' selected' : ''}>无副标题</option>
    </select>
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
  card.classList.add('recomposing');
  try {
    const r = await fetch('/api/recompose', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        product_id: pid,
        rel_path: rel,
        layout: get('.rc-layout'),
        text_style: get('.rc-text-style'),
        model_spec: modelSpec,
        subtitle: get('.rc-subtitle'),  // ''|on|off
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
  let info;
  try {
    const r = await fetch(`/api/recompose/model_box?product_id=${encodeURIComponent(pid)}&rel_path=${encodeURIComponent(rel)}`);
    info = await safeJson(r);
    if (!r.ok || info.error) throw new Error(info.detail || info.error || '读取失败');
  } catch (err) {
    await showAlert('打开模特编辑器失败: ' + err.message);
    return;
  }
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

  overlay.querySelector('.me-save').onclick = async () => {
    document.removeEventListener('mousemove', onMove);
    document.removeEventListener('mouseup', onUp);
    window.removeEventListener('resize', applyBox);
    card.classList.add('recomposing');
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

function createResultCard(res) {
  const card = document.createElement('div');
  const pid = activeProduct()?.id || currentProjectId || '';

  if (res.ok) {
    // 原位替换（recompose / bg_regen 重生背景）后 rel_path 不变，浏览器会命中缓存
    // 返回旧图。用 mtime 做 cache-buster：文件变了 mtime 才变 → 强制刷新且不浪费缓存。
    // 新生成图无 mtime 时回退 Date.now()（文件名含唯一 batch 戳，本就不会撞缓存）。
    const url = `/outputs/${res.rel_path}?t=${res.mtime || Date.now()}`;
    const ms = modelShort(res.model);
    const meta = `图${res.page_index ?? '-'} · 方案${res.variant ?? '-'}${ms ? ' · ' + ms : ''}`;
    card.className = 'result-card';
    card.innerHTML = `
      <button class="del-btn" title="删除" data-rel="${res.rel_path}">&times;</button>
      <img src="${url}" data-full="${url}" alt="" />
      <div class="rc-body">
        <span class="rc-meta">${meta}</span>
        <div class="rc-actions">
          <button class="retry-btn" type="button" title="重试（使用顶部当前所选模型）"
            data-rel="${res.rel_path}"
            data-page="${res.page_index ?? ''}"
            data-variant="${res.variant ?? ''}"
            data-batch="${res.batch ?? ''}">重试</button>
          <button class="model-edit-btn" type="button" title="拖拽移动/缩放模特">🎯 调整模特</button>
          <a class="dl" href="${url}" download>下载</a>
        </div>
      </div>`;
    attachRecomposeBar(card, res);
    const meBtn = card.querySelector('.model-edit-btn');
    if (meBtn) {
      meBtn.addEventListener('click', () =>
        openModelEditor(res.rel_path, pid, card));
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

    const pageCount = mode === 'upload'
      ? (uploadProject?.pages?.length || 4)
      : (exampleProduct?.pages?.length || 0);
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
        model_spec: selectedModelSpec(),
        model_backend: selectedModelBackend(),
        bg_prompt: selectedBgPrompt(),
        background_source: selectedBgSource(),
        page_overrides: mode === 'upload' ? collectPageOverrides() : {},
      }),
    });
    const data = await resp.json();
    if (data.error) throw new Error(data.error);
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

$('#ex-gen-btn').addEventListener('click', () => {
  startGenerate(parseInt($('#ex-variants').value, 10), $('#ex-gen-btn'));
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
$('#ex-compare-btn')?.addEventListener('click', () => startCompare($('#ex-compare-btn')));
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
  if (mode === 'upload') {
    return document.querySelectorAll('#slots .slot-thumb img').length > 0;
  }
  if (mode === 'examples') {
    return document.querySelectorAll('#ex-pages .thumb[src]').length > 0;
  }
  return false;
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
      let url = null;
      if (mode === 'upload' && pg.file) {
        url = uploadSrcUrl(pid, pg.file);
      } else if (pg.screenshot) {
        url = screenshotUrl(pg.screenshot);
      }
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

function renderResults(results) {
  const el = $('#results');
  el.innerHTML = '';
  const sourceRow = buildSourceRow();
  if (sourceRow) el.appendChild(sourceRow);

  if (!hasSavedImages(results)) {
    $('#results-head').style.display = sourceRow ? 'flex' : 'none';
    if (sourceRow) bindLightbox();
    return;
  }
  $('#results-head').style.display = 'flex';

  const rows = buildResultRows(results);
  rows.forEach((row) => {
    const rowEl = document.createElement('div');
    rowEl.className = 'result-row';

    // 创建行头部
    const headerEl = document.createElement('div');
    headerEl.className = 'result-row-header';

    const infoEl = document.createElement('div');
    infoEl.className = 'result-row-info';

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

    const downloadBtn = document.createElement('button');
    downloadBtn.className = 'ghost-btn small';
    downloadBtn.textContent = '⬇ 打包下载';
    downloadBtn.onclick = () => {
      const prod = activeProduct();
      const pid = prod?.id || currentProjectId;
      if (!pid) return;
      window.location.href = `/api/download_zip?product_id=${encodeURIComponent(pid)}&batch_stamp=${encodeURIComponent(row.batch)}`;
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
          body: JSON.stringify({ product_id: pid, batch_stamp: row.batch }),
        });
        const data = await r.json();
        if (data.error) throw new Error(data.error);
        currentFailures = currentFailures.filter(f => (f.batch || f.batch_stamp) !== row.batch);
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
      if (cell) {
        grid.appendChild(createResultCard(cell));
      } else {
        grid.appendChild(createEmptySlot(pageIndex, row.variant, row.batch));
      }
    });

    rowEl.appendChild(grid);
    el.appendChild(rowEl);
  });

  bindDelete();
  bindRetry();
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
  const meta = card.querySelector('.rc-meta');
  if (meta) {
    const ms = modelShort(res.model);
    meta.textContent = `图${res.page_index ?? '-'} · 方案${res.variant ?? '-'}${ms ? ` · ${ms}` : ''}`;
  }
}

function bindRetry() {
  document.querySelectorAll('.retry-btn').forEach((btn) => {
    btn.onclick = async (e) => {
      e.stopPropagation();
      const card = btn.closest('.result-card');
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
            model_spec: selectedModelSpec(),
            model_backend: selectedModelBackend(),
            bg_prompt: selectedBgPrompt(),
            background_source: selectedBgSource(),
            batch_stamp: btn.dataset.batch || '',
            // 仅发该页 override（重试时只与原图同参），键为字符串页号。
            page_overrides: { [String(pageIndex)]: collectPageOverride(pageIndex) },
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
    };
  });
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

  // 根据 clicked 元素定位它所处的最近逻辑容器（示例图、生成图、或者模型对比组等），避免混淆
  const container = img.closest('.results-row-grid') || 
                    img.closest('#results') || 
                    img.closest('#ex-pages') || 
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
let batchPollTimer = null;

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

  // 批量状态条收起
  $('#batch-status-close')?.addEventListener('click', () => {
    $('#batch-status')?.classList.add('hidden');
  });

  // 刷新页面后若有未完成的批量任务，恢复轮询
  resumeBatchJob();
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

const BATCH_JOB_KEY = 'batchJobId';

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
      }),
    });
    const data = await safeJson(r);
    if (!r.ok || data.error) throw new Error(data.error || '批量生成失败');
    // 记下 job id：刷新/重开页面后可恢复轮询，看是否仍在生成。
    try { localStorage.setItem(BATCH_JOB_KEY, data.batch_job_id); } catch {}
    pollBatch(data.batch_job_id);
  } catch (e) {
    await showAlert('批量生成失败: ' + e.message);
  } finally {
    btn.textContent = orig;
    updateBatchGenerateBtn();
  }
}

/** 显示批量状态条并开始轮询。resuming=true 表示页面恢复时的静默续轮询。 */
function pollBatch(batchId, resuming = false) {
  const status = $('#batch-status');
  if (status) status.classList.remove('hidden');
  if (!resuming) renderBatchStatus({ status: 'queued' }, '正在提交批量任务…');

  if (batchPollTimer) clearInterval(batchPollTimer);
  batchPollTimer = setInterval(async () => {
    try {
      const r = await fetch(`/api/batch_job/${batchId}`);
      if (r.status === 404) {
        // job 已不存在（服务重启/被清理）：停止并清掉本地记录。
        clearInterval(batchPollTimer);
        batchPollTimer = null;
        try { localStorage.removeItem(BATCH_JOB_KEY); } catch {}
        if (status) status.classList.add('hidden');
        return;
      }
      const job = await safeJson(r);
      if (job.error && !job.status) throw new Error(job.error);
      renderBatchStatus(job);

      if (job.status === 'done' || job.status === 'error') {
        clearInterval(batchPollTimer);
        batchPollTimer = null;
        try { localStorage.removeItem(BATCH_JOB_KEY); } catch {}
        renderBatchStatus(job, null, true);
        loadProjects();
      }
    } catch (e) {
      clearInterval(batchPollTimer);
      batchPollTimer = null;
      renderBatchStatus({ status: 'error', error: e.message }, null, true);
    }
  }, 2000);
}

/** 页面加载时若本地有未完成的 batch job，恢复轮询。 */
function resumeBatchJob() {
  let id = null;
  try { id = localStorage.getItem(BATCH_JOB_KEY); } catch {}
  if (id) pollBatch(id, true);
}

/**
 * 渲染批量状态条：只显示「在跑什么 / 进度到哪 / 各项目状态」，不展示结果图。
 * overrideMsg 用于提交瞬间的占位文案；finished 标记终态显示汇总。
 */
function renderBatchStatus(job, overrideMsg = null, finished = false) {
  const title = $('#batch-status-title');
  const body = $('#batch-status-body');
  if (!body) return;

  const running = job.status === 'running' || job.status === 'queued';
  if (title) {
    title.textContent = running ? '⏳ 正在批量生成' : (job.status === 'error' ? '批量生成出错' : '批量生成完成');
  }

  if (overrideMsg) {
    body.innerHTML = `<div class="batch-status-line">${escapeHtml(overrideMsg)}</div>`;
    return;
  }

  const totalP = Number(job.total_projects) || 0;
  const doneP = Number(job.done_projects) || 0;
  const totalI = Number(job.total_images) || 0;
  const doneI = Number(job.done_images) || 0;

  let line = `项目 ${doneP}/${totalP}`;
  const cur = job.current_project;
  if (cur) {
    line += ` · 当前「${escapeHtml(cur.name)}」图 ${Number(cur.done) || 0}/${Number(cur.total) || 0}`;
  }
  const bar = `<progress max="${totalI || 1}" value="${doneI}"></progress> <span class="batch-status-count">${doneI}/${totalI} 张</span>`;

  // 每项目状态列表（仅状态，无结果图）
  const per = job.per_project || {};
  const icon = (s) => (s === 'done' ? '✓' : s === 'error' ? '✗' : '⏳');
  const rows = Object.entries(per).map(([pid, p]) => {
    const cls = p.status === 'error' ? 'err' : (p.status === 'done' ? 'ok' : 'run');
    const detail = p.status === 'error'
      ? '失败'
      : `${Number(p.ok_count) || 0} 成${(p.fail_count ? ` / ${p.fail_count} 败` : '')}`;
    return `<li class="batch-proj ${cls}"><span>${icon(p.status)} ${escapeHtml(p.name || pid)}</span><span class="batch-proj-detail">${detail}</span></li>`;
  }).join('');

  let tail = '';
  if (finished) {
    const failed = Object.values(per).filter(
      (p) => p.status === 'error' || (p.fail_count || 0) > 0
    ).length;
    if (job.status === 'error') {
      tail = `<div class="batch-status-done err">批量任务出错：${escapeHtml(job.error || '未知')}</div>`;
    } else {
      tail = `<div class="batch-status-done">完成：${doneP}/${totalP} 个项目`
           + (failed ? `，其中 ${failed} 个有失败。` : '。')
           + `</div>`;
    }
  }

  body.innerHTML =
    `<div class="batch-status-line">${line}</div>` +
    `<div class="batch-status-bar">${bar}</div>` +
    (rows ? `<ul class="batch-proj-list">${rows}</ul>` : '') +
    tail;
}

// ---------- 初始化 ----------
initSlots();
loadLayouts();
loadTextStyles();
loadModelSpecs();
loadModelBackends();
loadBgPrompts();
initBgPromptInfer();
loadProjects();
initBatch();
syncBgSourceUI();

// 默认打开「示例素材」并选中第一个示例产品
(function openFirstExampleByDefault() {
  const examplesTab = document.querySelector('.tab[data-tab="examples"]');
  if (examplesTab) examplesTab.click();
  const firstExample = document.querySelector('#side-examples .product-item');
  if (firstExample) firstExample.click();
})();
