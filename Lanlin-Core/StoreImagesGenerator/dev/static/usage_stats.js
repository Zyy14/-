/**
 * 用量统计 Tab：按日期看中转站调用次数，以及设计台 / 正式出图的套数和张数。
 * IIFE，仅暴露 window.UsageStats。
 */
(function () {
  'use strict';

  /** @type {HTMLElement|null} */
  let mount = null;
  let initialized = false;
  let loading = false;

  /** @type {object|null} */
  let payload = null;
  let loadError = '';

  let rangeFrom = localDaysAgo(29);
  let rangeTo = todayLocal();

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
    return { from: rangeFrom || '', to: rangeTo || '' };
  }

  function activePreset() {
    const today = todayLocal();
    if (!rangeFrom && !rangeTo) return 'all';
    if (rangeTo === today && rangeFrom === localDaysAgo(6)) return '7';
    if (rangeTo === today && rangeFrom === localDaysAgo(29)) return '30';
    return 'custom';
  }

  function rangeLabel() {
    if (rangeFrom && rangeTo) return `${rangeFrom} 至 ${rangeTo}`;
    if (rangeFrom) return `${rangeFrom} 起`;
    if (rangeTo) return `截至 ${rangeTo}`;
    return '全部';
  }

  function setPreset(preset) {
    if (preset === '7') {
      rangeFrom = localDaysAgo(6);
      rangeTo = todayLocal();
    } else if (preset === '30') {
      rangeFrom = localDaysAgo(29);
      rangeTo = todayLocal();
    } else if (preset === 'all') {
      rangeFrom = '';
      rangeTo = '';
    }
  }

  function buildUrl() {
    const { from, to } = queryRange();
    const params = new URLSearchParams();
    if (from) params.set('from', from);
    if (to) params.set('to', to);
    const q = params.toString();
    return q ? `/api/usage_stats?${q}` : '/api/usage_stats';
  }

  function notify(msg, title) {
    if (typeof showAlert === 'function') return showAlert(msg, title || '提示');
    window.alert(msg);
    return Promise.resolve();
  }

  function setCount(side) {
    const box = (payload && payload.sets && payload.sets[side]) || {};
    return {
      sets: Number(box.sets || 0),
      images: Number(box.images || 0),
    };
  }

  function renderCards() {
    const designer = setCount('designer');
    const formal = setCount('formal');
    return `
      <div class="us-cards">
        <div class="us-card">
          <div class="us-card-label">模板设计台</div>
          <div class="us-card-num">${designer.images} 张</div>
        </div>
        <div class="us-card">
          <div class="us-card-label">正式出图</div>
          <div class="us-card-num">${formal.sets} 套 · ${formal.images} 张</div>
        </div>
      </div>`;
  }

  function renderRows() {
    const calls = (payload && payload.calls) || [];
    if (!calls.length) {
      return '<p class="rs-empty">这个时间范围内没有调用记录</p>';
    }
    const rows = calls.map((row) => {
      const ok = Number(row.ok || 0);
      const fail = Number(row.fail || 0);
      return `
        <div class="us-row">
          <div class="us-cell">${escapeHtml(row.host)}</div>
          <div class="us-cell">${escapeHtml(row.model)}</div>
          <div class="us-cell us-num">${ok}</div>
          <div class="us-cell us-num">${fail}</div>
          <div class="us-cell us-num">${ok + fail}</div>
        </div>`;
    }).join('');
    return `
      <div class="us-table">
        <div class="us-row us-head">
          <div>中转站</div>
          <div>模型</div>
          <div class="us-num">成功</div>
          <div class="us-num">失败</div>
          <div class="us-num">合计</div>
        </div>
        ${rows}
      </div>`;
  }

  function renderShell() {
    if (!mount) return;
    const synced = payload && payload.synced_at ? payload.synced_at : '尚未同步';
    const current = activePreset();
    const presets = [
      ['7', '近 7 天'],
      ['30', '近 30 天'],
      ['all', '全部'],
    ];
    const presetBtns = presets.map(([id, label]) => (
      `<button type="button" class="rs-preset-btn${current === id ? ' active' : ''}" data-preset="${id}">${label}</button>`
    )).join('');
    mount.innerHTML = `
      <div class="rs-head">
        <div class="rs-toolbar">
          <div class="rs-range-group">${presetBtns}</div>
          <div class="rs-custom-range">
            <label>从 <input type="date" id="us-from" value="${escapeHtml(rangeFrom)}" /></label>
            <label>到 <input type="date" id="us-to" value="${escapeHtml(rangeTo)}" /></label>
            <button type="button" class="ghost-btn small" id="us-apply">查询</button>
          </div>
          <button type="button" class="ghost-btn small" id="us-refresh" ${loading ? 'disabled' : ''}>刷新</button>
        </div>
        <p class="rs-meta">统计区间 ${escapeHtml(rangeLabel())}。最近同步 ${escapeHtml(synced)}。服务每天 23:10 自动同步一次；日志原文不会被改写。</p>
        <p class="rs-error">${escapeHtml(loadError)}</p>
      </div>
      <div class="rs-body">
        ${payload ? renderCards() : ''}
        ${payload ? renderRows() : '<p class="rs-empty">加载中…</p>'}
      </div>`;
    bind();
  }

  function bind() {
    if (!mount) return;
    mount.querySelectorAll('[data-preset]').forEach((btn) => {
      btn.addEventListener('click', () => {
        setPreset(btn.getAttribute('data-preset') || '30');
        loadError = '';
        fetchStats();
      });
    });
    const apply = mount.querySelector('#us-apply');
    if (apply) {
      apply.addEventListener('click', () => {
        rangeFrom = (mount.querySelector('#us-from') || {}).value || '';
        rangeTo = (mount.querySelector('#us-to') || {}).value || '';
        if (rangeFrom && rangeTo && rangeFrom > rangeTo) {
          loadError = '开始日期不能晚于结束日期';
          renderShell();
          return;
        }
        loadError = '';
        fetchStats();
      });
    }
    const refresh = mount.querySelector('#us-refresh');
    if (refresh) refresh.addEventListener('click', () => fetchStats());
  }

  async function fetchStats() {
    if (loading) return;
    loading = true;
    loadError = '';
    renderShell();
    try {
      const r = await fetch(buildUrl());
      const data = await safeJson(r);
      if (!r.ok || !data.ok) {
        throw new Error(data.detail || data.error || data.message || '加载失败');
      }
      payload = data;
    } catch (err) {
      payload = null;
      loadError = err.message || String(err);
      await notify('加载用量统计失败: ' + loadError);
    } finally {
      loading = false;
      renderShell();
    }
  }

  function init() {
    mount = document.getElementById('panel-usage-stats');
    if (!mount || initialized) return;
    initialized = true;
    renderShell();
  }

  function onShow() {
    if (!initialized) init();
    fetchStats();
  }

  window.UsageStats = { onShow, refresh: fetchStats };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
