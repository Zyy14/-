import {
  ChevronDown,
  History,
  ListFilter,
  Loader2,
  Plus,
  RotateCcw,
  Save,
  Search,
  Trash2,
  Users,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import type { ModuleWorkspaceState } from "../hooks/useModuleWorkspace";
import { formatSyncTime } from "../lib/format";
import type { FieldFilter, ModuleMeta } from "../types";
import { MultiSelectFilter } from "./MultiSelectFilter";

interface FilterWorkbenchProps {
  meta: ModuleMeta;
  workspace: ModuleWorkspaceState;
}

function cloneFields(fields: FieldFilter[]): FieldFilter[] {
  return fields.map((item) => ({ field: item.field, values: [...item.values] }));
}

function parseAccounts(value: string): string[] {
  return Array.from(
    new Set(
      value
        .split(/[\s,，;；]+/)
        .map((item) => item.trim())
        .filter(Boolean),
    ),
  );
}

export function FilterWorkbench({ meta, workspace }: FilterWorkbenchProps) {
  const [draft, setDraft] = useState<FieldFilter[]>(() =>
    cloneFields(workspace.appliedFilters),
  );
  const [fieldToAdd, setFieldToAdd] = useState("");
  const [batchExpanded, setBatchExpanded] = useState(false);
  const [batchInput, setBatchInput] = useState("");
  const batchTextareaRef = useRef<HTMLTextAreaElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const handleShortcut = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const isTyping =
        target?.tagName === "INPUT" ||
        target?.tagName === "TEXTAREA" ||
        target?.isContentEditable;
      if (
        event.key === "/" &&
        !isTyping &&
        !document.querySelector('[role="dialog"]')
      ) {
        event.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", handleShortcut);
    return () => window.removeEventListener("keydown", handleShortcut);
  }, []);

  const appliedSignature = JSON.stringify(workspace.appliedFilters);
  useEffect(() => {
    setDraft(cloneFields(workspace.appliedFilters));
  }, [appliedSignature, meta.module]); // eslint-disable-line react-hooks/exhaustive-deps

  const fieldMap = useMemo(
    () => new Map(meta.fields.map((field) => [field.name, field])),
    [meta.fields],
  );
  const fixedFields = useMemo(
    () => new Set(meta.fixed_filters.map((filter) => filter.field)),
    [meta.fixed_filters],
  );
  const usedFields = new Set(draft.map((item) => item.field));
  const availableFields = meta.fields.filter(
    (field) => !usedFields.has(field.name),
  );

  const dirty = JSON.stringify(draft) !== appliedSignature;
  const batchActive = workspace.batchAccounts.length > 0;
  const batchResult = workspace.data?.batch;

  useEffect(() => {
    if (batchActive) {
      setBatchExpanded(true);
      setBatchInput(workspace.batchAccounts.join("\n"));
    }
  }, [batchActive, workspace.batchAccounts]);

  const updateFieldValues = (field: string, values: string[]) => {
    setDraft((previous) =>
      previous.map((item) =>
        item.field === field ? { ...item, values } : item,
      ),
    );
  };

  const addField = () => {
    if (!fieldToAdd) return;
    setDraft((previous) => [
      ...previous,
      { field: fieldToAdd, values: [] },
    ]);
    setFieldToAdd("");
  };

  const removeField = (field: string) => {
    if (fixedFields.has(field)) return;
    setDraft((previous) => previous.filter((item) => item.field !== field));
  };

  const submitBatch = () => {
    const accounts = parseAccounts(batchInput);
    if (!accounts.length) {
      toast.info("请先粘贴需要查询的账号");
      batchTextareaRef.current?.focus();
      return;
    }
    workspace.runBatchQuery(batchInput);
    setBatchExpanded(true);
  };

  const clearBatch = () => {
    setBatchInput("");
    workspace.clearBatchQuery();
  };

  const optionsFor = (field: string) =>
    workspace.fieldOptions[field] ??
    meta.fields.find((item) => item.name === field)?.filter_options ??
    [];

  return (
    <section className="filter-workbench" aria-label="列表筛选">
      <div className="filter-workbench__head">
        <div className="filter-workbench__title">
          <span className="section-kicker">FILTERS</span>
          <h3>列表筛选</h3>
          <span className="filter-workbench__hint">
            多选字段值，点击「筛选」更新列表
          </span>
        </div>
        <span className="filter-workbench__saved">
          {workspace.savedFilter?.saved ? (
            <>
              <span className="live-dot" />
              已保存方案 · {formatSyncTime(workspace.savedFilter.updated_at)}
            </>
          ) : (
            "尚未保存筛选方案"
          )}
        </span>
      </div>

      <div className="filter-field-grid">
        {draft.map((item) => {
          const field = fieldMap.get(item.field);
          if (!field) return null;
          return (
            <div className="filter-field" key={item.field}>
              <div className="filter-field__head">
                <span title={field.label}>{field.label}</span>
                {!fixedFields.has(item.field) ? (
                  <button
                    type="button"
                    className="filter-field__remove"
                    onClick={() => removeField(item.field)}
                    aria-label={`移除${field.label}筛选`}
                  >
                    <Trash2 size={12} />
                    移除
                  </button>
                ) : null}
              </div>
              <MultiSelectFilter
                label={field.label}
                options={optionsFor(item.field)}
                selected={item.values}
                onChange={(values) => updateFieldValues(item.field, values)}
                onOpen={() => void workspace.loadFieldOptions(item.field)}
                loading={Boolean(workspace.loadingOptions[item.field])}
                showLabel={false}
                allLabel="全部"
              />
            </div>
          );
        })}
      </div>

      <div className="filter-action-row">
        <div className="filter-action-row__buttons">
          <button
            type="button"
            className="primary-button filter-apply-button"
            onClick={() => workspace.applyFilters(draft)}
          >
            {workspace.isQueryLoading ? (
              <Loader2 size={15} className="spin" />
            ) : (
              <Search size={15} strokeWidth={2} />
            )}
            筛选
          </button>
          <button
            type="button"
            className="ghost-button"
            onClick={() => void workspace.saveFilters(draft)}
            disabled={workspace.isSavingFilter}
          >
            {workspace.isSavingFilter ? (
              <Loader2 size={15} className="spin" />
            ) : (
              <Save size={15} strokeWidth={1.8} />
            )}
            保存筛选
          </button>
          <button
            type="button"
            className="ghost-button"
            onClick={workspace.temporaryResetFilters}
          >
            <RotateCcw size={15} strokeWidth={1.8} />
            临时重置
          </button>
          <button
            type="button"
            className="ghost-button"
            onClick={() => void workspace.restoreSavedFilters()}
            disabled={!workspace.savedFilter?.saved}
            title={
              workspace.savedFilter?.saved
                ? "重新载入已保存的筛选方案"
                : "当前还没有保存过筛选方案"
            }
          >
            <History size={15} strokeWidth={1.8} />
            恢复已保存
          </button>
          {dirty ? (
            <span className="filter-dirty">
              <span className="filter-dirty__dot" />
              有未应用的修改
            </span>
          ) : null}
        </div>

        <div className="search-field filter-workbench__search">
          <Search size={16} strokeWidth={1.8} aria-hidden="true" />
          <input
            ref={searchRef}
            type="search"
            value={workspace.search}
            onChange={(event) => workspace.setSearch(event.target.value)}
            placeholder={
              meta.module === "registration"
                ? "搜索账号、公司或邮箱…"
                : "搜索应用、账号或包名…"
            }
            aria-label="搜索数据"
          />
          {workspace.search ? (
            <button
              type="button"
              className="search-field__clear"
              onClick={() => workspace.setSearch("")}
              aria-label="清空搜索"
            >
              <X size={14} />
            </button>
          ) : (
            <kbd className="search-field__kbd">/</kbd>
          )}
          {workspace.isQueryLoading ? (
            <span className="search-field__loading" />
          ) : null}
        </div>
      </div>

      <div className="filter-add-row">
        <label className="filter-add-row__label" htmlFor={`add-filter-${meta.module}`}>
          <Plus size={14} strokeWidth={1.9} />
          添加筛选
        </label>
        <select
          id={`add-filter-${meta.module}`}
          value={fieldToAdd}
          onChange={(event) => setFieldToAdd(event.target.value)}
        >
          <option value="">选择字段</option>
          {meta.field_groups.map((group) => {
            const fields = availableFields.filter((field) => field.group === group);
            if (!fields.length) return null;
            return (
              <optgroup label={group} key={group}>
                {fields.map((field) => (
                  <option value={field.name} key={field.name}>
                    {field.label}
                  </option>
                ))}
              </optgroup>
            );
          })}
        </select>
        <button
          type="button"
          className="ghost-button filter-add-row__button"
          onClick={addField}
          disabled={!fieldToAdd}
        >
          添加
        </button>
      </div>

      <div className={`batch-query${batchActive ? " is-active" : ""}`}>
        <div className="batch-query__head">
          <button
            type="button"
            className="batch-query__toggle"
            onClick={() => {
              setBatchExpanded((previous) => !previous);
              window.setTimeout(() => batchTextareaRef.current?.focus(), 60);
            }}
            aria-expanded={batchExpanded}
          >
            <span className="batch-query__icon">
              <Users size={15} strokeWidth={1.8} />
            </span>
            批量查询账号
            <ChevronDown
              size={14}
              className={batchExpanded ? "is-open" : ""}
            />
          </button>
          <span className="batch-query__hint">
            按账号查找，忽略上方筛选 · Ctrl/⌘ + Enter 查询
          </span>
          {batchActive ? <span className="batch-query__badge">查询中</span> : null}
        </div>

        {batchExpanded ? (
          <div className="batch-query__body">
            <textarea
              ref={batchTextareaRef}
              value={batchInput}
              onChange={(event) => setBatchInput(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
                  event.preventDefault();
                  submitBatch();
                }
              }}
              rows={3}
              placeholder="粘贴账号，每行一个，也可用空格、逗号分隔"
              aria-label="批量查询账号"
            />
            <div className="batch-query__actions">
              <button type="button" className="primary-button" onClick={submitBatch}>
                查询
              </button>
              <button
                type="button"
                className="ghost-button"
                onClick={clearBatch}
                disabled={!batchInput && !batchActive}
              >
                清除
              </button>
            </div>
            {batchResult?.active ? (
              <div className="batch-query__result">
                <span>
                  命中 <strong>{batchResult.matched_accounts}</strong> 个账号
                  {batchResult.requested > 0
                    ? ` / 共提交 ${batchResult.requested} 个`
                    : ""}
                </span>
                {batchResult.missing_accounts.length ? (
                  <details>
                    <summary>
                      {batchResult.missing_accounts.length} 个账号未找到
                    </summary>
                    <p>{batchResult.missing_accounts.join("、")}</p>
                  </details>
                ) : (
                  <span className="batch-query__all-found">全部账号已找到</span>
                )}
              </div>
            ) : null}
          </div>
        ) : null}
      </div>

      {batchActive ? (
        <div className="batch-mode-note">
          <ListFilter size={14} strokeWidth={1.8} />
          <span>当前为批量查询结果，上方筛选条件暂不参与查询。</span>
          <button type="button" className="text-button" onClick={clearBatch}>
            退出批量查询
          </button>
        </div>
      ) : null}
    </section>
  );
}
