/* ═══════════════════════════════════════════════════════
   模板设计台 · 前端逻辑
   ═══════════════════════════════════════════════════════ */

const state = {
  drafts: [],
  currentDraft: null,
  currentPage: 0,
  generating: false,
  analyzing: false,
  analyzingDraftId: null,
  splitCount: 5,
  conflictVersion: null,
  /* pageRuntime[index] = { status: 'running'|'done'|'error', url, error, taskId } */
  pageRuntime: {},
};

const STORE_W = 1290, STORE_H = 2796;
const TITLE_W = 1290, TITLE_H = 543;

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

const dom = {
  draftList:       $('#draft-list'),
  workspace:       $('#workspace'),
  workspaceEmpty:  $('#workspace-empty'),
  stepIndicator:   $('#step-indicator'),
  splitStage:      $('#split-stage'),
  analyzeStage:    $('#analyze-stage'),
  configStage:     $('#config-stage'),
  pageSelector:    $('#page-selector'),
  opPanel:         $('#op-panel'),
  resultPanel:     $('#result-panel'),
  actionBar:       $('#action-bar'),
  toast:           $('#toast'),
};

/* ── API ── */
async function api(url, opts = {}) {
  const resp = await fetch(url, opts);
  const ct = resp.headers.get('content-type') || '';
  const body = ct.includes('json') ? await resp.json() : await resp.text();
  if (!resp.ok) {
    const err = new Error(typeof body === 'object' ? (body.error || JSON.stringify(body)) : body);
    err.status = resp.status;
    err.body = body;
    throw err;
  }
  return body;
}
function apiJson(url, data, method = 'POST') {
  return api(url, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
}
function apiForm(url, fd, method = 'POST') {
  return api(url, { method, body: fd });
}

/* ── Toast ── */
let toastTimer = null;
function toast(msg, type = 'err') {
  dom.toast.textContent = msg;
  dom.toast.className = 'toast show ' + type;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { dom.toast.className = 'toast'; }, 3200);
}

/* ── 分析提示词配置 ── */
$('#btn-analysis-config')?.addEventListener('click', async () => {
  try {
    const cfg = await api('/api/designer/analysis-config');
    $('#ac-model').value = cfg.model || '';
    $('#ac-system-prompt').value = cfg.system_prompt || '';
  } catch (e) {
    toast('加载分析配置失败：' + e.message);
    return;
  }
  showModal('modal-analysis-config');
});

$('#modal-ac-cancel')?.addEventListener('click', () => hideModal('modal-analysis-config'));
$('#modal-ac-save')?.addEventListener('click', async () => {
  const model = $('#ac-model').value.trim();
  const systemPrompt = $('#ac-system-prompt').value;
  try {
    await apiJson('/api/designer/analysis-config', { model, system_prompt: systemPrompt }, 'PUT');
    toast('分析配置已保存', 'ok');
    hideModal('modal-analysis-config');
  } catch (e) {
    toast('保存配置失败：' + e.message);
  }
});

/* ── Helpers ── */
function assetUrl(draftId, filename) {
  return `/api/designer/assets/${encodeURIComponent(draftId)}/${encodeURIComponent(filename)}`;
}

let dirty = false;
function markDirty() { dirty = true; }
function clearDirty() { dirty = false; }
window.addEventListener('beforeunload', (e) => { if (dirty) e.preventDefault(); });

function esc(s) {
  const d = document.createElement('div');
  d.textContent = s;
  return d.innerHTML;
}
function setHidden(el, hidden) {
  if (hidden) el.setAttribute('hidden', '');
  else el.removeAttribute('hidden');
}

const STATUS_ICONS  = { created:'○', uploaded:'📂', split:'✂️', analyzing:'⏳', analyzed:'✅', published:'📦' };
const STATUS_LABELS = { created:'已创建', uploaded:'已上传', split:'已切分', analyzing:'分析中', analyzed:'已分析', published:'已发布' };

/* ═══════════════════════════════════════
   草稿列表
   ═══════════════════════════════════════ */
let archiveListOpen = false;

function isArchived(d) {
  if (d.archived === true) return true;
  if (d.archived === false) return false;
  return d.status === 'published';
}

function compareDraftByName(a, b) {
  const left = a.name || '未命名';
  const right = b.name || '未命名';
  return left.localeCompare(right, 'zh-CN', { numeric: true, sensitivity: 'base' });
}

async function loadDrafts() {
  try {
    state.drafts = await api('/api/designer/drafts');
    renderDraftList();
  } catch (e) { toast('加载草稿列表失败: ' + e.message); }
}

function draftItemHtml(d, activeId) {
  const archived = isArchived(d);
  const archiveLabel = archived ? '取出' : '归档';
  const name = esc(d.name || '未命名');
  return `
    <div class="draft-item ${d.id === activeId ? 'active' : ''}" data-draft-id="${d.id}">
      <div class="draft-name">${name}</div>
      <div class="draft-meta">
        <span class="status-badge ${d.status}">${STATUS_LABELS[d.status] || d.status}</span>
        <span>${d.page_count || 0}页</span>
      </div>
      <div class="draft-actions">
        <button class="draft-archive" data-archive-id="${d.id}" data-archive-next="${archived ? '0' : '1'}"
                title="${archiveLabel}" aria-label="${archiveLabel} ${name}" type="button">${archived ? '↑' : '↓'}</button>
        <button class="draft-rename" data-rename-id="${d.id}" title="修改名称"
                aria-label="修改草稿名称 ${name}" type="button">✎</button>
        <button class="draft-delete" data-delete-id="${d.id}" title="删除草稿"
                aria-label="删除草稿 ${name}" type="button">✕</button>
      </div>
    </div>`;
}

function renderDraftList() {
  const list = dom.draftList;
  if (!state.drafts.length) {
    list.innerHTML = '<div class="sidebar-empty">暂无草稿，点击上方「新建」开始</div>';
    return;
  }
  const activeId = state.currentDraft?.id;
  const visible = state.drafts.filter((d) => !isArchived(d));
  const archived = state.drafts.filter((d) => isArchived(d)).sort(compareDraftByName);
  let html = visible.map((d) => draftItemHtml(d, activeId)).join('');
  if (!visible.length) {
    html += '<div class="sidebar-empty sidebar-empty-compact">草稿都在归档里</div>';
  }
  if (archived.length) {
    const open = archiveListOpen;
    html += `<button class="draft-group-toggle" type="button" data-toggle-archive aria-expanded="${open ? 'true' : 'false'}">
      <span class="draft-group-chevron" aria-hidden="true">${open ? '▾' : '▸'}</span>
      归档 · ${archived.length}
    </button>`;
    if (open) html += archived.map((d) => draftItemHtml(d, activeId)).join('');
  }
  list.innerHTML = html;
}

function beginRename(id) {
  const item = dom.draftList.querySelector(`[data-draft-id="${id}"]`);
  if (!item || item.classList.contains('renaming')) return;
  const summary = state.drafts.find((d) => d.id === id);
  const original = (summary?.name || '').trim();
  const nameEl = item.querySelector('.draft-name');
  if (!nameEl) return;

  item.classList.add('renaming');
  const input = document.createElement('input');
  input.type = 'text';
  input.className = 'draft-name-input';
  input.value = original;
  input.setAttribute('aria-label', '草稿名称');
  input.autocomplete = 'off';
  nameEl.textContent = '';
  nameEl.appendChild(input);

  let settled = false;
  let pointerTarget = null;
  const onPointerDown = (e) => { pointerTarget = e.target; };
  document.addEventListener('pointerdown', onPointerDown, true);

  const restoreName = () => {
    item.classList.remove('renaming');
    nameEl.textContent = original || '未命名';
  };

  const finish = (commit) => {
    if (settled) return;
    settled = true;
    document.removeEventListener('pointerdown', onPointerDown, true);
    const next = input.value.trim();
    const hitDelete = Boolean(pointerTarget?.closest?.('[data-delete-id]'));
    const hitArchive = Boolean(pointerTarget?.closest?.('[data-archive-id]'));
    if (!commit || hitDelete || hitArchive || next === original) {
      restoreName();
      return;
    }
    if (!next) {
      toast('请填写草稿名称');
      restoreName();
      return;
    }
    if (summary) summary.name = next;
    item.classList.remove('renaming');
    nameEl.textContent = next;
    commitRename(id, next, original);
  };

  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      e.stopPropagation();
      finish(true);
    } else if (e.key === 'Escape') {
      e.preventDefault();
      e.stopPropagation();
      finish(false);
    }
  });
  input.addEventListener('click', (e) => e.stopPropagation());
  input.addEventListener('blur', () => finish(true));
  input.focus();
  input.select();
}

async function commitRename(id, name, previous) {
  const summary = state.drafts.find((d) => d.id === id);
  try {
    let version = state.currentDraft?.id === id ? state.currentDraft.version : null;
    if (version == null) {
      const detail = await api(`/api/designer/drafts/${id}`);
      version = detail.version;
    }
    const res = await apiJson(`/api/designer/drafts/${id}`, {
      client_version: version, name,
    }, 'PUT');
    if (state.currentDraft?.id === id) {
      state.currentDraft.name = name;
      state.currentDraft.version = res.version;
    }
    if (summary) {
      summary.name = name;
      const idx = state.drafts.indexOf(summary);
      if (idx > 0) {
        state.drafts.splice(idx, 1);
        state.drafts.unshift(summary);
      }
    }
    toast('名称已更新', 'ok');
    if (!dom.draftList.querySelector('.draft-name-input')) renderDraftList();
  } catch (err) {
    if (summary) summary.name = previous;
    const shown = dom.draftList.querySelector(`[data-draft-id="${id}"] .draft-name`);
    if (shown && !shown.querySelector('input')) shown.textContent = previous || '未命名';
    const message = err.status === 409
      ? (err.body?.message || '此草稿已被修改，请重试')
      : ('改名失败: ' + err.message);
    toast(message);
    if (!dom.draftList.querySelector('.draft-name-input')) renderDraftList();
  }
}

async function setDraftArchived(id, archived) {
  const summary = state.drafts.find((d) => d.id === id);
  const previous = summary ? summary.archived : undefined;
  if (summary) summary.archived = archived;
  if (!dom.draftList.querySelector('.draft-name-input')) renderDraftList();
  try {
    let version = state.currentDraft?.id === id ? state.currentDraft.version : null;
    if (version == null) {
      const detail = await api(`/api/designer/drafts/${id}`);
      version = detail.version;
    }
    const res = await apiJson(`/api/designer/drafts/${id}`, {
      client_version: version, archived,
    }, 'PUT');
    if (state.currentDraft?.id === id) {
      state.currentDraft.archived = archived;
      state.currentDraft.version = res.version;
    }
    toast(archived ? '已归档' : '已取出', 'ok');
  } catch (err) {
    if (summary) summary.archived = previous;
    const message = err.status === 409
      ? (err.body?.message || '此草稿已被修改，请重试')
      : ((archived ? '归档失败: ' : '取出失败: ') + err.message);
    toast(message);
    if (!dom.draftList.querySelector('.draft-name-input')) renderDraftList();
  }
}

dom.draftList.addEventListener('click', async (e) => {
  if (e.target.closest('.draft-name-input')) return;
  const toggle = e.target.closest('[data-toggle-archive]');
  if (toggle) {
    archiveListOpen = !archiveListOpen;
    renderDraftList();
    return;
  }
  const archiveBtn = e.target.closest('[data-archive-id]');
  if (archiveBtn) {
    e.stopPropagation();
    setDraftArchived(archiveBtn.dataset.archiveId, archiveBtn.dataset.archiveNext === '1');
    return;
  }
  const renameBtn = e.target.closest('[data-rename-id]');
  if (renameBtn) {
    e.stopPropagation();
    beginRename(renameBtn.dataset.renameId);
    return;
  }
  const delBtn = e.target.closest('[data-delete-id]');
  if (delBtn) {
    e.stopPropagation();
    const id = delBtn.dataset.deleteId;
    if (!confirm('确定删除此草稿？')) return;
    try {
      await api(`/api/designer/drafts/${id}`, { method: 'DELETE' });
      toast('已删除', 'ok');
      if (state.currentDraft?.id === id) { state.currentDraft = null; showStage('empty'); }
      await loadDrafts();
    } catch (err) { toast('删除失败: ' + err.message); }
    return;
  }
  const item = e.target.closest('[data-draft-id]');
  if (item) selectDraft(item.dataset.draftId);
});

async function selectDraft(id) {
  try {
    state.currentDraft = await api(`/api/designer/drafts/${id}`);
    state.currentPage = 0;
    state.pageRuntime = {};
    renderDraftList();
    enterStageByStatus();
    loadTasks(id);
  } catch (e) { toast('加载草稿详情失败: ' + e.message); }
}

function analysisDone(analysis) {
  if (!analysis || analysis.error || analysis.parse_error) return false;
  return _hasAnalysisContent(analysis);
}

function pageSpread(page) {
  return page?.spread?.id ? page.spread : null;
}

function analysisCurrent(page) {
  if (!analysisDone(page?.analysis)) return false;
  const marker = page.analysis_for;
  const group = pageSpread(page);
  if (group) return marker === group.id;
  return marker == null || marker === '';
}

function spreadMembers(draft, page) {
  const group = pageSpread(page);
  if (!group) return [page];
  return (draft?.pages || [])
    .filter((item) => item?.spread?.id === group.id)
    .sort((a, b) => (a.spread?.index || 0) - (b.spread?.index || 0));
}

function spreadAnchorPage(draft, page) {
  return spreadMembers(draft, page)[0] || page;
}

function _mirrorSpreadConfig(draft, anchor) {
  if (!draft || !anchor?.config) return;
  const shared = JSON.parse(JSON.stringify(anchor.config));
  for (const member of spreadMembers(draft, anchor)) {
    if (member !== anchor) member.config = JSON.parse(JSON.stringify(shared));
  }
}

function spreadLabel(members) {
  if (!members || members.length < 2) return '';
  const first = members[0].index + 1;
  const last = members[members.length - 1].index + 1;
  return `P${first}–P${last}`;
}

function _applyAnalyzeResponse(draft, page, res) {
  const rows = Array.isArray(res.pages) && res.pages.length ? res.pages : [{
    index: page.index,
    analysis: res.analysis,
    models: res.models,
    analysis_for: page.spread?.id || '',
  }];
  for (const row of rows) {
    const target = (draft.pages || []).find((item) => item.index === row.index);
    if (!target) continue;
    if (row.analysis) target.analysis = row.analysis;
    if (row.analysis_for != null) target.analysis_for = row.analysis_for;
    const cfg = target.config || (target.config = {});
    const analysis = row.analysis || {};
    if (analysis.initial_prompt) cfg.prompt = promptText(analysis.initial_prompt);
    if (analysis.bg_prompt) cfg.bg_prompt = promptText(analysis.bg_prompt);
    if (analysis.decor_prompt) cfg.decor_prompt = promptText(analysis.decor_prompt);
    if (analysis.ai_prompt) cfg.ai_prompt = promptText(analysis.ai_prompt);
    if (row.has_screenshot != null) cfg.has_screenshot = row.has_screenshot;
    if (Array.isArray(row.models)) {
      cfg.models = row.models.map((item) => ({
        gender: item && item.gender === 'male' ? 'male' : 'female',
      }));
      cfg.has_model = cfg.models.length > 0;
      cfg.model_gender = cfg.models[0] ? cfg.models[0].gender : 'female';
    }
  }
  if (res.version != null) draft.version = res.version;
  if (res.draft_status) draft.status = res.draft_status;
  _mirrorSpreadConfig(draft, spreadAnchorPage(draft, page));
}

function groupsFromSeams(indexes, flags) {
  const groups = [];
  let run = [indexes[0]];
  for (let i = 0; i < flags.length; i += 1) {
    if (flags[i] && indexes[i + 1] === indexes[i] + 1) run.push(indexes[i + 1]);
    else {
      if (run.length > 1) groups.push(run);
      run = [indexes[i + 1]];
    }
  }
  if (run.length > 1) groups.push(run);
  return groups.filter((group) => group.length > 1);
}

async function saveSpreadGroups(groups) {
  const d = state.currentDraft;
  if (!d) return;
  const res = await apiJson(`/api/designer/drafts/${d.id}/spreads`, {
    groups, client_version: d.version,
  }, 'PUT');
  state.currentDraft = res;
  if (!$('#config-stage').hidden) renderConfigGrid();
}

function _hasAnalysisContent(value) {
  if (value && typeof value === 'object' && !Array.isArray(value)) {
    return Object.values(value).some(_hasAnalysisContent);
  }
  if (Array.isArray(value)) return value.some(_hasAnalysisContent);
  if (typeof value === 'string') return value.trim().length > 0;
  return value != null;
}

function isPageHidden(p) { return p?.hidden === true; }
function visiblePages(d) { return (d?.pages || []).filter((p) => !isPageHidden(p)); }

function allPagesAnalyzed(d) {
  const pages = visiblePages(d);
  return pages.length > 0 && pages.every((p) => analysisCurrent(p));
}

function enterStageByStatus() {
  const d = state.currentDraft;
  if (!d) { showStage('empty'); return; }
  const s = d.status;
  if (s === 'uploaded' || s === 'created') { showStage('split'); renderSplitStage(); }
  else if (!allPagesAnalyzed(d)) { showStage('analyze'); renderAnalyzeStage(); }
  else { showStage('config'); renderConfigGrid(); }
}

function showStage(name) {
  setHidden(dom.workspaceEmpty, name !== 'empty');
  setHidden(dom.stepIndicator,  name === 'empty');
  setHidden(dom.splitStage,    name !== 'split');
  setHidden(dom.analyzeStage,  name !== 'analyze');
  setHidden(dom.configStage,   name !== 'config');
  setHidden(dom.actionBar,     name !== 'config');
  if (name === 'config') _syncPublishButton();
  updateStepIndicator(name);
}

const STEP_ORDER = ['upload', 'split', 'analyze', 'config'];
function updateStepIndicator(activeStage) {
  if (activeStage === 'empty') return;
  const activeIdx = STEP_ORDER.indexOf(activeStage);
  dom.stepIndicator.querySelectorAll('.step').forEach((el, i) => {
    el.classList.remove('active', 'done');
    if (i < activeIdx) el.classList.add('done');
    else if (i === activeIdx) el.classList.add('active');
  });
  dom.stepIndicator.querySelectorAll('.step-line').forEach((el, i) => {
    el.classList.toggle('done', i < activeIdx);
  });
}

