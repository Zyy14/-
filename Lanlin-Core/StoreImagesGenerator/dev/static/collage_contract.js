(function exposeCollageContract(root, factory) {
  const contract = factory();
  if (typeof module === 'object' && module.exports) module.exports = contract;
  if (root) root.CollageContract = contract;
}(typeof globalThis !== 'undefined' ? globalThis : this, function createContract() {
  function validateConfig(templates, config) {
    // 随机模板：不要求前端指定具体 template_id/source_pages，由后端按每个
    // 项目自身截图数各自挑选，前端无需（也无法）预校验。
    if (config.random) return '';
    const template = templates.find((item) => item.id === config.template_id);
    if (!template) return '请选择可用模板';
    // 设计台模板允许少选：服务端按所选顺序循环补齐，例如 1、2、1、2。
    if (template.engine === 'designer_ai') {
      if (!config.source_pages.length || config.source_pages.some((page) => !page)) {
        return '请至少选择 1 张截图';
      }
      if (config.source_pages.length > template.need) {
        return `模板需要 ${template.need} 张截图`;
      }
    } else if (config.source_pages.length !== template.need || config.source_pages.some((page) => !page)) {
      return `模板需要 ${template.need} 张截图`;
    }
    if (new Set(config.source_pages).size !== config.source_pages.length) {
      return '每个素材位必须选择不同截图';
    }
    return '';
  }

  function requestPayload(payload, config) {
    return { ...payload, engine: 'collage', collage: config };
  }

  function warningDetails(warnings) {
    return (warnings || []).map((warning) => {
      const item = warning && typeof warning === 'object' ? warning : {};
      const explicitMessage = typeof item.message === 'string' ? item.message.trim() : '';
      const message = explicitMessage || item.code
        || (warning && typeof warning === 'object' ? '模板生成警告' : String(warning));
      const details = [];
      if (item.stage) details.push(`stage: ${item.stage}`);
      if (item.step_id) details.push(`step_id: ${item.step_id}`);
      if (item.code && item.code !== message) details.push(`code: ${item.code}`);
      if (item.fallback) details.push(`fallback: ${item.fallback}`);
      if (Object.prototype.hasOwnProperty.call(item, 'retryable')) {
        details.push(`retryable: ${Boolean(item.retryable)}`);
      }
      return details.length ? `${message} (${details.join('; ')})` : message;
    });
  }

  function createWarningTrigger(document, warnings, onOpen) {
    const details = warningDetails(warnings);
    const trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.className = 'template-badge template-warning-trigger';
    trigger.textContent = `⚠ ${details.length}`;
    trigger.title = details.join('\n');
    trigger.setAttribute('aria-label', `查看 ${details.length} 条模板生成警告`);
    trigger.addEventListener('click', (event) => {
      event.stopPropagation();
      onOpen(details);
    });
    return trigger;
  }

  function resultGridClass(engine) {
    return engine === 'collage'
      ? 'results-row-grid collage-results-row-grid'
      : 'results-row-grid';
  }

  function previewState(images, requestedIndex) {
    const items = Array.isArray(images) ? images : [];
    if (!items.length) {
      return { index: 0, total: 0, current: null, hasNavigation: false };
    }
    const rawIndex = Number.isFinite(Number(requestedIndex)) ? Number(requestedIndex) : 0;
    const index = ((Math.trunc(rawIndex) % items.length) + items.length) % items.length;
    return {
      index,
      total: items.length,
      current: items[index],
      hasNavigation: items.length > 1,
    };
  }

  function resultRows(items) {
    const bySet = new Map();
    for (const item of items) {
      if (item.engine !== 'collage' || !item.ok) continue;
      const key = `${item.batch || '_unknown'}:${item.variant || 1}`;
      if (!bySet.has(key)) {
        bySet.set(key, {
          batch: item.batch || '_unknown',
          variant: item.variant || 1,
          engine: 'collage',
          template_id: item.template_id,
          template_label: item.template_label || item.template_id,
          capabilities: item.capabilities || {},
          warnings: item.warnings || [],
          cells: [],
        });
      }
      bySet.get(key).cells.push(item);
    }
    return [...bySet.values()]
      .map((row) => ({
        ...row,
        cells: row.cells.slice().sort((a, b) => (a.position || 0) - (b.position || 0)),
      }))
      .sort((a, b) => (a.batch < b.batch ? 1 : a.batch > b.batch ? -1 : a.variant - b.variant));
  }

  return {
    createWarningTrigger,
    previewState,
    requestPayload,
    resultGridClass,
    resultRows,
    validateConfig,
    warningDetails,
  };
}));
