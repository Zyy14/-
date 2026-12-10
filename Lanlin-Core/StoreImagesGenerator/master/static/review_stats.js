/**
 * 过审统计 Tab：时间筛选、主表排序、模板参考图、标准生成维度下钻、行明细、同步过审状态。
 * IIFE，仅暴露 window.ReviewStats。
 */
(function () {
  'use strict';

  const KIND_LABEL = {
    collage: 'collage',
    designer: '设计台',
    standard: '标准',
    unselected: '未选套',
    unknown: '未知',
  };

  const STATUS_LABEL = {
    approved: '过审',
    rejected: '未过审',
    pending: '待出结果',
  };

  const DIM_LABEL = {
    text_style: '文字样式',
    bg_prompt: '背景',
    frame_style: '边框',
    font: '字体',
    grade: '级别',
    headline_mode: '标题模式',
    layout: '布局',
  };

  const DIM_KEYS = Object.keys(DIM_LABEL);

  const COLUMNS = [
    { id: 'label', label: '模板 / 方式', sortable: true },
    { id: 'kind', label: '类型', sortable: true },
    { id: 'decided', label: '已出结果', sortable: true, numeric: true },
    { id: 'approved', label: '过审', sortable: true, numeric: true },
    { id: 'rejected', label: '未过审', sortable: true, numeric: true },
    { id: 'returned', label: '被打回', sortable: true, numeric: true },
    { id: 'rate', label: '过审率', sortable: true, numeric: true },
  ];

  /** @type {HTMLElement|null} */
  let mount = null;
  let initialized = false;
  let everShown = false;
  let loading = false;
  let syncing = false;

  /** @type {object|null} */
  let payload = null;
  let loadError = '';

  let datePreset = 'all'; // all | 7 | 30 | custom
  let customFrom = '';
  let customTo = '';
  let sortCol = 'rate';
  let sortDir = 'desc';
  /** @type {Set<string>} */
  const expandedKeys = new Set();
  let standardDimOpen = false;
  let selectedDim = 'text_style';

  function escapeHtml(s) {
    return String(s ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  async function safeJson(r) {
    try {
      return await r.json();
    } catch {
      return {};
    }
  }

  function formatLocalDate(d) {
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    return `${y}-${m}-${day}`;
  }

  function todayLocal() {
    return formatLocalDate(new Date());
  }

  function localDaysAgo(n) {
    const d = new Date();
    d.setHours(0, 0, 0, 0);
    d.setDate(d.getDate() - n);
    return formatLocalDate(d);
  }

  function queryRange() {
    const to = todayLocal();
    if (datePreset === '7') return { from: localDaysAgo(6), to };
    if (datePreset === '30') return { from: localDaysAgo(29), to };
    if (datePreset === 'custom') {
      return { from: customFrom || '', to: customTo || '' };
    }
    return { from: '', to: '' };
  }

  function buildStatsUrl() {
    const { from, to } = queryRange();
    const params = new URLSearchParams();
    if (from) params.set('from', from);
    if (to) params.set('to', to);
    const q = params.toString();
    return q ? `/api/review_stats?${q}` : '/api/review_stats';
  }

  function rowKey(row, prefix) {
    return `${prefix || 'g'}:${row.key}`;
  }

  function countOf(row, field) {
    const c = row.counts || {};
    return Number(c[field] || 0);
  }

  function sortValue(row, col) {
    switch (col) {
      case 'label': return row.label || row.key || '';
      case 'kind': return KIND_LABEL[row.kind] || row.kind || '';
      case 'decided': return Number(row.decided || 0);
      case 'approved': return countOf(row, 'approved');
      case 'rejected': return countOf(row, 'rejected');
      case 'returned': return countOf(row, 'returned');
      case 'rate':
        return row.rate == null ? null : Number(row.rate);
      default:
        return 0;
    }
  }

  function compareRows(a, b, col, dir) {
    const va = sortValue(a, col);
    const vb = sortValue(b, col);
    const mul = dir === 'asc' ? 1 : -1;
    if (col === 'rate') {
      if (va == null && vb == null) return 0;
      if (va == null) return 1;
      if (vb == null) return -1;
      if (va !== vb) return (va - vb) * mul;
      return Number(b.decided || 0) - Number(a.decided || 0);
    }
    if (typeof va === 'string' || typeof vb === 'string') {
      return String(va).localeCompare(String(vb), 'zh-CN') * mul;
    }
    if (va !== vb) return (va - vb) * mul;
    return Number(b.decided || 0) - Number(a.decided || 0);
  }

  function sortedRows(rows) {
    const list = [...(rows || [])];
    const rest = [];
    const unknown = [];
    for (const r of list) {
      if (r.key === 'unknown') unknown.push(r);
      else rest.push(r);
    }
    rest.sort((a, b) => compareRows(a, b, sortCol, sortDir));
    return rest.concat(unknown);
  }

  function formatRate(rate) {
    if (rate == null || Number.isNaN(rate)) return '—';
    return `${(Number(rate) * 100).toFixed(1)}%`;
  }

  function rateBarWidth(rate) {
    if (rate == null || Number.isNaN(rate)) return 0;
    return Math.max(0, Math.min(100, Number(rate) * 100));
  }

  function kindTagClass(kind) {
    const k = String(kind || 'unknown').replace(/[^a-z0-9_-]/gi, '');
    return `rs-kind rs-kind-${k || 'unknown'}`;
  }

  function templatePreviewUrl(templateId) {
    return `/api/collage/templates/${encodeURIComponent(templateId)}/previews/0`;
  }

  function renderThumb(row) {
    if (row.kind !== 'collage' && row.kind !== 'designer') return '';
    const url = templatePreviewUrl(row.key);
    const alt = `${row.label || row.key || '模板'} 参考图`;
    return `<img class="rs-thumb" src="${escapeHtml(url)}" data-full="${escapeHtml(url)}" alt="${escapeHtml(alt)}" title="查看参考图" />`;
  }

  function statusBadge(status) {
    const s = String(status || 'pending');
    const label = STATUS_LABEL[s] || s;
    return `<span class="review-badge review-${escapeHtml(s)}">${escapeHtml(label)}</span>`;
  }

  function notify(msg, title) {
    if (typeof showAlert === 'function') return showAlert(msg, title || '提示');
    window.alert(msg);
    return Promise.resolve();
  }

  async function fetchStats() {
    if (loading) return;
    loading = true;
    loadError = '';
    render();
    try {
      const r = await fetch(buildStatsUrl());
      const data = await safeJson(r);
      if (!r.ok || !data.ok) {
        throw new Error(data.detail || data.error || data.message || '加载失败');
      }
      payload = data;
    } catch (err) {
      payload = null;
      loadError = err.message || String(err);
      await notify('加载过审统计失败: ' + loadError);
    } finally {
      loading = false;
      render();
    }
  }

  async function syncReview() {
    if (syncing) return;
    syncing = true;
    render();
    try {
      const r = await fetch('/api/review/sync', { method: 'POST' });
      const data = await safeJson(r);
      if (!r.ok || !data.ok) {
        throw new Error(data.detail || data.error || '同步失败');
      }
      const updated = Number(data.updated || 0);
      const matched = Number(data.matched || 0);
      await notify(`已同步过审状态，更新 ${updated} 个包，匹配 ${matched} 条。`, '同步完成');
      await fetchStats();
    } catch (err) {
      await notify('同步失败: ' + (err.message || String(err)));
    } finally {
      syncing = false;
      render();
    }
  }

  function onPresetClick(preset) {
    datePreset = preset;
    fetchStats();
  }

  function onCustomApply() {
    if (!mount) return;
    const fromInp = mount.querySelector('#rs-date-from');
    const toInp = mount.querySelector('#rs-date-to');
    customFrom = fromInp ? fromInp.value : '';
    customTo = toInp ? toInp.value : '';
    datePreset = 'custom';
    fetchStats();
  }

  function onSortClick(col) {
    if (sortCol === col) sortDir = sortDir === 'asc' ? 'desc' : 'asc';
    else {
      sortCol = col;
      sortDir = col === 'label' || col === 'kind' ? 'asc' : 'desc';
    }
    render();
  }

  function toggleExpand(key) {
    if (expandedKeys.has(key)) expandedKeys.delete(key);
    else expandedKeys.add(key);
    render();
  }

  function onRowClick(row, prefix) {
    const key = rowKey(row, prefix);
    if (row.key === 'standard' && prefix === 'g') {
      const willExpand = !expandedKeys.has(key);
      standardDimOpen = willExpand;
      if (standardDimOpen && !selectedDim) selectedDim = 'text_style';
    }
    toggleExpand(key);
  }

  function renderDetailApps(apps, showReason) {
    if (!apps || !apps.length) {
      return '<p class="rs-detail-empty">无明细</p>';
    }
    const head = `
      <div class="rs-detail-head${showReason ? ' rs-detail-head-with-reason' : ''}">
        <span>App 名</span><span>包名</span><span>选套日期</span><span>状态</span><span>飞书原始状态</span>
        ${showReason ? '<span>原因</span>' : ''}
      </div>`;
    const rows = apps.map((app) => {
      const reasonCell = showReason
        ? `<span>${escapeHtml(app.reason || '—')}</span>`
        : '';
      return `<div class="rs-detail-row${showReason ? ' rs-detail-row-with-reason' : ''}">
        <span>${escapeHtml(app.name || '—')}</span>
        <span class="rs-mono">${escapeHtml(app.package_name || '—')}</span>
        <span>${escapeHtml(app.submit_date || '—')}</span>
        <span>${statusBadge(app.status)}${app.returned ? ' <span class="review-badge review-returned">被打回</span>' : ''}</span>
        <span class="rs-muted">${escapeHtml(app.raw || '—')}</span>
        ${reasonCell}
      </div>`;
    }).join('');
    return `<div class="rs-detail-table">${head}${rows}</div>`;
  }

  function renderDataRow(row, prefix) {
    const key = rowKey(row, prefix);
    const expanded = expandedKeys.has(key);
    const counts = row.counts || {};
    const ratePct = formatRate(row.rate);
    const barW = rateBarWidth(row.rate);
    const showReason = row.kind === 'unknown';
    return `
      <div class="rs-row-wrap${expanded ? ' expanded' : ''}" data-rs-key="${escapeHtml(key)}">
        <button type="button" class="rs-row${row.key === 'standard' && prefix === 'g' && standardDimOpen ? ' rs-row-standard-active' : ''}" data-action="toggle-row" data-key="${escapeHtml(key)}" data-prefix="${escapeHtml(prefix)}" data-row-key="${escapeHtml(row.key)}">
          <span class="rs-cell rs-cell-label">
            <span class="rs-expand-icon" aria-hidden="true">${expanded ? '▾' : '▸'}</span>
            ${renderThumb(row)}
            <span class="rs-label-text">${escapeHtml(row.label || row.key || '—')}</span>
          </span>
          <span class="rs-cell"><span class="${kindTagClass(row.kind)}">${escapeHtml(KIND_LABEL[row.kind] || row.kind || '未知')}</span></span>
          <span class="rs-cell rs-num">${Number(row.decided || 0)}</span>
          <span class="rs-cell rs-num">${Number(counts.approved || 0)}</span>
          <span class="rs-cell rs-num">${Number(counts.rejected || 0)}</span>
          <span class="rs-cell rs-num">${Number(counts.returned || 0)}</span>
          <span class="rs-cell rs-cell-rate">
            <span class="rs-rate-text">${escapeHtml(ratePct)}</span>
            <span class="rs-rate-bar" aria-hidden="true"><span class="rs-rate-fill" style="width:${barW}%"></span></span>
          </span>
        </button>
        ${expanded ? `<div class="rs-detail">${renderDetailApps(row.apps, showReason)}</div>` : ''}
      </div>`;
  }

  function renderTableHead(firstLabel) {
    return COLUMNS.map((col) => {
      const displayLabel = col.id === 'label' && firstLabel ? firstLabel : col.label;
      const numClass = col.numeric ? ' rs-th-num' : '';
      if (!col.sortable) {
        return `<span class="rs-th${numClass}">${escapeHtml(displayLabel)}</span>`;
      }
      const active = sortCol === col.id;
      const arrow = active ? (sortDir === 'asc' ? ' ↑' : ' ↓') : '';
      return `<button type="button" class="rs-th rs-th-sort${numClass}${active ? ' active' : ''}" data-action="sort" data-col="${escapeHtml(col.id)}">${escapeHtml(displayLabel)}${arrow}</button>`;
    }).join('');
  }

  function groupsRows() {
    return (payload && payload.groups) || [];
  }

  function dimRows() {
    if (!payload || !selectedDim) return [];
    const dims = payload.standard_dims || {};
    return dims[selectedDim] || [];
  }

  function renderTableBlock(rows, prefix, emptyMsg) {
    const sorted = sortedRows(rows);
    if (!sorted.length) {
      return `<p class="rs-empty">${escapeHtml(emptyMsg || '暂无已选套数据')}</p>`;
    }
    const firstLabel = prefix === 'd' ? (DIM_LABEL[selectedDim] || selectedDim) : undefined;
    return `
      <div class="rs-table">
        <div class="rs-thead">${renderTableHead(firstLabel)}</div>
        <div class="rs-tbody">
          ${sorted.map((row) => renderDataRow(row, prefix)).join('')}
        </div>
      </div>`;
  }

  function renderDimBar() {
    if (!standardDimOpen) return '';
    const hint = selectedDim === 'layout'
      ? '<p class="rs-layout-hint">一套含多个布局，合计大于套数</p>'
      : '';
    const buttons = DIM_KEYS.map((dk) => {
      const active = selectedDim === dk;
      return `<button type="button" class="rs-dim-btn${active ? ' active' : ''}" data-action="dim" data-dim="${escapeHtml(dk)}">${escapeHtml(DIM_LABEL[dk])}</button>`;
    }).join('');
    return `<div class="rs-dim-bar"><span class="rs-dim-label">标准生成 · 维度</span>${buttons}</div>${hint}`;
  }

  function renderToolbarMeta() {
    if (!payload) return '';
    const parts = [];
    if (payload.generated_at) {
      parts.push(`数据生成时间：${escapeHtml(String(payload.generated_at).replace('T', ' '))}`);
    }
    if (Number(payload.total || 0) >= 0) {
      parts.push(`样本 ${Number(payload.total || 0)} 套`);
    }
    if (Number(payload.skipped || 0) > 0) {
      parts.push(`已跳过 ${Number(payload.skipped)} 个异常项目`);
    }
    return parts.length ? `<div class="rs-meta">${parts.join(' · ')}</div>` : '';
  }

  function renderShell() {
    if (!mount) return;
    const presetClass = (p) => (datePreset === p ? ' active' : '');
    const customHidden = datePreset === 'custom' ? '' : ' hidden';
    const loadingText = loading ? '加载中…' : '';
    mount.innerHTML = `
      <div class="uploader-head rs-head">
        <h2>📊 过审统计</h2>
        <div class="rs-toolbar">
          <div class="rs-range-group" role="group" aria-label="时间范围">
            <button type="button" class="rs-preset-btn${presetClass('all')}" data-action="preset" data-preset="all">全部</button>
            <button type="button" class="rs-preset-btn${presetClass('7')}" data-action="preset" data-preset="7">近 7 天</button>
            <button type="button" class="rs-preset-btn${presetClass('30')}" data-action="preset" data-preset="30">近 30 天</button>
            <button type="button" class="rs-preset-btn${presetClass('custom')}" data-action="preset" data-preset="custom">自定义</button>
          </div>
          <div class="rs-custom-range${customHidden}" id="rs-custom-range">
            <label>起 <input id="rs-date-from" type="date" value="${escapeHtml(customFrom)}" /></label>
            <label>止 <input id="rs-date-to" type="date" value="${escapeHtml(customTo)}" /></label>
            <button type="button" class="ghost-btn small" data-action="apply-custom">应用</button>
          </div>
          <button type="button" id="rs-sync-btn" class="ghost-btn small"${syncing ? ' disabled' : ''}>${syncing ? '同步中…' : '🔄 同步过审状态'}</button>
        </div>
        ${renderToolbarMeta()}
        ${loadError ? `<p class="rs-error">${escapeHtml(loadError)}</p>` : '<p class="rs-error rs-muted"></p>'}
        ${loadingText ? `<p class="rs-loading hint">${escapeHtml(loadingText)}</p>` : ''}
      </div>
      <div class="rs-body">
        ${payload && !loading ? renderTableBlock(groupsRows(), 'g') : (loading ? '' : '<p class="rs-empty">暂无已选套数据</p>')}
        ${payload && !loading && standardDimOpen ? renderDimBar() + renderTableBlock(dimRows(), 'd', '该维度暂无数据') : ''}
      </div>
    `;
    bindMountEvents();
  }

  function bindMountEvents() {
    if (!mount) return;
    mount.querySelectorAll('[data-action="preset"]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const preset = btn.getAttribute('data-preset');
        if (preset === 'custom') {
          datePreset = 'custom';
          render();
          return;
        }
        onPresetClick(preset);
      });
    });
    const applyBtn = mount.querySelector('[data-action="apply-custom"]');
    if (applyBtn) applyBtn.addEventListener('click', onCustomApply);
    const syncBtn = mount.querySelector('#rs-sync-btn');
    if (syncBtn) syncBtn.addEventListener('click', syncReview);

    mount.querySelectorAll('[data-action="sort"]').forEach((btn) => {
      btn.addEventListener('click', () => onSortClick(btn.getAttribute('data-col')));
    });

    mount.querySelectorAll('[data-action="dim"]').forEach((btn) => {
      btn.addEventListener('click', () => {
        selectedDim = btn.getAttribute('data-dim') || 'text_style';
        for (const k of expandedKeys) {
          if (k.startsWith('d:')) expandedKeys.delete(k);
        }
        render();
      });
    });

    mount.querySelectorAll('[data-action="toggle-row"]').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        if (e.target.closest('.rs-thumb')) return;
        const prefix = btn.getAttribute('data-prefix') || 'g';
        const rowKeyVal = btn.getAttribute('data-row-key');
        const rows = prefix === 'd' ? dimRows() : groupsRows();
        const row = rows.find((r) => r.key === rowKeyVal);
        if (row) onRowClick(row, prefix);
      });
    });
  }

  function render() {
    renderShell();
  }

  function init() {
    mount = document.getElementById('panel-review-stats');
    if (!mount || initialized) return;
    initialized = true;
    mount.addEventListener('error', (e) => {
      const img = e.target;
      if (img && img.classList && img.classList.contains('rs-thumb')) img.remove();
    }, true);
    render();
  }

  function onShow() {
    if (!initialized) init();
    if (!everShown) {
      everShown = true;
      fetchStats();
    }
  }

  window.ReviewStats = { onShow };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