/* ═══════════════════════════════════════
   切分阶段
   ═══════════════════════════════════════ */
function renderSplitStage() {
  const d = state.currentDraft;
  if (!d) return;
  const refUrl = d.original_image ? assetUrl(d.id, d.original_image) : (d.pages?.[0]?.ref_url || '');
  $('#split-preview-img').src = refUrl;
  $('#split-previews').innerHTML = '';
  setHidden($('#split-results-card'), true);
  setHidden($('#split-confirm-card'), true);
  state.splitCount = 5;
  $$('.split-count-btn').forEach((b) => b.classList.toggle('active', b.dataset.count === '5'));
  $('#split-custom').value = '';
}

$('#split-counts').addEventListener('click', (e) => {
  const btn = e.target.closest('.split-count-btn');
  if (!btn) return;
  state.splitCount = parseInt(btn.dataset.count, 10);
  $$('.split-count-btn').forEach((b) => b.classList.remove('active'));
  btn.classList.add('active');
  $('#split-custom').value = '';
});

$('#split-custom').addEventListener('change', (e) => {
  const v = parseInt(e.target.value, 10);
  if (v >= 2 && v <= 10) {
    state.splitCount = v;
    $$('.split-count-btn').forEach((b) => b.classList.remove('active'));
  }
});

$('#btn-split').addEventListener('click', async () => {
  const d = state.currentDraft;
  if (!d) return;
  const btn = $('#btn-split');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> 切分中…';
  try {
    const res = await apiJson(`/api/designer/drafts/${d.id}/split`, { count: state.splitCount });
    if (res.version != null) d.version = res.version;
    const pages = res.pages || [];
    $('#split-previews').innerHTML = pages.map((p, i) => {
      const img = `<img class="zoomable" src="${p.ref_url || assetUrl(d.id, 'ref_p' + p.index + '.png')}" alt="P${p.index + 1}" />`;
      if (i === pages.length - 1) return img;
      return `${img}<label class="spread-seam"><input type="checkbox" class="spread-seam-check" data-left="${p.index}" /> 连页</label>`;
    }).join('');
    $('#split-result-count').textContent = pages.length;
    setHidden($('#split-results-card'), false);
    setHidden($('#split-confirm-card'), false);
    toast('切分完成，确认后进入分析', 'ok');
  } catch (e) { toast('切分失败: ' + e.message); }
  finally { btn.disabled = false; btn.textContent = '切分'; }
});

$('#btn-split-confirm').addEventListener('click', async () => {
  await selectDraft(state.currentDraft.id);
});

$('#split-previews')?.addEventListener('change', async (e) => {
  const box = e.target.closest('.spread-seam-check');
  if (!box) return;
  const d = state.currentDraft;
  if (!d) return;
  const checks = [...document.querySelectorAll('.spread-seam-check')];
  const indexes = [];
  const flags = checks.map((item) => item.checked);
  checks.forEach((item) => indexes.push(Number(item.dataset.left)));
  const last = indexes[indexes.length - 1];
  if (last != null) indexes.push(last + 1);
  try {
    await saveSpreadGroups(groupsFromSeams(indexes, flags));
    if (d.version !== state.currentDraft.version) d.version = state.currentDraft.version;
  } catch (err) {
    box.checked = !box.checked;
    toast(err.message || '连页失败');
  }
});

/* ═══════════════════════════════════════
   分析阶段 — 逐页分析 + 实时进度
   ═══════════════════════════════════════ */
function renderAnalyzeStage() {
  const d = state.currentDraft;
  if (!d?.pages) return;
  const container = $('#analyze-cards');
  if (container) {
    const visible = d.pages.filter((p) => !isPageHidden(p));
    const hidden = d.pages.filter((p) => isPageHidden(p));
    const card = (p) => {
      const i = p.index;
      const hasDone = analysisDone(p.analysis);
      return `
    <div class="analyze-card ${hasDone ? 'done' : ''}" id="acard-${i}">
      <img class="zoomable" src="${p.ref_url || assetUrl(d.id, 'ref_p' + i + '.png')}" alt="P${i + 1}" />
      <div class="card-footer" id="acard-status-${i}">
        <span>P${i + 1}</span>
        <span>${hasDone ? '✅' : '○'}</span>
        <button class="page-hide" type="button" data-hide-index="${i}">隐藏</button>
      </div>
    </div>`;
    };
    let html = visible.map(card).join('');
    if (hidden.length) {
      html += `<button class="page-hidden-toggle" type="button" data-toggle-hidden-pages aria-expanded="${hiddenPagesOpen ? 'true' : 'false'}">
        ${hiddenPagesOpen ? '▾' : '▸'} 已隐藏 · ${hidden.length}
      </button>`;
      if (hiddenPagesOpen) {
        html += hidden.map((p) => `
          <div class="analyze-card is-hidden" id="acard-${p.index}">
            <img class="zoomable" src="${p.ref_url || assetUrl(d.id, 'ref_p' + p.index + '.png')}" alt="P${p.index + 1}" />
            <div class="card-footer">
              <span>P${p.index + 1}</span>
              <button class="page-restore" type="button" data-restore-index="${p.index}">恢复</button>
            </div>
          </div>`).join('');
      }
    }
    container.innerHTML = html;
  }

  syncAnalyzeButton();
}

function syncAnalyzeButton() {
  const btn = $('#btn-analyze');
  const d = state.currentDraft;
  if (!btn || !d?.pages) return;
  const busy = state.analyzing && state.analyzingDraftId === d.id;
  btn.disabled = busy;
  if (busy) {
    btn.innerHTML = '<span class="spinner"></span> 分析中…';
    return;
  }
  if (allPagesAnalyzed(d)) {
    btn.textContent = '进入配置 →';
  } else {
    const pending = visiblePages(d).filter((p) => !analysisDone(p.analysis)).length;
    btn.textContent = `开始逐页分析（${pending} 页待分析）`;
  }
}

function _setAnalyzeCard(i, kind, html) {
  const card = $(`#acard-${i}`);
  const statusEl = $(`#acard-status-${i}`);
  if (card) card.className = kind ? `analyze-card ${kind}` : 'analyze-card';
  if (statusEl) statusEl.innerHTML = html;
}

async function enterConfigAfterAnalyze(d) {
  if (state.currentDraft?.id !== d.id) return;
  try {
    state.currentDraft = await api(`/api/designer/drafts/${d.id}`);
  } catch (e) {
    if (allPagesAnalyzed(d)) {
      d.status = 'analyzed';
      state.currentDraft = d;
    } else {
      toast('刷新草稿失败: ' + e.message);
      return;
    }
  }
  enterStageByStatus();
}

$('#analyze-cards')?.addEventListener('click', onPageStripClick);

$('#btn-analyze').addEventListener('click', async () => {
  const d = state.currentDraft;
  if (!d?.pages || state.analyzing) return;

  if (allPagesAnalyzed(d)) {
    await enterConfigAfterAnalyze(d);
    return;
  }

  state.analyzing = true;
  state.analyzingDraftId = d.id;
  syncAnalyzeButton();

  let failed = 0;
  try {
    const seen = new Set();
    for (const page of d.pages) {
      const i = page.index;
      if (isPageHidden(page) || seen.has(i)) continue;
      const members = spreadMembers(d, page);
      members.forEach((item) => seen.add(item.index));
      const label = spreadLabel(members) || `P${i + 1}`;
      if (members.every((item) => analysisCurrent(item))) {
        members.forEach((item) => {
          _setAnalyzeCard(item.index, 'done', `<span>${label}</span><span>✅ 已有</span>`);
        });
        continue;
      }
      members.forEach((item) => {
        _setAnalyzeCard(item.index, 'active', `<span>${label}</span><span class="spinner-sm"></span><span>分析中…</span>`);
      });
      try {
        const res = await apiJson(`/api/designer/drafts/${d.id}/analyze/${i}`, {});
        _applyAnalyzeResponse(d, page, res);
        members.forEach((item) => {
          _setAnalyzeCard(item.index, 'done', `<span>${label}</span><span>✅</span>`);
        });
      } catch (e) {
        failed += 1;
        members.forEach((item) => {
          _setAnalyzeCard(item.index, 'error', `<span>${label}</span><span>❌</span>`);
        });
      }
    }
  } finally {
    state.analyzing = false;
    state.analyzingDraftId = null;
    renderAnalyzeStage();
  }

  if (!allPagesAnalyzed(d)) {
    toast(failed ? `分析结束，${failed} 页失败` : '还有页面未分析完成', 'err');
    return;
  }

  toast('全部分析完成', 'ok');
  await enterConfigAfterAnalyze(d);
});

/* ═══════════════════════════════════════
   配置阶段 — 页面选择条 + 左右分栏
   ═══════════════════════════════════════ */
function renderConfigGrid() {
  const d = state.currentDraft;
  if (!d?.pages?.length) return;
  if (d.pages[state.currentPage]?.hidden || state.currentPage >= d.pages.length || state.currentPage < 0) {
    const next = d.pages.findIndex((p) => !isPageHidden(p));
    state.currentPage = next >= 0 ? next : 0;
  }
  renderWorkspaceDocPanel();
  renderPageSelector();
  renderPageEditor();
  renderResultPanel();
}

/* ═══════════════════════════════════════
   主题信息常驻面板（草稿级别，跨页共享，编辑即自动保存）
   ═══════════════════════════════════════ */
function renderWorkspaceDocPanel() {
  const d = state.currentDraft;
  if (!d) return;
  const hasUrl = !!d.product_doc_url;
  $$('input[name="wsdoc-source"]').forEach((r) => {
    r.checked = (r.value === (hasUrl ? 'feishu' : 'manual'));
  });
  $('#wsdoc-manual').value = (!hasUrl && d.product_doc) || '';
  $('#wsdoc-feishu-url').value = d.product_doc_url || '';
  $('#wsdoc-feishu-status').textContent = hasUrl
    ? `已读取（${(d.product_doc || '').length} 字），改链接后需重新点「读取并保存」`
    : '粘贴链接后点「读取并保存」，会联网抓正文当作主题信息。';
  _syncWsDocSourceUI(hasUrl ? 'feishu' : 'manual');
  _setWsDocSaveIndicator('');
}

function _syncWsDocSourceUI(source) {
  setHidden($('#wsdoc-manual-fields'), source !== 'manual');
  setHidden($('#wsdoc-feishu-fields'), source !== 'feishu');
}

function _setWsDocSaveIndicator(state_, text) {
  const el = $('#wsdoc-save-indicator');
  if (!el) return;
  el.className = 'save-indicator' + (state_ ? ' ' + state_ : '');
  el.textContent = text || '';
}

/* 手填文本：静默自动保存（防抖），失败也只在指示条提示，不打断输入 */
let _wsDocSaveTimer = null;
function _scheduleSaveProductDocManual(text) {
  clearTimeout(_wsDocSaveTimer);
  _setWsDocSaveIndicator('saving', '保存中…');
  _wsDocSaveTimer = setTimeout(() => { _saveProductDoc({ source: 'manual', product_doc: text }); }, 700);
}

async function _saveProductDoc(payload) {
  const d = state.currentDraft;
  if (!d) return;
  _setWsDocSaveIndicator('saving', '保存中…');
  try {
    const res = await apiJson(`/api/designer/drafts/${d.id}/product-doc`, payload, 'PUT');
    d.version = res.version;
    d.product_doc = res.product_doc;
    d.product_doc_url = res.product_doc_url;
    _setWsDocSaveIndicator('ok', '已保存');
    return res;
  } catch (e) {
    _setWsDocSaveIndicator('err', '保存失败: ' + e.message);
    throw e;
  }
}

$$('input[name="wsdoc-source"]').forEach((r) => r.addEventListener('change', () => {
  const source = document.querySelector('input[name="wsdoc-source"]:checked')?.value || 'manual';
  _syncWsDocSourceUI(source);
}));
$('#wsdoc-manual')?.addEventListener('input', (e) => _scheduleSaveProductDocManual(e.target.value));
$('#wsdoc-feishu-fetch')?.addEventListener('click', async () => {
  const url = $('#wsdoc-feishu-url').value.trim();
  if (!url) { toast('请先填写飞书文档链接'); return; }
  const btn = $('#wsdoc-feishu-fetch');
  btn.disabled = true;
  try {
    const res = await _saveProductDoc({ source: 'feishu', product_doc_url: url });
    $('#wsdoc-feishu-status').textContent = `已读取（${(res.product_doc || '').length} 字），改链接后需重新点「读取并保存」`;
    toast('主题信息已读取并保存', 'ok');
  } catch (e) {
    toast('读取失败: ' + e.message);
  } finally {
    btn.disabled = false;
  }
});

function _fmtSec(sec) {
  const n = Number(sec);
  if (!Number.isFinite(n)) return '';
  if (n < 60) return `${n}s`;
  const m = Math.floor(n / 60);
  const s = Math.round(n % 60);
  return s ? `${m}分${s}秒` : `${m}分`;
}

function _pageElapsedSec(page, rt) {
  if (rt?.status === 'running') return null;
  if (rt && rt.elapsedSec != null && rt.status !== 'error') return rt.elapsedSec;
  if (rt?.status === 'error') return rt.elapsedSec ?? null;
  if (page && page.elapsed_sec != null) return page.elapsed_sec;
  return null;
}

function _setResultElapsed(sec) {
  const el = $('#result-elapsed');
  if (!el) return;
  if (sec == null) {
    el.hidden = true;
    el.textContent = '';
    return;
  }
  el.hidden = false;
  el.textContent = `本页耗时 ${_fmtSec(sec)}`;
}

function _pageStatus(i) {
  const rt = state.pageRuntime[i];
  if (rt) {
    if (rt.status === 'running') return 'running';
    if (rt.status === 'error') return 'error';
    if (rt.status === 'done') return 'done';
  }
  const p = state.currentDraft?.pages?.[i];
  if (p?.gen_url) return 'done';
  return 'pending';
}

function renderPageSelector() {
  const d = state.currentDraft;
  if (!d?.pages) return;
  const refUrl = d.original_image ? assetUrl(d.id, d.original_image) : (d.pages[0]?.ref_url || '');
  const refCardHtml = refUrl ? `
    <div class="page-card-sel ref-card-sel" id="page-sel-ref" title="查看原始参考图">
      <img class="zoomable" src="${refUrl}" alt="原始参考图" loading="lazy" />
      <div class="pn"><span>🖼 原图</span></div>
    </div>` : '';
  const cardHtml = (p, hiddenCard) => {
    const i = d.pages.indexOf(p);
    const st = _pageStatus(i);
    const dotClass = st === 'running' ? 'badge-running' : st === 'error' ? 'badge-error' : st === 'done' ? 'badge-done' : 'badge-pending';
    const refSrc = p.ref_url || assetUrl(d.id, 'ref_p' + p.index + '.png');
    const elapsed = _pageElapsedSec(p, state.pageRuntime[p.index] || state.pageRuntime[i]);
    const timeHtml = elapsed != null ? `<span class="page-card-elapsed">${_fmtSec(elapsed)}</span>` : '';
    const action = hiddenCard
      ? `<button class="page-restore" type="button" data-restore-index="${p.index}">恢复</button>`
      : `<button class="page-hide" type="button" data-hide-index="${p.index}">隐藏</button>`;
    return `
    <div class="page-card-sel ${hiddenCard ? 'is-hidden' : ''} ${i === state.currentPage ? 'active' : ''}" data-page-idx="${i}" tabindex="0" role="button"
         aria-pressed="${i === state.currentPage}" aria-label="页面 ${p.index + 1}">
      <img src="${refSrc}" alt="P${p.index + 1} 参考图" loading="lazy" />
      <div class="pn"><span>P${p.index + 1}</span>${timeHtml}${action}<span class="badge-dot ${dotClass}"></span></div>
    </div>`;
  };
  const visible = d.pages.filter((p) => !isPageHidden(p));
  const hidden = d.pages.filter((p) => isPageHidden(p));
  let cardsHtml = visible.map((p, i) => {
    const card = cardHtml(p, false);
    const next = visible[i + 1];
    if (!next || next.index !== p.index + 1) return card;
    const linked = pageSpread(p) && pageSpread(next) && p.spread.id === next.spread.id;
    return `${card}<button type="button" class="spread-link" data-spread-left="${p.index}" data-spread-linked="${linked ? '1' : '0'}">${linked ? '解开' : '连'}</button>`;
  }).join('');
  if (hidden.length) {
    cardsHtml += `<button class="page-hidden-toggle" type="button" data-toggle-hidden-pages aria-expanded="${hiddenPagesOpen ? 'true' : 'false'}">${hiddenPagesOpen ? '▾' : '▸'} 已隐藏 · ${hidden.length}</button>`;
    if (hiddenPagesOpen) cardsHtml += hidden.map((p) => cardHtml(p, true)).join('');
  }
  dom.pageSelector.innerHTML = refCardHtml + cardsHtml;
}

let hiddenPagesOpen = false;
let pendingHideIndex = null;

function askHidePage(index) {
  const d = state.currentDraft;
  if (!d) return;
  if (visiblePages(d).length <= 1) { toast('至少保留一页'); return; }
  pendingHideIndex = index;
  $('#hide-page-msg').textContent = `隐藏 P${index + 1}？之后全套生成和发布只包含剩下的页。这一页的参考图、分析和配置会留着，可以恢复。`;
  showModal('modal-hide-page');
}

async function setPageHidden(index, hidden) {
  const d = state.currentDraft;
  if (!d) return;
  try {
    const page = d.pages.find((p) => p.index === index);
    const wasSpread = pageSpread(page);
    const res = await apiJson(`/api/designer/drafts/${d.id}/pages/${index}/hidden`, { hidden }, 'PUT');
    if (page) page.hidden = hidden;
    if (hidden && wasSpread) {
      await selectDraft(d.id);
      toast('已隐藏，连页已拆开', 'ok');
      return;
    }
    d.version = res.version;
    if (hidden && d.pages[state.currentPage]?.hidden) {
      const next = d.pages.findIndex((p) => !isPageHidden(p));
      if (next >= 0) state.currentPage = next;
    }
    toast(hidden ? '已隐藏' : '已恢复', 'ok');
    if (!$('#analyze-stage').hidden) renderAnalyzeStage();
    if (!$('#config-stage').hidden) renderConfigGrid();
  } catch (e) {
    toast((hidden ? '隐藏失败: ' : '恢复失败: ') + e.message);
  }
}

