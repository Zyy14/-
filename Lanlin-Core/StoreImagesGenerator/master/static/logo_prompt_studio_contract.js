(function exposeLogoPromptStudioContract(root, factory) {
  const contract = factory();
  if (typeof module === 'object' && module.exports) module.exports = contract;
  if (root) root.LogoPromptStudioContract = contract;
}(typeof globalThis !== 'undefined' ? globalThis : this, function createContract() {
  'use strict';

  const FREQUENCIES = Object.freeze({
    occasionally: 0.5,
    balanced: 1.0,
    often: 2.0,
  });
  const REFERENCE_USAGES = new Set(['analysis_only', 'generation_input']);
  const SUPPORTED_MODULE_TYPES = new Set([
    'identity',
    'categories',
    'dimension',
    'styles',
    'references',
    'rules',
    'recipes',
    'direct_template',
    'llm_template',
    'img2img_template',
  ]);
  const MODULE_GROUP_ORDER = Object.freeze(['dimensions', 'resources', 'rules', 'advanced']);
  const MODULE_GROUPS = Object.freeze({
    dimensions: Object.freeze({
      title: '设计维度（本主题专属）',
      description: '可以新增、修改或停用的视觉方向；每次生成会按适用范围选择。',
    }),
    resources: Object.freeze({
      title: '生成资源（当前主题独立配置）',
      description: '所有主题都会使用这类模块，但每个主题的内容分别维护。',
    }),
    rules: Object.freeze({
      title: '生成规则（当前主题独立配置）',
      description: '控制多个维度如何组合，以及结果需要遵守的质量底线。',
    }),
    advanced: Object.freeze({
      title: '高级配置（一般无需修改）',
      description: 'Prompt 的技术结构；改动会影响整套生成方式。',
    }),
  });
  const GENERATION_FLOW = Object.freeze([
    Object.freeze({ id: 'category', label: '确定主体', detail: '选择要生成的 Logo 主体类别' }),
    Object.freeze({ id: 'style', label: '确定风格', detail: '选择与主体兼容的整体画法' }),
    Object.freeze({ id: 'dimensions', label: '抽取维度', detail: '按适用范围和频率，从各维度的启用方向中各选一个' }),
    Object.freeze({ id: 'prompt', label: '合成 Prompt', detail: '拼接各方向的英文生成描述' }),
    Object.freeze({ id: 'constraints', label: '加入约束', detail: '叠加品质规则和参与生图的参考图' }),
    Object.freeze({ id: 'image', label: '生成 Logo', detail: '发送给图片模型生成最终结果' }),
  ]);
  const PROMPT_ASSEMBLY_GUIDE = Object.freeze({
    selection_precedence: Object.freeze(['组合方向必选', '手动固定', '组合方向优选', '按权重抽取']),
    fields: Object.freeze([
      Object.freeze({ id: 'app_name', label: 'App 名称', source: '本次生成输入', value: '按“是否包含名称”决定是否写入' }),
      Object.freeze({ id: 'description', label: '产品描述', source: '本次生成输入', value: '按“是否包含产品描述”决定是否写入' }),
      Object.freeze({ id: 'logo_requirement', label: 'Logo 要求', source: '本次生成输入', value: '本次额外的 Logo 设计要求' }),
      Object.freeze({ id: 'category', label: '主体类别', source: '生成资源', value: '类别 ID 和类别描述' }),
      Object.freeze({ id: 'branch', label: '类别分支', source: '主体类别', value: '用于过滤维度和规则的适用范围' }),
      Object.freeze({ id: 'style', label: '风格方向', source: '生成资源', value: '风格 ID 和风格 prompt_fragment' }),
      Object.freeze({ id: 'dimensions', label: '设计维度', source: '每个适用维度中选中的方向', value: '各方向的 prompt_fragment，按维度逐行拼接' }),
      Object.freeze({ id: 'references', label: '优质案例', source: '生成资源', value: '优质案例的构图氛围 Prompt' }),
      Object.freeze({ id: 'rules', label: '品质规则', source: '生成规则', value: '所有适用品质规则的 prompt_fragment' }),
    ]),
    modes: Object.freeze([
      Object.freeze({ id: 'direct', label: '直接生成', template: 'direct_template', result: '渲染后直接成为图片 Prompt' }),
      Object.freeze({ id: 'llm', label: '创意生成', template: 'llm_template', result: '先由文本模型扩写，再成为图片 Prompt' }),
      Object.freeze({ id: 'img2img', label: '参考图生成', template: 'img2img_template', result: '渲染后与参与生图的参考图一起发送' }),
    ]),
    final_step: '最后追加当前主题适配器的硬约束',
  });
  const STABLE_ID = /^[a-z][a-z0-9_-]{0,127}$/;

  function clone(value) {
    if (value === undefined) return undefined;
    return JSON.parse(JSON.stringify(value));
  }

  function requiredText(value, message) {
    if (typeof value !== 'string' || !value.trim()) throw new Error(message);
    return value.trim();
  }

  function validPromptFragment(value) {
    return typeof value === 'string'
      && Boolean(value.trim())
      && value.length <= 8000
      && !/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/.test(value);
  }

  function frequencyWeight(label) {
    if (!Object.prototype.hasOwnProperty.call(FREQUENCIES, label)) {
      throw new Error('出现频率不合法');
    }
    return FREQUENCIES[label];
  }

  function frequencyLabel(weight) {
    const numeric = Number(weight);
    if (numeric <= FREQUENCIES.occasionally) return '偶尔';
    if (numeric >= FREQUENCIES.often) return '经常';
    return '适中';
  }

  function editorDescriptor(module) {
    const moduleType = module && module.module_type;
    if (SUPPORTED_MODULE_TYPES.has(moduleType)) {
      return { supported: true, renderer: moduleType };
    }
    return { supported: false, blockingCode: 'unknown_module_type' };
  }

  function moduleGroup(module) {
    const source = module && module.module ? module.module : module;
    const moduleType = source && source.module_type;
    if (moduleType === 'dimension') return 'dimensions';
    if (['identity', 'categories', 'styles', 'references'].includes(moduleType)) return 'resources';
    if (['rules', 'recipes'].includes(moduleType)) return 'rules';
    return 'advanced';
  }

  function moduleGroupMeta(moduleOrGroup) {
    const requested = typeof moduleOrGroup === 'string'
      ? moduleOrGroup
      : moduleGroup(moduleOrGroup);
    const id = Object.prototype.hasOwnProperty.call(MODULE_GROUPS, requested)
      ? requested
      : 'advanced';
    return { id, ...MODULE_GROUPS[id] };
  }

  function moduleGroupOrder() {
    return [...MODULE_GROUP_ORDER];
  }

  function moduleGroupDisclosure(expandedGroupIds) {
    const expanded = new Set(
      expandedGroupIds === null || expandedGroupIds === undefined
        ? ['dimensions']
        : expandedGroupIds,
    );
    return Object.fromEntries(MODULE_GROUP_ORDER.map((groupId) => [groupId, expanded.has(groupId)]));
  }

  function dimensionDisclosure(item, selectedModuleKey, expandedModuleKeys) {
    const module = item && item.module;
    const options = Array.isArray(module && module.options) ? module.options : [];
    const expanded = new Set(Array.isArray(expandedModuleKeys) ? expandedModuleKeys : []);
    return {
      collapsible: Boolean(module && module.module_type === 'dimension'),
      selected: Boolean(item && item.key === selectedModuleKey),
      expanded: Boolean(item && expanded.has(item.key)),
      enabledCount: options.filter((option) => option && option.enabled !== false).length,
      optionCount: options.length,
      options: options.filter(Boolean).map((option) => ({
        id: option.id,
        label: option.label || '未命名方向',
        enabled: option.enabled !== false,
      })),
    };
  }

  function generationFlow() {
    return GENERATION_FLOW.map((step) => ({ ...step }));
  }

  function promptAssemblyGuide() {
    return clone(PROMPT_ASSEMBLY_GUIDE);
  }

  function visibleModules(theme) {
    const modules = theme && theme.modules && typeof theme.modules === 'object'
      ? theme.modules
      : {};
    return Object.entries(modules)
      .map(([key, module], sourceIndex) => ({
        key,
        module,
        sourceIndex,
        ...editorDescriptor(module),
      }))
      .sort((left, right) => {
        const leftDimension = left.module && left.module.module_type === 'dimension' ? 0 : 1;
        const rightDimension = right.module && right.module.module_type === 'dimension' ? 0 : 1;
        return leftDimension - rightDimension || left.sourceIndex - right.sourceIndex;
      })
      .map(({ sourceIndex, ...item }) => item);
  }

  function validateOptionForm(dimension, form, editingId) {
    const id = requiredText(form && form.id, '方向 ID 不能为空');
    if (!STABLE_ID.test(id)) throw new Error('方向 ID 不合法');
    const options = Array.isArray(dimension && dimension.options) ? dimension.options : [];
    if (options.some((option) => option && option.id === id && option.id !== editingId)) {
      throw new Error('方向 ID 已存在');
    }
    const label = requiredText(form.label, '中文名称不能为空');
    const description = requiredText(form.description_zh, '视觉描述不能为空');
    if (!validPromptFragment(form.prompt_fragment)) throw new Error('英文描述不合法');
    return {
      id,
      label,
      description_zh: description,
      prompt_fragment: form.prompt_fragment.trim(),
      weight: frequencyWeight(form.frequency),
    };
  }

  function createOptionDraft(dimension, form) {
    const current = clone(dimension || {});
    const option = {
      ...validateOptionForm(current, form, null),
      enabled: true,
      references: clone(Array.isArray(form && form.references) ? form.references : []),
    };
    current.options = [...(current.options || []), option];
    return current;
  }

  function updateOption(dimension, optionId, form) {
    const current = clone(dimension || {});
    const index = (current.options || []).findIndex((option) => option && option.id === optionId);
    if (index < 0) throw new Error('找不到该设计方向');
    const existing = current.options[index];
    const values = validateOptionForm(
      current,
      { ...form, id: form && form.id ? form.id : optionId },
      optionId,
    );
    current.options[index] = { ...existing, ...values };
    return current;
  }

  function copyOption(dimension, optionId, newId) {
    const current = clone(dimension || {});
    const source = (current.options || []).find((option) => option && option.id === optionId);
    if (!source) throw new Error('找不到要复制的设计方向');
    const id = requiredText(newId, '方向 ID 不能为空');
    if (!STABLE_ID.test(id)) throw new Error('方向 ID 不合法');
    if (current.options.some((option) => option && option.id === id)) {
      throw new Error('方向 ID 已存在');
    }
    current.options = [...current.options, { ...clone(source), id }];
    return current;
  }

  function setOptionEnabled(dimension, optionId, enabled) {
    const current = clone(dimension || {});
    let found = false;
    current.options = (current.options || []).map((option) => {
      if (!option || option.id !== optionId) return option;
      found = true;
      return { ...option, enabled: Boolean(enabled) };
    });
    if (!found) throw new Error('找不到该设计方向');
    return current;
  }

  function addReference(target, reference) {
    const current = clone(target || {});
    const assetId = requiredText(reference && reference.asset_id, '参考图缺少资产标识');
    const mediaType = requiredText(reference && reference.media_type, '参考图缺少文件类型');
    const references = Array.isArray(current.references) ? current.references : [];
    if (references.some((item) => item && item.asset_id === assetId)) {
      throw new Error('参考图已添加');
    }
    const usage = reference.usage || 'analysis_only';
    if (!REFERENCE_USAGES.has(usage)) throw new Error('参考图用途不合法');
    current.references = [...references, { asset_id: assetId, media_type: mediaType, usage }];
    return current;
  }

  function updateReferenceUsage(target, assetId, usage) {
    if (!REFERENCE_USAGES.has(usage)) throw new Error('参考图用途不合法');
    const current = clone(target || {});
    let found = false;
    current.references = (current.references || []).map((reference) => {
      if (!reference || reference.asset_id !== assetId) return reference;
      found = true;
      return { ...reference, usage };
    });
    if (!found) throw new Error('找不到该参考图');
    return current;
  }

  function removeReference(target, assetId) {
    const current = clone(target || {});
    current.references = (current.references || []).filter(
      (reference) => reference && reference.asset_id !== assetId,
    );
    return current;
  }

  function buildModulePatch(draftId, moduleKey, expectedVersion, module) {
    const normalizedDraftId = requiredText(draftId, '草稿标识缺失');
    const normalizedModuleKey = requiredText(moduleKey, '模块标识缺失');
    if (!Number.isInteger(expectedVersion) || expectedVersion < 1) {
      throw new Error('草稿版本缺失');
    }
    if (!module || typeof module !== 'object' || Array.isArray(module)) {
      throw new Error('模块内容不合法');
    }
    return {
      draftId: normalizedDraftId,
      body: {
        module_key: normalizedModuleKey,
        expected_version: expectedVersion,
        module: clone(module),
      },
    };
  }

  function normalizedDimensionId(value) {
    const text = requiredText(value, '调整项标识缺失');
    return text.startsWith('dimension/') ? text.slice('dimension/'.length) : text;
  }

  function analysisDimensions(result) {
    if (!result || typeof result !== 'object') return [];
    if (Array.isArray(result.dimensions)) {
      return result.dimensions.map((item) => ({ item, id: item && (item.dimension_id || item.id) }));
    }
    if (Array.isArray(result.results)) {
      return result.results.map((item) => ({ item, id: item && (item.dimension_id || item.id) }));
    }
    const values = result.analysis && typeof result.analysis === 'object'
      ? result.analysis
      : null;
    if (values && !Array.isArray(values)) {
      return Object.entries(values).map(([id, item]) => ({ item, id: item && (item.dimension_id || item.id) || id }));
    }
    return [];
  }

  function analysisOption(item, decision) {
    const source = item && (
      item.suggested_option || item.proposed_option || item.new_option || item.option
    );
    const sourceOption = source && typeof source === 'object' ? clone(source) : {};
    const optionId = decision.option_id || sourceOption.id || item.suggested_option_id;
    if (!optionId) return null;
    const label = sourceOption.label
      || sourceOption.label_zh
      || item.suggested_label
      || item.suggested_name_zh
      || item.observation_zh
      || optionId;
    const description = sourceOption.description_zh
      || sourceOption.description
      || item.observation_zh
      || item.visible_evidence
      || label;
    const prompt = sourceOption.prompt_fragment
      || sourceOption.prompt
      || item.prompt_fragment
      || item.suggested_prompt_fragment
      || item.observation_en
      || label;
    return {
      ...sourceOption,
      id: String(optionId),
      label,
      description_zh: description,
      prompt_fragment: prompt,
      weight: Number.isFinite(Number(sourceOption.weight)) ? Number(sourceOption.weight) : 1.0,
      enabled: sourceOption.enabled !== false,
      references: Array.isArray(sourceOption.references) ? clone(sourceOption.references) : [],
    };
  }

  function recipeBindings(bindings) {
    const output = {};
    for (const [dimensionId, binding] of Object.entries(bindings || {})) {
      if (!binding || typeof binding !== 'object') continue;
      const optionId = typeof binding.option_id === 'string' ? binding.option_id.trim() : '';
      if (!optionId) continue;
      // `free` means the dimension is deliberately left to normal selection;
      // recipes only persist explicit hard/preferred bindings.
      if (!['hard', 'preferred'].includes(binding.mode)) continue;
      const mode = binding.mode;
      output[normalizedDimensionId(dimensionId)] = { option_id: optionId, mode };
    }
    return output;
  }

  function recipeModuleFromAnalysis(result, bindings, metadata) {
    const details = metadata && typeof metadata === 'object' ? clone(metadata) : {};
    const normalized = recipeBindings(bindings);
    const module = {
      module_type: 'recipes',
      schema_version: '1.0',
      bindings: normalized,
    };
    if (details.id) module.id = String(details.id);
    if (details.label || result && result.recipe_label) {
      module.label = details.label || result.recipe_label;
    }
    if (details.description_zh || result && result.recipe_description_zh) {
      module.description_zh = details.description_zh || result.recipe_description_zh;
    }
    for (const [key, value] of Object.entries(details)) {
      if (!(key in module) && key !== 'bindings') module[key] = value;
    }
    if (!module.label) module.label = '分析组合方向';
    return module;
  }

  function analysisDecisionPayload(result, decisions) {
    const normalizedDecisions = decisions && typeof decisions === 'object' ? decisions : {};
    const moduleUpdates = [];
    const bindings = {};
    const unresolved = [];
    const applied = [];
    for (const entry of analysisDimensions(result)) {
      const item = entry.item || {};
      if (!entry.id) continue;
      const dimensionId = normalizedDimensionId(entry.id);
      const decision = normalizedDecisions[dimensionId] || {};
      const action = decision.action || item.suggested_action || 'unresolved';
      const optionId = decision.option_id
        || (item.existing_match && (item.existing_match.option_id || item.existing_match.id))
        || item.matched_option_id
        || item.suggested_option_id
        || (item.suggested_option && item.suggested_option.id);
      if (action === 'ignore') {
        applied.push({ dimension_id: dimensionId, action: 'ignore' });
        continue;
      }
      if (!['use_existing', 'create_new'].includes(action) || !optionId) {
        unresolved.push({
          dimension_id: dimensionId,
          reason: item.confidence < 0.7
            || item.review_duplicate
            || item.suspected_duplicate
            || item.requires_confirmation
            || item.suggested_action === 'review_duplicate'
            ? 'needs_review'
            : 'decision_required',
        });
        continue;
      }
      const mode = ['hard', 'preferred', 'free'].includes(decision.binding)
        ? decision.binding
        : 'free';
      bindings[dimensionId] = { option_id: String(optionId), mode };
      applied.push({ dimension_id: dimensionId, action, option_id: String(optionId) });
      if (action === 'create_new') {
        const option = analysisOption(item, decision);
        if (!option) {
          unresolved.push({ dimension_id: dimensionId, reason: 'option_missing' });
          delete bindings[dimensionId];
          applied.pop();
          continue;
        }
        const update = {
          module_key: `dimension/${dimensionId}`,
          action: 'append_option',
          option,
        };
        const expectedVersion = item.expected_version || item.version
          || (result.module_versions && result.module_versions[dimensionId]);
        if (Number.isInteger(expectedVersion) && expectedVersion > 0) {
          update.expected_version = expectedVersion;
        }
        moduleUpdates.push(update);
      }
    }
    return {
      theme: result && result.theme,
      revision_id: result && (result.revision_id || result.snapshot_revision_id),
      module_updates: moduleUpdates,
      recipe: recipeModuleFromAnalysis(result, bindings, result && result.recipe_metadata),
      unresolved,
      applied,
      can_apply: unresolved.length === 0,
    };
  }

  function revisionDimensions(revision) {
    if (!revision || typeof revision !== 'object') return {};
    const modules = revision.modules && typeof revision.modules === 'object' ? revision.modules : {};
    const output = {};
    for (const [moduleKey, module] of Object.entries(modules)) {
      if (!module || module.module_type !== 'dimension') continue;
      const id = normalizedDimensionId(module.id || moduleKey);
      const options = Array.isArray(module.options) ? module.options : [];
      output[id] = new Set(options.map((option) => option && option.id).filter(Boolean));
    }
    if (Array.isArray(revision.dimensions)) {
      for (const dimension of revision.dimensions) {
        const id = dimension && (dimension.dimension_id || dimension.id);
        if (!id) continue;
        const options = Array.isArray(dimension.options) ? dimension.options : [];
        output[normalizedDimensionId(id)] = new Set(options.map((option) => option && (option.id || option.option_id)).filter(Boolean));
      }
    }
    return output;
  }

  function comparisonCompatibility(leftRevision, rightRevision, fixedOptions) {
    const left = revisionDimensions(leftRevision);
    const right = revisionDimensions(rightRevision);
    const missing = {};
    for (const [dimensionKey, optionValue] of Object.entries(fixedOptions || {})) {
      const dimensionId = normalizedDimensionId(dimensionKey);
      const optionId = String(optionValue);
      if (!left[dimensionId] || !left[dimensionId].has(optionId)) {
        (missing.left || (missing.left = [])).push(`${dimensionId}:${optionId}`);
      }
      if (!right[dimensionId] || !right[dimensionId].has(optionId)) {
        (missing.right || (missing.right = [])).push(`${dimensionId}:${optionId}`);
      }
    }
    return {
      compatible: Object.keys(missing).length === 0,
      missing,
      requiresPolicyChoice: Object.keys(missing).length > 0,
    };
  }

  function comparisonPayload(left, right, inputs, policy) {
    if (!left || typeof left !== 'object' || !right || typeof right !== 'object') {
      throw new Error('对比版本不能为空');
    }
    if (!['fixed_common', 'per_snapshot_defaults'].includes(policy)) {
      throw new Error('对比策略不能为空');
    }
    const source = inputs && typeof inputs === 'object' ? clone(inputs) : {};
    const compileInput = source.compile_input && typeof source.compile_input === 'object'
      ? clone(source.compile_input)
      : {};
    const compileKeys = [
      'theme', 'mode', 'app_name', 'description', 'logo_requirement',
      'include_name', 'include_product_description', 'revision_id', 'draft_id',
      'seed', 'category_id', 'recipe_id', 'fixed_options',
    ];
    if (!source.compile_input) {
      for (const key of compileKeys) {
        if (Object.prototype.hasOwnProperty.call(source, key)) compileInput[key] = source[key];
      }
    }
    const count = source.count_per_side === undefined ? 1 : Number(source.count_per_side);
    if (!Number.isInteger(count) || count < 1 || count > 4) throw new Error('每侧输出数量必须为 1 到 4');
    const size = source.size === undefined ? '1024x1024' : requiredText(source.size, '输出尺寸不能为空');
    const payload = {
      left: clone(left),
      right: clone(right),
      compile_input: compileInput,
      selection_policy: policy,
      count_per_side: count,
      size,
    };
    if (source.evaluation && typeof source.evaluation === 'object') payload.evaluation = clone(source.evaluation);
    return payload;
  }

  function restorePayload(theme, sourceRevisionId, moduleKeys) {
    const payload = {
      theme: requiredText(theme, '主题标识缺失'),
      source_revision_id: requiredText(sourceRevisionId, '来源版本缺失'),
    };
    if (moduleKeys === null || moduleKeys === undefined) {
      payload.restore_all = true;
      return payload;
    }
    if (!Array.isArray(moduleKeys) || !moduleKeys.length) throw new Error('至少选择一个模块');
    const normalized = moduleKeys.map((key) => requiredText(key, '模块标识缺失'));
    payload.module_keys = [...new Set(normalized)];
    return payload;
  }

  function publishPayload(draft, validationToken, publisherName, changeNote, evidenceIds) {
    const draftId = requiredText(draft && (draft.draft_id || draft.id), '草稿标识缺失');
    const token = requiredText(validationToken, '校验令牌缺失');
    const publisher = requiredText(publisherName, '发布人不能为空');
    const note = requiredText(changeNote, '变更说明不能为空');
    if (evidenceIds !== undefined && (!Array.isArray(evidenceIds)
      || !evidenceIds.every((value) => typeof value === 'string' && value.trim()))) {
      throw new Error('证据标识不合法');
    }
    return {
      draftId,
      body: {
        validation_token: token,
        publisher_name: publisher,
        change_note: note,
        evidence_ids: (evidenceIds || []).map((value) => value.trim()),
      },
    };
  }

  return Object.freeze({
    FREQUENCIES,
    addReference,
    analysisOption,
    analysisDecisionPayload,
    buildModulePatch,
    copyOption,
    comparisonCompatibility,
    comparisonPayload,
    createOptionDraft,
    dimensionDisclosure,
    editorDescriptor,
    frequencyLabel,
    frequencyWeight,
    generationFlow,
    moduleGroup,
    moduleGroupDisclosure,
    moduleGroupMeta,
    moduleGroupOrder,
    promptAssemblyGuide,
    removeReference,
    publishPayload,
    recipeModuleFromAnalysis,
    restorePayload,
    setOptionEnabled,
    updateOption,
    updateReferenceUsage,
    visibleModules,
  });
}));
