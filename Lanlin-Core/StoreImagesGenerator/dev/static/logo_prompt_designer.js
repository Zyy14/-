(() => {
  'use strict';

  const $ = (sel) => document.querySelector(sel);
  const themeSelect = $('#theme-select');
  const newThemeBtn = $('#new-theme-btn');
  const newThemeRow = $('#new-theme-row');
  const newThemeInput = $('#new-theme-input');
  const confirmNewTheme = $('#confirm-new-theme');
  const cancelNewTheme = $('#cancel-new-theme');
  const themeFormatHint = $('#theme-format-hint');
  const existingThemeInfo = $('#existing-theme-info');
  const analysisForm = $('#analysis-form');
  const analyzeBtn = $('#analyze-btn');
  const analysisStatus = $('#analysis-status');
  const fileDrop = $('#file-drop');
  const uploadPreview = $('#upload-preview');
  const previewImage = $('#preview-image');
  const clearFileBtn = $('#clear-file');
  const seedList = $('#seed-list');
  const dimensionStatus = $('#dimension-status');
  const dimensionList = $('#dimension-list');
  const existingDimensions = $('#existing-dimensions');
  const existingDimCount = $('#existing-dim-count');
  const existingDimList = $('#existing-dim-list');
  const toggleExistingBtn = $('#toggle-existing');
  const addDimensionBtn = $('#add-dimension-btn');
  const previewForm = $('#preview-form');
  const previewOutput = $('#preview-output');
  const promptPreview = $('#prompt-preview');
  const generateBtn = $('#generate-btn');
  const generationPreview = $('#generation-preview');
  const generationStatus = $('#generation-status');
  const generatedImages = $('#generated-images');
  const publishForm = $('#publish-form');
  const publishStatus = $('#publish-status');
  const comboPanel = $('#combo-panel');
  const comboList = $('#combo-list');
  const randomizeBtn = $('#randomize-btn');

  const THEME_RE = /^[a-z][a-z0-9_-]{0,127}$/;

  const templatePanel = $('#template-suggestions');
  const templateList = $('#template-list');

  const state = {
    currentStep: 1,
    theme: '',
    seedIds: new Set(),
    // 工作区（持久化批次）
    batchId: null,
    batchVersion: null,
    dimensions: [],
    workspaceLoaded: false,
    // 当次分析
    assetId: null,
    analysisId: null,
    lastMergeSummary: null,
    // 维度模板
    templates: [],
    // 每个维度手动/随机选定的 option_id（供预览、生成使用）
    selections: {},
    // 发布
    draftVersion: null,
  };

  // ── Helpers ──
  function randomId(prefix) {
    if (window.crypto && typeof window.crypto.randomUUID === 'function') {
      return `${prefix}${window.crypto.randomUUID().replace(/-/g, '').slice(0, 8)}`;
    }
    let hex = '';
    while (hex.length < 8) hex += Math.floor(Math.random() * 16).toString(16);
    return `${prefix}${hex}`;
  }

  function errorMsg(body, fallback) {
    return (body && body.error && body.error.message) || fallback;
  }

  async function api(url, options) {
    try {
      const res = await fetch(url, options);
      let body = null;
      try { body = await res.json(); } catch (_) { body = null; }
      return { ok: res.ok, status: res.status, body };
    } catch (_) {
      return { ok: false, status: 0, body: { error: { message: '网络异常，请重试' } } };
    }
  }

  function setStatus(el, text, type) {
    el.textContent = text;
    el.className = 'status-msg' + (type ? ` ${type}` : '');
  }

  function setEmptyState(container, message) {
    container.innerHTML = `<p class="empty-state">${message}</p>`;
  }

  // ── Wizard ──
  function goToStep(step) {
    if (step < 1 || step > 3) return;
    state.currentStep = step;
    document.querySelectorAll('.wizard-panel').forEach((p) => {
      p.classList.toggle('active', p.id === `step-${step}`);
    });
    document.querySelectorAll('.wizard-step').forEach((btn) => {
      const s = Number(btn.dataset.step);
      btn.classList.toggle('active', s === step);
      btn.classList.toggle('done', s < step);
    });
  }

  document.querySelectorAll('.wizard-step').forEach((btn) => {
    btn.addEventListener('click', () => {
      const t = Number(btn.dataset.step);
      if (t === 1) goToStep(1);
      else if (t === 2 && state.workspaceLoaded) goToStep(2);
      else if (t === 3 && state.dimensions.length) goToStep(3);
    });
  });
  $('#next-to-2').addEventListener('click', () => goToStep(2));
  $('#next-to-3').addEventListener('click', () => goToStep(3));
  $('#back-to-1').addEventListener('click', () => goToStep(1));
  $('#back-to-2').addEventListener('click', () => goToStep(2));

  function updateNavState() {
    $('#next-to-2').disabled = !state.workspaceLoaded;
    $('#next-to-3').disabled = !state.dimensions.length;
    addDimensionBtn.hidden = !state.batchId;
  }

  // ── 主题切换 → 加载工作区 ──
  let workspaceAbort = null;

  async function loadWorkspace() {
    if (!state.theme || !THEME_RE.test(state.theme)) {
      state.workspaceLoaded = false;
      state.batchId = null;
      state.dimensions = [];
      existingThemeInfo.hidden = true;
      existingDimensions.hidden = true;
      renderDimensions();
      updateNavState();
      return;
    }
    if (workspaceAbort) workspaceAbort.abort();
    const ctrl = new AbortController();
    workspaceAbort = ctrl;

    existingThemeInfo.textContent = '正在加载工作区…';
    existingThemeInfo.hidden = false;
    existingThemeInfo.className = 'field-note info';

    const res = await api(
      `/api/logo-prompts/v2/themes/${encodeURIComponent(state.theme)}/workspace`,
      { signal: ctrl.signal },
    ).catch(() => ({ ok: false, body: null }));

    if (ctrl.signal.aborted) return;
    workspaceAbort = null;

    if (!res.ok) {
      existingThemeInfo.textContent = '工作区加载失败';
      existingThemeInfo.className = 'field-note warn';
      state.workspaceLoaded = false;
      updateNavState();
      return;
    }

    state.batchId = res.body.batch_id;
    state.batchVersion = res.body.version;
    state.dimensions = res.body.dimensions || [];
    state.workspaceLoaded = true;

    const n = state.dimensions.length;
    if (n > 0) {
      existingThemeInfo.innerHTML = `工作区已加载，当前有 <strong>${n}</strong> 个维度（含预设模板）。可直接 <a href="#" id="skip-to-edit">进入编辑 →</a>，或上传图片追加分析。`;
      existingThemeInfo.className = 'field-note info';
      setTimeout(() => {
        const skipLink = document.getElementById('skip-to-edit');
        if (skipLink) skipLink.addEventListener('click', (e) => { e.preventDefault(); goToStep(2); });
      }, 0);
    } else {
      existingThemeInfo.textContent = '工作区为空，上传 Logo 图片开始分析。';
      existingThemeInfo.className = 'field-note info';
    }
    renderDimensions();
    renderTemplates();
    updateNavState();
  }

  // ── 维度模板 ──
  async function loadTemplates() {
    if (!state.theme || !THEME_RE.test(state.theme)) {
      state.templates = [];
      state.extraTemplates = [];
      templatePanel.hidden = true;
      return;
    }
    const res = await api(`/api/logo-prompts/v2/dimension-templates?theme=${encodeURIComponent(state.theme)}`);
    if (res.ok) {
      state.templates = res.body.recommended || [];
      state.extraTemplates = res.body.extra || [];
    } else {
      state.templates = [];
      state.extraTemplates = [];
    }
    renderTemplates();
  }

  function _renderChips(container, list, existingIds) {
    for (const tmpl of list) {
      const wrap = document.createElement('div');
      wrap.className = 'template-chip-wrap';

      const chip = document.createElement('button');
      chip.className = 'template-chip';
      const already = existingIds.has(tmpl.id);
      if (already) chip.classList.add('added');
      const optCount = (tmpl.options || []).length;
      chip.innerHTML = `<span class="chip-icon">${already ? '✓' : '+'}</span>${tmpl.name_zh}（${optCount} 个选项）`;
      chip.title = tmpl.description_zh || tmpl.name_zh;
      if (!already) {
        chip.addEventListener('click', () => addTemplateToWorkspace(tmpl));
      }
      wrap.appendChild(chip);

      // 从「可用维度模板」面板移除：只影响当前主题以后的推荐，不影响已经加进
      // 工作区的同名维度（那个删除走 Step 2 卡片上现有的「删除」按钮）。
      const delBtn = document.createElement('button');
      delBtn.type = 'button';
      delBtn.className = 'template-chip-del';
      delBtn.title = `不再在「${state.theme}」主题下推荐这个模板`;
      delBtn.textContent = '×';
      delBtn.addEventListener('click', () => hideTemplate(tmpl));
      wrap.appendChild(delBtn);

      container.appendChild(wrap);
    }
  }

  async function hideTemplate(tmpl) {
    if (!confirm(`确定不再在「${state.theme}」主题下推荐维度模板「${tmpl.name_zh}」吗？\n只影响当前主题，其他主题不受影响；已加入工作区的同名维度也不会被删除。`)) {
      return;
    }
    const res = await api(`/api/logo-prompts/v2/dimension-templates/${encodeURIComponent(tmpl.id)}?theme=${encodeURIComponent(state.theme)}`, {
      method: 'DELETE',
    });
    if (res.ok) {
      state.templates = state.templates.filter((t) => t.id !== tmpl.id);
      state.extraTemplates = state.extraTemplates.filter((t) => t.id !== tmpl.id);
      renderTemplates();
    } else {
      setStatus(dimensionStatus, errorMsg(res.body, '隐藏模板失败'), 'error');
    }
  }

  function renderTemplates() {
    const all = [...state.templates, ...state.extraTemplates];
    if (!all.length) { templatePanel.hidden = true; return; }
    const existingIds = new Set(state.dimensions.map((d) => d.id));
    templatePanel.hidden = false;
    templateList.innerHTML = '';

    if (state.templates.length) {
      const label = document.createElement('div');
      label.className = 'template-group-label';
      label.textContent = '推荐维度';
      templateList.appendChild(label);
      _renderChips(templateList, state.templates, existingIds);
    }
    if (state.extraTemplates.length) {
      const label = document.createElement('div');
      label.className = 'template-group-label';
      label.textContent = '更多可选';
      templateList.appendChild(label);
      _renderChips(templateList, state.extraTemplates, existingIds);
    }
  }

  async function addTemplateToWorkspace(tmpl) {
    if (!state.batchId) {
      setStatus(dimensionStatus, '请先加载工作区', 'error');
      return;
    }
    const ops = [
      { op: 'add_dimension', dimension_id: tmpl.id, name_zh: tmpl.name_zh, prompt_fragment: (tmpl.options && tmpl.options[0]) ? tmpl.options[0].prompt_fragment : '' },
    ];
    const extraOpts = (tmpl.options || []).slice(1);
    for (const opt of extraOpts) {
      ops.push({
        op: 'add_option', dimension_id: tmpl.id,
        option_id: opt.id || randomId('opt-'),
        name_zh: opt.name_zh || '', prompt_fragment: opt.prompt_fragment,
      });
    }
    if (tmpl.options && tmpl.options[0]) {
      const first = tmpl.options[0];
      ops.push({
        op: 'add_option', dimension_id: tmpl.id,
        option_id: first.id || randomId('opt-'),
        name_zh: first.name_zh || '', prompt_fragment: first.prompt_fragment,
      });
    }
    await patchCandidate(ops);
    renderTemplates();
  }

  // ── AI 推荐维度 ──
  const aiSuggestBtn = $('#ai-suggest-btn');
  const aiSuggestStatus = $('#ai-suggest-status');
  const aiSuggestions = $('#ai-suggestions');
  const aiRefFile = $('#ai-ref-file');
  const aiRefName = $('#ai-ref-name');

  let aiRefAssetId = null;

  aiRefFile.addEventListener('change', () => {
    const file = aiRefFile.files[0];
    if (file) {
      aiRefName.textContent = `📎 ${file.name}`;
      aiRefAssetId = null;
    } else {
      aiRefName.textContent = '';
    }
  });

  aiSuggestBtn.addEventListener('click', async () => {
    if (!state.theme || !THEME_RE.test(state.theme)) return;
    aiSuggestBtn.disabled = true;
    aiSuggestions.hidden = true;

    // 如果用户在 AI 推荐区域选了图片，先上传
    const refFile = aiRefFile.files[0];
    let assetIdForSuggest = aiRefAssetId || state.assetId;

    if (refFile && !aiRefAssetId) {
      setStatus(aiSuggestStatus, '⏳ 正在上传示意图…', 'loading');
      const fd = new FormData();
      fd.append('file', refFile);
      const uploadRes = await api('/api/logo-prompts/v2/assets', { method: 'POST', body: fd });
      if (!uploadRes.ok) {
        setStatus(aiSuggestStatus, errorMsg(uploadRes.body, '示意图上传失败'), 'error');
        aiSuggestBtn.disabled = false;
        return;
      }
      aiRefAssetId = uploadRes.body.asset_id;
      assetIdForSuggest = aiRefAssetId;
    }

    const withImage = !!assetIdForSuggest;
    setStatus(aiSuggestStatus,
      withImage
        ? '⏳ AI 正在分析示意图并推荐维度…'
        : '⏳ AI 正在根据主题推荐维度…',
      'loading');

    const existingIds = state.dimensions.map((d) => d.id);
    const payload = { existing_ids: existingIds, count: 3 };
    if (assetIdForSuggest) payload.asset_id = assetIdForSuggest;

    const res = await api(`/api/logo-prompts/v2/themes/${encodeURIComponent(state.theme)}/suggest-dimensions`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    aiSuggestBtn.disabled = false;

    if (!res.ok) {
      setStatus(aiSuggestStatus, errorMsg(res.body, 'AI 推荐失败'), 'error');
      return;
    }
    const dims = res.body.suggestions || [];
    if (!dims.length) {
      setStatus(aiSuggestStatus, 'AI 未返回新维度建议', 'info');
      return;
    }
    const label = withImage ? '（基于示意图）' : '';
    setStatus(aiSuggestStatus, `✅ 推荐了 ${dims.length} 个新维度${label}，点击添加`, 'success');
    renderAiSuggestions(dims);
  });

  function renderAiSuggestions(dims) {
    aiSuggestions.innerHTML = '';
    aiSuggestions.hidden = false;
    for (const dim of dims) {
      const card = document.createElement('div');
      card.className = 'ai-dim-card';
      const optTags = (dim.options || []).map(
        (o) => `<span class="ai-opt-tag">${o.name_zh}</span>`
      ).join('');
      card.innerHTML = `
        <h4>${dim.name_zh}（${dim.id}）</h4>
        <p class="ai-dim-desc">${dim.description_zh || ''}</p>
        <div class="ai-opt-list">${optTags}</div>
      `;
      const addBtn = document.createElement('button');
      addBtn.className = 'btn-primary ai-add-btn';
      addBtn.textContent = '+ 添加到工作区';
      addBtn.addEventListener('click', async () => {
        await addTemplateToWorkspace(dim);
        addBtn.textContent = '✓ 已添加';
        addBtn.disabled = true;
        card.style.opacity = '0.5';
      });
      card.appendChild(addBtn);
      aiSuggestions.appendChild(card);
    }
  }

  // ── 主题选择（下拉框 + 新建）──
  async function loadThemeList() {
    const res = await api('/api/logo-prompts/v2/designer/themes');
    themeSelect.innerHTML = '';
    const placeholder = document.createElement('option');
    placeholder.value = '';
    placeholder.disabled = true;
    placeholder.textContent = '— 选择主题 —';
    themeSelect.appendChild(placeholder);

    const themes = (res.ok && res.body.themes) || [];
    for (const t of themes) {
      const opt = document.createElement('option');
      opt.value = t.id;
      const labels = { published: '✅ 已发布', workspace: '📝 编辑中', template: '📋 预设' };
      const extra = t.dimension_count ? ` (${t.dimension_count} 维度)` : '';
      opt.textContent = `${t.id}  ${labels[t.status] || ''}${extra}`;
      themeSelect.appendChild(opt);
    }

    if (state.theme && themes.some((t) => t.id === state.theme)) {
      themeSelect.value = state.theme;
    } else {
      placeholder.selected = true;
    }
  }

  function selectTheme(theme) {
    state.theme = theme;
    themeFormatHint.hidden = true;
    analyzeBtn.disabled = !fileInput.files[0] || !state.theme;
    loadSeeds();
    loadWorkspace();
    loadTemplates();
  }

  themeSelect.addEventListener('change', () => {
    selectTheme(themeSelect.value);
  });

  newThemeBtn.addEventListener('click', () => {
    newThemeRow.hidden = false;
    newThemeInput.value = '';
    newThemeInput.focus();
    themeFormatHint.hidden = true;
  });
  cancelNewTheme.addEventListener('click', () => {
    newThemeRow.hidden = true;
    themeFormatHint.hidden = true;
  });
  newThemeInput.addEventListener('input', () => {
    const v = newThemeInput.value.trim();
    themeFormatHint.hidden = !v || THEME_RE.test(v);
  });
  confirmNewTheme.addEventListener('click', () => {
    const v = newThemeInput.value.trim();
    if (!v || !THEME_RE.test(v)) {
      themeFormatHint.hidden = false;
      return;
    }
    // 添加到下拉框并选中
    let existing = false;
    for (const opt of themeSelect.options) {
      if (opt.value === v) { existing = true; break; }
    }
    if (!existing) {
      const opt = document.createElement('option');
      opt.value = v;
      opt.textContent = `${v}  🆕 新建`;
      themeSelect.appendChild(opt);
    }
    themeSelect.value = v;
    newThemeRow.hidden = true;
    themeFormatHint.hidden = true;
    selectTheme(v);
  });

  // ── Seeds ──
  async function loadSeeds() {
    state.seedIds.clear();
    if (!state.theme) { setEmptyState(seedList, '请先填写主题。'); return; }
    setEmptyState(seedList, '加载中…');
    const res = await api(`/api/logo-prompts/v2/seeds?theme=${encodeURIComponent(state.theme)}`);
    if (!res.ok) { setEmptyState(seedList, errorMsg(res.body, '加载失败')); return; }
    const items = res.body.seeds || [];
    if (!items.length) { setEmptyState(seedList, '该主题暂无优质 Prompt，可跳过。'); return; }
    seedList.innerHTML = '';
    for (const seed of items) {
      const label = document.createElement('label');
      label.className = 'seed-item';
      const cb = document.createElement('input');
      cb.type = 'checkbox'; cb.value = seed.id;
      cb.addEventListener('change', () => {
        if (cb.checked) state.seedIds.add(seed.id); else state.seedIds.delete(seed.id);
      });
      const span = document.createElement('span');
      const snippet = String(seed.prompt || '').slice(0, 80);
      const score = seed.quality_score == null ? '-' : seed.quality_score;
      span.textContent = `${seed.name || seed.id} · ${snippet} · 质量分 ${score}`;
      label.append(cb, span);
      seedList.appendChild(label);
    }
  }

  // ── File Upload ──
  const fileInput = analysisForm.elements.file;

  function showFilePreview(file) {
    state.assetId = null;
    if (!file) {
      uploadPreview.hidden = true;
      fileDrop.hidden = false;
      analyzeBtn.disabled = true;
      return;
    }
    const url = URL.createObjectURL(file);
    previewImage.onload = () => URL.revokeObjectURL(url);
    previewImage.src = url;
    uploadPreview.hidden = false;
    fileDrop.hidden = true;
    analyzeBtn.disabled = !state.theme;
  }

  fileInput.addEventListener('change', () => showFilePreview(fileInput.files[0]));
  clearFileBtn.addEventListener('click', () => { fileInput.value = ''; showFilePreview(null); });

  // ── 分析：上传 → 分析 → 合并进工作区 ──
  analysisForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const file = fileInput.files[0];
    if (!file) { setStatus(analysisStatus, '请先选择图片', 'error'); return; }
    if (!state.theme || !THEME_RE.test(state.theme)) { setStatus(analysisStatus, '请先填写合法主题', 'error'); return; }

    analyzeBtn.disabled = true;

    // A: 上传
    setStatus(analysisStatus, '⏳ 正在上传示例…', 'loading');
    const fd = new FormData();
    fd.append('file', file);
    const uploadRes = await api('/api/logo-prompts/v2/assets', { method: 'POST', body: fd });
    if (!uploadRes.ok) {
      setStatus(analysisStatus, errorMsg(uploadRes.body, '上传失败'), 'error');
      analyzeBtn.disabled = false;
      return;
    }
    state.assetId = uploadRes.body.asset_id;

    // B: 分析 + 合并（单次调用）
    setStatus(analysisStatus, '⏳ 正在分析并合并到工作区（可能需要 10-30 秒）…', 'loading');
    const mergeRes = await api(`/api/logo-prompts/v2/themes/${encodeURIComponent(state.theme)}/workspace/analyze`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ asset_id: state.assetId, mode: 'rediscover' }),
    });
    if (!mergeRes.ok) {
      setStatus(analysisStatus, errorMsg(mergeRes.body, '分析失败'), 'error');
      analyzeBtn.disabled = false;
      return;
    }

    state.batchId = mergeRes.body.batch_id;
    state.batchVersion = mergeRes.body.version;
    state.dimensions = mergeRes.body.dimensions || [];
    state.analysisId = mergeRes.body.analysis_id;
    state.workspaceLoaded = true;

    const summary = mergeRes.body.merge_summary || {};
    const newCount = summary.new || 0;
    const updatedCount = summary.updated || 0;
    const total = state.dimensions.length;
    let msg = `✅ 分析完成！`;
    if (newCount > 0) msg += ` 新增 ${newCount} 个维度`;
    if (updatedCount > 0) msg += `${newCount > 0 ? '，' : ' '}${updatedCount} 个已有维度追加了新建议`;
    if (newCount === 0 && updatedCount === 0) msg += ' 未发现新维度（可能与已有维度完全重叠）';
    msg += `。工作区共 ${total} 个维度。`;
    setStatus(analysisStatus, msg, 'success');

    analyzeBtn.disabled = false;
    fileInput.value = '';
    showFilePreview(null);
    renderDimensions();
    renderTemplates();
    updateNavState();
  });

  // ── 维度 CRUD ──
  function enabledOptions(dim) {
    const all = dim.options || [];
    const opts = all.filter((o) => o.enabled !== false);
    // 刚新增的维度（手动新增 / AI 合并）往往只有顶层 prompt_fragment，还没有任何 options——
    // 后端 promote_to_draft 发布时会把它物化成一个默认 option（保证能编译进最终 prompt），
    // 但前端在物化之前完全看不到这个维度：Step 3 的下拉框、"编译后的 Prompt" 预览都会把它
    // 漏掉，体感就是"新增维度之后测试 & 预览没有对应维度"。这里做同样的兜底物化，让前端
    // 展示和后端发布语义保持一致。
    // 注意：已有子项但全部禁用时不要走这条兜底，否则用户主动关掉的维度会在 Step 3 假复活。
    if (!all.length && (dim.prompt_fragment || '').trim()) {
      return [{ id: `${dim.id}-default`, name_zh: dim.name_zh || '默认表达', prompt_fragment: dim.prompt_fragment }];
    }
    return opts;
  }

  // 收集所有维度里「启用中」的 option id（不压扁成单选，交给 selections 决定编译时具体用哪个）
  function allEnabledOptionIds() {
    return state.dimensions.flatMap((dim) => enabledOptions(dim).map((o) => o.id));
  }

  // ── 维度组合选择器（Step 3）：手动挑选 / 随机组合 ──
  function renderCombinationSelectors() {
    if (!comboPanel) return;
    comboList.innerHTML = '';
    const dimsWithOptions = state.dimensions.filter((dim) => enabledOptions(dim).length > 0);
    if (!dimsWithOptions.length) { comboPanel.hidden = true; return; }
    comboPanel.hidden = false;
    dimsWithOptions.forEach((dim) => {
      const opts = enabledOptions(dim);
      const row = document.createElement('div');
      row.className = 'combo-row';
      const label = document.createElement('label');
      label.textContent = dim.name_zh || dim.id;
      const select = document.createElement('select');
      select.dataset.dimensionId = dim.id;
      opts.forEach((opt) => {
        const o = document.createElement('option');
        o.value = opt.id;
        o.textContent = opt.name_zh || (opt.prompt_fragment || '').slice(0, 30) || opt.id;
        select.appendChild(o);
      });
      const current = state.selections[dim.id];
      if (current && opts.some((o) => o.id === current)) {
        select.value = current;
      } else {
        select.value = opts[0].id;
        state.selections[dim.id] = select.value;
      }
      select.addEventListener('change', () => {
        state.selections[dim.id] = select.value;
      });
      row.append(label, select);
      comboList.appendChild(row);
    });
    // 清理已被删除维度残留的 selections
    const validIds = new Set(dimsWithOptions.map((d) => d.id));
    Object.keys(state.selections).forEach((id) => {
      if (!validIds.has(id)) delete state.selections[id];
    });
  }

  if (randomizeBtn) {
    randomizeBtn.addEventListener('click', () => {
      state.dimensions.forEach((dim) => {
        const opts = enabledOptions(dim);
        if (opts.length > 1) {
          state.selections[dim.id] = opts[Math.floor(Math.random() * opts.length)].id;
        }
      });
      renderCombinationSelectors();
    });
  }

  async function patchCandidate(operations) {
    if (!state.batchId) return false;
    const res = await api(`/api/logo-prompts/v2/candidates/${state.batchId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ expected_version: state.batchVersion, operations }),
    });
    if (res.ok) {
      state.dimensions = res.body.dimensions || [];
      state.batchVersion = res.body.version;
      setStatus(dimensionStatus, '已保存', 'success');
      renderDimensions();
      updateNavState();
      return true;
    }
    if (res.status === 409) {
      const latest = await api(`/api/logo-prompts/v2/candidates/${state.batchId}`);
      if (latest.ok) {
        state.dimensions = latest.body.dimensions || [];
        state.batchVersion = latest.body.version;
      }
      setStatus(dimensionStatus, '版本冲突，已刷新，请重试', 'error');
      renderDimensions();
      return false;
    }
    setStatus(dimensionStatus, errorMsg(res.body, '更新失败'), 'error');
    return false;
  }

  function renderDimensions() {
    renderCombinationSelectors();
    if (!state.dimensions.length) {
      setEmptyState(dimensionList,
        state.workspaceLoaded
          ? '工作区暂无维度。上传 Logo 图片分析，或手动新增。'
          : '请先选择主题加载工作区。'
      );
      return;
    }
    dimensionList.innerHTML = '';
    state.dimensions.forEach((dim) => {
      const card = document.createElement('article');
      card.className = 'dimension-card';

      // Header
      const header = document.createElement('div');
      header.className = 'card-header';
      const title = document.createElement('h3');
      title.textContent = `${dim.name_zh || dim.id}（${dim.id}）`;
      header.appendChild(title);
      const actions = document.createElement('div');
      actions.style.display = 'flex';
      actions.style.gap = '6px';
      actions.style.alignItems = 'center';
      if (dim.confidence != null) {
        const badge = document.createElement('span');
        badge.className = 'card-badge';
        badge.textContent = `置信度 ${Math.round(dim.confidence * 100)}%`;
        actions.appendChild(badge);
      }
      const srcBadge = document.createElement('span');
      srcBadge.className = 'card-badge';
      srcBadge.style.background = '#2a3a2a';
      srcBadge.style.color = '#8fc';
      const sources = dim.sources || [];
      srcBadge.textContent = sources.includes('published') ? '已发布' : sources.includes('analysis') ? '分析' : '手动';
      actions.appendChild(srcBadge);
      const removeBtn = document.createElement('button');
      removeBtn.className = 'btn-danger';
      removeBtn.textContent = '删除';
      removeBtn.style.fontSize = '12px'; removeBtn.style.padding = '4px 10px';
      removeBtn.addEventListener('click', () => {
        if (confirm(`确定删除维度「${dim.name_zh || dim.id}」？`)) {
          patchCandidate([{ op: 'remove_dimension', dimension_id: dim.id }]);
        }
      });
      actions.appendChild(removeBtn);
      header.appendChild(actions);
      card.appendChild(header);

      // Observation
      if (dim.observation_zh) {
        const obs = document.createElement('p');
        obs.className = 'muted';
        obs.style.cssText = 'font-size:12px;margin:0 0 10px';
        obs.textContent = `观察：${dim.observation_zh}`;
        card.appendChild(obs);
      }

      // Name row
      const nameRow = document.createElement('div');
      nameRow.className = 'dimension-row';
      const nameInput = document.createElement('input');
      nameInput.value = dim.name_zh || ''; nameInput.placeholder = '维度中文名';
      const renameBtn = document.createElement('button');
      renameBtn.textContent = '重命名';
      renameBtn.addEventListener('click', () => {
        patchCandidate([{ op: 'rename_dimension', dimension_id: dim.id, name_zh: nameInput.value }]);
      });
      nameRow.append(nameInput, renameBtn);
      card.appendChild(nameRow);

      const fairRow = document.createElement('label');
      fairRow.className = 'fair-draw-toggle';
      const fairBox = document.createElement('input');
      fairBox.type = 'checkbox';
      fairBox.checked = Boolean(dim.fair_draw);
      fairBox.addEventListener('change', () => {
        patchCandidate([{ op: 'set_fair_draw', dimension_id: dim.id, fair_draw: fairBox.checked }]);
      });
      fairRow.append(fairBox, document.createTextNode('跨次均匀抽（按历史加权，刚出过的仍可能中）'));
      card.appendChild(fairRow);

      // Fragment row
      const fragRow = document.createElement('div');
      fragRow.className = 'dimension-row';
      const fragInput = document.createElement('textarea');
      fragInput.value = dim.prompt_fragment || ''; fragInput.placeholder = '英文 Prompt 片段';
      const saveBtn = document.createElement('button');
      saveBtn.textContent = '保存';
      saveBtn.addEventListener('click', () => {
        patchCandidate([{ op: 'replace_fragment', dimension_id: dim.id, prompt_fragment: fragInput.value }]);
      });
      fragRow.append(fragInput, saveBtn);
      card.appendChild(fragRow);

      // Options
      const options = dim.options || [];
      if (options.length) {
        const ul = document.createElement('ul');
        ul.className = 'option-list';
        options.forEach((opt) => {
          const li = document.createElement('li');

          // 展示态：文本 + 译 + 编辑 + 启用/禁用 + 删除。点“编辑”时把 li 内容换成编辑态，
          // “取消”/保存成功后都靠 renderDimensions() 整体重绘还原，不额外维护编辑中状态。
          const renderView = () => {
            li.innerHTML = '';
            const isEnabled = opt.enabled !== false;
            li.classList.toggle('option-disabled', !isEnabled);
            const textWrap = document.createElement('div');
            textWrap.className = 'opt-text-wrap';
            const span = document.createElement('span');
            const label = opt.name_zh ? `${opt.name_zh}：` : '';
            span.textContent = `${label}${opt.prompt_fragment}`;
            textWrap.appendChild(span);
            // 翻译按钮
            if (opt.prompt_fragment) {
              const transBtn = document.createElement('button');
              transBtn.className = 'btn-trans';
              transBtn.textContent = '译';
              transBtn.title = '翻译为中文';
              transBtn.addEventListener('click', async () => {
                transBtn.disabled = true;
                transBtn.textContent = '…';
                const r = await api('/api/logo-prompts/v2/translate-fragment', {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ text: opt.prompt_fragment }),
                });
                if (r.ok && r.body.translation) {
                  const tip = document.createElement('span');
                  tip.className = 'opt-translation';
                  tip.textContent = r.body.translation;
                  textWrap.appendChild(tip);
                  transBtn.remove();
                } else {
                  transBtn.textContent = '译';
                  transBtn.disabled = false;
                }
              });
              textWrap.appendChild(transBtn);
            }
            li.appendChild(textWrap);
            const editBtn = document.createElement('button');
            editBtn.textContent = '编辑';
            editBtn.addEventListener('click', renderEdit);
            li.appendChild(editBtn);
            const toggleBtn = document.createElement('button');
            toggleBtn.textContent = isEnabled ? '禁用' : '启用';
            toggleBtn.className = isEnabled ? 'btn-secondary' : 'btn-primary';
            toggleBtn.addEventListener('click', () => {
              patchCandidate([{
                op: 'set_option_enabled',
                dimension_id: dim.id,
                option_id: opt.id,
                enabled: !isEnabled,
              }]);
            });
            li.appendChild(toggleBtn);
            const delBtn = document.createElement('button');
            delBtn.className = 'btn-danger'; delBtn.textContent = '删除';
            delBtn.addEventListener('click', () => {
              patchCandidate([{ op: 'delete_option', dimension_id: dim.id, option_id: opt.id }]);
            });
            li.appendChild(delBtn);
          };

          // 编辑态：中文名 input + 英文片段 textarea + 保存 + 取消，
          // 沿用下方“+ 直接添加”备选行同款输入框风格，不引入弹窗。
          const renderEdit = () => {
            li.innerHTML = '';
            const editWrap = document.createElement('div');
            editWrap.className = 'opt-edit-wrap';
            const nameInput = document.createElement('input');
            nameInput.value = opt.name_zh || ''; nameInput.placeholder = '子项中文名';
            const fragInput = document.createElement('textarea');
            fragInput.value = opt.prompt_fragment || ''; fragInput.placeholder = '英文 Prompt 片段';
            editWrap.append(nameInput, fragInput);
            li.appendChild(editWrap);
            const saveBtn = document.createElement('button');
            saveBtn.textContent = '保存';
            saveBtn.addEventListener('click', () => {
              patchCandidate([{
                op: 'update_option', dimension_id: dim.id, option_id: opt.id,
                name_zh: nameInput.value.trim(), prompt_fragment: fragInput.value.trim(),
              }]);
            });
            li.appendChild(saveBtn);
            const cancelBtn = document.createElement('button');
            cancelBtn.className = 'btn-secondary'; cancelBtn.textContent = '取消';
            cancelBtn.addEventListener('click', renderView);
            li.appendChild(cancelBtn);
          };

          renderView();
          ul.appendChild(li);
        });
        card.appendChild(ul);
        if (!enabledOptions(dim).length) {
          const warn = document.createElement('p');
          warn.className = 'option-all-disabled-warn';
          warn.textContent = '⚠️ 该维度没有启用中的子项，测试/发布时会跳过';
          card.appendChild(warn);
        }
      }

      // Add option (支持 AI 优化)
      const addRow = document.createElement('div');
      addRow.className = 'dimension-row add-option-row';
      const addName = document.createElement('input');
      addName.placeholder = '备选名称'; addName.style.maxWidth = '120px';
      const addFrag = document.createElement('input');
      addFrag.placeholder = '简单描述（中英文均可，AI 会优化）';
      addFrag.className = 'add-frag-input';
      const addBtn = document.createElement('button');
      addBtn.textContent = '+ 直接添加';
      addBtn.addEventListener('click', async () => {
        const v = addFrag.value.trim();
        if (!v) return;
        const newOptionId = randomId('opt-');
        const ok = await patchCandidate([{
          op: 'add_option', dimension_id: dim.id, option_id: newOptionId,
          name_zh: addName.value.trim(), prompt_fragment: v,
        }]);
        // 新增子项后必须让它成为该维度当前选中项：否则「测试 & 发布」的下拉框会
        // 沿用旧的 state.selections[dim.id]（多半是历史默认第一项），新增项只是
        // 被追加到下拉列表末尾，用户不展开下拉框根本看不到——体感就是"新增没生效"。
        if (ok) {
          state.selections[dim.id] = newOptionId;
          renderCombinationSelectors();
        }
      });
      const aiBtn = document.createElement('button');
      aiBtn.className = 'btn-ai-sm';
      aiBtn.textContent = '🤖 AI 优化';
      aiBtn.title = '用简单语言描述，AI 帮你写成专业英文 prompt';
      aiBtn.addEventListener('click', async () => {
        const raw = addFrag.value.trim();
        if (!raw) { addFrag.focus(); return; }
        aiBtn.disabled = true; aiBtn.textContent = '⏳';
        const r = await api('/api/logo-prompts/v2/refine-fragment', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            raw_input: raw,
            dimension_name: dim.name_zh || dim.id,
            theme: state.theme,
          }),
        });
        aiBtn.disabled = false; aiBtn.textContent = '🤖 AI 优化';
        if (r.ok) {
          addFrag.value = r.body.prompt_fragment || addFrag.value;
          if (r.body.name_zh && !addName.value.trim()) addName.value = r.body.name_zh;
          addFrag.style.borderColor = '#6a5acd';
          setTimeout(() => { addFrag.style.borderColor = ''; }, 2000);
        } else {
          setStatus(dimensionStatus, errorMsg(r.body, 'AI 优化失败'), 'error');
        }
      });
      addRow.append(addName, addFrag, aiBtn, addBtn);
      card.appendChild(addRow);

      dimensionList.appendChild(card);
    });
  }

  // ── 手动新增维度 ──
  addDimensionBtn.addEventListener('click', () => {
    if (dimensionList.querySelector('.add-dim-form')) return;
    const form = document.createElement('div');
    form.className = 'add-dim-form';
    form.innerHTML = `
      <div class="form-row">
        <label>维度 ID（英文）<input name="dim_id" placeholder="如 shape_style" autocapitalize="off" autocorrect="off" autocomplete="off" spellcheck="false"></label>
        <label>中文名称<input name="dim_name" placeholder="如 形状风格"></label>
      </div>
      <label>Prompt 片段<textarea name="dim_fragment" placeholder="英文描述"></textarea></label>
      <div style="display:flex;gap:8px">
        <button type="button" class="btn-primary add-dim-confirm">确认添加</button>
        <button type="button" class="btn-secondary add-dim-cancel">取消</button>
      </div>
    `;
    dimensionList.prepend(form);
    form.querySelector('.add-dim-confirm').addEventListener('click', () => {
      const id = form.querySelector('[name="dim_id"]').value.trim();
      const name = form.querySelector('[name="dim_name"]').value.trim();
      const frag = form.querySelector('[name="dim_fragment"]').value.trim();
      if (!id) { setStatus(dimensionStatus, '维度 ID 不能为空', 'error'); return; }
      if (!THEME_RE.test(id)) {
        // 之前只提示"格式不合规"，不说明具体哪里错——用户很容易看不出问题在哪（常见踩坑：
        // 用数字开头、混入中文/大写/空格）。这里按实际违反的规则给出具体原因。
        const reason = !/^[a-z]/.test(id)
          ? '必须以小写英文字母开头（不能用数字、大写字母、中文或符号开头）'
          : '只能包含小写字母、数字、下划线(_)和短横线(-)';
        setStatus(dimensionStatus, `维度 ID 格式不合规：${reason}，例如 shape_style`, 'error');
        return;
      }
      patchCandidate([{ op: 'add_dimension', dimension_id: id, name_zh: name || id, prompt_fragment: frag }]);
      form.remove();
    });
    form.querySelector('.add-dim-cancel').addEventListener('click', () => form.remove());
  });

  // ── 预览 Prompt ──
  previewForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!state.batchId) { previewOutput.textContent = '请先加载工作区'; return; }
    const optionIds = allEnabledOptionIds();
    const fd = new FormData(previewForm);
    const inputs = {
      app_name: fd.get('app_name') || '',
      description: fd.get('description') || '',
      logo_requirement: fd.get('logo_requirement') || '',
    };
    const res = await api(`/api/logo-prompts/v2/candidates/${state.batchId}/preview`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ option_ids: optionIds, inputs, selections: { ...state.selections } }),
    });
    previewOutput.textContent = res.ok ? (res.body.prompt || '') : errorMsg(res.body, '预览失败');
    promptPreview.hidden = false;
  });

  // ── 生成 Logo ──
  generateBtn.addEventListener('click', async () => {
    if (!state.batchId) { setStatus(generationStatus, '请先加载工作区', 'error'); return; }
    generateBtn.disabled = true;
    generationPreview.hidden = false;
    generatedImages.innerHTML = '';
    setStatus(generationStatus, '⏳ 正在编译并生成 Logo（可能需要 30-60 秒）…', 'loading');
    const optionIds = allEnabledOptionIds();
    const fd = new FormData(previewForm);
    const inputs = {
      app_name: fd.get('app_name') || '',
      description: fd.get('description') || '',
      logo_requirement: fd.get('logo_requirement') || '',
    };
    const res = await api(`/api/logo-prompts/v2/candidates/${state.batchId}/generate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ option_ids: optionIds, inputs, selections: { ...state.selections }, size: '1024x1024' }),
    });
    generateBtn.disabled = false;
    if (!res.ok) { setStatus(generationStatus, errorMsg(res.body, '生成失败'), 'error'); return; }
    setStatus(generationStatus, '✅ 生成完成', 'success');
    const img = document.createElement('img');
    img.src = `/api/logo-prompts/v2/assets/${res.body.asset_id}`;
    img.alt = '生成的 Logo';
    img.loading = 'lazy';
    generatedImages.appendChild(img);
    if (res.body.prompt && !previewOutput.textContent) {
      previewOutput.textContent = res.body.prompt;
      promptPreview.hidden = false;
    }
  });

  // ── 发布 ──
  publishForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!state.batchId || !state.dimensions.length) {
      setStatus(publishStatus, '工作区为空，无法发布', 'error'); return;
    }
    if (!state.theme) { setStatus(publishStatus, '请先填写主题', 'error'); return; }

    setStatus(publishStatus, '⏳ 正在读取草稿…', 'loading');
    const draftRes = await api(`/api/logo-prompts/v2/themes/${encodeURIComponent(state.theme)}/draft`);
    if (!draftRes.ok) { setStatus(publishStatus, errorMsg(draftRes.body, '读取草稿失败'), 'error'); return; }

    // 发布时保留每个维度所有「启用」的选项（不压扁成单选），
    // 这样生产页才能按维度展示多个可选方向供用户挑选。
    const optionIds = allEnabledOptionIds();
    let draftVersion = draftRes.body.version;
    setStatus(publishStatus, '⏳ 正在提升草稿…', 'loading');
    let promoteRes = await api(`/api/logo-prompts/v2/candidates/${state.batchId}/promote`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ option_ids: optionIds, expected_version: draftVersion }),
    });
    if (promoteRes.status === 409) {
      const latest = await api(`/api/logo-prompts/v2/themes/${encodeURIComponent(state.theme)}/draft`);
      if (latest.ok) {
        draftVersion = latest.body.version;
        promoteRes = await api(`/api/logo-prompts/v2/candidates/${state.batchId}/promote`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ option_ids: optionIds, expected_version: draftVersion }),
        });
      }
    }
    if (!promoteRes.ok) { setStatus(publishStatus, errorMsg(promoteRes.body, '提升草稿失败'), 'error'); return; }
    state.draftVersion = promoteRes.body.version;

    const fd = new FormData(publishForm);
    setStatus(publishStatus, '⏳ 正在发布…', 'loading');
    let pubRes = await api(`/api/logo-prompts/v2/themes/${encodeURIComponent(state.theme)}/publish`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        expected_version: state.draftVersion,
        publisher: fd.get('publisher') || '',
        change_note: fd.get('change_note') || '',
      }),
    });
    if (pubRes.status === 409) {
      const latestDraft = await api(`/api/logo-prompts/v2/themes/${encodeURIComponent(state.theme)}/draft`);
      if (latestDraft.ok) {
        state.draftVersion = latestDraft.body.version;
        pubRes = await api(`/api/logo-prompts/v2/themes/${encodeURIComponent(state.theme)}/publish`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            expected_version: state.draftVersion,
            publisher: fd.get('publisher') || '',
            change_note: fd.get('change_note') || '',
          }),
        });
      }
    }
    if (!pubRes.ok) { setStatus(publishStatus, errorMsg(pubRes.body, '发布失败'), 'error'); return; }
    setStatus(publishStatus, `✅ 已发布 revision ${pubRes.body.revision_id}`, 'success');
  });

  // ── Init ──
  loadThemeList();
  updateNavState();
})();