function onPageStripClick(e) {
  const toggle = e.target.closest('[data-toggle-hidden-pages]');
  if (toggle) {
    hiddenPagesOpen = !hiddenPagesOpen;
    if (!$('#analyze-stage').hidden) renderAnalyzeStage();
    if (!$('#config-stage').hidden) renderPageSelector();
    return;
  }
  const hideBtn = e.target.closest('[data-hide-index]');
  if (hideBtn) {
    e.stopPropagation();
    askHidePage(Number(hideBtn.dataset.hideIndex));
    return;
  }
  const restoreBtn = e.target.closest('[data-restore-index]');
  if (restoreBtn) {
    e.stopPropagation();
    setPageHidden(Number(restoreBtn.dataset.restoreIndex), false);
  }
}

dom.pageSelector.addEventListener('click', async (e) => {
  const link = e.target.closest('.spread-link');
  if (link) {
    e.stopPropagation();
    const d = state.currentDraft;
    if (!d) return;
    const left = Number(link.dataset.spreadLeft);
    const turnOn = link.dataset.spreadLinked !== '1';
    const visible = visiblePages(d);
    const indexes = visible.map((page) => page.index);
    const flags = [];
    for (let i = 0; i < visible.length - 1; i += 1) {
      const linked = pageSpread(visible[i]) && pageSpread(visible[i]).id === pageSpread(visible[i + 1])?.id
        && visible[i + 1].index === visible[i].index + 1;
      flags.push(visible[i].index === left ? turnOn : linked);
    }
    try {
      await saveSpreadGroups(groupsFromSeams(indexes, flags));
    } catch (err) {
      toast(err.message || '连页失败');
    }
    return;
  }
  if (e.target.closest('#page-sel-ref')) return; /* 交给全局 lightbox 处理 */
  onPageStripClick(e);
  if (e.target.closest('[data-hide-index], [data-restore-index], [data-toggle-hidden-pages]')) return;
  const card = e.target.closest('[data-page-idx]');
  if (!card || card.classList.contains('is-hidden')) return;
  selectPage(parseInt(card.dataset.pageIdx, 10));
});
dom.pageSelector.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter' && e.key !== ' ') return;
  const card = e.target.closest('[data-page-idx]');
  if (!card) return;
  e.preventDefault();
  selectPage(parseInt(card.dataset.pageIdx, 10));
});

function selectPage(idx) {
  const d = state.currentDraft;
  if (!d?.pages?.[idx]) return;
  state.currentPage = idx;
  renderPageSelector();
  renderPageEditor();
  renderResultPanel();
}

/* ── 左：页面配置面板（常驻，直接编辑即生效） ── */

/* 只用于显示。打开旧页时不把 models / main_title / title_placements 写进配置。 */
function displayModels(cfg) {
  if (Object.prototype.hasOwnProperty.call(cfg, 'models')) return (cfg.models || []).slice(0, 4);
  return cfg.has_model ? [{ gender: cfg.model_gender === 'male' ? 'male' : 'female' }] : [];
}

function displayCopy(cfg) {
  if (Object.prototype.hasOwnProperty.call(cfg, 'main_title') || Object.prototype.hasOwnProperty.call(cfg, 'subtitle')) {
    return { main: cfg.main_title || '', sub: cfg.subtitle || '' };
  }
  if ((cfg.slogan_mode || 'manual') === 'ai') return { main: '', sub: '' };
  const parts = String(cfg.slogan || '').split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
  return { main: parts[0] || '', sub: parts.slice(1).join(' ') };
}

function displayPlacements(cfg) {
  if (Object.prototype.hasOwnProperty.call(cfg, 'title_placements')) return cfg.title_placements || [];
  return [{ x: cfg.title_x || 0, y: cfg.title_y || 0, scale: 1 }];
}

/* 只用于显示。没有 titles 时不写回配置。 */
function displayTitles(cfg) {
  cfg = cfg || {};
  if (Object.prototype.hasOwnProperty.call(cfg, 'titles')) {
    return (cfg.titles || []).slice(0, 4).filter((item) => item && typeof item === 'object').map((item) => ({
      text: item.text == null ? '' : String(item.text),
      x: Math.round(Number(item.x) || 0),
      y: Math.round(Number(item.y) || 0),
      scale: _clampScale(item.scale != null ? item.scale : 1),
    }));
  }
  let text = '';
  if ((cfg.slogan_mode || 'manual') !== 'ai') {
    if (Object.prototype.hasOwnProperty.call(cfg, 'main_title') || Object.prototype.hasOwnProperty.call(cfg, 'subtitle')) {
      const main = String(cfg.main_title || '').trim();
      const sub = String(cfg.subtitle || '').trim();
      text = main && sub ? `${main}\n${sub}` : (main || sub);
    } else {
      text = String(cfg.slogan || '').trim();
    }
  }
  return displayPlacements(cfg).map((item) => ({
    text,
    x: Math.round(Number(item.x) || 0),
    y: Math.round(Number(item.y) || 0),
    scale: _clampScale(item.scale != null ? item.scale : 1),
  }));
}

const _SCALE_MIN = 0.25;
const _SCALE_MAX = 2;

function _clampScale(raw) {
  const value = Number(raw);
  if (!Number.isFinite(value)) return 1;
  return Math.max(_SCALE_MIN, Math.min(_SCALE_MAX, value));
}

function _modelSnapshot(cfg) {
  return displayModels(cfg || {}).map((item) => ({
    gender: item && item.gender === 'male' ? 'male' : 'female',
  }));
}

function _placementSnapshot(cfg) {
  return displayPlacements(cfg || {}).map((item) => ({
    x: Math.round(Number(item && item.x) || 0),
    y: Math.round(Number(item && item.y) || 0),
    scale: _clampScale(item && item.scale != null ? item.scale : 1),
  }));
}

/* 新的一处：scale 为 1；有上一处则 x、y 各加 40，再收进画布。 */
function _nextPlacement(list) {
  if (!list.length) return { x: 0, y: 0, scale: 1 };
  const prev = list[list.length - 1];
  const scale = 1;
  const maxX = Math.max(0, STORE_W - TITLE_W * scale);
  const maxY = Math.max(0, STORE_H - TITLE_H * scale);
  const x = Math.min(Math.max(0, (Number(prev.x) || 0) + 80), maxX);
  const y = Math.min(Math.max(0, (Number(prev.y) || 0) + 200), maxY);
  return { x: Math.round(x), y: Math.round(y), scale };
}

function _renderModelList(models) {
  const host = $('#pe-model-list');
  if (!host) return;
  host.innerHTML = models.map((item, i) => {
    const gender = item && item.gender === 'male' ? 'male' : 'female';
    return `<div class="inline-row" data-model-index="${i}" style="gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:6px">
      <span style="font-size:12px;color:var(--muted)">模特 ${i + 1}</span>
      <label class="radio-label"><input type="radio" name="pe-model-${i}" value="female" ${gender === 'female' ? 'checked' : ''} /> 女</label>
      <label class="radio-label"><input type="radio" name="pe-model-${i}" value="male" ${gender === 'male' ? 'checked' : ''} /> 男</label>
      <button class="btn btn-sm btn-ghost" type="button" data-remove-model="${i}">删除</button>
    </div>`;
  }).join('');
  const add = $('#pe-add-model');
  if (add) add.disabled = models.length >= 4;
}

function _renderTitleList(list) {
  const host = $('#pe-title-list');
  if (!host) return;
  const cfg = _collectEditConfig() || {};
  const isAi = (cfg.slogan_mode || 'manual') === 'ai';
  const add = $('#pe-add-title');
  if (add) add.disabled = (list || []).length >= 4;
  host.innerHTML = (list || []).map((item, i) => {
    const x = Math.round(Number(item && item.x) || 0);
    const y = Math.round(Number(item && item.y) || 0);
    const pct = Math.round(_clampScale(item && item.scale != null ? item.scale : 1) * 100);
    const separate = (cfg.title_mode || 'separate') !== 'ai_integrated';
    const field = isAi ? '' : `<input type="text" data-title-index="${i}" data-title-field="text" value="${esc(item.text || '')}" placeholder="${i === 0 ? '例：轻松记录每日穿搭' : '留空则由 AI 写'}" autocomplete="off" style="flex:1;min-width:140px" />`;
    const place = separate ? `
      <label style="font-size:12px;color:var(--muted)">x <input type="number" data-title-index="${i}" data-title-field="x" value="${x}" style="width:72px" /></label>
      <label style="font-size:12px;color:var(--muted)">y <input type="number" data-title-index="${i}" data-title-field="y" value="${y}" style="width:72px" /></label>
      <label style="font-size:12px;color:var(--muted)">缩放 <input type="number" data-title-index="${i}" data-title-field="scale" value="${pct}" min="25" max="200" style="width:64px" />%</label>
      <button class="btn btn-sm" type="button" data-position-title="${i}">拖动</button>` : '';
    return `<div class="inline-row" style="gap:8px;align-items:center;flex-wrap:wrap;margin-top:6px">
      <span style="font-size:12px;color:var(--text2)">标题 ${i + 1}</span>
      ${field}
      ${place}
      <button class="btn btn-sm btn-ghost" type="button" data-remove-title="${i}">删除</button>
    </div>`;
  }).join('');
}

function _syncPlacementButton(list) {
  const first = list && list.length ? list[0] : null;
  const xEl = $('#pe-title-x-display');
  const yEl = $('#pe-title-y-display');
  if (xEl) xEl.textContent = first ? (Math.round(Number(first.x) || 0)) : 0;
  if (yEl) yEl.textContent = first ? (Math.round(Number(first.y) || 0)) : 0;
}

/* 用户改模特后才写入 models，并同步旧的 has_model / model_gender。 */
function _commitModels(list) {
  const cfg = _collectEditConfig();
  if (!cfg) return;
  const clean = list.slice(0, 4).map((item) => ({
    gender: item && item.gender === 'male' ? 'male' : 'female',
  }));
  cfg.models = clean;
  cfg.has_model = clean.length > 0;
  cfg.model_gender = clean[0] ? clean[0].gender : 'female';
  const d = state.currentDraft;
  const page = d?.pages?.[state.currentPage];
  if (page) _mirrorSpreadConfig(d, spreadAnchorPage(d, page));
  markDirty();
  const box = $('#pe-has-model');
  if (box) box.checked = clean.length > 0;
  _syncModelGenderUI(clean.length > 0);
  _renderModelList(clean);
}

/* 用户改某一条后才写入 titles，并镜像旧的主标题和摆放。来源只由单选决定。 */
function _commitTitles(list, options) {
  const cfg = _collectEditConfig();
  if (!cfg) return;
  const render = !options || options.render !== false;
  const clean = (list || []).slice(0, 4).map((item) => ({
    text: item && item.text != null ? String(item.text) : '',
    x: Math.round(Number(item && item.x) || 0),
    y: Math.round(Number(item && item.y) || 0),
    scale: _clampScale(item && item.scale != null ? item.scale : 1),
  }));
  cfg.titles = clean;
  cfg.title_placements = clean.map((item) => ({ x: item.x, y: item.y, scale: item.scale }));
  const first = clean[0] || { text: '', x: 0, y: 0 };
  cfg.main_title = first.text || '';
  cfg.subtitle = '';
  cfg.slogan = first.text || '';
  cfg.title_x = first.x || 0;
  cfg.title_y = first.y || 0;
  const d = state.currentDraft;
  const page = d?.pages?.[state.currentPage];
  if (page) _mirrorSpreadConfig(d, spreadAnchorPage(d, page));
  markDirty();
  if (render) _renderTitleList(clean);
  _syncPlacementButton(clean);
}

function promptText(value) {
  if (typeof value === 'string') return value;
  if (value && typeof value === 'object' && !Array.isArray(value) && typeof value.prompt === 'string') {
    return value.prompt;
  }
  return '';
}

function renderPageEditor() {
  const d = state.currentDraft;
  const idx = state.currentPage;
  const page = d?.pages?.[idx];
  if (!page) return;
  const anchor = spreadAnchorPage(d, page);
  const cfg = anchor.config || (anchor.config = {});

  const members = spreadMembers(d, page);
  const grouped = members.length > 1;
  $('#op-page-label').textContent = grouped ? spreadLabel(members) : `P${idx + 1}`;
  const genBtn = $('#btn-gen-page');
  if (genBtn) genBtn.textContent = grouped ? `▶ 生成 ${spreadLabel(members)}` : '▶ 生成此页';
  const stale = page.analysis_for === 'stale' || (pageSpread(page) && page.analysis_for !== page.spread.id);
  const banner = $('#op-spread-note');
  if (banner) {
    banner.hidden = !grouped && !stale;
    banner.textContent = grouped
      ? `${spreadLabel(members)} 共用这一份配置。改这里会同时作用于整组。${stale ? '连页分析已过期，可重新分析，或确认手改后的 Prompt。' : ''}`
      : (stale ? '这页刚从连页里拆出，分析已过期。' : '');
  }
  $('#pe-prompt').value = promptText(cfg.prompt);
  $('#pe-ai-prompt').value = promptText(cfg.ai_prompt);
  $('#pe-bg-prompt').value = promptText(cfg.bg_prompt);
  $('#pe-decor-prompt').value = promptText(cfg.decor_prompt);
  _syncDecorPromptVisibility(cfg);
  $('#pe-has-screenshot').checked = cfg.has_screenshot !== false;
  const countSelect = $('#pe-screenshot-count');
  if (countSelect) {
    const count = Math.min(4, Math.max(1, parseInt(cfg.screenshot_count, 10) || 1));
    countSelect.value = String(count);
  }
  const models = displayModels(cfg);
  const titles = displayTitles(cfg);
  $('#pe-has-model').checked = models.length > 0;
  _renderModelList(models);
  _renderTitleList(titles);
  _syncPlacementButton(titles);
  $$('input[name="pe-title-mode"]').forEach((r) => { r.checked = (r.value === (cfg.title_mode || 'separate')); });
  $$('input[name="pe-slogan-source"]').forEach((r) => { r.checked = (r.value === (cfg.slogan_mode || 'manual')); });
  _syncSloganSourceUI(cfg.slogan_mode || 'manual');
  $$('input[name="pe-title-style-source"]').forEach((r) => { r.checked = (r.value === (cfg.title_style_source || 'library')); });
  $('#pe-title-style').innerHTML = titleStyleOptions(cfg.title_style);
  _syncTitleStyleSourceUI(cfg.title_style_source || 'library');
  _syncModelGenderUI(models.length > 0);
  _fillLayoutSelects(cfg);
  _syncRenderModeUI(
    cfg.render_mode === 'fan' ? 'fan' : (cfg.render_mode === 'layout_decorate' ? 'layout_decorate' : 'ai_edit'),
    cfg,
  );
  $$('input[name="pe-decorate-mode"]').forEach((r) => {
    r.checked = r.value === (cfg.decorate_mode === 'overlay' ? 'overlay' : 'edit');
  });

  _refreshScreenshotStatus(cfg, d.id);
}

function _syncDecorPromptVisibility(cfg) {
  const mode = cfg?.render_mode === 'fan'
    ? 'fan'
    : (cfg?.render_mode === 'layout_decorate' ? 'layout_decorate' : 'ai_edit');
  const layoutMode = mode === 'layout_decorate' || mode === 'fan';
  const overlay = cfg?.decorate_mode === 'overlay';
  const normalizedPrompt = promptText(cfg?.prompt).trim();
  const promptGroup = $('#pe-prompt-group');
  const promptHint = $('#pe-prompt-hint');
  const decorGroup = $('#pe-decor-prompt-group');
  const aiGroup = $('#pe-ai-prompt-group');

  let showPrompt = true;
  let hint = '';
  if (!layoutMode) {
    showPrompt = normalizedPrompt.length === 0 && !promptText(cfg?.ai_prompt).trim();
    hint = '整图出图不使用这段。整图 Prompt 或背景 Prompt 有一个即可。标题由 AI 写且单独合成时，这段仍是版式骨架。';
  } else if (!overlay) {
    hint = '原样作为装饰摆位，写进最后一次出图。';
  } else {
    hint = '绿幕 Prompt 为空时，装饰步才会改用这段。生成也要求它非空。';
  }
  if (promptGroup) setHidden(promptGroup, !showPrompt);
  if (promptHint) promptHint.textContent = hint;
  if (decorGroup) setHidden(decorGroup, !(layoutMode && overlay));
  if (aiGroup) setHidden(aiGroup, layoutMode);
}

/* 单独合成显示风格组和摆放列表；AI 直出时两者一起收起。 */
function _syncTitleModeUI(mode) {
  const styleGroup = $('#pe-title-style-group');
  if (styleGroup) {
    styleGroup.style.display = mode === 'ai_integrated' ? 'none' : '';
  }
  const cfg = _collectEditConfig();
  if (cfg) _renderTitleList(displayTitles(cfg));
  const hint = $('#pe-slogan-hint');
  if (hint) {
    hint.textContent = mode === 'ai_integrated'
      ? '这几句会交给模型画进图里。第 1 条留空则不画这一条；后面的空条由 AI 写。'
      : '第 1 条留空则不贴这一条；后面的空条由 AI 写。每条单独填位置和缩放，或点拖动。';
  }
}

/* 手填显示每一条的输入框；AI 生成只留位置和说明。 */
function _syncSloganSourceUI(mode) {
  const manualHint = $('#pe-slogan-hint');
  const aiHint = $('#pe-slogan-ai-hint');
  const isAi = mode === 'ai';
  if (manualHint) setHidden(manualHint, isAi);
  if (aiHint) setHidden(aiHint, !isAi);
  const cfg = _collectEditConfig();
  if (cfg) _renderTitleList(displayTitles(cfg));
}

