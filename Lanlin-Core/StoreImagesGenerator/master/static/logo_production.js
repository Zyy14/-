(() => {
  const escapeHtml = (value) => String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
  const form = document.querySelector('#production-form');
  const submitButton = form.querySelector('button[type=submit]');
  const addAppButton = document.querySelector('#add-app');
  const appList = document.querySelector('#app-list');
  const status = document.querySelector('#production-status');
  const grid = document.querySelector('#result-grid');
  const meta = document.querySelector('#production-meta');
  const countLabel = document.querySelector('#result-count');
  const downloadAllButton = document.querySelector('#download-all');
  const historyList = document.querySelector('#history-list');
  let publishedThemes = [];
  let currentJobId = '';
  const STATUS_LABEL = {
    completed: '完成',
    partial: '部分完成',
    failed: '失败',
    generating: '生成中',
    queued: '排队',
    compiling: '编译中',
    cancelled: '已取消',
  };
  const formatWhen = (iso) => {
    if (!iso) return '';
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return iso;
    return date.toLocaleString('zh-CN', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' });
  };
  const markHistory = (jobId) => {
    historyList.querySelectorAll('.history-item').forEach((item) => {
      item.classList.toggle('active', item.dataset.jobId === jobId);
    });
  };
  const updateSubmitLabel = () => {
    const n = appList.querySelectorAll('.app-card').length;
    submitButton.textContent = n > 1 ? `生成 Logo（${n} 个 App）` : '生成 Logo';
  };
  const themeOptions = (selected) => publishedThemes.map((item) => {
    const current = item.theme === selected ? ' selected' : '';
    return `<option value="${escapeHtml(item.theme)}"${current}>${escapeHtml(item.theme)}</option>`;
  }).join('');
  const loadPreferencesFor = async (card) => {
    const theme = card.querySelector('[data-field=theme]').value;
    const box = card.querySelector('.preference-fields');
    if (!theme) { box.innerHTML = '<p class="field-note">该主题暂无可选方向。</p>'; return; }
    try {
      const response = await fetch(`/api/logo-prompts/v2/themes/${encodeURIComponent(theme)}/active`);
      const payload = await response.json();
      if (!response.ok || payload.error) { box.innerHTML = '<p class="field-note">该主题暂无可选方向。</p>'; return; }
      const dimensions = payload.package?.dimensions || [];
      box.innerHTML = dimensions.length ? dimensions.map((dimension) => {
        const options = (dimension.options || []).filter((option) => option.enabled !== false);
        return options.length ? `<label>${escapeHtml(dimension.name_zh || dimension.id)}<select data-dimension="${escapeHtml(dimension.id)}"><option value="">默认（随机）</option>${options.map((option) => `<option value="${escapeHtml(option.id)}">${escapeHtml(option.name_zh || option.id)}</option>`).join('')}</select></label>` : '';
      }).join('') : '<p class="field-note">该主题使用默认方向。</p>';
    } catch (error) {
      box.innerHTML = '<p class="field-note">方向加载失败，将使用默认设置。</p>';
    }
  };
  const syncSourceFields = (card) => {
    const source = card.querySelector('[data-field=source]:checked')?.value || 'manual';
    card.querySelector('.doc-fields').hidden = source !== 'doc';
    card.querySelector('.manual-fields').hidden = source !== 'manual';
  };
  const addAppRow = () => {
    const index = appList.querySelectorAll('.app-card').length + 1;
    const card = document.createElement('article');
    card.className = 'app-card';
    card.innerHTML = `
      <header class="app-card-head"><strong>App ${index}</strong><button type="button" class="ghost-btn small remove-app" ${index === 1 ? 'hidden' : ''}>删除</button></header>
      <label>App 名称<input data-field="app_name" required placeholder="例如：Momo"></label>
      <label>已发布主题<select data-field="theme">${themeOptions(publishedThemes[0]?.theme)}</select></label>
      <fieldset class="source-fields">
        <legend>产品信息</legend>
        <label class="inline"><input type="radio" data-field="source" name="source-${index}" value="doc"> 飞书文档</label>
        <label class="inline"><input type="radio" data-field="source" name="source-${index}" value="manual" checked> 手填</label>
      </fieldset>
      <div class="doc-fields" hidden>
        <label>飞书文档链接<input data-field="product_doc_url" placeholder="https://xxx.feishu.cn/wiki/ 或 /docx/"></label>
      </div>
      <div class="manual-fields">
        <label>产品描述<textarea data-field="description" placeholder="一句话描述产品气质"></textarea></label>
        <label>Logo 要求<textarea data-field="logo_requirement" placeholder="例如：适合小尺寸图标使用"></textarea></label>
      </div>
      <details class="preferences"><summary>设计偏好（默认随机）</summary><div class="preference-fields"><p class="field-note">正在读取已发布主题的可选方向…</p></div></details>
      <label>参考图（可选）<input data-field="reference" type="file" accept="image/png,image/jpeg,image/webp"></label>
    `;
    // radio name 必须每张卡唯一，否则多行会串选
    const radios = card.querySelectorAll('[data-field=source]');
    const group = `source-${Date.now()}-${Math.random().toString(16).slice(2)}`;
    radios.forEach((radio) => { radio.name = group; });
    appList.append(card);
    card.querySelector('[data-field=theme]').addEventListener('change', () => { loadPreferencesFor(card); });
    card.querySelectorAll('[data-field=source]').forEach((radio) => {
      radio.addEventListener('change', () => syncSourceFields(card));
    });
    card.querySelector('.remove-app').addEventListener('click', () => {
      if (appList.querySelectorAll('.app-card').length <= 1) return;
      card.remove();
      updateSubmitLabel();
      refreshCardLabels();
    });
    syncSourceFields(card);
    loadPreferencesFor(card);
    updateSubmitLabel();
    refreshCardLabels();
  };
  const refreshCardLabels = () => {
    [...appList.querySelectorAll('.app-card')].forEach((card, index) => {
      card.querySelector('.app-card-head strong').textContent = `App ${index + 1}`;
      card.querySelector('.remove-app').hidden = appList.querySelectorAll('.app-card').length <= 1;
    });
  };
  const loadThemes = async () => {
    const response = await fetch('/api/logo-prompts/v2/themes');
    const payload = await response.json();
    publishedThemes = payload.themes || [];
    if (publishedThemes.length) {
      submitButton.disabled = false;
      if (status.dataset.state === 'empty-themes') { status.textContent = ''; status.dataset.state = ''; }
    } else {
      submitButton.disabled = true;
      status.textContent = '暂无已发布主题，请先在设计台发布';
      status.dataset.state = 'empty-themes';
    }
    if (!appList.querySelector('.app-card')) addAppRow();
    else {
      appList.querySelectorAll('[data-field=theme]').forEach((select) => {
        const current = select.value;
        select.innerHTML = themeOptions(current || publishedThemes[0]?.theme);
      });
    }
  };
  const loadHistory = async () => {
    try {
      const response = await fetch('/api/logo-production/jobs');
      const payload = await response.json();
      if (!response.ok || isApiError(payload)) throw new Error(payload.error?.message || '读取历史失败');
      const jobs = payload.jobs || [];
      historyList.innerHTML = jobs.length ? jobs.map((job) => {
        const n = Number(job.app_count || 1);
        const title = n > 1
          ? `${job.app_name || '未命名'} 等 ${n} 个 App`
          : ([job.app_name, job.theme].filter(Boolean).join(' · ') || job.job_id);
        const count = `${job.output_count || 0} 张`;
        const state = STATUS_LABEL[job.status] || job.status || '';
        return `<button type="button" class="history-item" data-job-id="${escapeHtml(job.job_id)}" data-status="${escapeHtml(job.status || '')}"><span class="history-title">${escapeHtml(title)}</span><span class="history-meta">${escapeHtml(count)}</span><span class="history-meta status">${escapeHtml(state)} · ${escapeHtml(formatWhen(job.created_at))}</span></button>`;
      }).join('') : '<p class="empty-state">还没有历史任务。</p>';
    } catch (error) {
      historyList.innerHTML = `<p class="empty-state">${escapeHtml(error.message || '历史任务加载失败')}</p>`;
    }
  };
  const openHistoryJob = async (jobId) => {
    status.dataset.state = '';
    status.textContent = '正在读取历史任务…';
    try {
      const response = await fetch(`/api/logo-production/jobs/${encodeURIComponent(jobId)}`);
      const job = await response.json();
      if (!response.ok || isApiError(job)) throw new Error(job.error?.message || '读取任务失败');
      renderJob(job);
      status.textContent = describeStatus(job);
      markHistory(jobId);
    } catch (error) { fail(error.message || '读取历史失败', jobId); }
  };
  const fail = (message, jobId) => {
    status.textContent = message; status.dataset.state = 'error';
    downloadAllButton.hidden = true;
    if (jobId) {
      const retryBtn = document.createElement('button');
      retryBtn.type = 'button'; retryBtn.textContent = '重试';
      retryBtn.addEventListener('click', () => retryJob(jobId));
      status.append(' ', retryBtn);
    }
  };
  const describeStatus = (job) => {
    const apps = job.apps || [];
    if (apps.length > 1) {
      const ok = apps.filter((item) => item.status === 'completed').length;
      if (job.status === 'completed') return `生成完成（${apps.length} 个 App）`;
      if (job.status === 'partial') return `部分完成（${ok}/${apps.length} 个 App）`;
    }
    const got = (job.outputs || []).length;
    const want = (job.count || got) * Math.max(apps.length, 1);
    if (job.status === 'completed') return '生成完成';
    if (job.status === 'partial') return `部分完成（${got}/${want}）`;
    return '任务已结束';
  };
  const isApiError = (payload) => Boolean(payload && payload.error && payload.error.code);
  const uploadReference = async (file) => {
    if (!file || !file.size) return null;
    const body = new FormData(); body.append('file', file);
    const response = await fetch('/api/logo-prompts/v2/assets', { method: 'POST', body });
    const payload = await response.json();
    if (!response.ok || payload.error) throw new Error(payload.error?.message || '参考图上传失败');
    return payload.asset_id;
  };
  const poll = async (jobId) => {
    for (let attempt = 0; attempt < 120; attempt += 1) {
      const response = await fetch(`/api/logo-production/jobs/${encodeURIComponent(jobId)}`);
      const payload = await response.json();
      if (!response.ok || isApiError(payload)) throw new Error(payload.error?.message || '读取任务失败');
      if (['completed', 'partial', 'failed', 'cancelled'].includes(payload.status)) return payload;
      await new Promise((resolve) => setTimeout(resolve, 800));
    }
    throw new Error('生成等待超时，请在任务记录中查看');
  };
  const retryJob = async (jobId, appIndex) => {
    status.textContent = '正在重试…'; status.dataset.state = ''; downloadAllButton.hidden = true; grid.classList.remove('is-grouped'); grid.innerHTML = '<p class="empty-state loading">正在生成，请稍候…</p>';
    try {
      const body = appIndex == null ? undefined : JSON.stringify({ app_index: appIndex });
      const response = await fetch(`/api/logo-production/jobs/${encodeURIComponent(jobId)}/retry`, {
        method: 'POST',
        headers: body ? { 'Content-Type': 'application/json' } : {},
        body,
      });
      const job = await response.json();
      if (!response.ok || isApiError(job)) {
        const err = new Error(job.error?.message || '重试失败');
        err.jobId = job.job_id || jobId;
        throw err;
      }
      const completed = await poll(job.job_id); renderJob(completed);
      status.textContent = describeStatus(completed);
      await loadHistory();
      markHistory(completed.job_id);
    } catch (error) {
      grid.classList.remove('is-grouped');
      grid.innerHTML = '<p class="empty-state">暂时没有结果。</p>';
      fail(error.message || '重试失败', error.jobId);
      loadHistory();
    }
  };
  const outputFileName = (output) => {
    const raw = String(output.app_name || '').trim()
      .replace(/[\\/:*?"<>|\u0000-\u001f]+/g, '_')
      .replace(/^[ ._]+|[ ._]+$/g, '')
      .slice(0, 60);
    const ext = String(output.extension || 'png').toLowerCase().replace(/[^a-z0-9]/g, '') || 'png';
    const index = Number(output.index) || 1;
    if (!raw) return `logo-${index}.${ext}`;
    return `${raw}-logo-${index}.${ext}`;
  };
  const uniqueFileName = (used, output) => {
    const base = outputFileName(output);
    if (!used.has(base)) {
      used.add(base);
      return base;
    }
    const dot = base.lastIndexOf('.');
    const stem = dot >= 0 ? base.slice(0, dot) : base;
    const suffix = dot >= 0 ? base.slice(dot) : '';
    let serial = 2;
    while (used.has(`${stem}_${serial}${suffix}`)) serial += 1;
    const name = `${stem}_${serial}${suffix}`;
    used.add(name);
    return name;
  };
  const outputFigure = (output, alt, fileName) => {
    const combo = Object.values(output.selected_options || {}).join('、');
    const prompt = output.prompt || '';
    const href = `/api/logo-production/assets/${encodeURIComponent(output.asset_id)}`;
    const downloadHref = `${href}?name=${encodeURIComponent(fileName)}`;
    return `<figure class="result-card"><img src="${href}" alt="${escapeHtml(alt)}"><a href="${downloadHref}">下载</a>${combo ? `<figcaption class="result-combo">${escapeHtml(combo)}</figcaption>` : ''}${prompt ? `<details class="result-prompt"><summary>查看 Prompt</summary><pre>${escapeHtml(prompt)}</pre></details>` : ''}</figure>`;
  };
  const renderJob = (job) => {
    currentJobId = job.job_id || currentJobId;
    const apps = job.apps || [];
    const outputs = job.outputs || [];
    if (job.status === 'failed' && !outputs.length) {
      const err = new Error(job.error?.message || '生成失败');
      err.jobId = job.job_id;
      throw err;
    }
    countLabel.textContent = outputs.length ? `${outputs.length} 张` : '';
    downloadAllButton.hidden = !outputs.length;
    const downloadNames = new Map();
    const usedNames = new Set();
    [...outputs].sort((a, b) => (a.app_index || 0) - (b.app_index || 0) || (a.index || 0) - (b.index || 0))
      .forEach((output) => downloadNames.set(output.asset_id, uniqueFileName(usedNames, output)));
    grid.classList.toggle('is-grouped', Boolean(apps.length));
    if (apps.length) {
      grid.innerHTML = apps.map((app) => {
        const figures = (app.outputs || []).map((output) => outputFigure(
          { ...output, app_name: output.app_name || app.app_name },
          `${app.app_name} Logo ${output.index}`,
          downloadNames.get(output.asset_id) || outputFileName({ ...output, app_name: output.app_name || app.app_name }),
        )).join('');
        const state = STATUS_LABEL[app.status] || app.status || '';
        const retry = app.status === 'failed' ? `<button type="button" class="ghost-btn small" data-retry-app="${app.index}">重试此 App</button>` : '';
        const source = app.product_doc_url ? '飞书文档' : (app.description ? '手填' : '未填产品信息');
        const themeLine = app.product_theme ? `<p class="field-note">产品主题：${escapeHtml(app.product_theme)}</p>` : '';
        const errorLine = app.error?.message && app.status !== 'completed' ? `<p class="app-error">${escapeHtml(app.error.message)}</p>` : '';
        return `<section class="app-results" data-status="${escapeHtml(app.status || '')}"><header class="app-results-head"><h3>${escapeHtml(app.app_name || '未命名')} · ${escapeHtml(app.theme || '')}</h3><span>${escapeHtml(state)} · ${(app.outputs || []).length}/${job.count || 0} 张</span>${retry}</header><p class="field-note">${escapeHtml(source)} · ${job.mode === 'llm' ? 'LLM' : '生硬'}</p>${themeLine}${errorLine}<div class="result-grid">${figures || '<p class="empty-state">本次没有生成可用图片。</p>'}</div></section>`;
      }).join('');
    } else {
      grid.innerHTML = outputs.length ? outputs.map((output) => outputFigure(output, `生成的 Logo ${output.index}`, downloadNames.get(output.asset_id) || outputFileName(output))).join('') : '<p class="empty-state">本次没有生成可用图片。</p>';
    }
    const randomized = job.randomized_dimensions || [];
    const fields = [
      ['生成模式', job.mode === 'llm' ? 'LLM' : '生硬'],
      ['主题', job.theme],
      ['Prompt 版本', job.revision_id],
      ['版本哈希', job.package_hash || ''],
      ['App 数', String((job.apps || []).length || 1)],
      ['随机维度', randomized.length ? `${randomized.join('、')}（每张独立随机，见各图下方）` : '无（所有维度已固定）'],
    ];
    if (job.error?.message && job.status !== 'completed') {
      fields.push(['失败说明', job.error.message]);
    }
    meta.innerHTML = fields.map(([label, value]) => `<div><dt>${label}</dt><dd>${value || '-'}</dd></div>`).join('');
  };
  const filenameFromDisposition = (header) => {
    const starred = /filename\*=UTF-8''([^;]+)/i.exec(header || '');
    if (starred) {
      try { return decodeURIComponent(starred[1]); } catch { return 'logo.zip'; }
    }
    const plain = /filename="?([^";]+)"?/i.exec(header || '');
    return plain ? plain[1] : 'logo.zip';
  };
  downloadAllButton.addEventListener('click', async () => {
    if (!currentJobId) return;
    downloadAllButton.disabled = true;
    const previous = downloadAllButton.textContent;
    downloadAllButton.textContent = '打包中…';
    try {
      const response = await fetch(`/api/logo-production/jobs/${encodeURIComponent(currentJobId)}/download`);
      if (!response.ok) {
        let message = '下载失败';
        try {
          const payload = await response.json();
          message = payload.error?.message || message;
        } catch { /* 压缩包失败时不一定是 JSON */ }
        throw new Error(message);
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = filenameFromDisposition(response.headers.get('Content-Disposition'));
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (error) {
      status.textContent = error.message || '下载失败';
      status.dataset.state = 'error';
    } finally {
      downloadAllButton.disabled = false;
      downloadAllButton.textContent = previous;
    }
  });
  addAppButton.addEventListener('click', () => addAppRow());
  historyList.addEventListener('click', (event) => {
    const item = event.target.closest('.history-item');
    if (!item || !item.dataset.jobId) return;
    openHistoryJob(item.dataset.jobId);
  });
  grid.addEventListener('click', (event) => {
    const button = event.target.closest('[data-retry-app]');
    if (!button) return;
    const jobId = currentJobId || historyList.querySelector('.history-item.active')?.dataset.jobId;
    if (!jobId) return;
    retryJob(jobId, Number(button.dataset.retryApp));
  });
  loadHistory();
  loadThemes().catch(() => { status.textContent = '主题加载失败，请刷新重试。'; status.dataset.state = 'error'; });
  form.addEventListener('submit', async (event) => {
    event.preventDefault(); status.dataset.state = ''; status.textContent = '准备生成…'; grid.classList.remove('is-grouped'); grid.innerHTML = '<p class="empty-state loading">正在生成，请稍候…</p>';
    try {
      const cards = [...appList.querySelectorAll('.app-card')];
      if (!cards.length) throw new Error('请至少添加一个 App');
      const apps = [];
      for (const card of cards) {
        const appName = card.querySelector('[data-field=app_name]').value.trim();
        const theme = card.querySelector('[data-field=theme]').value;
        if (!appName) throw new Error('每个 App 都需要名称');
        if (!theme) throw new Error('每个 App 都需要已发布主题');
        const source = card.querySelector('[data-field=source]:checked')?.value || 'manual';
        const selections = Object.fromEntries([...card.querySelectorAll('select[data-dimension]')].filter((field) => field.value).map((field) => [field.dataset.dimension, field.value]));
        const referenceId = await uploadReference(card.querySelector('[data-field=reference]').files[0]);
        const app = { theme, app_name: appName, selections, reference_asset_ids: referenceId ? [referenceId] : [] };
        if (source === 'doc') {
          const url = card.querySelector('[data-field=product_doc_url]').value.trim();
          if (!url) throw new Error(`${appName} 请填写飞书文档链接`);
          app.product_doc_url = url;
        } else {
          app.description = card.querySelector('[data-field=description]').value.trim();
          app.logo_requirement = card.querySelector('[data-field=logo_requirement]').value.trim();
        }
        apps.push(app);
      }
      const response = await fetch('/api/logo-production/jobs', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          mode: form.elements.mode.value || 'direct',
          count: Number(form.elements.count.value || 3),
          apps,
        }),
      });
      const job = await response.json();
      if (!response.ok || isApiError(job)) {
        const err = new Error(job.error?.message || '无法创建生成任务');
        err.jobId = job.job_id;
        throw err;
      }
      const completed = await poll(job.job_id); renderJob(completed);
      status.textContent = describeStatus(completed);
      await loadHistory();
      markHistory(completed.job_id);
    } catch (error) {
      grid.classList.remove('is-grouped');
      grid.innerHTML = '<p class="empty-state">暂时没有结果。</p>';
      fail(error.message || '生成失败', error.jobId);
      loadHistory();
    }
  });
})();
