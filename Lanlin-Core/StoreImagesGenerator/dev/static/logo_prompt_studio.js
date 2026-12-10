(function initializeLogoPromptStudio() {
  'use strict';

  const contract = window.LogoPromptStudioContract;
  const bootstrap = window.LOGO_PROMPT_STUDIO_BOOTSTRAP || {};
  const themeLabels = {
    cartoon: '卡通',
    beauty: '美妆',
    fruit: '水果',
    word: '文字',
  };
  const moduleLabels = {
    identity: '主题设置',
    categories: '标志类别',
    styles: '风格方向',
    references: '优质案例',
    rules: '品质规则',
    recipes: '组合方向',
    direct_template: '直接生成结构',
    llm_template: '创意生成结构',
    img2img_template: '参考图生成结构',
  };
  const modulePurposes = {
    identity: '定义主题名称、说明和生产状态',
    categories: '决定 Logo 要生成的主体类别',
    styles: '决定整体画法、质感和视觉气质',
    references: '提供可复用的优秀案例和参考图',
    rules: '约束结果不能出现什么，守住质量底线',
    recipes: '把多个维度绑定成一套组合方向',
    direct_template: '把选中的内容直接组装成图片 Prompt',
    llm_template: '把选中的内容交给模型扩写成图片 Prompt',
    img2img_template: '把图片 Prompt 和参与生图的参考图组合起来',
  };
  const collectionTypes = new Set(['categories', 'styles', 'references', 'rules', 'recipes']);

  const state = {
    catalog: null,
    theme: null,
    draft: null,
    selectedModuleKey: null,
    selectedEntries: new Map(),
    expandedDimensionKeys: new Set(),
    expandedModuleGroups: new Set(['dimensions']),
    dirtyModuleKeys: new Set(),
    saveStatus: 'idle',
    validation: null,
    advancedOpen: false,
    generationFlowOpen: true,
    pendingOption: null,
    conflictVersion: null,
    saveTimer: null,
    savePromise: null,
    analysis: {
      asset: null,
      themeId: null,
      theme: null,
      themeConfirmed: false,
      job: null,
      result: null,
      decisions: {},
      applied: new Set(),
    },
    comparison: {
      job: null,
      payload: null,
      result: null,
      evaluation: null,
    },
    evidenceIds: new Set(),
    dialogLastFocus: null,
  };

  const dom = {};

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function icon(name) {
    const node = element('i');
    node.dataset.lucide = name;
    node.setAttribute('aria-hidden', 'true');
    return node;
  }

  function button(label, options) {
    const settings = options || {};
    const node = element('button', settings.className || 'lps-button');
    node.type = 'button';
    if (settings.icon) node.appendChild(icon(settings.icon));
    if (label) node.appendChild(element('span', '', label));
    if (settings.title) {
      node.title = settings.title;
      node.setAttribute('aria-label', settings.title);
    }
    if (settings.action) node.dataset.action = settings.action;
    if (settings.disabled) node.disabled = true;
    return node;
  }

  function refreshIcons() {
    if (window.lucide && typeof window.lucide.createIcons === 'function') {
      window.lucide.createIcons({ attrs: { 'aria-hidden': 'true' } });
    }
  }

  function showToast(message) {
    dom.toast.textContent = message;
    dom.toast.hidden = false;
    window.clearTimeout(showToast.timer);
    showToast.timer = window.setTimeout(() => { dom.toast.hidden = true; }, 3600);
  }

  class APIError extends Error {
    constructor(error, status) {
      super(error && error.message ? error.message : '请求失败');
      this.code = error && error.code ? error.code : 'request_failed';
      this.details = error && error.details ? error.details : {};
      this.status = status;
    }
  }

  async function request(url, options) {
    const response = await fetch(url, options);
    const contentType = response.headers.get('content-type') || '';
    const payload = contentType.includes('application/json') ? await response.json() : null;
    if (!response.ok) throw new APIError(payload && payload.error, response.status);
    return payload;
  }

  const api = {
    catalog: () => request('/api/logo-prompt/catalog'),
    theme: (themeId) => request(`/api/logo-prompt/themes/${encodeURIComponent(themeId)}`),
    createDraft: (themeId, baseRevisionId) => request('/api/logo-prompt/drafts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ theme: themeId, base_revision_id: baseRevisionId }),
    }),
    draft: (draftId) => request(`/api/logo-prompt/drafts/${encodeURIComponent(draftId)}`),
    patchModule: (patch) => request(
      `/api/logo-prompt/drafts/${encodeURIComponent(patch.draftId)}/modules`,
      {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(patch.body),
      },
    ),
    uploadAsset: (file) => {
      const body = new FormData();
      body.append('file', file);
      return request('/api/logo-prompt/assets', { method: 'POST', body });
    },
    promptFragment: (description, assetIds) => request('/api/logo-prompt/prompt-fragment', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ description_zh: description, asset_ids: assetIds }),
    }),
    compile: (payload) => request('/api/logo-prompt/compile', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
    revisions: (themeId) => request(`/api/logo-prompt/revisions?theme=${encodeURIComponent(themeId)}`),
    validate: (draftId) => request(`/api/logo-prompt/drafts/${encodeURIComponent(draftId)}/validate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: '{}',
    }),
    publish: (draftId, payload) => request(`/api/logo-prompt/drafts/${encodeURIComponent(draftId)}/publish`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
    analyze: (payload) => request('/api/logo-prompt/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
    compare: (payload) => request('/api/logo-prompt/compare', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
    job: (jobId) => request(`/api/logo-prompt/jobs/${encodeURIComponent(jobId)}`),
    retryJob: (jobId, step) => request(`/api/logo-prompt/jobs/${encodeURIComponent(jobId)}/retry`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ step }),
    }),
    revision: (revisionId) => request(`/api/logo-prompt/revisions/${encodeURIComponent(revisionId)}`),
    diff: (left, right) => request('/api/logo-prompt/diff', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ left, right }),
    }),
    restore: (payload) => request('/api/logo-prompt/restore', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
    recordEvaluation: (comparisonId, evaluation) => request(
      `/api/logo-prompt/comparisons/${encodeURIComponent(comparisonId)}/evaluation`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ evaluation }),
      },
    ),
  };

  function selectedModule() {
    return state.theme && state.theme.modules
      ? state.theme.modules[state.selectedModuleKey]
      : null;
  }

  function entryList(module) {
    if (!module) return [];
    if (module.module_type === 'dimension') return Array.isArray(module.options) ? module.options : [];
    if (collectionTypes.has(module.module_type)) return Array.isArray(module.items) ? module.items : [];
    return [];
  }

  function enabledEntryCount(module) {
    return entryList(module).filter((entry) => entry && entry.enabled !== false).length;
  }

  function modulePurpose(module) {
    if (module && module.module_type === 'dimension') {
      return module.description_zh || '控制一个 Logo 的视觉维度';
    }
    return modulePurposes[module && module.module_type] || '当前主题的生成配置';
  }

  function moduleEffectSteps(module) {
    if (module && module.module_type === 'dimension') {
      return [
        '启用的方向才会进入候选池。',
        '每次生成会按适用范围选择一个方向。',
        '英文生成描述会写入 Prompt；中文说明主要帮助设计查看。',
      ];
    }
    const steps = {
      identity: ['定义当前主题的名称和生产状态。'],
      categories: ['先决定生成什么主体，再影响后续可用的风格和维度。'],
      styles: ['从当前类别兼容的风格中选择，影响整体画法和质感。'],
      references: ['参考图可只用于分析，也可标记为参与生图。'],
      rules: ['把质量底线加入 Prompt，限制不应出现的内容。'],
      recipes: ['存在组合方向时，可以让多个维度按一套方案一起生效。'],
      direct_template: ['把类别、风格、维度和规则直接拼成最终 Prompt。'],
      llm_template: ['把类别、风格、维度和规则交给模型扩写成最终 Prompt。'],
      img2img_template: ['把最终 Prompt 与标记为“参与生图”的参考图一起发送。'],
    };
    return steps[module && module.module_type] || ['这是当前主题的生成配置。'];
  }

  const branchLabels = {
    default: '全部类别',
    anime: '动漫插画',
    silhouette: '人物剪影',
    suggestive: '成熟暗示',
    playful: '潮酷趣味',
  };

  function dimensionScope(module) {
    const branches = module && Array.isArray(module.applicable_branches)
      ? module.applicable_branches.filter(Boolean)
      : [];
    if (!branches.length || branches.includes('default')) return '适用全部类别';
    return `适用：${branches.map((branch) => branchLabels[branch] || branch).join('、')}`;
  }

  function updateThemeOverview() {
    if (!dom.themeOverviewTitle || !state.theme) return;
    const modules = contract.visibleModules(state.theme);
    const findModule = (type) => modules.find((item) => item.module && item.module.module_type === type);
    const dimensions = modules.filter((item) => item.module && item.module.module_type === 'dimension');
    const categories = findModule('categories');
    const styles = findModule('styles');
    const references = findModule('references');
    const themeLabel = themeLabels[state.theme.id] || state.theme.id;
    dom.themeOverviewTitle.textContent = `${themeLabel}主题`;
    dom.themeOverviewDescription.textContent = '先调整“设计维度”；其余模块负责选择资源、组合规则和生成方式。';
    dom.themeOverviewStats.textContent = [
      `${dimensions.length} 个设计维度`,
      `${enabledEntryCount(categories && categories.module)} 个启用主体类别`,
      `${enabledEntryCount(styles && styles.module)} 个启用风格方向`,
      `${enabledEntryCount(references && references.module)} 个优质案例`,
    ].join(' · ');
  }

  function selectedEntry(module) {
    if (state.pendingOption && module && module.module_type === 'dimension') return state.pendingOption;
    const entries = entryList(module);
    const selectedId = state.selectedEntries.get(state.selectedModuleKey);
    return entries.find((item) => item && item.id === selectedId) || entries[0] || null;
  }

  function ensureSelection(moduleKey, module) {
    const entries = entryList(module);
    const selectedId = state.selectedEntries.get(moduleKey);
    if (!entries.some((entry) => entry && entry.id === selectedId)) {
      state.selectedEntries.set(moduleKey, entries[0] ? entries[0].id : null);
    }
  }

  function setSaveStatus(status, message) {
    const labels = {
      idle: '已保存',
      dirty: '待保存',
      saving: '保存中…',
      saved: '已保存',
      error: '保存失败',
      conflict: '需要合并',
    };
    state.saveStatus = status;
    dom.saveStatus.dataset.state = status;
    dom.saveStatus.textContent = message || labels[status] || labels.idle;
  }

  function updateWorkspaceBadge() {
    const isDraft = Boolean(state.draft);
    dom.workspaceBadge.textContent = isDraft ? '草稿' : '生产版';
    dom.workspaceBadge.className = `lps-badge ${isDraft ? 'lps-badge-draft' : 'lps-badge-production'}`;
    dom.revisionLabel.textContent = state.theme
      ? (isDraft ? `草稿 v${state.draft.version}` : '当前生产版')
      : '正在连接';
  }

  function unknownModules() {
    if (!state.theme) return [];
    return contract.visibleModules(state.theme).filter((item) => !item.supported);
  }

  function updateCommandState() {
    const hasTheme = Boolean(state.theme);
    const blockers = unknownModules();
    dom.publishButton.disabled = !bootstrap.write_enabled || !state.draft || blockers.length > 0;
    dom.compareButton.disabled = !hasTheme;
    dom.historyButton.disabled = !hasTheme;
    dom.analysisButton.disabled = !bootstrap.write_enabled || !hasTheme;
    dom.blockerCount.hidden = blockers.length === 0;
    dom.blockerCount.textContent = String(blockers.length);
    dom.blockerCount.title = `${blockers.length} 个模块会阻止发布`;
  }

  async function ensureDraft() {
    if (state.draft) return state.draft;
    if (!bootstrap.write_enabled) throw new Error('当前为只读模式');
    const created = await api.createDraft(state.theme.id, state.theme.active_revision_id);
    state.draft = created;
    updateWorkspaceBadge();
    updateCommandState();
    return created;
  }

  function markModuleDirty(moduleKey) {
    state.dirtyModuleKeys.add(moduleKey);
    state.validation = null;
    setSaveStatus('dirty');
    updateCommandState();
    window.clearTimeout(state.saveTimer);
    state.saveTimer = window.setTimeout(() => {
      state.saveTimer = null;
      saveDirtyModules().catch(() => {});
    }, 700);
  }

  async function saveDirtyModules() {
    if (state.savePromise) return state.savePromise;
    if (!state.dirtyModuleKeys.size) return null;
    state.savePromise = (async () => {
      setSaveStatus('saving');
      try {
        await ensureDraft();
        while (state.dirtyModuleKeys.size) {
          const moduleKey = state.dirtyModuleKeys.values().next().value;
          const module = state.theme.modules[moduleKey];
          const patch = contract.buildModulePatch(
            state.draft.draft_id,
            moduleKey,
            state.draft.version,
            module,
          );
          const updated = await api.patchModule(patch);
          state.draft = updated;
          state.dirtyModuleKeys.delete(moduleKey);
          updateWorkspaceBadge();
        }
        state.conflictVersion = null;
        dom.conflictBanner.hidden = true;
        setSaveStatus('saved');
        updateCommandState();
        return state.draft;
      } catch (error) {
        if (error.code === 'draft_version_conflict') {
          state.conflictVersion = Number(error.details.actual) || null;
          dom.conflictBanner.hidden = false;
          setSaveStatus('conflict');
        } else {
          setSaveStatus('error');
          showToast(error.message || '保存失败');
        }
        throw error;
      } finally {
        state.savePromise = null;
      }
    })();
    return state.savePromise;
  }

  async function flushAutosave() {
    window.clearTimeout(state.saveTimer);
    state.saveTimer = null;
    if (state.savePromise) await state.savePromise;
    if (state.dirtyModuleKeys.size) await saveDirtyModules();
  }

  function moduleDisplayName(item) {
    const module = item.module || {};
    if (module.module_type === 'dimension') return module.label || '未命名调整项';
    if (!item.supported) return '无法编辑的模块';
    return moduleLabels[module.module_type] || '其他设置';
  }

  function renderModuleList() {
    dom.moduleList.replaceChildren();
    updateThemeOverview();
    const groups = new Map(contract.moduleGroupOrder().map((groupId) => [groupId, []]));
    for (const item of contract.visibleModules(state.theme)) {
      const groupId = contract.moduleGroup(item.module);
      if (!groups.has(groupId)) groups.set(groupId, []);
      groups.get(groupId).push(item);
    }
    for (const groupId of contract.moduleGroupOrder()) {
      const items = groups.get(groupId) || [];
      if (!items.length) continue;
      const meta = contract.moduleGroupMeta(groupId);
      const group = element('details', 'lps-module-group');
      group.dataset.groupId = groupId;
      group.open = state.expandedModuleGroups.has(groupId);
      const summary = element('summary', 'lps-module-group-heading');
      const summaryMeta = element('span', 'lps-module-group-summary-meta');
      summaryMeta.append(
        element('span', 'lps-module-group-count', `${items.length} 项`),
        icon('chevron-down'),
      );
      summary.append(element('strong', '', meta.title), summaryMeta);
      group.append(summary, element('p', 'lps-module-group-description', meta.description));
      group.addEventListener('toggle', () => {
        if (group.open) state.expandedModuleGroups.add(groupId);
        else state.expandedModuleGroups.delete(groupId);
      });
      const list = element('div', 'lps-module-group-list');
      for (const item of items) {
        if (groupId === 'dimensions') {
          const disclosure = contract.dimensionDisclosure(
            item,
            state.selectedModuleKey,
            [...state.expandedDimensionKeys],
          );
          const panel = element('section', 'lps-dimension-nav-item');
          panel.dataset.selected = String(disclosure.selected);
          panel.dataset.expanded = String(disclosure.expanded);
          const toggle = element('button', 'lps-dimension-toggle');
          toggle.type = 'button';
          toggle.dataset.moduleKey = item.key;
          toggle.dataset.dimensionToggle = 'true';
          toggle.setAttribute('aria-expanded', String(disclosure.expanded));
          const heading = element('span', 'lps-dimension-toggle-heading');
          heading.append(
            element('strong', '', moduleDisplayName(item)),
            element('span', 'lps-dimension-count', `${disclosure.enabledCount}/${disclosure.optionCount} 已启用`),
          );
          const meta = element('span', 'lps-dimension-toggle-meta');
          meta.append(
            element('span', '', dimensionScope(item.module)),
            icon(disclosure.expanded ? 'chevron-up' : 'chevron-down'),
          );
          toggle.append(heading, meta);
          panel.appendChild(toggle);
          if (disclosure.expanded) {
            const options = element('div', 'lps-dimension-nav-options');
            for (const option of disclosure.options) {
              const optionButton = element('button', 'lps-dimension-nav-option');
              optionButton.type = 'button';
              optionButton.dataset.moduleKey = item.key;
              optionButton.dataset.navOptionId = option.id;
              optionButton.dataset.disabled = String(!option.enabled);
              optionButton.setAttribute('aria-current', String(
                disclosure.selected && state.selectedEntries.get(item.key) === option.id,
              ));
              optionButton.append(
                element('span', 'lps-dimension-option-status'),
                element('span', '', option.label),
              );
              options.appendChild(optionButton);
            }
            if (!disclosure.options.length) options.appendChild(element('p', 'lps-empty', '暂无方向'));
            panel.appendChild(options);
          }
          list.appendChild(panel);
          continue;
        }
        const tab = element('button', 'lps-module-tab');
        tab.type = 'button';
        tab.dataset.moduleKey = item.key;
        tab.dataset.blocked = String(!item.supported);
        tab.setAttribute('role', 'tab');
        tab.setAttribute('aria-selected', String(item.key === state.selectedModuleKey));
        const heading = element('span', 'lps-module-tab-heading');
        heading.appendChild(element('strong', '', moduleDisplayName(item)));
        heading.appendChild(element('span', 'lps-module-tab-scope', groupId === 'dimensions' ? '主题专属' : '当前主题'));
        tab.appendChild(heading);
        const subline = item.module && item.module.module_type === 'dimension'
          ? `${enabledEntryCount(item.module)} 个启用方向 · ${dimensionScope(item.module)}`
          : (!item.supported ? '发布阻断' : modulePurpose(item.module));
        tab.appendChild(element('small', '', subline));
        list.appendChild(tab);
      }
      group.appendChild(list);
      dom.moduleList.appendChild(group);
    }
  }

  function renderGenerationFlow() {
    const flow = element('details', 'lps-generation-flow');
    flow.open = state.generationFlowOpen;
    const summary = element('summary', 'lps-generation-flow-summary');
    const summaryCopy = element('span');
    summaryCopy.append(
      element('strong', '', '当前 Prompt 最后怎么组装'),
      element('small', '', '选择规则、字段顺序和三种生成模式'),
    );
    summary.append(summaryCopy, icon('chevron-down'));
    flow.appendChild(summary);
    const steps = element('ol', 'lps-generation-steps');
    for (const [index, step] of contract.generationFlow().entries()) {
      const item = element('li', 'lps-generation-step');
      item.dataset.step = step.id;
      item.append(
        element('span', 'lps-generation-step-number', String(index + 1)),
        element('strong', '', step.label),
        element('small', '', step.detail),
      );
      steps.appendChild(item);
    }
    flow.appendChild(steps);
    const guide = contract.promptAssemblyGuide();
    const precedence = element('section', 'lps-assembly-section');
    precedence.appendChild(element('h3', '', '方向选择优先级'));
    const precedenceList = element('div', 'lps-precedence-list');
    for (const [index, label] of guide.selection_precedence.entries()) {
      const item = element('span', 'lps-precedence-item');
      item.append(element('b', '', String(index + 1)), element('span', '', label));
      precedenceList.appendChild(item);
    }
    precedence.appendChild(precedenceList);
    flow.appendChild(precedence);

    const fieldsSection = element('section', 'lps-assembly-section');
    fieldsSection.appendChild(element('h3', '', '写入模板的字段'));
    const fields = element('div', 'lps-assembly-fields');
    for (const field of guide.fields) {
      const row = element('article', 'lps-assembly-field');
      const heading = element('div');
      heading.append(element('strong', '', field.label), element('span', '', field.source));
      row.append(heading, element('p', '', field.value));
      fields.appendChild(row);
    }
    fieldsSection.appendChild(fields);
    flow.appendChild(fieldsSection);

    const modesSection = element('section', 'lps-assembly-section');
    modesSection.appendChild(element('h3', '', '选择一种生成模式'));
    const modes = element('div', 'lps-assembly-modes');
    for (const mode of guide.modes) {
      const card = element('article', 'lps-assembly-mode');
      card.append(
        element('strong', '', mode.label),
        element('p', '', mode.result),
      );
      const templateModule = state.theme && state.theme.modules && state.theme.modules[mode.template];
      const template = element('details', 'lps-template-preview');
      template.appendChild(element('summary', '', '查看当前模板'));
      template.appendChild(element('pre', '', templateModule && templateModule.template
        ? templateModule.template
        : '当前主题未配置此模板'));
      card.appendChild(template);
      modes.appendChild(card);
    }
    modesSection.appendChild(modes);
    flow.appendChild(modesSection);
    flow.appendChild(element('p', 'lps-assembly-final', guide.final_step));
    flow.addEventListener('toggle', () => {
      state.generationFlowOpen = flow.open;
    });
    return flow;
  }

  function renderHeading(module, trailing) {
    const heading = element('div', 'lps-editor-heading');
    const copy = element('div');
    copy.appendChild(element('h2', '', module.label || moduleLabels[module.module_type] || '主题设置'));
    copy.appendChild(element(
      'span',
      'lps-editor-scope',
      module.module_type === 'dimension' ? '本主题专属维度' : '当前主题配置',
    ));
    if (module.description_zh) copy.appendChild(element('p', '', module.description_zh));
    copy.appendChild(element('p', 'lps-editor-guidance', `怎么生效：${moduleEffectSteps(module)[0]}`));
    heading.appendChild(copy);
    if (trailing) heading.appendChild(trailing);
    return heading;
  }

  function frequencyControl(weight, disabled) {
    const wrapper = element('fieldset', 'lps-field');
    const legend = element('legend', '', '出现频率');
    wrapper.appendChild(legend);
    const segmented = element('div', 'lps-segmented');
    for (const [value, label] of [['occasionally', '偶尔'], ['balanced', '适中'], ['often', '经常']]) {
      const optionLabel = element('label');
      const input = element('input');
      input.type = 'radio';
      input.name = 'lps-frequency';
      input.value = value;
      input.checked = contract.frequencyLabel(weight) === label;
      input.disabled = disabled;
      optionLabel.append(input, element('span', '', label));
      segmented.appendChild(optionLabel);
    }
    wrapper.appendChild(segmented);
    return wrapper;
  }

  function textField(label, name, value, options) {
    const settings = options || {};
    const wrapper = element('label', 'lps-field');
    wrapper.appendChild(element('span', '', label));
    const input = element(settings.multiline ? 'textarea' : 'input');
    input.name = name;
    input.value = value || '';
    if (!settings.multiline) input.type = settings.type || 'text';
    if (settings.placeholder) input.placeholder = settings.placeholder;
    input.disabled = Boolean(settings.disabled);
    wrapper.appendChild(input);
    return wrapper;
  }

  function renderOptionList(module) {
    const list = element('div', 'lps-option-list');
    const selected = selectedEntry(module);
    for (const option of entryList(module)) {
      const row = element('button', 'lps-option-row');
      row.type = 'button';
      row.dataset.optionId = option.id;
      row.dataset.disabled = String(option.enabled === false);
      row.setAttribute('aria-selected', String(!state.pendingOption && selected && selected.id === option.id));
      const copy = element('span', 'lps-option-copy');
      copy.appendChild(element('strong', '', option.label || '未命名方向'));
      copy.appendChild(element('span', '', option.description_zh || option.description || '待补充视觉描述'));
      row.append(copy, element('span', 'lps-frequency', contract.frequencyLabel(option.weight)));
      list.appendChild(row);
    }
    if (!entryList(module).length) list.appendChild(element('p', 'lps-empty', '暂无设计方向'));
    return list;
  }

  function optionFormValues(form) {
    const selectedFrequency = form.querySelector('input[name="lps-frequency"]:checked');
    return {
      id: form.elements.id.value,
      label: form.elements.label.value,
      description_zh: form.elements.description_zh.value,
      prompt_fragment: form.elements.prompt_fragment.value,
      frequency: selectedFrequency ? selectedFrequency.value : 'balanced',
    };
  }

  function generateOptionId(label) {
    const base = String(label || '')
      .normalize('NFKD')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 36) || 'direction';
    const suffix = Math.random().toString(36).slice(2, 7);
    return `${/^[a-z]/.test(base) ? base : `direction-${base}`}-${suffix}`;
  }

  function renderDimensionEditor(module) {
    const addButton = button('新增方向', {
      className: 'lps-button lps-button-primary', icon: 'plus', action: 'new-option',
      disabled: !bootstrap.write_enabled,
    });
    dom.editor.appendChild(renderHeading(module, addButton));
    const layout = element('div', 'lps-dimension-layout');
    layout.appendChild(renderOptionList(module));
    const form = element('form', 'lps-form-surface');
    form.id = 'lps-option-form';
    const option = selectedEntry(module);
    if (!option) {
      form.appendChild(element('p', 'lps-empty', '点击“新增方向”开始编辑'));
      layout.appendChild(form);
      dom.editor.appendChild(layout);
      renderInspector(module, null);
      return;
    }
    const isNew = Boolean(state.pendingOption);
    form.dataset.optionId = option.id;
    form.appendChild(textField('中文名称', 'label', option.label, {
      placeholder: '例如：软丝带字', disabled: !bootstrap.write_enabled,
    }));
    form.appendChild(textField('视觉描述（给设计看的说明）', 'description_zh', option.description_zh, {
      multiline: true, placeholder: '描述形态、材质和氛围', disabled: !bootstrap.write_enabled,
    }));
    form.appendChild(element('p', 'lps-field-hint', '这段中文帮助团队理解方向，不会直接写入图片 Prompt。'));
    form.appendChild(textField('生成描述（实际生效）', 'prompt_fragment', option.prompt_fragment, {
      multiline: true, disabled: !bootstrap.write_enabled,
    }));
    form.appendChild(element('p', 'lps-field-hint', '这段英文会写入 Prompt 的“设计维度”部分，决定模型实际画什么。'));
    const fragmentActions = element('div', 'lps-inline-actions lps-fragment-actions');
    fragmentActions.appendChild(button('根据参考图生成英文描述', {
      className: 'lps-button lps-button-small', icon: 'sparkles', action: 'suggest-fragment',
      disabled: !bootstrap.write_enabled,
    }));
    form.appendChild(fragmentActions);
    form.appendChild(frequencyControl(option.weight, !bootstrap.write_enabled));

    const enabledRow = element('div', 'lps-field-row');
    const enabledLabel = element('label', 'lps-switch');
    const enabledInput = element('input');
    enabledInput.type = 'checkbox';
    enabledInput.name = 'enabled';
    enabledInput.checked = option.enabled !== false;
    enabledInput.disabled = isNew || !bootstrap.write_enabled;
    enabledLabel.append(enabledInput, element('span', '', '在生成时使用'));
    enabledRow.appendChild(enabledLabel);
    form.appendChild(enabledRow);

    const advanced = element('details', 'lps-advanced');
    advanced.open = state.advancedOpen;
    advanced.appendChild(element('summary', '', '内部信息'));
    const idField = textField('方向 ID', 'id', option.id, { disabled: !isNew || !bootstrap.write_enabled });
    advanced.append(idField);
    form.appendChild(advanced);

    const actions = element('div', 'lps-inline-actions');
    if (isNew) {
      actions.append(
        button('加入方向', { className: 'lps-button lps-button-primary', icon: 'check', action: 'commit-new-option' }),
        button('取消', { className: 'lps-button lps-button-quiet', action: 'cancel-new-option' }),
      );
    } else {
      actions.append(
        button('', { className: 'lps-icon-button', icon: 'copy', action: 'copy-option', title: '复制当前方向' }),
        button(option.enabled === false ? '启用' : '停用', {
          className: option.enabled === false ? 'lps-button lps-button-small' : 'lps-button lps-button-small lps-button-danger',
          icon: option.enabled === false ? 'circle-check' : 'circle-off', action: 'toggle-option',
          disabled: !bootstrap.write_enabled,
        }),
      );
    }
    form.append(actions, element('p', 'lps-validation-message'));
    layout.appendChild(form);
    dom.editor.appendChild(layout);
    bindDimensionForm(form, module, option, isNew);
    renderInspector(module, option);
  }

  function bindDimensionForm(form, module, option, isNew) {
    const validation = form.querySelector('.lps-validation-message');
    form.querySelector('.lps-advanced').addEventListener('toggle', (event) => {
      state.advancedOpen = event.currentTarget.open;
    });
    if (isNew) {
      form.addEventListener('input', () => {
        const values = optionFormValues(form);
        state.pendingOption = { ...state.pendingOption, ...values, weight: contract.frequencyWeight(values.frequency) };
        validation.textContent = '';
        renderInspector(module, state.pendingOption);
      });
      return;
    }
    const update = () => {
      try {
        const updated = contract.updateOption(module, option.id, optionFormValues(form));
        updated.options = updated.options.map((item) => item.id === option.id
          ? { ...item, enabled: form.elements.enabled.checked }
          : item);
        state.theme.modules[state.selectedModuleKey] = updated;
        validation.textContent = '';
        markModuleDirty(state.selectedModuleKey);
        renderModuleList();
        renderInspector(updated, selectedEntry(updated));
      } catch (error) {
        validation.textContent = error.message;
      }
    };
    form.addEventListener('input', update);
    form.addEventListener('change', update);
  }

  function renderIdentityEditor(module) {
    dom.editor.appendChild(renderHeading(module));
    const form = element('form', 'lps-form-surface');
    form.appendChild(textField('主题名称', 'label', module.label, { disabled: !bootstrap.write_enabled }));
    form.appendChild(textField('主题描述', 'description_zh', module.description_zh, {
      multiline: true, disabled: !bootstrap.write_enabled,
    }));
    const enabledLabel = element('label', 'lps-switch');
    const enabled = element('input');
    enabled.type = 'checkbox';
    enabled.name = 'production_enabled';
    enabled.checked = module.production_enabled !== false;
    enabled.disabled = !bootstrap.write_enabled;
    enabledLabel.append(enabled, element('span', '', '允许用于生产生成'));
    form.appendChild(enabledLabel);
    form.addEventListener('input', () => {
      state.theme.modules[state.selectedModuleKey] = {
        ...module,
        label: form.elements.label.value,
        description_zh: form.elements.description_zh.value,
        production_enabled: form.elements.production_enabled.checked,
      };
      markModuleDirty(state.selectedModuleKey);
    });
    dom.editor.appendChild(form);
    renderInspector(module, null);
  }

  function updateCollectionItem(module, itemId, changes) {
    return {
      ...module,
      items: entryList(module).map((item) => item.id === itemId ? { ...item, ...changes } : item),
    };
  }

  function renderCollectionEditor(module) {
    dom.editor.appendChild(renderHeading(module));
    const layout = element('div', 'lps-dimension-layout');
    layout.appendChild(renderOptionList(module));
    const item = selectedEntry(module);
    const form = element('form', 'lps-form-surface');
    if (!item) {
      form.appendChild(element('p', 'lps-empty', '当前没有可编辑内容'));
    } else {
      form.dataset.optionId = item.id;
      form.appendChild(textField('中文名称', 'label', item.label, { disabled: !bootstrap.write_enabled }));
      const descriptionKey = Object.prototype.hasOwnProperty.call(item, 'description_zh') ? 'description_zh' : 'description';
      form.appendChild(textField('视觉描述', 'description', item[descriptionKey] || '', {
        multiline: true, disabled: !bootstrap.write_enabled,
      }));
      form.appendChild(frequencyControl(item.weight, !bootstrap.write_enabled));
      const enabledLabel = element('label', 'lps-switch');
      const enabled = element('input');
      enabled.type = 'checkbox';
      enabled.name = 'enabled';
      enabled.checked = item.enabled !== false;
      enabled.disabled = !bootstrap.write_enabled;
      enabledLabel.append(enabled, element('span', '', '启用'));
      form.appendChild(enabledLabel);
      const advanced = element('details', 'lps-advanced');
      advanced.open = state.advancedOpen;
      advanced.appendChild(element('summary', '', '高级详情'));
      const idLabel = element('label', '', '内部 ID');
      idLabel.appendChild(element('code', '', item.id || ''));
      advanced.appendChild(idLabel);
      const promptKey = Object.prototype.hasOwnProperty.call(item, 'prompt_fragment')
        ? 'prompt_fragment'
        : (Object.prototype.hasOwnProperty.call(item, 'prompt') ? 'prompt' : null);
      if (promptKey) advanced.appendChild(textField('英文生成描述', 'prompt', item[promptKey], {
        multiline: true, disabled: !bootstrap.write_enabled,
      }));
      form.appendChild(advanced);
      form.addEventListener('input', () => {
        const selectedFrequency = form.querySelector('input[name="lps-frequency"]:checked');
        const changes = {
          label: form.elements.label.value,
          [descriptionKey]: form.elements.description.value,
          weight: contract.frequencyWeight(selectedFrequency ? selectedFrequency.value : 'balanced'),
          enabled: form.elements.enabled.checked,
        };
        if (promptKey && form.elements.prompt) changes[promptKey] = form.elements.prompt.value;
        const updated = updateCollectionItem(module, item.id, changes);
        state.theme.modules[state.selectedModuleKey] = updated;
        markModuleDirty(state.selectedModuleKey);
        renderModuleList();
        renderInspector(updated, selectedEntry(updated));
      });
      form.querySelector('.lps-advanced').addEventListener('toggle', (event) => {
        state.advancedOpen = event.currentTarget.open;
      });
    }
    layout.appendChild(form);
    dom.editor.appendChild(layout);
    renderInspector(module, item);
  }

  function renderTemplateEditor(module) {
    dom.editor.appendChild(renderHeading({ ...module, label: moduleLabels[module.module_type] }));
    const preview = element('div', 'lps-preview');
    preview.append(
      element('strong', '', '生成结构已配置'),
      element('p', '', '当前主题的设计方向会按此结构组合。'),
    );
    dom.editor.appendChild(preview);
    const advanced = element('details', 'lps-advanced');
    advanced.open = state.advancedOpen;
    advanced.appendChild(element('summary', '', '高级详情'));
    const templateField = textField('模板内容', 'template', module.template, {
      multiline: true, disabled: !bootstrap.write_enabled,
    });
    advanced.appendChild(templateField);
    advanced.addEventListener('toggle', (event) => { state.advancedOpen = event.currentTarget.open; });
    templateField.querySelector('textarea').addEventListener('input', (event) => {
      state.theme.modules[state.selectedModuleKey] = { ...module, template: event.target.value };
      markModuleDirty(state.selectedModuleKey);
    });
    dom.editor.appendChild(advanced);
    renderInspector(module, null);
  }

  function renderUnknownEditor() {
    const blocker = element('div', 'lps-blocker');
    blocker.append(
      element('h2', '', '该模块暂无编辑器'),
      element('p', '', '为了避免丢失设计规则，当前草稿不能发布。'),
    );
    dom.editor.appendChild(blocker);
    renderInspector(null, null);
  }

  function renderEditor() {
    dom.editor.replaceChildren();
    const module = selectedModule();
    if (!module) {
      dom.editor.appendChild(element('p', 'lps-empty', '该主题没有可编辑模块'));
      renderInspector(null, null);
      return;
    }
    dom.editor.appendChild(renderGenerationFlow());
    const descriptor = contract.editorDescriptor(module);
    if (!descriptor.supported) renderUnknownEditor();
    else if (descriptor.renderer === 'dimension') renderDimensionEditor(module);
    else if (descriptor.renderer === 'identity') renderIdentityEditor(module);
    else if (collectionTypes.has(descriptor.renderer)) renderCollectionEditor(module);
    else renderTemplateEditor(module);
    refreshIcons();
  }

  function referencesFor(entry) {
    return entry && Array.isArray(entry.references) ? entry.references : [];
  }

  function renderInspector(module, entry) {
    dom.inspector.replaceChildren();
    const previewSection = element('section', 'lps-inspector-section');
    previewSection.appendChild(element('h2', 'lps-section-title', '当前方向'));
    const preview = element('div', 'lps-preview');
    preview.append(
      element('strong', '', entry ? (entry.label || '未命名方向') : (module && module.label ? module.label : '主题设置')),
      element('p', '', entry ? (entry.description_zh || entry.description || '待补充视觉描述') : '未选择具体方向'),
    );
    previewSection.appendChild(preview);
    dom.inspector.appendChild(previewSection);

    const effectSection = element('section', 'lps-inspector-section');
    effectSection.appendChild(element('h2', 'lps-section-title', '如何生效'));
    const effectList = element('ul', 'lps-effect-list');
    for (const step of moduleEffectSteps(module)) effectList.appendChild(element('li', '', step));
    effectSection.appendChild(effectList);
    dom.inspector.appendChild(effectSection);

    if (entry) {
      const referenceSection = element('section', 'lps-inspector-section');
      referenceSection.appendChild(element('h2', 'lps-section-title', '参考图'));
      referenceSection.appendChild(element('p', 'lps-field-hint', '仅分析只用于理解风格；参与生图会随 Prompt 一起发送给图片模型。'));
      const list = element('div', 'lps-reference-list');
      for (const reference of referencesFor(entry)) {
        const row = element('div', 'lps-reference');
        const head = element('div', 'lps-reference-head');
        const image = element('img');
        image.alt = '设计参考图';
        image.loading = 'lazy';
        image.src = `/api/logo-prompt/assets/${encodeURIComponent(reference.asset_id)}`;
        const meta = element('div', 'lps-reference-meta');
        meta.appendChild(element('strong', '', reference.media_type || '图像'));
        const details = element('details', 'lps-reference-details');
        details.appendChild(element('summary', '', '高级详情'));
        details.appendChild(element('code', '', reference.asset_id));
        meta.appendChild(details);
        head.append(image, meta);
        const actions = element('div', 'lps-reference-actions');
        const select = element('select');
        select.dataset.referenceUsage = reference.asset_id;
        for (const [value, label] of [['analysis_only', '仅分析'], ['generation_input', '参与生图']]) {
          const option = element('option', '', label);
          option.value = value;
          option.selected = (reference.usage || 'analysis_only') === value;
          select.appendChild(option);
        }
        select.disabled = !bootstrap.write_enabled;
        const remove = button('', {
          className: 'lps-icon-button lps-button-danger', icon: 'trash-2', action: 'remove-reference', title: '移除参考图',
          disabled: !bootstrap.write_enabled,
        });
        remove.dataset.assetId = reference.asset_id;
        actions.append(select, remove);
        row.append(head, actions);
        list.appendChild(row);
      }
      if (!referencesFor(entry).length) list.appendChild(element('p', 'lps-empty', '暂无参考图'));
      referenceSection.appendChild(list);
      const uploadLabel = element('label', 'lps-button lps-upload');
      uploadLabel.append(icon('image-plus'), element('span', '', '添加参考图'));
      const input = element('input');
      input.type = 'file';
      input.accept = 'image/png,image/jpeg,image/webp';
      input.disabled = !bootstrap.write_enabled;
      input.id = 'lps-reference-upload';
      uploadLabel.appendChild(input);
      referenceSection.appendChild(uploadLabel);
      dom.inspector.appendChild(referenceSection);
    }

    const testSection = element('section', 'lps-inspector-section');
    testSection.appendChild(element('h2', 'lps-section-title', '单项测试'));
    testSection.appendChild(textField('App 名称', 'app_name', '', { placeholder: '例如：Momo' }));
    const testButton = button('编译实际 Prompt', {
      className: 'lps-button', icon: 'play', action: 'compile-option', disabled: !state.theme,
    });
    testSection.appendChild(testButton);
    const summary = element('p', 'lps-compile-summary');
    summary.id = 'lps-compile-summary';
    const output = element('div', 'lps-compile-output');
    output.id = 'lps-compile-output';
    testSection.append(summary, output);
    dom.inspector.appendChild(testSection);
    refreshIcons();
  }

  function replaceEntryReferences(module, entryId, updatedEntry) {
    if (module.module_type === 'dimension') {
      return { ...module, options: entryList(module).map((item) => item.id === entryId ? updatedEntry : item) };
    }
    return { ...module, items: entryList(module).map((item) => item.id === entryId ? updatedEntry : item) };
  }

  function currentFormEntry() {
    const module = selectedModule();
    return { module, entry: selectedEntry(module) };
  }

  async function handleReferenceUpload(file) {
    if (!file) return;
    if (file.size > Number(bootstrap.asset_limit_bytes || 0)) {
      showToast('参考图超过上传大小限制');
      return;
    }
    const { module, entry } = currentFormEntry();
    if (!module || !entry) return;
    setSaveStatus('saving', '上传中…');
    try {
      const asset = await api.uploadAsset(file);
      const updatedEntry = contract.addReference(entry, asset);
      if (state.pendingOption) {
        state.pendingOption = updatedEntry;
      } else {
        state.theme.modules[state.selectedModuleKey] = replaceEntryReferences(module, entry.id, updatedEntry);
        markModuleDirty(state.selectedModuleKey);
      }
      renderEditor();
      if (state.pendingOption) setSaveStatus('dirty');
    } catch (error) {
      setSaveStatus('error');
      showToast(error.message || '参考图上传失败');
    }
  }

  function compilePayload(useDraft, fixed) {
    const appNameInput = dom.inspector.querySelector('input[name="app_name"]');
    const appName = appNameInput ? appNameInput.value.trim() : '';
    if (!appName) throw new Error('请填写 App 名称');
    const { module, entry } = currentFormEntry();
    const productionReferences = referencesFor(entry).filter((item) => item.usage === 'generation_input');
    const payload = {
      theme: state.theme.id,
      mode: productionReferences.length ? 'img2img' : 'direct',
      app_name: appName,
    };
    if (useDraft && state.draft) payload.draft_id = state.draft.draft_id;
    if (fixed && module && module.module_type === 'dimension' && entry) {
      payload.fixed_options = { [module.id]: entry.id };
    }
    return payload;
  }

  async function compileSelectedOption() {
    try {
      await flushAutosave();
      const { module, entry } = currentFormEntry();
      const result = await api.compile(compilePayload(Boolean(state.draft), true));
      const output = dom.inspector.querySelector('#lps-compile-output');
      const summary = dom.inspector.querySelector('#lps-compile-summary');
      summary.textContent = module && module.module_type === 'dimension' && entry
        ? `${module.label || '调整项'} · ${entry.label || '未命名方向'}`
        : (entry ? entry.label : '当前主题');
      output.textContent = result.image_prompt || '';
    } catch (error) {
      showToast(error.message || '编译失败');
    }
  }

  function openDialog(title, content) {
    state.dialogLastFocus = document.activeElement;
    dom.dialogTitle.textContent = title;
    dom.dialogBody.replaceChildren(content);
    dom.dialogBackdrop.hidden = false;
    refreshIcons();
    dom.dialogClose.focus();
  }

  function closeDialog() {
    dom.dialogBackdrop.hidden = true;
    dom.dialogBody.replaceChildren();
    const previous = state.dialogLastFocus;
    state.dialogLastFocus = null;
    if (previous && typeof previous.focus === 'function') previous.focus();
  }

  function dialogKeydown(event) {
    if (dom.dialogBackdrop.hidden) return;
    if (event.key === 'Escape') {
      event.preventDefault();
      closeDialog();
      return;
    }
    if (event.key !== 'Tab') return;
    const focusable = [...dom.dialog.querySelectorAll(
      'button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [href], [tabindex]:not([tabindex="-1"])',
    )];
    if (!focusable.length) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }

  function sleep(milliseconds) {
    return new Promise((resolve) => window.setTimeout(resolve, milliseconds));
  }

  async function pollJob(jobId, onUpdate) {
    let attempts = 0;
    while (attempts < 240) {
      const job = await api.job(jobId);
      if (typeof onUpdate === 'function') onUpdate(job);
      if (['completed', 'partial', 'failed', 'cancelled'].includes(job.status)) return job;
      attempts += 1;
      await sleep(500);
    }
    throw new Error('任务等待超时，可稍后从历史任务继续查看');
  }

  function analysisEntries(result) {
    if (!result || typeof result !== 'object') return [];
    if (Array.isArray(result.dimensions)) return result.dimensions;
    if (Array.isArray(result.results)) return result.results;
    if (result.analysis && typeof result.analysis === 'object' && !Array.isArray(result.analysis)) {
      return Object.entries(result.analysis).map(([dimension_id, item]) => ({
        ...(item || {}), dimension_id: item && (item.dimension_id || item.id) || dimension_id,
      }));
    }
    return [];
  }

  function analysisDimensionId(item) {
    const value = item && (item.dimension_id || item.id || item.module_id);
    return value ? String(value).replace(/^dimension\//, '') : '';
  }

  function analysisTheme() {
    return state.analysis.theme && typeof state.analysis.theme === 'object'
      ? state.analysis.theme
      : state.theme;
  }

  function analysisDimensionModule(dimensionId) {
    const theme = analysisTheme();
    const modules = theme && theme.modules && typeof theme.modules === 'object' ? theme.modules : {};
    return modules[`dimension/${dimensionId}`] || modules[dimensionId] || null;
  }

  function analysisDimensionLabel(item, dimensionId) {
    const module = analysisDimensionModule(dimensionId);
    return item && (item.label || item.dimension_label)
      || module && (module.label || module.label_zh)
      || dimensionId;
  }

  function analysisOptionId(item, decision) {
    if (decision && decision.option_id) return decision.option_id;
    const source = item && (item.suggested_option || item.proposed_option || item.new_option || item.option);
    const sourceId = source && (source.id || source.option_id);
    return sourceId || item && (decision && decision.action === 'create_new'
      ? item.suggested_option_id
      : (item.suggested_option_id || item.matched_option_id)) || '';
  }

  function ensureAnalysisOptionId(item, dimensionId, decision) {
    if (!decision || decision.action !== 'create_new' || decision.option_id) return decision;
    const module = analysisDimensionModule(dimensionId);
    const existingIds = new Set((module && Array.isArray(module.options) ? module.options : [])
      .map((option) => option && option.id).filter(Boolean));
    const sourceId = analysisOptionId(item, decision);
    if (sourceId && !existingIds.has(String(sourceId))) {
      decision.option_id = String(sourceId);
      return decision;
    }
    let candidate = generateOptionId(item && (item.suggested_name_zh || item.observation_zh) || dimensionId);
    while (existingIds.has(candidate)) candidate = generateOptionId(dimensionId);
    decision.option_id = candidate;
    return decision;
  }

  function analysisDecisionFor(item) {
    const id = analysisDimensionId(item);
    const existing = item && (item.existing_match || item.existing_option);
    const confidence = Number(item && item.confidence);
    const duplicate = Boolean(item && (
      item.review_duplicate || item.suspected_duplicate || item.requires_confirmation
      || item.suggested_action === 'review_duplicate'
    ));
    const current = state.analysis.decisions[id];
    if (current) return current;
    const suggested = item && (item.suggested_action || item.action);
    const action = confidence < 0.7 || duplicate
      ? 'unresolved'
      : (['use_existing', 'create_new', 'ignore'].includes(suggested)
        ? suggested
        : (existing ? 'use_existing' : 'create_new'));
    const proposed = item && (item.suggested_option || item.proposed_option || item.new_option || item.option);
    const option = action === 'create_new' ? proposed : (existing || proposed);
    const decision = {
      action,
      option_id: option && (option.option_id || option.id)
        || item && (action === 'create_new'
          ? item.suggested_option_id
          : (item.suggested_option_id || item.matched_option_id)) || '',
      binding: 'free',
    };
    return ensureAnalysisOptionId(item, id, decision);
  }

  function formatConfidence(value) {
    const numeric = Number(value);
    return Number.isFinite(numeric) ? `${Math.round(Math.max(0, Math.min(1, numeric)) * 100)}%` : '待确认';
  }

  function evidenceList(item) {
    if (!item || typeof item !== 'object') return [];
    if (Array.isArray(item.evidence)) return item.evidence;
    if (Array.isArray(item.references)) return item.references;
    return Array.isArray(item.visible_evidence) ? item.visible_evidence : [];
  }

  function analysisOptionCandidates(item, dimensionId, decision, match) {
    const module = analysisDimensionModule(dimensionId);
    const candidates = [];
    const seen = new Set();
    const add = (option) => {
      if (!option || typeof option !== 'object') return;
      const id = option.id || option.option_id;
      if (!id || seen.has(id)) return;
      seen.add(id);
      candidates.push({ ...option, id: String(id) });
    };
    if (decision.action !== 'create_new') {
      for (const option of module && Array.isArray(module.options) ? module.options : []) {
        if (option && option.enabled !== false) add(option);
      }
      add(match);
    } else {
      add(contract.analysisOption(item, decision));
    }
    if (decision.option_id && !seen.has(decision.option_id)) {
      add({ id: decision.option_id, label: item.suggested_name_zh || item.observation_zh || decision.option_id });
    }
    return candidates;
  }

  function renderAnalysisReview(result) {
    const wrapper = element('div', 'lps-analysis-review');
    const dimensions = analysisEntries(result);
    const heading = element('div', 'lps-view-heading');
    heading.append(
      element('div', '', `${themeLabels[result && result.theme] || themeLabels[state.theme && state.theme.id] || '当前'}主题分析`),
      element('span', 'lps-job-stage', `${dimensions.length} 个调整项`),
    );
    wrapper.appendChild(heading);
    const list = element('div', 'lps-analysis-list');
    for (const item of dimensions) {
      const dimensionId = analysisDimensionId(item);
      if (!dimensionId) continue;
      const decision = analysisDecisionFor(item);
      state.analysis.decisions[dimensionId] = { ...decision };
      const row = element('article', 'lps-analysis-row');
      row.dataset.dimensionId = dimensionId;
      const title = element('div', 'lps-analysis-row-title');
      title.append(
        element('strong', '', analysisDimensionLabel(item, dimensionId)),
        element('span', 'lps-analysis-confidence', `置信度 ${formatConfidence(item.confidence)}`),
      );
      row.appendChild(title);
      row.appendChild(element('p', 'lps-analysis-observation', item.observation_zh || item.observation || '未提供中文观察'));
      const matchedId = item.matched_option_id;
      const matchedModuleOption = matchedId && analysisDimensionModule(dimensionId)
        && Array.isArray(analysisDimensionModule(dimensionId).options)
        && analysisDimensionModule(dimensionId).options.find((option) => option && option.id === matchedId);
      const match = item.existing_match || item.existing_option
        || (matchedId ? { ...(matchedModuleOption || {}), option_id: matchedId, similarity: item.similarity } : null);
      const matchText = match
        ? `已有方向：${match.label || match.label_zh || match.option_id || match.id || '未命名'} · 相似度 ${formatConfidence(match.similarity)}`
        : '暂无已有方向匹配';
      row.appendChild(element('p', 'lps-analysis-match', matchText));
      const suggestedOption = decision.action === 'create_new' ? contract.analysisOption(item, decision) : null;
      if (suggestedOption) {
        row.appendChild(element(
          'p', 'lps-analysis-match',
          `建议新增：${suggestedOption.label} · ${suggestedOption.description_zh}`,
        ));
        if (suggestedOption.prompt_fragment) {
          const promptDetails = element('details', 'lps-advanced');
          promptDetails.appendChild(element('summary', '', '英文生成描述'));
          promptDetails.appendChild(element('p', 'lps-muted-copy', suggestedOption.prompt_fragment));
          row.appendChild(promptDetails);
        }
      }
      if (item.visible_evidence && typeof item.visible_evidence === 'string') {
        row.appendChild(element('p', 'lps-analysis-match', `可见证据：${item.visible_evidence}`));
      }
      const evidence = element('div', 'lps-analysis-evidence');
      for (const itemEvidence of evidenceList(item)) {
        const assetId = itemEvidence && (itemEvidence.asset_id || itemEvidence.id);
        if (!assetId) continue;
        const image = element('img');
        image.src = `/api/logo-prompt/assets/${encodeURIComponent(assetId)}`;
        image.alt = itemEvidence.label || '分析证据';
        image.loading = 'lazy';
        evidence.appendChild(image);
        const details = element('details', 'lps-advanced');
        details.appendChild(element('summary', '', itemEvidence.label || '可见证据'));
        details.appendChild(element('code', '', assetId));
        evidence.appendChild(details);
      }
      if (!evidence.childElementCount) evidence.appendChild(element('span', 'lps-muted-copy', '暂无可见证据'));
      row.appendChild(evidence);

      const controls = element('div', 'lps-analysis-controls');
      const actionLabel = element('label', 'lps-analysis-choice');
      actionLabel.appendChild(element('span', '', '处理方式'));
      const actionSelect = element('select');
      actionSelect.dataset.analysisAction = dimensionId;
      for (const [value, label] of [
        ['unresolved', '待确认'],
        ['use_existing', '沿用已有'],
        ['create_new', '新建设计方向'],
        ['ignore', '忽略'],
      ]) {
        const option = element('option', '', label);
        option.value = value;
        option.selected = decision.action === value;
        actionSelect.appendChild(option);
      }
      actionLabel.appendChild(actionSelect);
      controls.appendChild(actionLabel);
      const bindingLabel = element('label', 'lps-analysis-choice');
      bindingLabel.appendChild(element('span', '', '组合绑定'));
      const bindingSelect = element('select');
      bindingSelect.dataset.analysisBinding = dimensionId;
      for (const [value, label] of [['hard', '硬约束'], ['preferred', '优先偏好'], ['free', '自由维度']]) {
        const option = element('option', '', label);
        option.value = value;
        option.selected = decision.binding === value;
        bindingSelect.appendChild(option);
      }
      bindingLabel.appendChild(bindingSelect);
      controls.appendChild(bindingLabel);
      const candidates = analysisOptionCandidates(item, dimensionId, decision, match);
      if (candidates.length) {
        const optionSelect = element('select');
        optionSelect.dataset.analysisOption = dimensionId;
        for (const candidate of candidates) {
          const choice = element(
            'option', '',
            candidate.label || candidate.label_zh || candidate.description_zh || candidate.id,
          );
          choice.value = candidate.id;
          choice.selected = candidate.id === decision.option_id;
          optionSelect.appendChild(choice);
        }
        optionSelect.disabled = decision.action === 'ignore';
        controls.appendChild(optionSelect);
      }
      row.appendChild(controls);
      list.appendChild(row);
    }
    if (!list.childElementCount) list.appendChild(element('p', 'lps-empty', '分析结果暂未包含可用调整项'));
    wrapper.appendChild(list);

    const recipe = element('details', 'lps-analysis-recipe');
    recipe.open = true;
    recipe.appendChild(element('summary', '', '保存为组合方向'));
    recipe.appendChild(textField('组合名称', 'recipe_label', '', { placeholder: '例如：果冻字基础组合' }));
    recipe.appendChild(element('p', 'lps-muted-copy', '每个调整项的绑定方式沿用上方选择。'));
    wrapper.appendChild(recipe);
    const actions = element('div', 'lps-inline-actions');
    actions.appendChild(button('应用分析结果', {
      className: 'lps-button lps-button-primary', icon: 'check-check', action: 'apply-analysis',
    }));
    actions.appendChild(button('重新分析', {
      className: 'lps-button lps-button-quiet', icon: 'refresh-cw', action: 'restart-analysis',
    }));
    wrapper.appendChild(actions);
    return wrapper;
  }

  function renderAnalysisJob(job) {
    const wrapper = element('div', 'lps-analysis-job');
    const progress = job && job.progress || {};
    wrapper.append(
      element('div', 'lps-view-heading', `${job.status === 'failed' ? '分析失败' : '正在分析 Logo'}`),
      element('p', 'lps-job-stage', `${progress.stage || 'queued'} · ${progress.completed || 0}/${progress.total || 0}`),
    );
    if (job && job.error) wrapper.appendChild(element('p', 'lps-error-copy', job.error.message || '分析任务失败'));
    if (job && ['failed', 'cancelled'].includes(job.status)) {
      wrapper.appendChild(button('重试分析', { className: 'lps-button', icon: 'refresh-cw', action: 'retry-analysis' }));
    }
    return wrapper;
  }

  async function runAnalysis(assetId) {
    const body = dom.dialogBody;
    body.replaceChildren(renderAnalysisJob({ status: 'queued', progress: { stage: 'queued' } }));
    try {
      if (!state.analysis.theme || state.analysis.theme.id !== state.analysis.themeId) {
        state.analysis.theme = await api.theme(state.analysis.themeId || state.theme.id);
      }
      const job = await api.analyze({ theme: state.analysis.themeId || state.theme.id, asset_id: assetId });
      state.analysis.job = job;
      const finalJob = await pollJob(job.job_id, (current) => {
        state.analysis.job = current;
        body.replaceChildren(renderAnalysisJob(current));
      });
      state.analysis.result = finalJob.partial_result || finalJob.result || {};
      if (finalJob.status === 'failed' || finalJob.status === 'cancelled') return;
      body.replaceChildren(renderAnalysisReview(state.analysis.result));
      refreshIcons();
    } catch (error) {
      body.replaceChildren(element('p', 'lps-error-copy', error.message || '分析任务失败'));
    }
  }

  function showAnalysis() {
    state.analysis = {
      asset: null,
      themeId: state.theme && state.theme.id,
      theme: state.theme,
      themeConfirmed: false,
      job: null,
      result: null,
      decisions: {},
      applied: new Set(),
    };
    const form = element('form', 'lps-analysis-start');
    form.appendChild(element('p', 'lps-muted-copy', '上传一张 Logo 后先确认分析主题。分析不会直接修改草稿。'));
    const themeField = element('label', 'lps-field');
    themeField.appendChild(element('span', '', '分析主题'));
    const themeSelect = element('select');
    themeSelect.name = 'analysis_theme';
    for (const theme of state.catalog && state.catalog.themes || [{ id: state.theme.id }]) {
      const option = element('option', '', themeLabels[theme.id] || theme.id);
      option.value = theme.id;
      option.selected = theme.id === state.theme.id;
      themeSelect.appendChild(option);
    }
    themeField.appendChild(themeSelect);
    form.appendChild(themeField);
    const upload = element('label', 'lps-button lps-upload');
    upload.append(icon('image-plus'), element('span', '', '选择 Logo 图片'));
    const file = element('input');
    file.type = 'file';
    file.accept = 'image/png,image/jpeg,image/webp';
    file.name = 'analysis_asset';
    upload.appendChild(file);
    form.appendChild(upload);
    const fileName = element('p', 'lps-file-name', '尚未选择图片');
    form.appendChild(fileName);
    const confirm = element('label', 'lps-switch');
    const confirmInput = element('input');
    confirmInput.type = 'checkbox';
    confirmInput.name = 'confirm_theme';
    confirm.append(confirmInput, element('span', '', '我确认使用此主题分析'));
    form.appendChild(confirm);
    const status = element('p', 'lps-validation-message');
    form.appendChild(status);
    const actions = element('div', 'lps-inline-actions');
    actions.appendChild(button('开始分析', { className: 'lps-button lps-button-primary', icon: 'scan-search', action: 'start-analysis' }));
    form.appendChild(actions);
    file.addEventListener('change', () => {
      const selected = file.files && file.files[0];
      state.analysis.asset = selected || null;
      fileName.textContent = selected ? selected.name : '尚未选择图片';
    });
    themeSelect.addEventListener('change', () => {
      state.analysis.themeId = themeSelect.value;
      state.analysis.theme = themeSelect.value === (state.theme && state.theme.id) ? state.theme : null;
    });
    confirmInput.addEventListener('change', () => { state.analysis.themeConfirmed = confirmInput.checked; });
    form.addEventListener('submit', (event) => event.preventDefault());
    openDialog('分析 Logo', form);
  }

  async function applyAnalysis() {
    const result = state.analysis.result;
    if (!result) return;
    const payload = contract.analysisDecisionPayload(result, state.analysis.decisions);
    if (!payload.can_apply) {
      showToast('请先处理所有低置信度或待确认的调整项');
      return;
    }
    const buttonNode = dom.dialogBody.querySelector('[data-action="apply-analysis"]');
    if (buttonNode) buttonNode.disabled = true;
    try {
      await flushAutosave();
      if (payload.theme && state.theme && payload.theme !== state.theme.id) {
        await loadTheme(payload.theme, { skipFlush: true });
      }
      await ensureDraft();
      for (const update of payload.module_updates) {
        if (state.analysis.applied.has(update.module_key)) continue;
        const current = state.theme.modules[update.module_key];
        if (!current || current.module_type !== 'dimension') {
          throw new Error(`${update.module_key} 当前不可用`);
        }
        const options = Array.isArray(current.options) ? current.options : [];
        if (!options.some((item) => item && item.id === update.option.id)) {
          state.theme.modules[update.module_key] = {
            ...current,
            options: [...options, update.option],
          };
        }
        const patch = contract.buildModulePatch(
          state.draft.draft_id,
          update.module_key,
          state.draft.version,
          state.theme.modules[update.module_key],
        );
        state.draft = await api.patchModule(patch);
        state.analysis.applied.add(update.module_key);
      }

      const recipeKey = contract.visibleModules(state.theme)
        .find((item) => item.module && item.module.module_type === 'recipes');
      const recipeLabel = dom.dialogBody.querySelector('input[name="recipe_label"]');
      const recipe = contract.recipeModuleFromAnalysis(result, payload.recipe.bindings, {
        ...(result.recipe_metadata || {}),
        ...(recipeLabel && recipeLabel.value.trim() ? { label: recipeLabel.value.trim() } : {}),
      });
      const recipeModuleKey = recipeKey ? recipeKey.key : 'recipes';
      const currentRecipe = recipeKey && recipeKey.module;
      const recipeValue = currentRecipe && Array.isArray(currentRecipe.items)
        ? { ...currentRecipe, items: [...currentRecipe.items, recipe] }
        : recipe;
      const recipePatch = contract.buildModulePatch(
        state.draft.draft_id,
        recipeModuleKey,
        state.draft.version,
        recipeValue,
      );
      state.draft = await api.patchModule(recipePatch);
      if (currentRecipe) state.theme.modules[recipeModuleKey] = recipeValue;
      updateWorkspaceBadge();
      updateCommandState();
      renderModuleList();
      renderEditor();
      showToast('分析结果已应用到草稿');
      closeDialog();
    } catch (error) {
      if (buttonNode) buttonNode.disabled = false;
      setSaveStatus(error.code === 'draft_version_conflict' ? 'conflict' : 'error');
      if (error.code === 'draft_version_conflict') dom.conflictBanner.hidden = false;
      showToast(error.message || '部分分析结果未应用，可重试');
    }
  }

  async function retryAnalysis() {
    const job = state.analysis.job;
    if (!job || !job.job_id) return;
    try {
      const retry = await api.retryJob(job.job_id, 'analysis');
      state.analysis.job = retry;
      const finalJob = await pollJob(retry.job_id, (current) => {
        state.analysis.job = current;
        dom.dialogBody.replaceChildren(renderAnalysisJob(current));
      });
      state.analysis.result = finalJob.partial_result || {};
      if (finalJob.status !== 'failed' && finalJob.status !== 'cancelled') {
        dom.dialogBody.replaceChildren(renderAnalysisReview(state.analysis.result));
        refreshIcons();
      }
    } catch (error) {
      showToast(error.message || '重试分析失败');
    }
  }

  function revisionSummary(revision) {
    const metadata = revision.metadata && typeof revision.metadata === 'object' ? revision.metadata : {};
    const changed = revision.changed_modules || revision.module_labels || revision.changed_module_labels
      || metadata.changed_modules || metadata.changed_module_labels;
    const changedText = Array.isArray(changed) ? changed.join('、') : (changed || '未记录模块变化');
    const validation = revision.validation || revision.validation_status || metadata.validation || '未校验';
    const evidence = revision.evidence_ids || revision.evidence || [];
    return {
      publisher: revision.publisher_name || revision.created_by || revision.publisher || '系统',
      note: revision.change_note || revision.note || '无变更说明',
      validation: typeof validation === 'object' ? validation.status || '未校验' : validation,
      evidence: Array.isArray(evidence) ? evidence : [],
      parent: revision.parent_revision_id || revision.parent || '无',
      changed: changedText,
    };
  }

  function renderHistory(response) {
    const wrapper = element('div', 'lps-history-view');
    const revisions = Array.isArray(response && response.revisions) ? response.revisions : [];
    state.historyRevisions = revisions;
    const list = element('div', 'lps-dialog-list');
    for (const revision of revisions) {
      const row = element('article', 'lps-dialog-row lps-history-row');
      const revisionId = revision.revision_id || revision.id;
      row.dataset.revisionId = revisionId || '';
      const summary = revisionSummary(revision);
      row.append(
        element('button', 'lps-history-select', summary.note),
        element('span', '', `${summary.publisher} · ${revision.created_at || revision.updated_at || ''}`),
        element('span', '', `校验：${summary.validation} · 变更：${summary.changed}`),
        element('span', '', `父版本：${summary.parent} · 证据 ${summary.evidence.length} 项`),
      );
      const details = element('details', 'lps-advanced');
      details.appendChild(element('summary', '', '版本详情'));
      details.appendChild(element('code', '', revisionId || ''));
      row.appendChild(details);
      list.appendChild(row);
    }
    if (!list.childElementCount) list.appendChild(element('p', 'lps-empty', '暂无历史版本'));
    wrapper.appendChild(list);
    const controls = element('div', 'lps-history-controls');
    const left = element('select');
    left.name = 'history_left';
    const right = element('select');
    right.name = 'history_right';
    for (const revision of revisions) {
      const id = revision.revision_id || revision.id;
      if (!id) continue;
      const label = `${revision.change_note || revision.note || id}`;
      const leftOption = element('option', '', `左：${label}`);
      leftOption.value = id;
      const rightOption = element('option', '', `右：${label}`);
      rightOption.value = id;
      left.appendChild(leftOption);
      right.appendChild(rightOption);
    }
    if (right.options.length > 1) right.selectedIndex = 1;
    controls.append(left, right);
    const diffButton = button('查看模块差异', { className: 'lps-button', icon: 'git-compare', action: 'history-diff' });
    const restoreAll = button('恢复整个主题', { className: 'lps-button', icon: 'history', action: 'restore-all' });
    const restoreModule = button('恢复此模块', { className: 'lps-button lps-button-quiet', icon: 'corner-up-left', action: 'restore-module' });
    controls.append(diffButton, restoreAll, restoreModule);
    wrapper.appendChild(controls);
    return wrapper;
  }

  async function showHistory() {
    openDialog('版本与对比', element('p', 'lps-empty', '正在载入历史版本…'));
    try {
      const response = await api.revisions(state.theme.id);
      dom.dialogBody.replaceChildren(renderHistory(response));
      refreshIcons();
    } catch (error) {
      dom.dialogBody.replaceChildren(element('p', 'lps-error-copy', error.message || '历史版本载入失败'));
    }
  }

  async function showRevisionDiff(leftId, rightId) {
    if (!leftId || !rightId || leftId === rightId) {
      showToast('请选择两个不同的版本');
      return;
    }
    const body = dom.dialogBody;
    body.replaceChildren(element('p', 'lps-empty', '正在载入模块差异…'));
    try {
      const [leftResponse, rightResponse] = await Promise.all([api.revision(leftId), api.revision(rightId)]);
      const left = leftResponse && leftResponse.revision ? leftResponse.revision : leftResponse;
      const right = rightResponse && rightResponse.revision ? rightResponse.revision : rightResponse;
      const diff = await api.diff({ revision_id: leftId, theme: state.theme.id }, { revision_id: rightId, theme: state.theme.id });
      body.replaceChildren(renderDiffResult(diff, left, right));
      refreshIcons();
    } catch (error) {
      body.replaceChildren(element('p', 'lps-error-copy', error.message || '模块差异载入失败'));
    }
  }

  function renderDiffResult(diff, left, right) {
    const wrapper = element('div', 'lps-diff-view');
    wrapper.appendChild(element('p', 'lps-muted-copy', `${left.revision_id || '左版本'} → ${right.revision_id || '右版本'}`));
    const changes = diff && (diff.diffs || diff.modules || diff.changes || diff.diff) || [];
    const entries = Array.isArray(changes)
      ? changes
      : Object.entries(changes).map(([module_key, value]) => ({ module_key, ...(value || {}) }));
    const list = element('div', 'lps-dialog-list');
    for (const change of entries) {
      const row = element('article', 'lps-dialog-row');
      const moduleKey = change.module_key || change.key || '';
      const themeModule = state.theme && state.theme.modules && state.theme.modules[moduleKey];
      const label = change.label || change.module_label
        || (themeModule ? moduleDisplayName({ key: moduleKey, module: themeModule, supported: true }) : '')
        || moduleLabels[change.module_type]
        || (moduleKey.startsWith('dimension/') ? '调整项' : '主题设置');
      const summary = change.summary || change.description
        || (change.change === 'added' ? '新增模块'
          : change.change === 'removed' ? '移除模块' : '模块内容已变化');
      row.append(element('strong', '', label), element('span', '', summary));
      const details = element('details', 'lps-advanced');
      details.appendChild(element('summary', '', '查看原始差异'));
      details.appendChild(element('pre', '', JSON.stringify(change, null, 2)));
      row.appendChild(details);
      list.appendChild(row);
    }
    if (!list.childElementCount) list.appendChild(element('p', 'lps-empty', '两个版本没有模块差异'));
    wrapper.appendChild(list);
    return wrapper;
  }

  function requestRestore(sourceRevisionId, moduleKeys) {
    const payload = contract.restorePayload(state.theme.id, sourceRevisionId, moduleKeys);
    state.pendingRestore = payload;
    const summary = element('div', 'lps-restore-confirm');
    summary.appendChild(element('p', 'lps-muted-copy', payload.restore_all
      ? '将基于此版本创建一个新的主题草稿。生产历史不会被修改。'
      : `将基于此版本的 ${payload.module_keys.join('、')} 创建新的草稿。`));
    const details = element('details', 'lps-advanced');
    details.appendChild(element('summary', '', '确认摘要'));
    details.appendChild(element('code', '', JSON.stringify(payload)));
    summary.appendChild(details);
    const actions = element('div', 'lps-inline-actions');
    actions.appendChild(button('确认创建草稿', { className: 'lps-button lps-button-primary', icon: 'copy-plus', action: 'confirm-restore' }));
    actions.appendChild(button('取消', { className: 'lps-button lps-button-quiet', action: 'cancel-restore' }));
    summary.appendChild(actions);
    dom.dialogBody.replaceChildren(summary);
  }

  function resolvedDraftModules(draft) {
    const modules = draft && (draft.resolved_modules || draft.modules_resolved);
    return modules && typeof modules === 'object' && !Array.isArray(modules) ? modules : null;
  }

  function applyDraftToWorkspace(draft) {
    if (!draft || typeof draft !== 'object') return false;
    state.draft = draft;
    const modules = resolvedDraftModules(draft);
    if (!modules) return false;
    state.theme = { ...state.theme, id: draft.theme || state.theme.id, modules };
    if (dom.themeSelect) dom.themeSelect.value = state.theme.id;
    const visible = contract.visibleModules(state.theme);
    const first = visible.find((item) => item.module && item.module.module_type === 'dimension') || visible[0];
    state.selectedModuleKey = first ? first.key : null;
    state.expandedDimensionKeys.clear();
    if (first) ensureSelection(first.key, first.module);
    renderModuleList();
    renderEditor();
    updateWorkspaceBadge();
    updateCommandState();
    setSaveStatus('saved');
    return true;
  }

  async function hydrateDraft(draft) {
    if (!draft || typeof draft !== 'object') return draft;
    let current = draft;
    if (!resolvedDraftModules(current) && current.draft_id) {
      current = await api.draft(current.draft_id);
    }
    applyDraftToWorkspace(current);
    return current;
  }

  async function confirmRestore() {
    if (!state.pendingRestore) return;
    const action = dom.dialogBody.querySelector('[data-action="confirm-restore"]');
    if (action) action.disabled = true;
    try {
      const draft = await api.restore(state.pendingRestore);
      await hydrateDraft(draft);
      state.pendingRestore = null;
      updateWorkspaceBadge();
      updateCommandState();
      closeDialog();
      showToast('已创建恢复草稿，历史版本保持不变');
    } catch (error) {
      if (action) action.disabled = false;
      showToast(error.message || '恢复失败');
    }
  }

  function renderComparisonJob(job) {
    const result = job && (job.partial_result || job.result) || {};
    const wrapper = element('div', 'lps-comparison-view');
    const progress = job && job.progress || {};
    wrapper.appendChild(element('p', 'lps-job-stage', `${progress.stage || job && job.status || 'queued'} · ${progress.completed || 0}/${progress.total || 0}`));
    const grid = element('div', 'lps-compare-grid');
    for (const side of ['left', 'right']) {
      const evidence = result[side] && typeof result[side] === 'object' ? result[side] : {};
      const section = element('section', 'lps-compare-side');
      section.dataset.side = side;
      section.appendChild(element('h3', '', side === 'left' ? '生产版' : '草稿版'));
      section.appendChild(element('p', 'lps-job-stage', evidence.status || '等待中'));
      const assets = Array.isArray(evidence.output_asset_ids) ? evidence.output_asset_ids : [];
      const images = element('div', 'lps-comparison-images');
      for (const assetId of assets) {
        const image = element('img');
        image.src = `/api/logo-prompt/assets/${encodeURIComponent(assetId)}`;
        image.alt = `${side === 'left' ? '生产版' : '草稿版'}输出`;
        image.loading = 'lazy';
        images.appendChild(image);
        state.evidenceIds.add(assetId);
      }
      section.appendChild(images);
      if (evidence.compile_result && evidence.compile_result.image_prompt) {
        const details = element('details', 'lps-advanced');
        details.appendChild(element('summary', '', '查看 Prompt 证据'));
        details.appendChild(element('pre', '', evidence.compile_result.image_prompt));
        section.appendChild(details);
      }
      if (evidence.error) section.appendChild(element('p', 'lps-error-copy', evidence.error.message || '此侧生成失败'));
      if (evidence.status === 'failed' && job && job.status !== 'cancelled') {
        const retry = button('仅重试此侧', { className: 'lps-button lps-button-small', icon: 'refresh-cw', action: 'retry-comparison' });
        retry.dataset.side = side;
        section.appendChild(retry);
      }
      grid.appendChild(section);
    }
    wrapper.appendChild(grid);
    const comparisonId = result.comparison_id;
    if (comparisonId && ['completed', 'partial'].includes(job.status)) {
      const evaluation = element('form', 'lps-evaluation-form');
      evaluation.appendChild(element('h3', '', '设计评价'));
      const winner = element('select');
      winner.name = 'winner';
      for (const [value, label] of [['unset', '尚未选择'], ['left', '生产版更好'], ['right', '草稿版更好'], ['tie', '两者相当']]) {
        const option = element('option', '', label);
        option.value = value;
        option.selected = state.comparison.evaluation && state.comparison.evaluation.winner === value;
        winner.appendChild(option);
      }
      evaluation.appendChild(winner);
      evaluation.appendChild(textField('评价备注', 'note', state.comparison.evaluation && state.comparison.evaluation.note || '', {
        multiline: true, placeholder: '记录本次比较的设计判断',
      }));
      const save = button('保存评价', { className: 'lps-button', icon: 'bookmark-check', action: 'save-evaluation' });
      save.dataset.comparisonId = comparisonId;
      evaluation.appendChild(save);
      evaluation.addEventListener('submit', (event) => event.preventDefault());
      wrapper.appendChild(evaluation);
    }
    return wrapper;
  }

  async function runComparison(payload) {
    state.comparison.payload = payload;
    dom.dialogBody.replaceChildren(renderComparisonJob({ status: 'queued', progress: { stage: 'queued' } }));
    try {
      const job = await api.compare(payload);
      state.comparison.job = job;
      const finalJob = await pollJob(job.job_id, (current) => {
        state.comparison.job = current;
        state.comparison.result = current.partial_result || {};
        dom.dialogBody.replaceChildren(renderComparisonJob(current));
        refreshIcons();
      });
      state.comparison.job = finalJob;
      state.comparison.result = finalJob.partial_result || {};
      dom.dialogBody.replaceChildren(renderComparisonJob(finalJob));
      refreshIcons();
    } catch (error) {
      dom.dialogBody.replaceChildren(element('p', 'lps-error-copy', error.message || '对比任务失败'));
    }
  }

  function showCompare() {
    const form = element('form', 'lps-comparison-start');
    form.appendChild(element('p', 'lps-muted-copy', '使用相同 App 输入和随机种子比较生产版与草稿版。'));
    form.appendChild(textField('App 名称', 'app_name', '', { placeholder: '例如：Momo' }));
    form.appendChild(textField('随机种子', 'seed', '0', { type: 'number' }));
    const countField = element('label', 'lps-field');
    countField.appendChild(element('span', '', '每侧输出数量'));
    const count = element('select');
    count.name = 'count_per_side';
    for (const value of [1, 2, 3, 4]) count.appendChild(element('option', '', String(value))).value = value;
    countField.appendChild(count);
    form.appendChild(countField);
    form.appendChild(textField('输出尺寸', 'size', '1024x1024'));
    const policyField = element('label', 'lps-field');
    policyField.appendChild(element('span', '', '选项策略'));
    const policy = element('select');
    policy.name = 'selection_policy';
    for (const [value, label] of [['fixed_common', '共同固定选项'], ['per_snapshot_defaults', '各版本使用默认值']]) {
      const option = element('option', '', label);
      option.value = value;
      policy.appendChild(option);
    }
    policyField.appendChild(policy);
    form.appendChild(policyField);
    const actions = element('div', 'lps-inline-actions');
    actions.appendChild(button('开始对比', { className: 'lps-button lps-button-primary', icon: 'columns-2', action: 'start-comparison' }));
    form.appendChild(actions);
    form.addEventListener('submit', (event) => event.preventDefault());
    openDialog('版本与对比', form);
  }

  async function startPublish() {
    try {
      await flushAutosave();
      if (unknownModules().length) throw new Error('存在无法识别的模块，暂不能发布');
      if (!state.draft) throw new Error('当前没有待发布的修改');
      setSaveStatus('saving', '校验中…');
      const report = await api.validate(state.draft.draft_id);
      state.validation = report;
      if (report.status !== 'passed') {
        setSaveStatus('error', '校验未通过');
        openDialog('发布主题', renderValidationIssues(report));
        return;
      }
      setSaveStatus('saved');
      const form = element('form');
      form.append(
        textField('发布人', 'publisher_name', '', { placeholder: '填写姓名' }),
        textField('变更说明', 'change_note', '', { multiline: true, placeholder: '概括这次设计调整' }),
      );
      const evidenceIds = [...state.evidenceIds];
      if (evidenceIds.length) {
        const evidenceField = element('fieldset', 'lps-field lps-evidence-field');
        evidenceField.appendChild(element('legend', '', '随发布保存的证据'));
        for (const [index, evidenceId] of evidenceIds.entries()) {
          const label = element('label', 'lps-switch');
          const input = element('input');
          input.type = 'checkbox';
          input.name = 'evidence_ids';
          input.value = evidenceId;
          input.checked = true;
          label.append(input, element('span', '', `证据 ${index + 1}`));
          const details = element('details', 'lps-advanced');
          details.appendChild(element('summary', '', '证据详情'));
          details.appendChild(element('code', '', evidenceId));
          evidenceField.append(label, details);
        }
        form.appendChild(evidenceField);
      }
      const actions = element('div', 'lps-inline-actions');
      actions.appendChild(button('确认发布', { className: 'lps-button lps-button-primary', icon: 'send', action: 'confirm-publish' }));
      form.appendChild(actions);
      form.addEventListener('submit', (event) => event.preventDefault());
      openDialog('发布主题', form);
    } catch (error) {
      setSaveStatus('error');
      if (error.code === 'validation_stale') dom.conflictBanner.hidden = false;
      showToast(error.message || '校验失败');
    }
  }

  function renderValidationIssues(report) {
    const wrapper = element('div', 'lps-validation-view');
    wrapper.appendChild(element('p', 'lps-error-copy', '草稿校验未通过，请处理以下模块或方向后重新校验。'));
    const list = element('div', 'lps-dialog-list');
    for (const issue of report && report.issues || []) {
      const row = element('article', 'lps-dialog-row');
      const moduleKey = issue.module_key || issue.module || '';
      const moduleLabel = moduleKey && state.theme && state.theme.modules && state.theme.modules[moduleKey]
        ? moduleDisplayName({ key: moduleKey, module: state.theme.modules[moduleKey], supported: true })
        : (issue.module_label || '主题设置');
      row.append(
        element('strong', '', moduleLabel),
        element('span', '', issue.option_label || issue.message || '存在阻断问题'),
      );
      if (issue.option_id || moduleKey) {
        const details = element('details', 'lps-advanced');
        details.appendChild(element('summary', '', '问题详情'));
        details.appendChild(element('code', '', JSON.stringify({ module_key: moduleKey, option_id: issue.option_id || '' })));
        row.appendChild(details);
      }
      list.appendChild(row);
    }
    if (!list.childElementCount) list.appendChild(element('p', 'lps-empty', '没有可显示的校验详情'));
    wrapper.appendChild(list);
    const actions = element('div', 'lps-inline-actions');
    actions.appendChild(button('重新校验', { className: 'lps-button', icon: 'refresh-cw', action: 'revalidate-publish' }));
    wrapper.appendChild(actions);
    return wrapper;
  }

  async function confirmPublish() {
    const form = dom.dialogBody.querySelector('form');
    if (!form || !state.validation) return;
    const publisherName = form.elements.publisher_name.value.trim();
    const changeNote = form.elements.change_note.value.trim();
    if (!publisherName || !changeNote) {
      showToast('请填写发布人和变更说明');
      return;
    }
    const submit = form.querySelector('[data-action="confirm-publish"]');
    submit.disabled = true;
    const evidence = [...form.querySelectorAll('input[name="evidence_ids"]:checked')]
      .map((input) => input.value);
    try {
      const payload = contract.publishPayload(
        state.draft,
        state.validation.validation_token,
        publisherName,
        changeNote,
        evidence,
      );
      await api.publish(payload.draftId, payload.body);
      closeDialog();
      const themeId = state.theme.id;
      state.draft = null;
      state.validation = null;
      await loadTheme(themeId, { skipFlush: true });
      showToast('主题已发布');
    } catch (error) {
      submit.disabled = false;
      if (error.code === 'validation_stale' || error.code === 'stale_validation_token') {
        dom.conflictBanner.hidden = false;
        setSaveStatus('conflict', '需要重新校验');
        showToast('草稿已变化，请重新校验；当前编辑仍保留');
        return;
      }
      showToast(error.message || '发布失败');
    }
  }

  async function loadTheme(themeId, options) {
    const settings = options || {};
    if (!settings.skipFlush && state.theme && state.theme.id !== themeId) await flushAutosave();
    dom.app.setAttribute('aria-busy', 'true');
    const detail = await api.theme(themeId);
    state.theme = detail;
    state.draft = null;
    state.validation = null;
    state.pendingOption = null;
    state.advancedOpen = false;
    state.expandedDimensionKeys.clear();
    state.dirtyModuleKeys.clear();
    const modules = contract.visibleModules(detail);
    const first = modules.find((item) => item.module.module_type === 'dimension') || modules[0];
    state.selectedModuleKey = first ? first.key : null;
    if (first) ensureSelection(first.key, first.module);
    dom.themeSelect.value = themeId;
    renderModuleList();
    renderEditor();
    updateWorkspaceBadge();
    updateCommandState();
    setSaveStatus('saved');
    dom.app.setAttribute('aria-busy', 'false');
  }

  async function loadCatalog() {
    state.catalog = await api.catalog();
    dom.themeSelect.replaceChildren();
    for (const theme of state.catalog.themes || []) {
      const option = element('option', '', themeLabels[theme.id] || theme.id);
      option.value = theme.id;
      dom.themeSelect.appendChild(option);
    }
    if (!dom.themeSelect.options.length) throw new Error('暂无可用的 Logo 主题');
    dom.themeSelect.disabled = false;
    await loadTheme(dom.themeSelect.options[0].value, { skipFlush: true });
  }

  function bindEvents() {
    dom.themeSelect.addEventListener('change', async (event) => {
      const previous = state.theme && state.theme.id;
      try {
        await loadTheme(event.target.value);
      } catch (error) {
        if (previous) event.target.value = previous;
        showToast(error.message || '切换主题失败');
      }
    });
    dom.moduleList.addEventListener('click', async (event) => {
      const tab = event.target.closest('[data-module-key]');
      if (!tab) return;
      const moduleKey = tab.dataset.moduleKey;
      const dimensionToggle = tab.dataset.dimensionToggle === 'true';
      const optionId = tab.dataset.navOptionId;
      if (dimensionToggle) {
        if (state.expandedDimensionKeys.has(moduleKey)) state.expandedDimensionKeys.delete(moduleKey);
        else state.expandedDimensionKeys.add(moduleKey);
      }
      if (moduleKey === state.selectedModuleKey) {
        if (optionId) {
          state.selectedEntries.set(moduleKey, optionId);
          state.pendingOption = null;
          renderEditor();
        }
        if (dimensionToggle || optionId) renderModuleList();
        return;
      }
      try {
        await flushAutosave();
        state.selectedModuleKey = moduleKey;
        state.pendingOption = null;
        state.advancedOpen = false;
        ensureSelection(state.selectedModuleKey, selectedModule());
        if (optionId) state.selectedEntries.set(moduleKey, optionId);
        renderModuleList();
        renderEditor();
      } catch (error) {
        showToast(error.message || '保存当前修改后才能切换');
      }
    });
    dom.editor.addEventListener('click', (event) => {
      const optionRow = event.target.closest('.lps-option-row[data-option-id]');
      if (optionRow && !event.target.closest('[data-action]')) {
        state.selectedEntries.set(state.selectedModuleKey, optionRow.dataset.optionId);
        state.pendingOption = null;
        renderModuleList();
        renderEditor();
        return;
      }
      const action = event.target.closest('[data-action]');
      if (!action) return;
      const module = selectedModule();
      const option = selectedEntry(module);
      if (action.dataset.action === 'new-option') {
        state.pendingOption = {
          id: generateOptionId(''), label: '', description_zh: '', prompt_fragment: '',
          weight: 1.0, enabled: true, references: [],
        };
        state.advancedOpen = false;
        renderEditor();
      } else if (action.dataset.action === 'cancel-new-option') {
        state.pendingOption = null;
        renderEditor();
      } else if (action.dataset.action === 'commit-new-option') {
        const form = dom.editor.querySelector('#lps-option-form');
        const validation = form.querySelector('.lps-validation-message');
        try {
          const updated = contract.createOptionDraft(module, {
            ...optionFormValues(form), references: referencesFor(state.pendingOption),
          });
          const newId = updated.options.at(-1).id;
          state.theme.modules[state.selectedModuleKey] = updated;
          state.selectedEntries.set(state.selectedModuleKey, newId);
          state.pendingOption = null;
          markModuleDirty(state.selectedModuleKey);
          renderModuleList();
          renderEditor();
        } catch (error) {
          validation.textContent = error.message;
        }
      } else if (action.dataset.action === 'copy-option' && option) {
        const newId = generateOptionId(option.label);
        const updated = contract.copyOption(module, option.id, newId);
        state.theme.modules[state.selectedModuleKey] = updated;
        state.selectedEntries.set(state.selectedModuleKey, newId);
        markModuleDirty(state.selectedModuleKey);
        renderModuleList();
        renderEditor();
      } else if (action.dataset.action === 'toggle-option' && option) {
        const updated = contract.setOptionEnabled(module, option.id, option.enabled === false);
        state.theme.modules[state.selectedModuleKey] = updated;
        markModuleDirty(state.selectedModuleKey);
        renderModuleList();
        renderEditor();
      } else if (action.dataset.action === 'suggest-fragment') {
        suggestFragment();
      }
    });
    dom.inspector.addEventListener('change', (event) => {
      if (event.target.id === 'lps-reference-upload') {
        handleReferenceUpload(event.target.files && event.target.files[0]);
      } else if (event.target.dataset.referenceUsage) {
        const { module, entry } = currentFormEntry();
        const updated = contract.updateReferenceUsage(entry, event.target.dataset.referenceUsage, event.target.value);
        if (state.pendingOption) state.pendingOption = updated;
        else {
          state.theme.modules[state.selectedModuleKey] = replaceEntryReferences(module, entry.id, updated);
          markModuleDirty(state.selectedModuleKey);
        }
        renderEditor();
      }
    });
    dom.inspector.addEventListener('click', (event) => {
      const action = event.target.closest('[data-action]');
      if (!action) return;
      if (action.dataset.action === 'compile-option') compileSelectedOption();
      else if (action.dataset.action === 'remove-reference') {
        const { module, entry } = currentFormEntry();
        const updated = contract.removeReference(entry, action.dataset.assetId);
        if (state.pendingOption) state.pendingOption = updated;
        else {
          state.theme.modules[state.selectedModuleKey] = replaceEntryReferences(module, entry.id, updated);
          markModuleDirty(state.selectedModuleKey);
        }
        renderEditor();
      }
    });
    dom.historyButton.addEventListener('click', showHistory);
    dom.analysisButton.addEventListener('click', showAnalysis);
    dom.compareButton.addEventListener('click', showCompare);
    dom.publishButton.addEventListener('click', startPublish);
    dom.dialogClose.addEventListener('click', closeDialog);
    dom.dialogBackdrop.addEventListener('click', (event) => {
      if (event.target === dom.dialogBackdrop) closeDialog();
    });
    dom.dialogBody.addEventListener('click', (event) => {
      const historyRow = event.target.closest('.lps-history-row[data-revision-id]');
      if (historyRow && event.target.closest('.lps-history-select')) {
        const leftSelect = dom.dialogBody.querySelector('select[name="history_left"]');
        if (leftSelect) leftSelect.value = historyRow.dataset.revisionId;
      }
      const action = event.target.closest('[data-action]');
      if (!action) return;
      const actionName = action.dataset.action;
      if (actionName === 'confirm-publish') confirmPublish();
      else if (actionName === 'start-analysis') {
        const form = dom.dialogBody.querySelector('form.lps-analysis-start');
        const file = form && form.elements.analysis_asset && form.elements.analysis_asset.files[0];
        const status = form && form.querySelector('.lps-validation-message');
        if (!form || !file || !state.analysis.themeConfirmed) {
          if (status) status.textContent = '请选择图片并确认分析主题';
          return;
        }
        action.disabled = true;
        api.uploadAsset(file).then((asset) => {
          state.analysis.asset = asset;
          state.evidenceIds.add(asset.asset_id);
          return runAnalysis(asset.asset_id);
        }).catch((error) => {
          action.disabled = false;
          if (status) status.textContent = error.message || '图片上传失败';
        });
      } else if (actionName === 'apply-analysis') applyAnalysis();
      else if (actionName === 'restart-analysis') showAnalysis();
      else if (actionName === 'retry-analysis') retryAnalysis();
      else if (actionName === 'history-diff') {
        const body = dom.dialogBody;
        showRevisionDiff(body.querySelector('select[name="history_left"]')?.value, body.querySelector('select[name="history_right"]')?.value);
      } else if (actionName === 'restore-all' || actionName === 'restore-module') {
        const body = dom.dialogBody;
        const sourceId = body.querySelector('select[name="history_right"]')?.value || body.querySelector('select[name="history_left"]')?.value;
        if (!sourceId) {
          showToast('请选择来源版本');
          return;
        }
        const keys = actionName === 'restore-all'
          ? null
          : [state.selectedModuleKey || 'rules'];
        requestRestore(sourceId, keys);
      } else if (actionName === 'confirm-restore') confirmRestore();
      else if (actionName === 'cancel-restore') {
        state.pendingRestore = null;
        showHistory();
      } else if (actionName === 'start-comparison') {
        const form = dom.dialogBody.querySelector('form.lps-comparison-start');
        const status = form && form.querySelector('.lps-validation-message');
        const appName = form && form.elements.app_name.value.trim();
        if (!form || !appName) {
          if (status) status.textContent = '请填写 App 名称';
          else showToast('请填写 App 名称');
          return;
        }
        action.disabled = true;
        flushAutosave().then(() => {
          const left = { theme: state.theme.id, revision_id: state.theme.active_revision_id };
          const right = state.draft
            ? { theme: state.theme.id, draft_id: state.draft.draft_id }
            : { theme: state.theme.id, revision_id: state.theme.active_revision_id };
          const payload = contract.comparisonPayload(left, right, {
            compile_input: {
              theme: state.theme.id,
              mode: 'direct',
              app_name: appName,
              seed: Number(form.elements.seed.value || 0),
            },
            count_per_side: Number(form.elements.count_per_side.value),
            size: form.elements.size.value.trim(),
          }, form.elements.selection_policy.value);
          return runComparison(payload);
        }).catch((error) => {
          action.disabled = false;
          showToast(error.message || '无法开始对比');
        });
      } else if (actionName === 'retry-comparison') {
        const side = action.dataset.side;
        if (!side || !state.comparison.job) return;
        action.disabled = true;
        api.retryJob(state.comparison.job.job_id, side).then((retry) => pollJob(retry.job_id, (current) => {
          state.comparison.job = current;
          state.comparison.result = current.partial_result || {};
          dom.dialogBody.replaceChildren(renderComparisonJob(current));
          refreshIcons();
        })).then((finalJob) => {
          state.comparison.job = finalJob;
          state.comparison.result = finalJob.partial_result || {};
          dom.dialogBody.replaceChildren(renderComparisonJob(finalJob));
          refreshIcons();
        }).catch((error) => {
          action.disabled = false;
          showToast(error.message || '重试此侧失败');
        });
      } else if (actionName === 'save-evaluation') {
        const form = dom.dialogBody.querySelector('.lps-evaluation-form');
        const comparisonId = action.dataset.comparisonId;
        if (!form || !comparisonId) return;
        const evaluation = {
          winner: form.elements.winner.value,
          note: form.elements.note.value.trim(),
        };
        action.disabled = true;
        api.recordEvaluation(comparisonId, evaluation).then(() => {
          state.comparison.evaluation = evaluation;
          state.evidenceIds.add(comparisonId);
          showToast('评价已保存');
          action.disabled = false;
        }).catch((error) => {
          action.disabled = false;
          showToast(error.message || '评价保存失败');
        });
      } else if (actionName === 'revalidate-publish') startPublish();
    });
    dom.dialogBody.addEventListener('change', (event) => {
      if (event.target.dataset.analysisAction) {
        const id = event.target.dataset.analysisAction;
        const decision = state.analysis.decisions[id] = {
          ...(state.analysis.decisions[id] || {}),
          action: event.target.value,
        };
        const item = analysisEntries(state.analysis.result).find((candidate) => analysisDimensionId(candidate) === id);
        ensureAnalysisOptionId(item, id, decision);
        if (state.analysis.result) {
          dom.dialogBody.replaceChildren(renderAnalysisReview(state.analysis.result));
          refreshIcons();
        }
      } else if (event.target.dataset.analysisBinding) {
        const id = event.target.dataset.analysisBinding;
        state.analysis.decisions[id] = {
          ...(state.analysis.decisions[id] || {}),
          binding: event.target.value,
        };
      } else if (event.target.dataset.analysisOption) {
        const id = event.target.dataset.analysisOption;
        state.analysis.decisions[id] = {
          ...(state.analysis.decisions[id] || {}),
          option_id: event.target.value,
        };
      }
    });
    window.addEventListener('keydown', dialogKeydown);
    dom.conflictReload.addEventListener('click', async () => {
      try {
        state.dirtyModuleKeys.clear();
        await loadTheme(state.theme.id, { skipFlush: true });
        dom.conflictBanner.hidden = true;
        showToast('已重新载入生产版');
      } catch (error) {
        showToast(error.message);
      }
    });
    dom.conflictMerge.addEventListener('click', async () => {
      if (!state.draft || !state.conflictVersion) return;
      state.draft.version = state.conflictVersion;
      dom.conflictBanner.hidden = true;
      try {
        await saveDirtyModules();
        showToast('本地修改已合并');
      } catch (_error) {
        // A repeated conflict returns to the explicit conflict state.
      }
    });
    window.addEventListener('beforeunload', (event) => {
      if (!state.dirtyModuleKeys.size) return;
      event.preventDefault();
      event.returnValue = '';
    });
  }

  async function suggestFragment() {
    const form = dom.editor.querySelector('#lps-option-form');
    if (!form) return;
    const description = form.elements.description_zh.value.trim();
    const assetIds = referencesFor(selectedEntry(selectedModule())).map((item) => item.asset_id);
    const validation = form.querySelector('.lps-validation-message');
    if (!description) {
      validation.textContent = '请先填写视觉描述';
      return;
    }
    if (!assetIds.length) {
      validation.textContent = '添加至少一张参考图后可生成英文描述';
      return;
    }
    const trigger = form.querySelector('[data-action="suggest-fragment"]');
    trigger.disabled = true;
    validation.textContent = '生成中…';
    try {
      const result = await api.promptFragment(description, assetIds);
      form.elements.prompt_fragment.value = result.prompt_fragment || '';
      form.elements.prompt_fragment.dispatchEvent(new Event('input', { bubbles: true }));
      validation.textContent = '';
    } catch (error) {
      validation.textContent = error.message || '生成失败';
    } finally {
      trigger.disabled = false;
    }
  }

  async function start() {
    Object.assign(dom, {
      app: document.querySelector('#logo-prompt-studio'),
      themeSelect: document.querySelector('#lps-theme-select'),
      workspaceBadge: document.querySelector('#lps-workspace-badge'),
      revisionLabel: document.querySelector('#lps-revision-label'),
      saveStatus: document.querySelector('#lps-save-status'),
      historyButton: document.querySelector('#lps-history-button'),
      analysisButton: document.querySelector('#lps-analysis-button'),
      compareButton: document.querySelector('#lps-compare-button'),
      publishButton: document.querySelector('#lps-publish-button'),
      moduleList: document.querySelector('#lps-module-list'),
      editor: document.querySelector('#lps-editor'),
      inspector: document.querySelector('#lps-inspector'),
      accessBanner: document.querySelector('#lps-access-banner'),
      conflictBanner: document.querySelector('#lps-conflict-banner'),
      conflictReload: document.querySelector('#lps-conflict-reload'),
      conflictMerge: document.querySelector('#lps-conflict-merge'),
      blockerCount: document.querySelector('#lps-blocker-count'),
      dialogBackdrop: document.querySelector('#lps-dialog-backdrop'),
      dialog: document.querySelector('#lps-dialog'),
      dialogTitle: document.querySelector('#lps-dialog-title'),
      dialogBody: document.querySelector('#lps-dialog-body'),
      dialogClose: document.querySelector('#lps-dialog-close'),
      toast: document.querySelector('#lps-toast'),
      themeOverview: document.querySelector('#lps-theme-overview'),
      themeOverviewTitle: document.querySelector('#lps-theme-overview-title'),
      themeOverviewDescription: document.querySelector('#lps-theme-overview-description'),
      themeOverviewStats: document.querySelector('#lps-theme-overview-stats'),
    });
    if (!contract) {
      dom.app.setAttribute('aria-busy', 'false');
      dom.editor.textContent = '页面资源加载失败';
      return;
    }
    if (!bootstrap.write_enabled) {
      dom.accessBanner.hidden = false;
      dom.accessBanner.textContent = '当前为只读模式，可查看和测试生产主题。';
    }
    bindEvents();
    dom.moduleList.append(element('div', 'lps-skeleton'), element('div', 'lps-skeleton'));
    try {
      await loadCatalog();
    } catch (error) {
      dom.app.setAttribute('aria-busy', 'false');
      dom.editor.replaceChildren(element('p', 'lps-empty', error.message || '工作台加载失败'));
      dom.inspector.replaceChildren();
      showToast(error.message || '工作台加载失败');
    }
    refreshIcons();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
}());