/* 根据标题风格来源显隐本地风格库下拉框 / AI 仿参考图提示 */
function _syncTitleStyleSourceUI(source) {
  const select = $('#pe-title-style');
  const mimicHint = $('#pe-title-style-mimic-hint');
  const isMimic = source === 'ai_mimic_reference';
  if (select) setHidden(select, isMimic);
  if (mimicHint) setHidden(mimicHint, !isMimic);
}

/* 「展示截图」关闭时，整块「此页 App 截图」上传区收起——不需要就别占地方 */
function _syncScreenshotGroupUI(hasScreenshot) {
  setHidden($('#pe-screenshot-group'), !hasScreenshot);
  _syncScreenshotCountUI(_collectEditConfig());
}

function _syncScreenshotCountUI(cfg) {
  const group = $('#pe-screenshot-count-group');
  if (!group) return;
  const mode = cfg?.render_mode === 'fan'
    ? 'fan'
    : (cfg?.render_mode === 'layout_decorate' ? 'layout_decorate' : 'ai_edit');
  setHidden(group, mode !== 'ai_edit' || cfg?.has_screenshot === false);
}

/* 「包含模特」打开后才选择画面外的人是女还是男。屏内换人不看这个开关。 */
function _syncModelGenderUI(hasModel) {
  setHidden($('#pe-model-gender-group'), !hasModel);
}

/* 刷新「此页 App 截图」区域的提示文案，随 has_screenshot 开关联动 */
function _refreshScreenshotStatus(cfg, draftId) {
  const ssThumb = $('#pe-screenshot-thumb');
  const ssName = $('#pe-screenshot-name');
  if (!ssThumb || !ssName) return;
  if (cfg.screenshot) {
    ssThumb.src = assetUrl(draftId, cfg.screenshot);
    ssThumb.style.display = '';
    ssName.textContent = cfg.screenshot;
  } else {
    ssThumb.style.display = 'none';
    ssThumb.src = '';
    ssName.textContent = cfg.has_screenshot === false
      ? '此页不展示截图，可不上传'
      : '未上传（用全局截图）';
  }
}

/* ── 右：结果面板 ── */
function renderResultPanel() {
  const d = state.currentDraft;
  const idx = state.currentPage;
  const page = d?.pages?.[idx];
  const chip = $('#result-status-chip');
  const preview = $('#result-preview');
  const actions = $('#result-actions');
  if (!page || !chip || !preview) return;
  _syncSceneButton(page);

  const rt = state.pageRuntime[idx];

  preview.classList.toggle('is-running', rt?.status === 'running');
  if (rt?.status === 'running') {
    chip.textContent = '⚙️ 生成中'; chip.className = 'status-chip running';
    _setResultElapsed(null);
    preview.innerHTML = '<div class="result-empty"><span class="spinner-lg-standalone"></span>正在生成，请稍候…</div>';
    setHidden(actions, true);
    _showIntermediate('');
    _showGreenscreen('');
    _showSentPrompt('');
    return;
  }

  if (rt?.status === 'error') {
    const failSec = _pageElapsedSec(page, rt);
    chip.textContent = failSec != null ? `❌ 失败 · ${_fmtSec(failSec)}` : '❌ 失败';
    chip.className = 'status-chip error';
    _setResultElapsed(failSec);
    preview.innerHTML = `<div class="result-empty">生成失败：${esc(rt.error || '未知错误')}</div>`;
    setHidden(actions, true);
    _showIntermediate('');
    _showGreenscreen('');
    _showSentPrompt('');
    return;
  }

  const url = (rt?.status === 'done' ? rt.url : null) || page.gen_url;
  if (url) {
    const titleNote = rt?.status === 'done' ? rt.titleNote : null;
    const elapsedSec = _pageElapsedSec(page, rt);
    const elapsedLabel = elapsedSec != null ? ` · ${_fmtSec(elapsedSec)}` : '';
    chip.textContent = `✅ 已生成${elapsedLabel}`; chip.className = 'status-chip done';
    _setResultElapsed(elapsedSec);
    const noteHtml = titleNote
      ? `<div class="result-title-note">⚠️ ${esc(titleNote)}</div>`
      : '';
    const members = spreadMembers(d, page);
    const spreadHtml = members.length > 1
      ? `<div class="spread-results">${members.map((item) => {
          const itemUrl = item.index === page.index ? url : (item.gen_url || '');
          return itemUrl
            ? `<figure class="spread-result"><img class="zoomable" src="${itemUrl}" alt="P${item.index + 1}" /><figcaption>P${item.index + 1}</figcaption></figure>`
            : '';
        }).join('')}</div>`
      : '';
    preview.innerHTML = spreadHtml || `${noteHtml}<img class="zoomable" id="result-img" src="${url}" alt="P${idx + 1} 生成结果" />`;
    setHidden(actions, false);
    _showIntermediate((rt?.status === 'done' ? rt.intermediateUrl : null) || page.intermediate_url);
    _showGreenscreen(
      (rt?.status === 'done' ? rt.greenscreenRawUrl : null) || page.greenscreen_raw_url,
      (rt?.status === 'done' ? rt.greenscreenKeyedUrl : null) || page.greenscreen_keyed_url,
    );
    _showSentPrompt((rt?.status === 'done' ? rt.finalPrompt : null) || page.sent_prompt || '');
  } else {
    chip.textContent = '未生成'; chip.className = 'status-chip none';
    _setResultElapsed(null);
    preview.innerHTML = '<div class="result-empty">该页尚未生成，点击左侧「生成此页」开始</div>';
    setHidden(actions, true);
    _showIntermediate('');
    _showGreenscreen('');
    _showSentPrompt('');
  }
}

function _showLayer(boxId, imgId, url) {
  const box = $(boxId);
  const img = $(imgId);
  if (!box || !img) return;
  if (!url) {
    img.removeAttribute('src');
    setHidden(box, true);
    return;
  }
  img.src = url;
  box.open = true;
  setHidden(box, false);
}

function _showIntermediate(url) {
  _showLayer('#result-intermediate', '#result-intermediate-img', url);
}

function _showGreenscreen(rawUrl, keyedUrl) {
  _showLayer('#result-greenscreen-raw', '#result-greenscreen-raw-img', rawUrl || '');
  _showLayer('#result-greenscreen-keyed', '#result-greenscreen-keyed-img', keyedUrl || '');
}

function _showSentPrompt(text) {
  const box = $('#result-sent-prompt');
  const pre = $('#result-sent-prompt-text');
  if (!box || !pre) return;
  const value = (text || '').trim();
  pre.textContent = value;
  setHidden(box, !value);
}

function _generationBrief(cfg, draft) {
  const key = _promptHelpModeKey(cfg);
  const fan = cfg?.render_mode === 'fan';
  const modeLabel = key === 'ai'
    ? '整图 AI · 一次出图'
    : `${fan ? '三列错落' : '布局贴图'} · ${key === 'overlay' ? '绿幕贴层' : '改中间图'}`;
  const pagePrompt = promptText(cfg?.prompt).trim();
  const aiPrompt = promptText(cfg?.ai_prompt).trim();
  const bgPrompt = promptText(cfg?.bg_prompt).trim();
  const decorPrompt = promptText(cfg?.decor_prompt).trim();
  const hasDoc = !!(draft?.product_doc || '').trim();
  const bgNote = hasDoc ? '有主题信息，会先重写再进入' : '没有主题信息，原文进入';
  const shot = (cfg?.screenshot || '').trim();
  const shotCount = Math.min(4, Math.max(1, parseInt(cfg?.screenshot_count, 10) || 1));
  const multiShot = key === 'ai' && cfg?.has_screenshot !== false && shotCount > 1;
  const needsShot = key !== 'ai' || cfg?.has_screenshot !== false;
  const images = [{ name: '参考图', detail: '本页参考图' }];
  if (needsShot && multiShot) {
    const pool = (draft?.pages || []).map((page) => String(page?.config?.screenshot || '').trim()).filter(Boolean);
    for (let i = 0; i < shotCount; i += 1) {
      const name = pool[i] || '';
      images.push({
        name: `截图 ${i + 1}`,
        file: name,
        detail: name
          ? `从传入列表第 ${i + 1} 张取 ${name}`
          : `从传入列表第 ${i + 1} 张取。本草稿里没有这么多张，不够就少拿`,
      });
    }
  } else if (needsShot) {
    images.push({
      name: '截图',
      file: shot,
      detail: shot
        ? `本页 ${shot}`
        : (fan ? '本页未上传，用本套已有截图，不够就复用' : '本页未上传'),
    });
  }
  const shownModels = displayModels(cfg || {});
  shownModels.forEach((item, i) => {
    images.push({
      name: shownModels.length > 1 ? `模特 ${i + 1}` : '模特',
      detail: item && item.gender === 'male' ? '男' : '女',
    });
  });
  if (needsShot && !fan) {
    images.push({ name: '截图内模特', detail: '另换一名女模特，不占上面的名单' });
  }
  const integrated = (cfg?.title_mode || 'separate') === 'ai_integrated';
  const aiCopy = (cfg?.slogan_mode || 'manual') === 'ai';
  const titles = displayTitles(cfg || {});
  titles.forEach((item, i) => {
    const text = String(item?.text || '').trim();
    let how = '由 AI 写';
    if (!aiCopy) how = text ? `手填「${text}」` : (i === 0 ? '留空，不贴这一条' : '留空，由 AI 写');
    const place = integrated
      ? '画进图里'
      : `(${Math.round(Number(item?.x) || 0)}, ${Math.round(Number(item?.y) || 0)}) · ${Math.round(_clampScale(item?.scale) * 100)}%`;
    images.push({ name: `标题 ${i + 1}`, detail: `${how} · ${place}` });
  });
  if (!titles.length) images.push({ name: '标题', detail: '这一页没有标题' });
  const prompts = [];
  const push = (tag, where, text, note, used) => {
    prompts.push({ tag, where, text: text || '（空）', note, used });
  };
  const doc = (draft?.product_doc || '').trim();
  const pushDoc = (note) => {
    push('产品文档', '系统步骤', doc || '（空）', note, !!doc);
  };
  if (key === 'ai') {
    pushDoc(aiPrompt ? '附在出图文案末尾。整图 Prompt 有字时背景不再改写' : '附在出图文案末尾。背景也会按它重写');
    if (aiPrompt) {
      push('整图 Prompt', '不变项和变化项', aiPrompt, '原文进入', true);
      push('背景 Prompt', '不进入整图', bgPrompt, '留给布局贴图的背景步', false);
      push('页面生成 Prompt', '不进入整图', pagePrompt, '留给改中间图', false);
    } else if (bgPrompt) {
      push('背景 Prompt', '背景 + 装饰方向', bgPrompt, bgNote, true);
      push(
        '页面生成 Prompt',
        cfg?.lock_layout ? '前景结构' : '不进入出图文案',
        pagePrompt,
        cfg?.lock_layout
          ? '锁定版式已打开，原文作为要保留的前景'
          : '标题由 AI 写且单独合成时，才拿它写 slogan',
        !!cfg?.lock_layout,
      );
    } else {
      push('整图 Prompt', '不变项和变化项', aiPrompt, '与背景 Prompt 至少填一个', false);
      push('背景 Prompt', '背景 + 装饰方向', bgPrompt, '与整图 Prompt 至少填一个', false);
      push('页面生成 Prompt', '不进入出图文案', pagePrompt, '两个方向都空，不能出图', false);
    }
  } else if (key === 'edit') {
    pushDoc('背景会按它重写，装饰主题也用它');
    push('背景 Prompt', '第 1 次 · 纯背景', bgPrompt, bgNote, true);
    push('页面生成 Prompt', '第 2 次 · 装饰摆位', pagePrompt, '原文进入', true);
  } else {
    pushDoc('背景会按它重写，装饰主题也用它');
    push('背景 Prompt', '第 1 次 · 纯背景', bgPrompt, bgNote, true);
    if (decorPrompt) {
      push('绿幕 Prompt', '第 2 次 · 绿幕摆位', decorPrompt, '原文进入', true);
      push('页面生成 Prompt', '不进入装饰文案', pagePrompt, '绿幕 Prompt 有字。生成仍要求这段非空', false);
    } else {
      push('页面生成 Prompt', '第 2 次 · 绿幕摆位', pagePrompt, '绿幕 Prompt 为空，改用这段', true);
    }
  }
  const title = titles.length
    ? titles.map((_, i) => `标题 ${i + 1}`).join('、') + (integrated ? '画进图里。' : '按各自位置贴上。')
    : '这一页没有标题。';
  return { modeLabel, images, prompts, title };
}

function _generationFlow(cfg) {
  const key = _promptHelpModeKey(cfg);
  const fan = cfg?.render_mode === 'fan';
  const integrated = (cfg?.title_mode || 'separate') === 'ai_integrated';
  const shotCount = Math.min(4, Math.max(1, parseInt(cfg?.screenshot_count, 10) || 1));
  const titleStep = integrated
    ? '每一条标题写进出图文案，由模型直接画上。整页选 AI 时每条都另写；手填时第 1 条用填写的字，后面的空条由 AI 写。'
    : '每一条按自己的坐标和缩放贴上。整页选 AI 时每条都另写；手填时第 1 条留空就不贴，后面的空条由 AI 写。';
  const phone = fan
    ? '按三列错落把截图贴上机模。截图不够就从头复用。'
    : '按所选布局把截图贴进一台机模。';
  if (key === 'ai') {
    const hasAiPrompt = !!promptText(cfg?.ai_prompt).trim();
    return [
      {
        title: '准备',
        text: hasAiPrompt
          ? '整图 Prompt 原文进入。标题按这一页的来源准备好。'
          : '背景 Prompt 有主题信息就先重写。标题按这一页的来源准备好。',
      },
      {
        title: '一次出图',
        text: hasAiPrompt
          ? `参考图、前 ${shotCount} 张截图和每一名模特与整图 Prompt 一起交给模型。产品文档附在文案末尾。`
          : `参考图、前 ${shotCount} 张截图和每一名模特与拼好的 Prompt 一起交给模型。产品文档附在文案末尾。`,
      },
      { title: '标题', text: titleStep },
    ];
  }
  if (key === 'edit') {
    return [
      { title: '纯背景', text: '只用重写后的背景 Prompt 出背景，不附参考图。' },
      { title: '贴手机', text: phone },
      { title: '装饰', text: '在已贴好的图上改装饰。参考图只提供疏密和位置，页面生成 Prompt 原文作为摆位。' },
      { title: '标题', text: titleStep },
    ];
  }
  return [
    { title: '纯背景', text: '只用重写后的背景 Prompt 出背景，不附参考图。' },
    { title: '贴手机', text: phone },
    { title: '绿幕层', text: '另出一张纯绿底的装饰。绿幕 Prompt 原文作为摆位；为空则改用页面生成 Prompt。' },
    { title: '叠回', text: '抠掉绿底，叠到中间图上。机模和背景保持不动。' },
    { title: '标题', text: titleStep },
  ];
}

function _generationScene(page, draft) {
  const cfg = page?.config || {};
  const brief = _generationBrief(cfg, draft);
  const refName = page?.ref_image || '';
  const refUrl = page?.spread_url
    || page?.ref_url
    || (refName && draft?.id ? assetUrl(draft.id, refName) : '');
  const shot = (cfg.screenshot || '').trim();
  const images = brief.images.map((item) => {
    const file = item.file || (item.name === '截图' ? shot : '');
    return file && draft?.id
      ? { ...item, url: assetUrl(draft.id, file) }
      : { ...item, url: '' };
  });
  return {
    mode_label: brief.modeLabel,
    flow: _generationFlow(cfg),
    ref: refUrl ? { url: refUrl, name: page?.spread_url ? '合并参考图' : (refName || '参考图') } : null,
    images,
    prompts: brief.prompts,
    title_note: brief.title,
    final_prompt: '',
  };
}

function _syncSceneButton(page) {
  const btn = $('#btn-result-scene');
  if (!btn) return;
  setHidden(btn, !(page?.generation_scene || (page?.sent_prompt || '').trim()));
}

function _executionFromPage(page) {
  const rt = state.pageRuntime?.[page?.index];
  const saved = page?.generation_scene?.execution;
  if (saved && typeof saved === 'object') return saved;
  const elapsed = page?.elapsed_sec ?? rt?.elapsedSec;
  const error = rt?.status === 'error' ? (rt.error || '') : '';
  const finalPrompt = (page?.sent_prompt || rt?.finalPrompt || '').trim();
  const titleNote = rt?.titleNote || '';
  if (elapsed == null && !error && !finalPrompt && !titleNote) return null;
  return {
    status: error ? 'error' : 'done',
    elapsed_sec: elapsed ?? null,
    title_note: titleNote,
    model_used: '',
    error,
  };
}

function _sceneFromPage(page, draft) {
  const live = page && draft ? _generationScene(page, draft) : null;
  const saved = page?.generation_scene;
  const execution = _executionFromPage(page);
  const finalPrompt = (saved?.final_prompt || page?.sent_prompt || '').trim();
  if (!saved && !live && !finalPrompt) return null;
  const frozen = saved && typeof saved === 'object';
  const hasSnapshot = frozen && (saved.images?.length || saved.prompts?.length || saved.flow?.length);
  return {
    mode_label: (frozen && saved.mode_label) || live?.mode_label || '已生成',
    flow: frozen && saved.flow?.length ? saved.flow : (live?.flow || []),
    ref: (frozen && saved.ref) || live?.ref || null,
    images: frozen && saved.images?.length ? saved.images : (live?.images || []),
    prompts: frozen && saved.prompts?.length ? saved.prompts : (live?.prompts || []),
    title_note: (frozen && saved.title_note) || live?.title_note || '',
    final_prompt: finalPrompt,
    execution,
    rebuilt: !hasSnapshot,
  };
}

function _fillGenScene(scene, mode) {
  const title = $('#modal-gen-scene-title');
  const lead = $('#modal-gen-scene-lead');
  const body = $('#modal-gen-scene-body');
  const ok = $('#modal-gen-scene-ok');
  const cancel = $('#modal-gen-scene-cancel');
  if (!body) return;
  if (title) title.textContent = mode === 'confirm' ? '确认生成这一页' : '这次生成的现场';
  if (lead) {
    lead.textContent = mode === 'confirm'
      ? '确认后才会开始生成。下面是这一页将要使用的流程、参考图、输入和 Prompt。'
      : '这是这一页开始生成时记下的现场，不会跟着后来改的配置变。';
  }
  if (ok) setHidden(ok, mode !== 'confirm');
  if (cancel) cancel.textContent = mode === 'confirm' ? '取消' : '关闭';
  const flow = (scene.flow || []).map((step, i) =>
    `<li><span class="scene-flow-n">${i + 1}</span><div><strong>${esc(step.title)}</strong><p>${esc(step.text)}</p></div></li>`
  ).join('');
  const figures = [];
  if (scene.ref?.url) {
    figures.push(`<figure><img class="zoomable" src="${esc(scene.ref.url)}" alt="参考图" /><figcaption>参考图 · ${esc(scene.ref.name || '')}</figcaption></figure>`);
  }
  (scene.images || []).forEach((item) => {
    if (!item.url) return;
    figures.push(`<figure><img class="zoomable" src="${esc(item.url)}" alt="${esc(item.name)}" /><figcaption>${esc(item.name)} · ${esc(item.detail || '')}</figcaption></figure>`);
  });
  const inputs = (scene.images || []).map((item) =>
    `<li><span>${esc(item.name)}</span><em>${esc(item.detail || '')}</em></li>`
  ).join('');
  const prompts = (scene.prompts || []).map((item) => _scenePromptHtml(item)).join('');
  const finalText = (scene.final_prompt || '').trim();
  const finalHtml = mode === 'record' && finalText
    ? _scenePromptHtml({
      tag: '当时发出的全文',
      where: '实际交给模型的完整文案',
      text: finalText,
      kind: 'sent',
    })
    : '';
  const execution = scene.execution;
  let executionHtml = '';
  if (mode === 'record' && execution) {
    const elapsed = execution.elapsed_sec != null ? `${execution.elapsed_sec} 秒` : '';
    const resultText = execution.status === 'error'
      ? `失败${elapsed ? ` · ${elapsed}` : ''}`
      : `已完成${elapsed ? ` · ${elapsed}` : ''}`;
    const rows = [`<li><span>结果</span><em>${esc(resultText)}</em></li>`];
    if (execution.model_used) rows.push(`<li><span>模特</span><em>本次抽到 ${esc(execution.model_used)}</em></li>`);
    if (execution.title_note) rows.push(`<li><span>标题</span><em>${esc(execution.title_note)}</em></li>`);
    if (execution.error) rows.push(`<li><span>错误</span><em>${esc(execution.error)}</em></li>`);
    executionHtml = `<p class="prompt-help-kicker">执行情况</p><ul class="gen-brief-inputs">${rows.join('')}</ul>`;
  }
  const rebuilt = mode === 'record' && scene.rebuilt
    ? '<p class="prompt-help-aside">这次没有单独留下输入快照，参考图、输入和 Prompt 按这一页现在的配置显示。</p>'
    : '';
  body.innerHTML = `
    <p class="prompt-help-kicker">${esc(scene.mode_label || '')}</p>
    ${flow ? `<ol class="scene-flow">${flow}</ol>` : ''}
    ${figures.length ? `<div class="scene-figures">${figures.join('')}</div>` : ''}
    ${inputs ? `<p class="prompt-help-kicker">输入</p><ul class="gen-brief-inputs">${inputs}</ul>` : ''}
    ${prompts ? `<div class="scene-prompt-tools"><span class="prompt-help-kicker">Prompt</span><button type="button" class="btn btn-sm btn-ghost" id="scene-prompt-toggle">展开全部</button></div><div class="prompt-stack" id="scene-prompt-list">${prompts}</div>` : ''}
    ${scene.title_note ? `<p class="prompt-help-aside">${esc(scene.title_note)}</p>` : ''}
    ${executionHtml}
    ${finalHtml}
    ${rebuilt}`;
  _bindScenePrompts(body);
}

function _scenePromptPreview(text) {
  const line = (text || '').replace(/\s+/g, ' ').trim();
  if (!line || line === '（空）') return '（空）';
  return line.length > 72 ? `${line.slice(0, 72)}…` : line;
}

function _scenePromptHtml(item) {
  const sent = item.kind === 'sent';
  const used = !!item.used;
  const preview = _scenePromptPreview(item.text);
  const badge = sent ? '已发出' : (used ? '会进入' : '不进入');
  const klass = sent ? 'is-sent' : (used ? 'is-in' : 'is-out');
  return `<details class="scene-prompt ${klass}"${sent ? ' open' : ''}>
    <summary>
      <span class="scene-prompt-head">
        <span class="scene-prompt-title">${esc(item.tag || '')}</span>
        <span class="scene-prompt-badge">${badge}</span>
      </span>
      <span class="scene-prompt-meta">${esc(item.where || '')}${item.note ? ` · ${esc(item.note)}` : ''}</span>
      ${sent ? '' : `<span class="scene-prompt-preview">${esc(preview)}</span>`}
    </summary>
    <div class="scene-prompt-body">
      <button type="button" class="btn btn-sm btn-ghost scene-prompt-copy">复制</button>
      <pre class="scene-prompt-text">${esc(item.text || '')}</pre>
    </div>
  </details>`;
}

function _bindScenePrompts(body) {
  const list = body.querySelector('#scene-prompt-list');
  const toggle = body.querySelector('#scene-prompt-toggle');
  if (toggle && list) {
    const syncToggle = () => {
      const items = [...list.querySelectorAll('.scene-prompt')];
      toggle.textContent = items.length && items.every((el) => el.open) ? '收起全部' : '展开全部';
    };
    toggle.addEventListener('click', () => {
      const items = [...list.querySelectorAll('.scene-prompt')];
      const openAll = items.some((el) => !el.open);
      items.forEach((el) => { el.open = openAll; });
      syncToggle();
    });
    list.addEventListener('toggle', (e) => {
      if (e.target.classList?.contains('scene-prompt')) syncToggle();
    });
  }
  body.querySelectorAll('.scene-prompt-copy').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const text = btn.parentElement?.querySelector('.scene-prompt-text')?.textContent || '';
      try {
        await navigator.clipboard.writeText(text);
        btn.textContent = '已复制';
      } catch (_) {
        btn.textContent = '复制失败';
      }
      setTimeout(() => { btn.textContent = '复制'; }, 1200);
    });
  });
}

function _openGenScene(scene, mode) {
  if (!scene) return;
  _fillGenScene(scene, mode);
  showModal('modal-gen-scene');
}

let _sceneConfirming = false;
async function _confirmGenScene() {
  if (_sceneConfirming) return;
  const d = state.currentDraft;
  const page = d?.pages?.[state.currentPage];
  if (!d || !page) return;
  _sceneConfirming = true;
  const ok = $('#modal-gen-scene-ok');
  if (ok) ok.disabled = true;
  page.generation_scene = _generationScene(page, d);
  hideModal('modal-gen-scene');
  try {
    await submitGenerate('single', state.currentPage, null);
  } finally {
    _sceneConfirming = false;
    if (ok) ok.disabled = false;
  }
}

$('#btn-result-view')?.addEventListener('click', () => {
  const img = $('#result-img');
  if (img?.src) openLightbox(img.src);
});
$('#btn-result-download')?.addEventListener('click', () => {
  const img = $('#result-img');
  if (!img?.src) return;
  const a = document.createElement('a');
  a.href = img.src;
  a.download = `page_${state.currentPage + 1}.png`;
  document.body.appendChild(a);
  a.click();
  a.remove();
});
$('#btn-result-regen')?.addEventListener('click', () => { $('#btn-gen-page')?.click(); });

function _pctX(px) { return ((px / STORE_W) * 100).toFixed(3); }
function _pctY(px) { return ((px / STORE_H) * 100).toFixed(3); }

let _titleStylesCache = [];
let _layoutOptionsCache = [];
let _frameStylesCache = [];

function _optionHtml(options, selected) {
  return options.map((item) =>
    `<option value="${esc(item.id)}" ${item.id === selected ? 'selected' : ''}>${esc(item.label)}</option>`
  ).join('');
}

function _layoutPhone(layoutId) {
  return _layoutOptionsCache.find((item) => item.id === layoutId)?.phone || null;
}

function _placePhoneBox(el, phone) {
  if (!el || !phone) return;
  el.style.left = `${phone.x * 100}%`;
  el.style.top = `${phone.y * 100}%`;
  el.style.width = `${phone.w * 100}%`;
  el.style.height = `${phone.h * 100}%`;
  // 布局角是 PIL 逆时针为正；CSS 旋转顺时针为正，取负后和贴图一致。
  const angle = Number(phone.angle) || 0;
  el.style.transform = `rotate(${-angle}deg)`;
  el.style.transformOrigin = 'center center';
}

function _syncLayoutSchematic(layoutId) {
  _placePhoneBox($('#pe-layout-phone'), _layoutPhone(layoutId));
}

function _fillLayoutSelects(cfg) {
  const layoutEl = $('#pe-layout-id');
  const frameEl = $('#pe-frame-style');
  if (layoutEl) {
    const selected = cfg.layout_id || 'centered_top_bleed';
    layoutEl.innerHTML = _optionHtml(_layoutOptionsCache, selected)
      || `<option value="centered_top_bleed" selected>居中吸顶·底部溢出</option>`;
  }
  if (frameEl) {
    const selected = cfg.frame_style_id || 'auto';
    frameEl.innerHTML = _optionHtml(_frameStylesCache, selected)
      || `<option value="auto" selected>自动（跟随背景）</option>`;
  }
  _syncLayoutSchematic(cfg.layout_id || 'centered_top_bleed');
}

function _syncRenderModeUI(mode, cfg) {
  const layoutMode = mode === 'layout_decorate';
  const fanMode = mode === 'fan';
  const fixedMode = layoutMode || fanMode;
  $$('input[name="pe-render-mode"]').forEach((r) => { r.checked = r.value === mode; });
  const fields = $('#pe-layout-fields');
  if (fields) setHidden(fields, !fixedMode);
  const layoutSelect = $('#pe-layout-select-group');
  if (layoutSelect) setHidden(layoutSelect, !layoutMode);
  const schematic = $('#pe-layout-schematic')?.parentElement;
  if (schematic) setHidden(schematic, !layoutMode);
  const fanNote = $('#pe-fan-note');
  if (fanNote) setHidden(fanNote, !fanMode);
  const hint = $('#pe-render-mode-hint');
  if (hint) {
    if (fanMode) hint.textContent = '背景由 AI 出。机模用代码贴上。最后一步不画手机；要不要画标题看这一页的标题模式。';
    else if (layoutMode) hint.textContent = '先按布局贴上一台机模和标题，再让 AI 改装饰和人物。';
    else hint.textContent = '整图 AI 按参考图一次重画。布局贴图和三列错落会把截图位置定死。';
  }
  const shot = $('#pe-has-screenshot');
  if (shot) {
    shot.disabled = fixedMode;
    if (fixedMode) shot.checked = true;
  }
  if (fixedMode && cfg) _syncScreenshotGroupUI(true);
  else if (cfg) _syncScreenshotGroupUI(cfg.has_screenshot !== false);
  if (cfg) _syncScreenshotCountUI(cfg);
  const titleMode = cfg?.title_mode || 'separate';
  $$('input[name="pe-title-mode"]').forEach((r) => { r.checked = r.value === titleMode; });
  _syncTitleModeUI(titleMode);
  if (cfg) _syncDecorPromptVisibility(cfg);
}
function titleStyleOptions(selected) {
  return _titleStylesCache.map((s) =>
    `<option value="${s.id}" ${s.id === (selected || 'random') ? 'selected' : ''}>${esc(s.label)}</option>`
  ).join('') || '<option value="random" selected>随机</option>';
}

/* ═══════════════════════════════════════
   页面配置面板 — 常驻编辑，输入即生效
   ═══════════════════════════════════════ */
function _collectEditConfig() {
  const d = state.currentDraft;
  const idx = state.currentPage;
  const page = d?.pages?.[idx];
  if (!page) return null;
  const anchor = spreadAnchorPage(d, page);
  return anchor.config || (anchor.config = {});
}

function _commitCfg(field, value) {
  const d = state.currentDraft;
  const cfg = _collectEditConfig();
  if (!cfg) return;
  cfg[field] = value;
  const page = d?.pages?.[state.currentPage];
  if (page) _mirrorSpreadConfig(d, spreadAnchorPage(d, page));
  markDirty();
}

$('#pe-add-title')?.addEventListener('click', () => {
  const cfg = _collectEditConfig();
  if (!cfg) return;
  const list = displayTitles(cfg);
  if (list.length >= 4) return;
  const spot = _nextPlacement(list);
  list.push({ text: '', x: spot.x, y: spot.y, scale: spot.scale });
  _commitTitles(list);
});
$('#pe-title-list')?.addEventListener('click', (e) => {
  const pos = e.target.closest('[data-position-title]');
  if (pos) {
    _openTitleDrag(parseInt(pos.dataset.positionTitle, 10) || 0);
    return;
  }
  const btn = e.target.closest('[data-remove-title]');
  if (!btn) return;
  const index = parseInt(btn.dataset.removeTitle, 10);
  const cfg = _collectEditConfig();
  if (!cfg || Number.isNaN(index)) return;
  const list = displayTitles(cfg);
  list.splice(index, 1);
  _commitTitles(list);
});
$('#pe-title-list')?.addEventListener('input', (e) => {
  const input = e.target.closest('[data-title-field]');
  if (!input) return;
  const index = parseInt(input.dataset.titleIndex, 10);
  const cfg = _collectEditConfig();
  if (!cfg || Number.isNaN(index)) return;
  const list = displayTitles(cfg);
  const item = list[index];
  if (!item) return;
  const field = input.dataset.titleField;
  if (field === 'text') item.text = input.value;
  else if (field === 'x') item.x = Math.round(Number(input.value) || 0);
  else if (field === 'y') item.y = Math.round(Number(input.value) || 0);
  else if (field === 'scale') item.scale = _clampScale((Number(input.value) || 100) / 100);
  _commitTitles(list, { render: false });
});
$('#pe-prompt')?.addEventListener('input', (e) => _commitCfg('prompt', e.target.value));
$('#pe-prompt')?.addEventListener('blur', () => _syncDecorPromptVisibility(_collectEditConfig()));
$('#btn-prompt-help')?.addEventListener('mousedown', (e) => e.stopPropagation());
$('#btn-prompt-help')?.addEventListener('click', (e) => {
  e.preventDefault();
  e.stopPropagation();
  _openPromptHelp();
});
$$('#modal-prompt-help [data-prompt-help-mode]').forEach((btn) => {
  btn.addEventListener('click', () => _setPromptHelpMode(btn.dataset.promptHelpMode));
});
$('#modal-prompt-help-close')?.addEventListener('click', () => hideModal('modal-prompt-help'));
$('#modal-prompt-help-ok')?.addEventListener('click', () => hideModal('modal-prompt-help'));
$('#pe-ai-prompt')?.addEventListener('input', (e) => {
  _commitCfg('ai_prompt', e.target.value);
  _syncDecorPromptVisibility(_collectEditConfig());
});
$('#pe-bg-prompt')?.addEventListener('input', (e) => _commitCfg('bg_prompt', e.target.value));
$('#pe-decor-prompt')?.addEventListener('input', (e) => _commitCfg('decor_prompt', e.target.value));
$('#pe-screenshot-count')?.addEventListener('change', (e) => {
  const count = Math.min(4, Math.max(1, parseInt(e.target.value, 10) || 1));
  _commitCfg('screenshot_count', count);
});
$('#pe-has-screenshot')?.addEventListener('change', (e) => {
  const cfg = _collectEditConfig();
  if (cfg?.render_mode === 'layout_decorate' || cfg?.render_mode === 'fan') {
    e.target.checked = true;
    return;
  }
  _commitCfg('has_screenshot', e.target.checked);
  _syncScreenshotGroupUI(e.target.checked);
  if (cfg) _syncScreenshotCountUI(cfg);
  if (cfg) _refreshScreenshotStatus(cfg, state.currentDraft?.id);
});
$('#pe-has-model')?.addEventListener('change', (e) => {
  const cfg = _collectEditConfig();
  if (!cfg) return;
  if (e.target.checked) {
    const list = _modelSnapshot(cfg);
    if (!list.length) _commitModels([{ gender: 'female' }]);
    else {
      _syncModelGenderUI(true);
      _renderModelList(list);
    }
  } else {
    _commitModels([]);
  }
});
$('#pe-model-list')?.addEventListener('change', (e) => {
  if (e.target.type !== 'radio') return;
  const row = e.target.closest('[data-model-index]');
  if (!row) return;
  const index = parseInt(row.dataset.modelIndex, 10);
  const cfg = _collectEditConfig();
  if (!cfg || Number.isNaN(index)) return;
  const list = _modelSnapshot(cfg);
  if (!list[index]) return;
  list[index] = { gender: e.target.value === 'male' ? 'male' : 'female' };
  _commitModels(list);
});
$('#pe-model-list')?.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-remove-model]');
  if (!btn) return;
  const index = parseInt(btn.dataset.removeModel, 10);
  const cfg = _collectEditConfig();
  if (!cfg || Number.isNaN(index)) return;
  const list = _modelSnapshot(cfg);
  list.splice(index, 1);
  _commitModels(list);
});
$('#pe-add-model')?.addEventListener('click', () => {
  const cfg = _collectEditConfig();
  if (!cfg) return;
  const list = _modelSnapshot(cfg);
  if (list.length >= 4) return;
  list.push({ gender: 'female' });
  _commitModels(list);
});
$('#pe-layout-id')?.addEventListener('change', (e) => {
  _commitCfg('layout_id', e.target.value);
  _syncLayoutSchematic(e.target.value);
});
$('#pe-frame-style')?.addEventListener('change', (e) => _commitCfg('frame_style_id', e.target.value));
$$('input[name="pe-decorate-mode"]').forEach((r) => r.addEventListener('change', () => {
  const mode = document.querySelector('input[name="pe-decorate-mode"]:checked')?.value || 'edit';
  _commitCfg('decorate_mode', mode === 'overlay' ? 'overlay' : 'edit');
  _syncDecorPromptVisibility(_collectEditConfig());
}));
$$('input[name="pe-render-mode"]').forEach((r) => r.addEventListener('change', () => {
  const mode = document.querySelector('input[name="pe-render-mode"]:checked')?.value || 'ai_edit';
  _commitCfg('render_mode', mode);
  const cfg = _collectEditConfig();
  if (!cfg) return;
  if (mode === 'layout_decorate' || mode === 'fan') {
    if (mode === 'layout_decorate' && !cfg.layout_id) _commitCfg('layout_id', 'centered_top_bleed');
    if (!cfg.frame_style_id) _commitCfg('frame_style_id', 'auto');
    if (cfg.has_screenshot === false) {
      _commitCfg('has_screenshot', true);
      _refreshScreenshotStatus(cfg, state.currentDraft?.id);
    }
  }
  _fillLayoutSelects(cfg);
  _syncRenderModeUI(mode, cfg);
}));
$('#pe-title-style')?.addEventListener('change', (e) => _commitCfg('title_style', e.target.value));
$$('input[name="pe-title-mode"]').forEach((r) => r.addEventListener('change', () => {
  const mode = document.querySelector('input[name="pe-title-mode"]:checked')?.value || 'separate';
  _commitCfg('title_mode', mode);
  _syncTitleModeUI(mode);
}));
$$('input[name="pe-slogan-source"]').forEach((r) => r.addEventListener('change', () => {
  const mode = document.querySelector('input[name="pe-slogan-source"]:checked')?.value || 'manual';
  _commitCfg('slogan_mode', mode);
  _syncSloganSourceUI(mode);
}));
$$('input[name="pe-title-style-source"]').forEach((r) => r.addEventListener('change', () => {
  const source = document.querySelector('input[name="pe-title-style-source"]:checked')?.value || 'library';
  _commitCfg('title_style_source', source);
  _syncTitleStyleSourceUI(source);
}));
$('#pe-screenshot-file')?.addEventListener('change', async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  const d = state.currentDraft;
  const idx = state.currentPage;
  if (!d || idx == null) return;
  const fd = new FormData();
  fd.append('screenshot', file);
  try {
    const anchor = spreadAnchorPage(d, d.pages[idx]);
    const res = await apiForm(`/api/designer/drafts/${d.id}/pages/${anchor.index}/screenshot`, fd);
    const cfg = anchor.config || (anchor.config = {});
    cfg.screenshot = `screenshot_p${anchor.index}.png`;
    _mirrorSpreadConfig(d, anchor);
    d.version = res.version;
    $('#pe-screenshot-thumb').src = res.screenshot_url;
    $('#pe-screenshot-thumb').style.display = '';
    $('#pe-screenshot-name').textContent = cfg.screenshot;
    toast('截图已上传', 'ok');
  } catch (err) {
    toast('截图上传失败: ' + err.message);
  }
  e.target.value = '';
});

$('#btn-reanalyze-page')?.addEventListener('click', async () => {
  const idx = state.currentPage;
  const btn = $('#btn-reanalyze-page');
  btn.disabled = true;
  const orig = btn.textContent;
  btn.textContent = '⏳';
  await reanalyzePage(idx);
  btn.disabled = false;
  btn.textContent = orig;
});

/* ═══════════════════════════════════════
   标题拖拽弹窗：每一处一个框，选中后在旁边缩放
   ═══════════════════════════════════════ */
let _tdPlacements = [];
let _tdSelected = 0;
let _tdMode = '';
let _tdIndex = 0;
let _tdStartX = 0, _tdStartY = 0, _tdOrigL = 0, _tdOrigT = 0;
let _tdAnchorX = 0, _tdAnchorY = 0, _tdStartScale = 1, _tdStartDiag = 1;

function _tdBoxEl(index) {
  return document.querySelector(`#td-boxes .title-drag[data-td-index="${index}"]`);
}

function _markTdSelected() {
  document.querySelectorAll('#td-boxes .title-drag').forEach((el) => {
    const on = parseInt(el.dataset.tdIndex, 10) === _tdSelected;
    el.style.borderStyle = on ? 'solid' : 'dashed';
    el.style.zIndex = on ? '3' : '2';
  });
}

function _syncTdReadout() {
  const p = _tdPlacements[_tdSelected];
  const which = $('#td-which');
  const xEl = $('#td-x-display');
  const yEl = $('#td-y-display');
  if (which) which.textContent = `标题 ${_tdSelected + 1}`;
  if (xEl) xEl.textContent = p ? p.x : 0;
  if (yEl) yEl.textContent = p ? p.y : 0;
}

function _renderTdPicks() {
  const host = $('#td-picks');
  if (!host) return;
  host.innerHTML = _tdPlacements.map((_, i) =>
    `<button type="button" class="btn btn-sm ${i === _tdSelected ? 'btn-primary' : 'btn-ghost'}" data-td-pick="${i}">标题 ${i + 1}</button>`
  ).join('');
}

function _selectTd(index) {
  if (!_tdPlacements.length) return;
  _tdSelected = Math.max(0, Math.min(index, _tdPlacements.length - 1));
  _markTdSelected();
  _renderTdPicks();
  _syncTdReadout();
  _placeTdScale();
  _tdBoxEl(_tdSelected)?.focus();
}

/* 滑杆放在选中框右侧；右侧放不下就贴在框下方，避免被画布裁掉。 */
function _placeTdScale() {
  const slider = $('#td-scale');
  const canvas = $('#td-canvas');
  const p = _tdPlacements[_tdSelected];
  if (!slider || !canvas) return;
  if (!p) {
    slider.hidden = true;
    return;
  }
  slider.hidden = false;
  slider.value = String(Math.round(_clampScale(p.scale) * 100));
  const rect = canvas.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  const scale = _clampScale(p.scale);
  const boxW = rect.width * (TITLE_W * scale / STORE_W);
  const boxH = rect.height * (TITLE_H * scale / STORE_H);
  const boxLeft = rect.width * (p.x / STORE_W);
  const boxTop = rect.height * (p.y / STORE_H);
  const sliderW = 120;
  let left = boxLeft + boxW + 6;
  let top = boxTop;
  if (left + sliderW > rect.width - 4) {
    left = Math.max(4, Math.min(boxLeft, rect.width - sliderW - 4));
    top = boxTop + boxH + 6;
    if (top + 18 > rect.height) top = Math.max(4, boxTop - 22);
  }
  slider.style.left = `${left}px`;
  slider.style.top = `${top}px`;
}

function _paintTdBox(index) {
  const p = _tdPlacements[index];
  const box = _tdBoxEl(index);
  if (!p || !box) return;
  const scale = _clampScale(p.scale);
  p.scale = scale;
  box.style.left = `${((p.x / STORE_W) * 100).toFixed(3)}%`;
  box.style.top = `${((p.y / STORE_H) * 100).toFixed(3)}%`;
  box.style.width = `${((TITLE_W * scale / STORE_W) * 100).toFixed(3)}%`;
  box.style.height = `${((TITLE_H * scale / STORE_H) * 100).toFixed(3)}%`;
}

function _renderTdBoxes() {
  const host = $('#td-boxes');
  if (!host) return;
  if (_tdSelected >= _tdPlacements.length) _tdSelected = 0;
  host.innerHTML = _tdPlacements.map((p, i) => {
    const scale = _clampScale(p.scale);
    const left = (p.x / STORE_W) * 100;
    const top = (p.y / STORE_H) * 100;
    const width = (TITLE_W * scale / STORE_W) * 100;
    const height = (TITLE_H * scale / STORE_H) * 100;
    return `<div class="title-drag" data-td-index="${i}" tabindex="0"
      style="left:${left.toFixed(3)}%;top:${top.toFixed(3)}%;width:${width.toFixed(3)}%;height:${height.toFixed(3)}%;touch-action:none">
      标题 ${i + 1}
      <span data-td-handle="${i}" title="拖角缩放" style="position:absolute;right:0;bottom:0;width:16px;height:16px;cursor:nwse-resize;background:rgba(255,255,255,.92);border-radius:3px 0 3px 0"></span>
    </div>`;
  }).join('');
  _markTdSelected();
  _renderTdPicks();
  _syncTdReadout();
  _placeTdScale();
}

function _tdBegin(index, cx, cy, mode) {
  const p = _tdPlacements[index];
  const rect = $('#td-canvas')?.getBoundingClientRect();
  if (!p || !rect) return;
  _tdMode = mode;
  _tdIndex = index;
  _tdSelected = index;
  _tdStartX = cx;
  _tdStartY = cy;
  _tdOrigL = (p.x / STORE_W) * 100;
  _tdOrigT = (p.y / STORE_H) * 100;
  _tdAnchorX = rect.left + (p.x / STORE_W) * rect.width;
  _tdAnchorY = rect.top + (p.y / STORE_H) * rect.height;
  _tdStartScale = _clampScale(p.scale);
  _tdStartDiag = Math.hypot(cx - _tdAnchorX, cy - _tdAnchorY) || 1;
  _markTdSelected();
  _renderTdPicks();
  _tdBoxEl(index)?.classList.add('dragging');
  _syncTdReadout();
  _placeTdScale();
}

function _tdMoveTo(cx, cy) {
  const p = _tdPlacements[_tdIndex];
  const rect = $('#td-canvas')?.getBoundingClientRect();
  if (!p || !rect?.width || !rect.height) return;
  const scale = _clampScale(p.scale);
  const wPct = TITLE_W * scale / STORE_W * 100;
  const hPct = TITLE_H * scale / STORE_H * 100;
  const dxPct = (cx - _tdStartX) / rect.width * 100;
  const dyPct = (cy - _tdStartY) / rect.height * 100;
  const nl = Math.min(Math.max(0, _tdOrigL + dxPct), Math.max(0, 100 - wPct));
  const nt = Math.min(Math.max(0, _tdOrigT + dyPct), Math.max(0, 100 - hPct));
  p.x = Math.round(nl / 100 * STORE_W);
  p.y = Math.round(nt / 100 * STORE_H);
  _paintTdBox(_tdIndex);
  _syncTdReadout();
  _placeTdScale();
}

/* 当前对角距离相对按下时的初始对角距离，乘上开始时的比例，再夹到 0.25 和 2。宽高一起变。 */
function _tdResizeTo(cx, cy) {
  const p = _tdPlacements[_tdIndex];
  if (!p) return;
  const diag = Math.hypot(cx - _tdAnchorX, cy - _tdAnchorY);
  const ratio = diag / _tdStartDiag;
  p.scale = _clampScale(_tdStartScale * ratio);
  _paintTdBox(_tdIndex);
  _syncTdReadout();
  _placeTdScale();
}

function _tdEnd() {
  if (!_tdMode) return;
  _tdMode = '';
  document.querySelectorAll('#td-boxes .title-drag.dragging').forEach((el) => el.classList.remove('dragging'));
}

function _tdNudge(index, key, shift) {
  const p = _tdPlacements[index];
  if (!p) return;
  const step = shift ? 10 : 1;
  const scale = _clampScale(p.scale);
  const maxX = Math.max(0, STORE_W - TITLE_W * scale);
  const maxY = Math.max(0, STORE_H - TITLE_H * scale);
  let x = p.x;
  let y = p.y;
  if (key === 'ArrowLeft') x = Math.max(0, x - step);
  else if (key === 'ArrowRight') x = Math.min(maxX, x + step);
  else if (key === 'ArrowUp') y = Math.max(0, y - step);
  else if (key === 'ArrowDown') y = Math.min(maxY, y + step);
  else return false;
  p.x = Math.round(x);
  p.y = Math.round(y);
  _tdSelected = index;
  _paintTdBox(index);
  _markTdSelected();
  _syncTdReadout();
  _placeTdScale();
  return true;
}

function _openTitleDrag(selectedIndex) {
  const d = state.currentDraft;
  const idx = state.currentPage;
  if (!d?.pages?.[idx]) return;
  const cfg = spreadAnchorPage(d, d.pages[idx]).config || {};
  const layoutMode = cfg.render_mode === 'layout_decorate';
  const fanMode = cfg.render_mode === 'fan';
  const canvas = $('#td-canvas');
  canvas?.classList.toggle('td-canvas-schematic', layoutMode);
  const phone = $('#td-layout-phone');
  if (phone) setHidden(phone, !layoutMode);
  if (layoutMode) _placePhoneBox(phone, _layoutPhone(cfg.layout_id || 'centered_top_bleed'));
  const refSrc = d.pages[idx].ref_url || assetUrl(d.id, 'ref_p' + idx + '.png');
  $('#td-canvas-bg').src = layoutMode ? '' : refSrc;
  const hint = document.querySelector('#modal-title-drag p');
  if (hint) {
    const scaleNote = '拖右下角或旁边滑杆缩放 · 方向键微调（Shift 加速）';
    hint.textContent = fanMode
      ? `三列手机整组倾斜后贴在上半区。先选中一条再拖。${scaleNote}`
      : (layoutMode
        ? `白框是这一布局的机模。先选中一条，再把蓝框放到机模旁边的空位。${scaleNote}`
        : `先选中一条，再拖它的蓝框。${scaleNote}`);
  }
  _tdPlacements = displayTitles(cfg).map((item) => ({ ...item }));
  _tdSelected = Number.isFinite(selectedIndex) ? selectedIndex : 0;
  _tdMode = '';
  _renderTdBoxes();
  showModal('modal-title-drag');
  requestAnimationFrame(() => _placeTdScale());
}

$('#pe-open-drag')?.addEventListener('click', () => _openTitleDrag(0));
$('#td-picks')?.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-td-pick]');
  if (!btn) return;
  _selectTd(parseInt(btn.dataset.tdPick, 10) || 0);
});

$('#td-boxes')?.addEventListener('mousedown', (e) => {
  const box = e.target.closest?.('.title-drag');
  if (!box) return;
  e.preventDefault();
  const index = parseInt(box.dataset.tdIndex, 10) || 0;
  const mode = e.target.closest('[data-td-handle]') ? 'resize' : 'move';
  _tdBegin(index, e.clientX, e.clientY, mode);
  box.focus();
});
document.addEventListener('mousemove', (e) => {
  if (_tdMode === 'move') _tdMoveTo(e.clientX, e.clientY);
  else if (_tdMode === 'resize') _tdResizeTo(e.clientX, e.clientY);
});
document.addEventListener('mouseup', () => _tdEnd());

$('#td-boxes')?.addEventListener('touchstart', (e) => {
  const box = e.target.closest?.('.title-drag');
  if (!box) return;
  e.preventDefault();
  const t = e.touches[0];
  const index = parseInt(box.dataset.tdIndex, 10) || 0;
  const mode = e.target.closest('[data-td-handle]') ? 'resize' : 'move';
  _tdBegin(index, t.clientX, t.clientY, mode);
}, { passive: false });
document.addEventListener('touchmove', (e) => {
  if (!_tdMode) return;
  const t = e.touches[0];
  if (!t) return;
  if (_tdMode === 'move') _tdMoveTo(t.clientX, t.clientY);
  else _tdResizeTo(t.clientX, t.clientY);
}, { passive: true });
document.addEventListener('touchend', () => _tdEnd());

$('#td-boxes')?.addEventListener('keydown', (e) => {
  const box = e.target.closest?.('.title-drag');
  if (!box) return;
  const index = parseInt(box.dataset.tdIndex, 10);
  if (_tdNudge(index, e.key, e.shiftKey)) e.preventDefault();
});

$('#td-scale')?.addEventListener('input', (e) => {
  const p = _tdPlacements[_tdSelected];
  if (!p) return;
  p.scale = _clampScale(Number(e.target.value) / 100);
  _paintTdBox(_tdSelected);
  _syncTdReadout();
});
$('#td-scale')?.addEventListener('change', () => _placeTdScale());

$('#modal-td-cancel')?.addEventListener('click', () => hideModal('modal-title-drag'));
$('#modal-td-confirm')?.addEventListener('click', () => {
  _commitTitles(_tdPlacements.map((p) => ({
    text: p.text || '', x: p.x, y: p.y, scale: p.scale,
  })));
  hideModal('modal-title-drag');
});

/* ═══════════════════════════════════════
   重新分析（单页 / 全部）
   ═══════════════════════════════════════ */
async function reanalyzePage(idx) {
  const d = state.currentDraft;
  if (!d) return;
  try {
    const res = await apiJson(`/api/designer/drafts/${d.id}/analyze/${idx}`, { force: true });
    _applyAnalyzeResponse(d, d.pages[idx], res);
    d.version = res.version;
    if (state.currentPage === idx) renderPageEditor();
    toast(`页面 ${idx + 1} 重新分析完成`, 'ok');
  } catch (e) { toast(`重新分析失败：${e.message}`); }
}

$('#btn-reanalyze-all')?.addEventListener('click', async () => {
  const d = state.currentDraft;
  if (!d?.pages) return;
  const btn = $('#btn-reanalyze-all');
  btn.disabled = true; btn.textContent = '🔄 分析中…';
  for (let i = 0; i < d.pages.length; i++) {
    await reanalyzePage(i);
  }
  renderPageSelector();
  renderPageEditor();
  btn.disabled = false; btn.textContent = '🔄 重新分析全部';
});

/* 第二个分析配置入口（操作栏） */
$('#btn-analysis-config-2')?.addEventListener('click', () => {
  $('#btn-analysis-config')?.click();
});

/* ═══════════════════════════════════════
   生成 — 输入弹窗
   ═══════════════════════════════════════ */
let genScreenshotFiles = [];
let genTargetScope = 'all';
let genTargetIdx = null;

const genZone = $('#gen-screenshot-zone');
const genFileInput = $('#gen-screenshot-file');
const genPreview = $('#gen-screenshot-preview');
let genScreenshotUrls = [];

genZone.addEventListener('click', () => genFileInput.click());
genZone.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); genFileInput.click(); }
});
genZone.addEventListener('dragover', (e) => { e.preventDefault(); genZone.classList.add('dragover'); });
genZone.addEventListener('dragleave', () => genZone.classList.remove('dragover'));
genZone.addEventListener('drop', (e) => {
  e.preventDefault(); genZone.classList.remove('dragover');
  if (e.dataTransfer.files.length) setGenScreenshots([...e.dataTransfer.files]);
});
genFileInput.addEventListener('change', () => {
  if (genFileInput.files.length) setGenScreenshots([...genFileInput.files]);
  genFileInput.value = '';
});
$('#gen-screenshot-clear').addEventListener('click', () => {
  genScreenshotFiles = [];
  renderGenScreenshotPreview();
  refreshGenerateModalCopy();
  _updateGenConfirmBtn();
});
$('#gen-screenshot-list').addEventListener('click', (e) => {
  const rm = e.target.closest('[data-rm-ss]');
  if (!rm) return;
  const i = parseInt(rm.dataset.rmSs, 10);
  if (Number.isNaN(i)) return;
  genScreenshotFiles.splice(i, 1);
  renderGenScreenshotPreview();
  refreshGenerateModalCopy();
  _updateGenConfirmBtn();
});

function revokeGenScreenshotUrls() {
  for (const url of genScreenshotUrls) URL.revokeObjectURL(url);
  genScreenshotUrls = [];
}

function genNeedScreenshotPages() {
  const d = state.currentDraft;
  if (!d?.pages) return [];
  const targets = genTargetScope === 'single' && genTargetIdx != null
    ? [d.pages[genTargetIdx]].filter(Boolean)
    : d.pages;
  return targets.filter((p) => p?.config?.has_screenshot !== false);
}

function screenshotSlotLabel(i, need) {
  if (genScreenshotFiles.length === 1) return '全局备用';
  if (i < need.length) {
    const idx = need[i].index ?? i;
    return `第 ${idx + 1} 页`;
  }
  return '多余';
}

function renderGenScreenshotPreview() {
  revokeGenScreenshotUrls();
  const list = $('#gen-screenshot-list');
  const zoneText = $('#gen-screenshot-zone-text');
  const need = genNeedScreenshotPages();
  genZone.classList.toggle('has-files', genScreenshotFiles.length > 0);
  if (!genScreenshotFiles.length) {
    list.innerHTML = '';
    setHidden(genPreview, true);
    if (zoneText) zoneText.textContent = '拖拽一整套截图到此处，或点击选择（支持多张）';
    return;
  }
  list.innerHTML = genScreenshotFiles.map((f, i) => {
    const url = URL.createObjectURL(f);
    genScreenshotUrls.push(url);
    const label = screenshotSlotLabel(i, need);
    const extra = genScreenshotFiles.length >= 2 && i >= need.length;
    const title = esc(f.name).replace(/"/g, '&quot;');
    return `<div class="gen-screenshot-item${extra ? ' is-extra' : ''}" role="listitem">
      <img src="${url}" alt="${esc(label)}" />
      <span class="gen-ss-label" title="${title}">${esc(label)}</span>
      <button class="gen-ss-remove" type="button" data-rm-ss="${i}" aria-label="移除${esc(label)}">✕</button>
    </div>`;
  }).join('');
  setHidden(genPreview, false);
  if (zoneText) zoneText.textContent = `已选 ${genScreenshotFiles.length} 张，继续拖入或点击可追加`;
}

function setGenScreenshots(fileList) {
  const incoming = [...fileList].filter((f) => /\.(png|jpe?g|webp)$/i.test(f.name || ''));
  if (!incoming.length) return;
  for (const f of incoming) {
    const dup = genScreenshotFiles.some((x) => x.name === f.name && x.size === f.size && x.lastModified === f.lastModified);
    if (!dup) genScreenshotFiles.push(f);
  }
  renderGenScreenshotPreview();
  refreshGenerateModalCopy();
  _updateGenConfirmBtn();
}

function _updateGenConfirmBtn() {
  const d = state.currentDraft;
  if (!d) return;
  const targets = genTargetScope === 'single' && genTargetIdx != null
    ? [d.pages[genTargetIdx]] : d.pages;
  // 只有「需要展示截图」的页面才纳入截图完整性判断，
  // has_screenshot === false 的页面允许完全没有截图
  const needSS = targets.filter(p => p?.config?.has_screenshot !== false);
  const withSS = needSS.filter(p => p?.config?.screenshot).length;
  const allHavePageSS = withSS === needSS.length && needSS.length > 0;
  const canStart = needSS.length === 0
    || allHavePageSS
    || genScreenshotFiles.length > 0
    || (genTargetScope === 'all' && withSS > 0);
  $('#modal-gen-confirm').disabled = !canStart;
}

function refreshGenerateModalCopy() {
  const d = state.currentDraft;
  const visible = visiblePages(d);
  const total = genTargetScope === 'single' ? 1 : visible.length;
  const targets = genTargetScope === 'single' && genTargetIdx != null
    ? [d?.pages?.[genTargetIdx]].filter((p) => p && !isPageHidden(p))
    : visible;
  const needSS = targets.filter(p => p?.config?.has_screenshot !== false);
  const withSS = needSS.filter(p => p?.config?.screenshot).length;
  const skipCount = targets.length - needSS.length;
  const picked = genScreenshotFiles.length;

  let hint = '';
  if (needSS.length === 0) {
    hint = '所选页面均无需展示截图，可不上传';
  } else if (picked === 0 && withSS === needSS.length) {
    hint = `需要截图的 ${withSS} 页均已有独立截图，可不上传`;
  } else if (picked === 0) {
    hint = `${needSS.length} 页需要截图。传 1 张则缺图页面共用这一张；传多张则按这些页面的顺序逐页对应`;
    if (withSS > 0) hint += `（其中 ${withSS} 页已有独立截图，多张上传会按顺序覆盖）`;
  } else if (picked === 1) {
    hint = '已选 1 张：作为全局备用，还没有独立截图的页面都用这一张，已有逐页截图的不会被覆盖';
  } else if (picked === needSS.length) {
    hint = `已选 ${picked} 张：按顺序对应需要截图的 ${picked} 页`;
  } else if (picked < needSS.length) {
    hint = `已选 ${picked} 张：前 ${picked} 个需要截图的页面会用到；其余页若还没有自己的截图，会用第 1 张作备用`;
  } else {
    hint = `已选 ${picked} 张，需要截图的只有 ${needSS.length} 页，多出的不会使用`;
  }
  if (skipCount > 0 && needSS.length > 0) {
    hint += `（另有 ${skipCount} 页不展示截图）`;
  }
  $('#gen-screenshot-hint').textContent = hint;
  const singlePage = d?.pages?.[genTargetIdx];
  $('#gen-scope-hint').textContent = genTargetScope === 'single'
    ? `将生成页面 ${(singlePage?.index ?? genTargetIdx ?? 0) + 1}`
    : `将生成全部 ${total} 页`;
}

function openGenerateModal(scope, idx) {
  genTargetScope = scope;
  genTargetIdx = idx;
  genScreenshotFiles = [];
  $$('input[name="gen-scope"]').forEach((r) => {
    if (scope === 'single' && r.value === 'single') r.checked = true;
    else if (scope === 'all') r.checked = (r.value === 'all');
  });
  renderGenScreenshotPreview();
  refreshGenerateModalCopy();
  _updateGenConfirmBtn();
  showModal('modal-generate');
}

$('#btn-gen-all').addEventListener('click', () => {
  if (state.generating) return;
  openGenerateModal('all', null);
});

/* 「生成此页」先看现场再确认。缺截图时仍由后端拒绝，并 toast 提示去补。 */
const QUALITY_GATE_KEY = 'designer-quality-gate';
const qualitySwitch = $('#quality-gate-switch');
if (qualitySwitch) {
  qualitySwitch.checked = localStorage.getItem(QUALITY_GATE_KEY) === '1';
  qualitySwitch.addEventListener('change', () => {
    localStorage.setItem(QUALITY_GATE_KEY, qualitySwitch.checked ? '1' : '0');
  });
}

$('#btn-gen-page')?.addEventListener('click', () => {
  if (state.generating || _sceneConfirming) return;
  const d = state.currentDraft;
  const page = d?.pages?.[state.currentPage];
  if (!page) return;
  _openGenScene(_generationScene(page, d), 'confirm');
});
$('#btn-result-scene')?.addEventListener('click', () => {
  const d = state.currentDraft;
  const page = d?.pages?.[state.currentPage];
  _openGenScene(_sceneFromPage(page, d), 'record');
});
$('#modal-gen-scene-ok')?.addEventListener('click', () => { _confirmGenScene(); });
$('#modal-gen-scene-cancel')?.addEventListener('click', () => hideModal('modal-gen-scene'));
$('#modal-gen-scene-close')?.addEventListener('click', () => hideModal('modal-gen-scene'));

$('#modal-gen-cancel').addEventListener('click', () => hideModal('modal-generate'));

$$('input[name="gen-scope"]').forEach((r) => {
  r.addEventListener('change', () => {
    genTargetScope = r.value;
    if (r.value === 'single' && genTargetIdx == null) genTargetIdx = state.currentPage;
    renderGenScreenshotPreview();
    refreshGenerateModalCopy();
    _updateGenConfirmBtn();
  });
});

$('#modal-gen-confirm').addEventListener('click', async () => {
  hideModal('modal-generate');
  await submitGenerate(genTargetScope, genTargetIdx, genScreenshotFiles);
});

/* ── 提交生成任务（供「生成此页」直接提交 / 弹窗确认 共用） ──
   主题信息已在常驻面板独立保存到草稿，这里不再经手，只负责截图 + 生成范围。 */
async function submitGenerate(scope, idx, screenshotFiles) {
  const d = state.currentDraft;
  if (!d) return;
  await saveDraftQuiet();

  const files = Array.isArray(screenshotFiles)
    ? screenshotFiles
    : (screenshotFiles ? [screenshotFiles] : []);
  const fd = new FormData();
  if (files.length === 1) fd.append('screenshot', files[0]);
  else files.forEach((f) => fd.append('screenshots[]', f));
  const single = scope === 'single' && idx != null ? d.pages[idx] : null;
  if (single) {
    if (isPageHidden(single)) { toast('这一页已隐藏'); return; }
    fd.append('page_index', single.index);
    if ($('#quality-gate-switch')?.checked) fd.append('quality_gate', '1');
  }

  try {
    const res = await apiForm(`/api/designer/drafts/${d.id}/generate`, fd);
    toast('生成任务已提交', 'ok');
    const pageIndices = single ? [single.index] : visiblePages(d).map((p) => p.index);
    markPagesRunning(pageIndices, res.task_id);
    startTaskPolling(res.task_id, d.id);
    loadTasks(d.id);
  } catch (e) {
    toast('提交任务失败: ' + e.message);
  }
}

function markPagesRunning(indices, taskId) {
  const d = state.currentDraft;
  for (const i of indices) {
    const page = d?.pages?.find((p) => p.index === i);
    state.pageRuntime[i] = { status: 'running', taskId, brief: page?.generation_scene || null };
  }
  renderPageSelector();
  if (indices.includes(state.currentPage)) renderResultPanel();
}

/* ═══════════════════════════════════════
   任务轮询与面板
   ═══════════════════════════════════════ */
const _activePolls = new Map();
let _taskPollTimer = null;

function startTaskPolling(taskId, draftId) {
  if (_activePolls.has(taskId)) return;
  _activePolls.set(taskId, { draftId, status: 'queued' });
  if (!_taskPollTimer) {
    _taskPollTimer = setInterval(pollActiveTasks, 2500);
  }
  pollActiveTasks();
}

async function pollActiveTasks() {
  const toRemove = [];
  for (const [taskId, meta] of _activePolls) {
    try {
      const t = await api(`/api/designer/tasks/${taskId}`);
      meta.status = t.status;
      renderTaskItem(t);
      applyTaskToPageRuntime(t);
      if (t.status === 'done' || t.status === 'error') {
        toRemove.push(taskId);
        if (t.status === 'done') {
          onTaskDone(t);
        } else {
          toast(`任务失败：${t.error || '未知错误'}`);
        }
      }
    } catch (_) { toRemove.push(taskId); }
  }
  for (const id of toRemove) _activePolls.delete(id);
  if (_activePolls.size === 0 && _taskPollTimer) {
    clearInterval(_taskPollTimer);
    _taskPollTimer = null;
  }
}

/* 把任务的逐页结果同步进 state.pageRuntime，驱动页面选择条 / 结果面板实时刷新 */
function applyTaskToPageRuntime(t) {
  const d = state.currentDraft;
  if (!d || d.id !== t.draft_id) return;
  const resultsByIdx = new Map((t.results || []).map((r) => [r.index, r]));
  let currentPageTouched = false;
  for (const idx of (t.page_indices || [])) {
    const r = resultsByIdx.get(idx);
    if (r) {
      if (r.url) {
        // title_note 必须带过来：标题合成失败/未填 Slogan 时后端会给出说明，
        // 主结果面板需要显著提示，否则「✅ 已生成」会让人误以为标题也在图里
        // （实际图上完全没有标题文字），体感就是「标题被漏掉了」却查不到原因。
        state.pageRuntime[idx] = {
          status: 'done', url: r.url, taskId: t.id,
          titleNote: r.title_note || null,
          finalPrompt: r.final_prompt || null,
          intermediateUrl: r.intermediate_url || null,
          greenscreenRawUrl: r.greenscreen_raw_url || null,
          greenscreenKeyedUrl: r.greenscreen_keyed_url || null,
          elapsedSec: r.elapsed_sec ?? null,
        };
        const page = d.pages.find((p) => p.index === idx);
        if (page) {
          page.gen_url = r.url + (r.url.includes('?') ? '&' : '?') + 't=' + Date.now();
          if (r.intermediate_url) {
            page.intermediate_url = r.intermediate_url + (r.intermediate_url.includes('?') ? '&' : '?') + 't=' + Date.now();
          }
          const stamp = 't=' + Date.now();
          if (r.greenscreen_raw_url) {
            page.greenscreen_raw_url = r.greenscreen_raw_url + (r.greenscreen_raw_url.includes('?') ? '&' : '?') + stamp;
          }
          if (r.greenscreen_keyed_url) {
            page.greenscreen_keyed_url = r.greenscreen_keyed_url + (r.greenscreen_keyed_url.includes('?') ? '&' : '?') + stamp;
          }
          if (r.final_prompt) {
            page.sent_prompt = r.final_prompt;
            if (page.generation_scene && typeof page.generation_scene === 'object') {
              page.generation_scene.final_prompt = r.final_prompt;
              const picked = r.model_used ? String(r.model_used).split('/').pop() : '';
              if (picked) {
                const modelItem = (page.generation_scene.images || []).find((item) => item.name === '模特');
                if (modelItem) modelItem.detail = `本次抽到 ${picked}`;
              }
              page.generation_scene.execution = {
                status: 'done',
                elapsed_sec: r.elapsed_sec ?? null,
                title_note: r.title_note || '',
                model_used: picked,
                error: '',
              };
            }
          }
          if (r.elapsed_sec != null) page.elapsed_sec = r.elapsed_sec;
        }
      } else if (r.error) {
        state.pageRuntime[idx] = {
          status: 'error', error: r.error, taskId: t.id,
          elapsedSec: r.elapsed_sec ?? null,
        };
      }
    } else if (t.status === 'running' || t.status === 'queued') {
      const prev = state.pageRuntime[idx];
      state.pageRuntime[idx] = { status: 'running', taskId: t.id, brief: prev?.brief || null };
    }
    if (idx === state.currentPage) currentPageTouched = true;
  }
  renderPageSelector();
  if (currentPageTouched) renderResultPanel();
}

async function onTaskDone(task) {
  const results = task.results || [];
  const ok = results.filter(r => r.url && !r.error);
  const fail = results.filter(r => r.error);

  if (fail.length === 0) {
    toast(`✅ 全部 ${ok.length} 页生成成功`, 'ok');
  } else if (ok.length > 0) {
    toast(`⚠️ ${ok.length} 页成功，${fail.length} 页失败`, 'err');
  } else {
    toast(`❌ 全部 ${fail.length} 页生成失败`, 'err');
  }
}

async function loadTasks(draftId) {
  try {
    const tasks = await api(`/api/designer/tasks?draft_id=${encodeURIComponent(draftId || '')}`);
    renderTaskList(tasks);
    for (const t of tasks) {
      if (t.status === 'queued' || t.status === 'running') {
        startTaskPolling(t.id, t.draft_id);
      }
    }
  } catch (_) {}
}

function renderTaskList(tasks) {
  const tab = $('#drawer-tab');
  const el = $('#task-list');
  const countEl = $('#task-count');
  if (!el) return;
  setHidden(tab, tasks.length === 0);
  if (countEl) countEl.textContent = tasks.length;
  if (!tasks.length) {
    el.innerHTML = '<div class="task-empty">暂无生成任务</div>';
    return;
  }
  el.innerHTML = tasks.map((t) => _taskItemHtml(t)).join('');
}

/* ── 任务抽屉开关 ── */
function openTaskDrawer() {
  $('#task-drawer')?.classList.add('open');
  setHidden($('#drawer-backdrop'), false);
}
function closeTaskDrawer() {
  $('#task-drawer')?.classList.remove('open');
  setHidden($('#drawer-backdrop'), true);
}
$('#drawer-tab')?.addEventListener('click', openTaskDrawer);
$('#task-drawer-close')?.addEventListener('click', closeTaskDrawer);
$('#drawer-backdrop')?.addEventListener('click', closeTaskDrawer);

function renderTaskItem(task) {
  const existing = $(`#task-${task.id}`);
  if (existing) {
    existing.outerHTML = _taskItemHtml(task);
  } else {
    const el = $('#task-list');
    const empty = el?.querySelector('.task-empty');
    if (empty) empty.remove();
    el?.insertAdjacentHTML('afterbegin', _taskItemHtml(task));
  }
  const countEl = $('#task-count');
  if (countEl) countEl.textContent = $$('.task-item').length;
}

function _taskItemHtml(t) {
  const icons = { queued: '⏳', running: '⚙️', done: '✅', error: '❌' };
  const labels = { queued: '排队中', running: '生成中', done: '已完成', error: '失败' };
  const prog = t.progress || {};
  const pctW = prog.total ? Math.round((prog.done / prog.total) * 100) : 0;
  const scope = t.scope === 'single' ? '单页' : '全套';
  const timeStr = t.created_at ? new Date(t.created_at).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' }) : '';
  const pageTimes = (t.page_elapsed && t.page_elapsed.length)
    ? t.page_elapsed
    : (t.results || []).map((r) => ({ index: r.index, elapsed_sec: r.elapsed_sec, error: !!r.error }));
  const pageTimeText = pageTimes
    .filter((r) => r.elapsed_sec != null)
    .map((r) => `P${Number(r.index) + 1} ${_fmtSec(r.elapsed_sec)}`)
    .join(' · ');
  let totalText = '';
  if (t.started_at && t.finished_at) {
    const ms = new Date(t.finished_at) - new Date(t.started_at);
    if (Number.isFinite(ms) && ms >= 0) totalText = _fmtSec(Math.round(ms / 100) / 10);
  }
  const globalErr = t.error ? `<div class="task-error">❌ ${esc(t.error)}</div>` : '';

  const results = t.results || [];
  let resultsHtml = '';
  if (results.length > 0) {
    resultsHtml = `<div class="task-results">${results.map(r => {
      const promptBtn = r.final_prompt ? `<button class="btn-prompt-peek" title="查看 Prompt" data-page-index="${r.index}" data-prompt="${esc(r.final_prompt).replace(/"/g, '&quot;')}">📋</button>` : '';
      if (r.error) {
        const elapsed = r.elapsed_sec != null ? `<span class="task-result-elapsed">${r.elapsed_sec}s</span>` : '';
        return `<div class="task-result-item task-result-fail" title="${esc(r.error)}"><span class="task-result-label">P${r.index + 1}</span><span class="task-result-err">✗ ${esc(r.error).substring(0, 40)}</span>${elapsed}${promptBtn}</div>`;
      }
      if (r.url) {
        const titleNote = r.title_note ? `<span class="task-result-note" title="${esc(r.title_note)}">ℹ️ ${esc(r.title_note)}</span>` : '';
        const elapsed = r.elapsed_sec != null ? `<span class="task-result-elapsed">${r.elapsed_sec}s</span>` : '';
        return `<div class="task-result-item task-result-ok"><span class="task-result-label">P${r.index + 1}</span><img class="task-result-thumb zoomable" src="${r.url}" alt="P${r.index + 1}" loading="lazy" />${elapsed}${titleNote}${promptBtn}</div>`;
      }
      return `<div class="task-result-item"><span class="task-result-label">P${r.index + 1}</span><span>…</span></div>`;
    }).join('')}</div>`;
  }

  return `
  <div class="task-item" id="task-${t.id}" data-task-id="${t.id}">
    <span class="task-icon">${icons[t.status] || '❓'}</span>
    <div class="task-info">
      <div class="task-title">${esc(t.draft_name || '未命名')} · ${scope}</div>
      <div class="task-meta">
        <span>${timeStr}</span>
        <span>${prog.done || 0}/${prog.total || 0} 页</span>
        ${totalText ? `<span>用时 ${esc(totalText)}</span>` : ''}
        ${pageTimeText ? `<span>${esc(pageTimeText)}</span>` : ''}
      </div>
      ${t.status === 'running' ? `<div class="task-progress-bar"><div class="task-progress-fill" style="width:${pctW}%"></div></div>` : ''}
      ${globalErr}
      ${resultsHtml}
    </div>
    <span class="task-status ${t.status}">${labels[t.status] || t.status}</span>
  </div>`;
}

/* 点击任务项展开详情 */
$('#task-list')?.addEventListener('click', async (e) => {
  const promptBtn = e.target.closest('.btn-prompt-peek');
  if (promptBtn) {
    e.stopPropagation();
    const pageIndex = Number(promptBtn.dataset.pageIndex);
    const page = state.currentDraft?.pages?.find((item) => item.index === pageIndex);
    const scene = _sceneFromPage(page, state.currentDraft) || {
      mode_label: '已生成',
      flow: [],
      ref: null,
      images: [],
      prompts: [],
      title_note: '这次生成没有留下输入和参考图现场，下面是当时发出的全文。',
      final_prompt: promptBtn.dataset.prompt || '',
    };
    if (promptBtn.dataset.prompt) scene.final_prompt = promptBtn.dataset.prompt;
    _openGenScene(scene, 'record');
    return;
  }

  const item = e.target.closest('.task-item');
  if (!item) return;
  const taskId = item.dataset.taskId;
  if (!taskId) return;
  try {
    const task = await api(`/api/designer/tasks/${taskId}`);
    renderTaskItem(task);
  } catch (_) {}
});

/* ═══════════════════════════════════════
   保存 / 冲突 / 发布
   ═══════════════════════════════════════ */
async function saveDraftQuiet() {
  const d = state.currentDraft;
  if (!d) return;
  const payload = {
    client_version: d.version, pages: d.pages, name: d.name,
    product_doc: d.product_doc || '', product_doc_url: d.product_doc_url || '',
  };
  try {
    const res = await apiJson(`/api/designer/drafts/${d.id}`, payload, 'PUT');
    d.version = res.version;
  } catch (_) {}
}

$('#btn-save').addEventListener('click', () => saveDraft());

async function saveDraft(forceVersion) {
  const d = state.currentDraft;
  if (!d) return;
  const btn = $('#btn-save');
  btn.disabled = true;

  const payload = {
    client_version: forceVersion ?? d.version, pages: d.pages, name: d.name,
    product_doc: d.product_doc || '', product_doc_url: d.product_doc_url || '',
  };
  try {
    const res = await apiJson(`/api/designer/drafts/${d.id}`, payload, 'PUT');
    d.version = res.version;
    clearDirty();
    toast('已保存', 'ok');
    await loadDrafts();
  } catch (e) {
    if (e.status === 409 && e.body) {
      state.conflictVersion = e.body.current_version;
      $('#conflict-msg').textContent = e.body.message || '此草稿已被其他用户修改过，请刷新或强制保存。';
      showModal('modal-conflict');
    } else { toast('保存失败: ' + e.message); }
  } finally { btn.disabled = false; }
}

$('#hide-page-cancel')?.addEventListener('click', () => { pendingHideIndex = null; hideModal('modal-hide-page'); });
$('#hide-page-confirm')?.addEventListener('click', async () => {
  const index = pendingHideIndex;
  pendingHideIndex = null;
  hideModal('modal-hide-page');
  if (index == null) return;
  await setPageHidden(index, true);
});

$('#conflict-reload').addEventListener('click', async () => {
  hideModal('modal-conflict');
  await selectDraft(state.currentDraft.id);
  toast('已刷新为最新版本', 'ok');
});
$('#conflict-force').addEventListener('click', async () => {
  hideModal('modal-conflict');
  await saveDraft(state.conflictVersion);
});

/* 草稿发布过且模板文件仍在 → 走「更新已发布模板」；否则是首次发布 */
function _isPublishedLive(d) {
  return Boolean(d?.published_as && d.published_exists);
}

/* 按「更新 / 另存新模板 / 首次发布」三种形态刷新弹窗与按钮文案 */
function _syncPublishModal() {
  const d = state.currentDraft;
  const live = _isPublishedLive(d);
  const asNew = live && $('#pub-as-new').checked;
  const updating = live && !asNew;
  setHidden($('#pub-update-hint'), !updating);
  setHidden($('#pub-as-new-group'), !live);
  $('#modal-pub-title').textContent = updating ? `更新模板「${d.published_as}」` : '发布为模板';
  $('#modal-pub-confirm').textContent = updating ? '确认更新' : '确认发布';
  const idInput = $('#pub-template-id');
  idInput.readOnly = updating;
  if (updating) {
    idInput.value = d.published_as;
    $('#pub-label').value = d.published_label || d.name || '';
  } else if (asNew) {
    idInput.value = '';
    $('#pub-label').value = d.name || '';
  }
}

function _syncPublishButton() {
  const btn = $('#btn-publish');
  if (!btn) return;
  btn.textContent = _isPublishedLive(state.currentDraft) ? '📦 更新已发布模板' : '📦 发布为模板';
}

$('#pub-as-new')?.addEventListener('change', _syncPublishModal);

let publishDespitePrompt = false;
let publishDespiteStale = false;

const _PROMPT_ISSUE_KINDS = {
  theme: '主题',
  copy: '标题文案',
  styling: '人物造型',
  decoration: '装饰',
  brand_color: '品牌色',
};

function _clearPublishIssues() {
  publishDespitePrompt = false;
  const box = $('#pub-prompt-issues');
  const list = $('#pub-prompt-issue-list');
  const cancel = $('#modal-pub-cancel');
  if (box) setHidden(box, true);
  if (list) list.innerHTML = '';
  if (cancel) cancel.textContent = '取消';
}

function _showPublishIssues(issues) {
  publishDespitePrompt = true;
  const list = $('#pub-prompt-issue-list');
  const rows = (issues || []).map((item) => {
    const pageNo = (Number(item.page_index) || 0) + 1;
    const kind = _PROMPT_ISSUE_KINDS[item.kind] || '';
    const where = [`第 ${pageNo} 页`, item.label || '', kind].filter(Boolean).join(' · ');
    return `<li class="pub-issue"><div class="pub-issue-where">${esc(where)}</div><div>${esc(item.reason || '')}</div><p class="pub-issue-quote">${esc(item.quote || '')}</p></li>`;
  });
  if (list) {
    list.innerHTML = rows.join('') || '<li class="pub-issue">Prompt 写死了应该随产品变化的内容。</li>';
  }
  const box = $('#pub-prompt-issues');
  if (box) setHidden(box, false);
  const cancel = $('#modal-pub-cancel');
  if (cancel) cancel.textContent = '返回修改';
}

$('#btn-publish').addEventListener('click', () => {
  const d = state.currentDraft;
  if (!d) return;
  $('#pub-template-id').value = '';
  $('#pub-label').value = d.name || '';
  $('#pub-as-new').checked = false;
  _clearPublishIssues();
  publishDespiteStale = false;
  _syncPublishModal();
  showModal('modal-publish');
});
$('#modal-pub-cancel').addEventListener('click', () => hideModal('modal-publish'));

$('#modal-pub-confirm').addEventListener('click', async () => {
  const d = state.currentDraft;
  if (!d) return;
  const live = _isPublishedLive(d);
  const updating = live && !$('#pub-as-new').checked;
  const templateId = $('#pub-template-id').value.trim();
  const label = $('#pub-label').value.trim();
  if (!templateId) { toast('请填写模板 ID'); return; }
  if (!label) { toast('请填写模板名称'); return; }

  const btn = $('#modal-pub-confirm');
  const acknowledge = publishDespitePrompt;
  const acknowledgeStale = publishDespiteStale;
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner"></span> ${updating ? '更新中…' : '发布中…'}`;
  try {
    await saveDraftQuiet();
    const res = await apiJson(`/api/designer/drafts/${d.id}/publish`, {
      template_id: templateId, label, overwrite: updating, acknowledge,
      acknowledge_stale: acknowledgeStale,
    });
    hideModal('modal-publish');
    clearDirty();
    const done = updating ? '模板已更新！' : '发布成功！';
    const note = res.prompt_check === 'skipped' ? ' 这次 Prompt 检查没有完成。' : '';
    toast(done + note, 'ok');
    await loadDrafts();
    await selectDraft(d.id);
  } catch (e) {
    if (e.body && (e.body.error === 'analysis_stale' || e.body.analysis_stale)) {
      publishDespiteStale = true;
      toast('连页分析已过期。再点一次发布会沿用当前 Prompt。');
    }
    if (e.body && e.body.error === 'prompt_locked') _showPublishIssues(e.body.issues);
    else if (!(e.body && (e.body.error === 'analysis_stale' || e.body.analysis_stale))) {
      toast((updating ? '更新失败: ' : '发布失败: ') + e.message);
    }
  }
  finally {
    btn.disabled = false;
    btn.textContent = publishDespitePrompt
      ? '仍要发布'
      : (updating ? '确认更新' : '确认发布');
  }
});

/* ═══════════════════════════════════════
   新建草稿模态框
   ═══════════════════════════════════════ */
let newDraftFiles = [];

$('#btn-new-draft').addEventListener('click', () => {
  $('#new-draft-name').value = '';
  newDraftFiles = [];
  renderUploadTags();
  showModal('modal-new');
});
$('#modal-new-cancel').addEventListener('click', () => hideModal('modal-new'));

const uploadZone = $('#upload-zone');
const fileInput = $('#new-draft-files');

uploadZone.addEventListener('click', () => fileInput.click());
uploadZone.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fileInput.click(); }
});
uploadZone.addEventListener('dragover', (e) => { e.preventDefault(); uploadZone.classList.add('dragover'); });
uploadZone.addEventListener('dragleave', () => uploadZone.classList.remove('dragover'));
uploadZone.addEventListener('drop', (e) => {
  e.preventDefault(); uploadZone.classList.remove('dragover');
  addFiles(e.dataTransfer.files);
});
fileInput.addEventListener('change', () => { addFiles(fileInput.files); fileInput.value = ''; });

function addFiles(fileList) {
  for (const f of fileList) {
    if (!newDraftFiles.find((x) => x.name === f.name && x.size === f.size)) newDraftFiles.push(f);
  }
  renderUploadTags();
}

function renderUploadTags() {
  const container = $('#upload-file-tags');
  container.innerHTML = newDraftFiles.map((f, i) =>
    `<span class="upload-file-tag" role="listitem">${esc(f.name)}<button class="remove" data-rm-idx="${i}" type="button" aria-label="移除 ${esc(f.name)}">✕</button></span>`
  ).join('');
}

$('#upload-file-tags').addEventListener('click', (e) => {
  const rm = e.target.closest('[data-rm-idx]');
  if (rm) { newDraftFiles.splice(parseInt(rm.dataset.rmIdx, 10), 1); renderUploadTags(); }
});

$('#modal-new-confirm').addEventListener('click', async () => {
  const name = $('#new-draft-name').value.trim();
  if (!name) { toast('请输入草稿名称'); return; }
  if (!newDraftFiles.length) { toast('请上传至少一个文件'); return; }
  const btn = $('#modal-new-confirm');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> 创建中…';
  const fd = new FormData();
  fd.append('name', name);
  newDraftFiles.forEach((f) => fd.append('files[]', f));
  try {
    const res = await apiForm('/api/designer/drafts', fd);
    hideModal('modal-new');
    newDraftFiles = [];
    toast('草稿已创建', 'ok');
    await loadDrafts();
    await selectDraft(res.id);
  } catch (e) { toast('创建失败: ' + e.message); }
  finally { btn.disabled = false; btn.textContent = '创建'; }
});

/* ═══════════════════════════════════════
   模态框通用
   ═══════════════════════════════════════ */
let _modalReturnFocus = null;

function _promptHelpModeKey(cfg) {
  const layout = cfg?.render_mode === 'layout_decorate' || cfg?.render_mode === 'fan';
  if (!layout) return 'ai';
  return cfg?.decorate_mode === 'overlay' ? 'overlay' : 'edit';
}

function _setPromptHelpMode(key) {
  const current = _promptHelpModeKey(_collectEditConfig());
  $$('#modal-prompt-help [data-prompt-help-mode]').forEach((btn) => {
    const on = btn.dataset.promptHelpMode === key;
    btn.classList.toggle('is-on', on);
    btn.setAttribute('aria-selected', on ? 'true' : 'false');
    const badge = btn.querySelector('.prompt-help-now');
    if (badge) setHidden(badge, btn.dataset.promptHelpMode !== current);
  });
  $$('#modal-prompt-help [data-prompt-help-panel]').forEach((panel) => {
    setHidden(panel, panel.dataset.promptHelpPanel !== key);
  });
}

function _openPromptHelp() {
  const key = _promptHelpModeKey(_collectEditConfig());
  _setPromptHelpMode(key);
  showModal('modal-prompt-help');
  const active = document.querySelector(`#modal-prompt-help [data-prompt-help-mode="${key}"]`);
  if (active) requestAnimationFrame(() => active.focus());
}

function showModal(id) {
  const el = document.getElementById(id);
  _modalReturnFocus = document.activeElement;
  el.classList.add('show');
  el.addEventListener('click', modalBackdropClose);
  const focusable = el.querySelector('input:not([hidden]):not([disabled]):not([tabindex="-1"]), button:not([disabled]), [tabindex="0"]');
  if (focusable) requestAnimationFrame(() => focusable.focus());
}

function hideModal(id) {
  const el = document.getElementById(id);
  el.classList.remove('show');
  el.removeEventListener('click', modalBackdropClose);
  if (_modalReturnFocus) { _modalReturnFocus.focus(); _modalReturnFocus = null; }
}

function modalBackdropClose(e) {
  if (e.target === e.currentTarget) e.currentTarget.classList.remove('show');
}

document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    $$('.modal-backdrop.show').forEach((m) => m.classList.remove('show'));
    closeTaskDrawer();
  }
});

/* ═══════════════════════════════════════
   Lightbox 大图预览
   ═══════════════════════════════════════ */
const lightbox = $('#lightbox');
const lightboxImg = $('#lightbox-img');

function openLightbox(src) {
  lightboxImg.src = src;
  setHidden(lightbox, false);
  requestAnimationFrame(() => lightbox.classList.add('show'));
}

function closeLightbox() {
  lightbox.classList.remove('show');
  setTimeout(() => { setHidden(lightbox, true); lightboxImg.src = ''; }, 200);
}

lightbox.addEventListener('click', (e) => {
  if (e.target === lightbox) closeLightbox();
});
$('#lightbox-close').addEventListener('click', closeLightbox);
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && !lightbox.hidden) { closeLightbox(); e.stopPropagation(); }
}, true);

document.addEventListener('click', (e) => {
  const img = e.target.closest('img.zoomable');
  if (img && img.src) openLightbox(img.src);
});

/* ═══════════════════════════════════════
   初始化
   ═══════════════════════════════════════ */
async function loadTitleStyles() {
  try {
    _titleStylesCache = await api('/api/designer/title-styles');
  } catch (_) {
    _titleStylesCache = [{ id: 'random', label: '随机' }];
  }
}

async function loadLayoutOptions() {
  try {
    const data = await api('/api/designer/layout-options');
    _layoutOptionsCache = data.layouts || [];
  } catch (_) {
    _layoutOptionsCache = [];
  }
  try {
    const data = await api('/api/frame_styles');
    _frameStylesCache = data.frame_styles || [];
  } catch (_) {
    _frameStylesCache = [];
  }
}

document.addEventListener('DOMContentLoaded', async () => {
  await loadTitleStyles();
  await loadLayoutOptions();
  await loadDrafts();
  showStage('empty');
});
