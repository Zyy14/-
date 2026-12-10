import {
  ArrowDown,
  ArrowUp,
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  ChevronsUpDown,
  Inbox,
  Link2,
  Paperclip,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { ModuleWorkspaceState } from "../hooks/useModuleWorkspace";
import {
  formatDate,
  formatDateTime,
  displayValue,
  extractFirstUrl,
  isLongTextField,
  monthLabel,
  valueTokens,
} from "../lib/format";
import type {
  FieldMeta,
  ModuleMeta,
  QueryResponse,
  RecordItem,
} from "../types";
import { Badge, type BadgeTone } from "./Badge";
import { ColumnPicker } from "./ColumnPicker";
import { FilterWorkbench } from "./FilterWorkbench";
import { QueryErrorPanel } from "./StatsPanels";
import { TableSkeleton } from "./Skeleton";

interface DataTableSectionProps {
  meta: ModuleMeta;
  data: QueryResponse | null;
  workspace: ModuleWorkspaceState;
  onOpenRecord: (record: RecordItem) => void;
}

const STATUS_FIELDS = new Set([
  "当前进度",
  "审核状态",
  "审核状态2",
  "审核状态（任务来源）",
  "审核状态（核验）",
  "研发原料状态",
  "协议状态",
  "官网状态",
  "白包研发进度",
  "账号注册状态",
  "注册进度",
  "账号注册状态（核验）",
]);

const COLUMN_WIDTHS: Record<string, number> = {
  账号: 110,
  应用名称: 170,
  当前进度: 130,
  审核状态2: 120,
  审核状态: 120,
  研发原料状态: 138,
  审核月份: 92,
  提审月份: 104,
  安全等级: 110,
  公司名称: 175,
  Google邮箱: 170,
  官网状态: 112,
  提交id验证的时间: 150,
  包类型: 145,
  开发负责人: 128,
  原料编号: 120,
  包名: 170,
  官网: 185,
  备注: 230,
};

function toneForStatus(fieldName: string, rawValue: string): BadgeTone {
  const value = rawValue.replace("✅", "").trim();
  if (/失败|被拒|拒绝|异常/.test(value)) return "danger";
  if (/完成注册|过审|已部署|完成养号|已Android化/.test(value)) return "success";
  if (/下架|停用|暂停/.test(value)) return "dark";
  if (/完成/.test(value)) return "success";
  if (/进行中|已提审|待提审|验证中|开发完成/.test(value)) return "info";
  if (/待|准备|配置/.test(value)) return "warning";
  if (fieldName === "当前进度" && /暂不注册/.test(value)) return "neutral";
  return "neutral";
}

function isStatusField(fieldName: string): boolean {
  return STATUS_FIELDS.has(fieldName);
}

function colWidth(field: FieldMeta): number {
  if (COLUMN_WIDTHS[field.name]) return COLUMN_WIDTHS[field.name];
  if (field.type === "datetime") return 160;
  if (field.filter_type === "date") return 150;
  if (isLongTextField(field)) return 260;
  return 170;
}

function readStoredColumns(meta: ModuleMeta): string[] {
  try {
    const stored = window.localStorage.getItem(`atlas.columns.${meta.module}`);
    if (stored) {
      const parsed = JSON.parse(stored) as unknown;
      if (Array.isArray(parsed)) {
        const valid = parsed.filter(
          (name): name is string =>
            typeof name === "string" &&
            meta.fields.some((field) => field.name === name),
        );
        if (valid.length) return valid;
      }
    }
  } catch {
    // Ignore unavailable storage.
  }
  return meta.default_columns.filter((name) =>
    meta.fields.some((field) => field.name === name),
  );
}

export function DataTableSection({
  meta,
  data,
  workspace,
  onOpenRecord,
}: DataTableSectionProps) {
  const [visibleColumns, setVisibleColumns] = useState<string[]>(() =>
    readStoredColumns(meta),
  );
  const [isOverflowing, setIsOverflowing] = useState(false);
  const tableWrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = tableWrapRef.current;
    if (!element) return;
    const updateOverflow = () => {
      setIsOverflowing(element.scrollWidth - element.clientWidth > 2);
    };
    updateOverflow();
    const observer = new ResizeObserver(updateOverflow);
    observer.observe(element);
    window.addEventListener("resize", updateOverflow);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", updateOverflow);
    };
  }, [visibleColumns, data?.items.length]);

  useEffect(() => {
    const valid = visibleColumns.filter((name) =>
      meta.fields.some((field) => field.name === name),
    );
    if (!valid.length) {
      setVisibleColumns(readStoredColumns(meta));
    } else if (valid.length !== visibleColumns.length) {
      setVisibleColumns(valid);
    }
  }, [meta, visibleColumns]);

  useEffect(() => {
    try {
      window.localStorage.setItem(
        `atlas.columns.${meta.module}`,
        JSON.stringify(visibleColumns),
      );
    } catch {
      // Persisting column preferences is a progressive enhancement.
    }
  }, [meta.module, visibleColumns]);

  const fieldMap = useMemo(
    () => new Map(meta.fields.map((field) => [field.name, field])),
    [meta.fields],
  );
  const columns = visibleColumns
    .map((name) => fieldMap.get(name))
    .filter((field): field is FieldMeta => Boolean(field));
  const tableMinWidth =
    columns.reduce((total, field) => total + colWidth(field), 0) + 48;
  const effectiveSortField = workspace.sortField ?? meta.default_sort;
  const effectiveSortDirection = workspace.sortField
    ? workspace.sortDirection
    : "asc";

  const isLoading = workspace.isQueryLoading;
  const hasData = Boolean(data);
  const showSkeleton = !hasData && isLoading;

  return (
    <section className="table-card" aria-label="数据列表">
      <div className="table-card__head">
        <div className="table-card__title">
          <div>
            <span className="section-kicker">DATA VIEW</span>
            <h2>数据列表</h2>
          </div>
          <div className="table-card__summary">
            <strong>{data?.total ?? 0}</strong>
            <span>条结果</span>
            <span className="table-card__summary-divider" />
            <span>{meta.eligible_record_count} 条可用数据</span>
            <span className="sr-only" aria-live="polite">
              当前筛选共有 {data?.total ?? 0} 条结果
            </span>
          </div>
        </div>
        <ColumnPicker
          meta={meta}
          selected={columns.map((field) => field.name)}
          onChange={setVisibleColumns}
        />
      </div>

      <FilterWorkbench meta={meta} workspace={workspace} />

      {isOverflowing && data?.items.length ? (
        <div className="table-scroll-hint is-visible">
          左右滑动查看完整字段
        </div>
      ) : null}

      {workspace.queryError && !hasData ? (
        <div className="table-card__error">
          <QueryErrorPanel message={workspace.queryError} onRetry={workspace.refresh} />
        </div>
      ) : (
        <div
          ref={tableWrapRef}
          className={`table-wrap${isLoading && hasData ? " is-refreshing" : ""}`}
        >
          {isLoading && hasData ? <span className="table-progress" /> : null}
          {showSkeleton ? (
            <TableSkeleton columns={Math.min(columns.length + 1, 9)} />
          ) : data && data.items.length > 0 ? (
            <table className="data-table" style={{ minWidth: tableMinWidth }}>
              <caption className="sr-only">{meta.title}数据列表</caption>
              <thead>
                <tr>
                  {columns.map((field, index) => {
                    const isSorted = effectiveSortField === field.name;
                    return (
                      <th
                        key={field.name}
                        scope="col"
                        style={{ width: colWidth(field) }}
                        className={index === 0 ? "is-first" : undefined}
                        aria-sort={
                          isSorted
                            ? effectiveSortDirection === "asc"
                              ? "ascending"
                              : "descending"
                            : "none"
                        }
                      >
                        <button
                          type="button"
                          className={`sort-button${isSorted ? " is-sorted" : ""}`}
                          onClick={() => workspace.changeSort(field.name)}
                          title={`按${field.label}排序`}
                        >
                          <span>{field.label}</span>
                          {isSorted ? (
                            effectiveSortDirection === "asc" ? (
                              <ArrowUp size={12} strokeWidth={2} />
                            ) : (
                              <ArrowDown size={12} strokeWidth={2} />
                            )
                          ) : (
                            <ChevronsUpDown
                              size={12}
                              strokeWidth={1.8}
                              className="sort-button__idle"
                            />
                          )}
                        </button>
                      </th>
                    );
                  })}
                  <th scope="col" className="action-column">
                    <span className="sr-only">操作</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((record) => (
                  <tr
                    key={record.record_id}
                    className="data-row"
                    onClick={() => onOpenRecord(record)}
                  >
                    {columns.map((field, index) => (
                      <td
                        key={field.name}
                        className={index === 0 ? "is-first" : undefined}
                      >
                        <CellValue field={field} value={record.values[field.name]} />
                      </td>
                    ))}
                    <td className="action-column">
                      <button
                        type="button"
                        className="row-action"
                        aria-label={`查看 ${getRecordTitle(meta, record)} 详情`}
                        onClick={(event) => {
                          event.stopPropagation();
                          onOpenRecord(record);
                        }}
                      >
                        <ArrowUpRight size={15} strokeWidth={1.8} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : data ? (
            <div className="empty-state">
              <span className="empty-state__icon">
                <Inbox size={26} strokeWidth={1.4} />
              </span>
              <h3>没有找到匹配的数据</h3>
              <p>尝试调整筛选条件或搜索关键词。</p>
              <button
                type="button"
                className="ghost-button"
                onClick={workspace.resetFilters}
              >
                清除全部筛选
              </button>
            </div>
          ) : null}
        </div>
      )}

      {data && data.items.length > 0 ? (
        <Pagination
          page={data.page}
          totalPages={data.total_pages}
          total={data.total}
          pageSize={data.page_size}
          onPageChange={workspace.setPage}
          onPageSizeChange={workspace.setPageSize}
        />
      ) : null}

    </section>
  );
}

function getRecordTitle(meta: ModuleMeta, record: RecordItem): string {
  const values = record.values;
  if (meta.module === "materials") {
    return String(values["应用名称"] || values["原料编号"] || values["账号"] || "记录");
  }
  return String(values["账号"] || values["公司名称"] || "记录");
}

interface CellValueProps {
  field: FieldMeta;
  value: unknown;
}

function CellValue({ field, value }: CellValueProps) {
  if (value === null || value === undefined || value === "") {
    return <span className="cell-empty">—</span>;
  }

  if (field.type === "datetime") {
    const text = formatSmartDate(value);
    return <span className="cell-date">{text || "—"}</span>;
  }

  if (field.name === "账号" || field.name === "原料编号") {
    return <span className="cell-mono">{displayValue(value)}</span>;
  }

  if (field.type === "user") {
    const tokens = valueTokens(value);
    if (!tokens.length) return <span className="cell-empty">—</span>;
    return (
      <span className="user-stack" title={tokens.join("、")}>
        {tokens.slice(0, 2).map((token) => (
          <span className="person" key={token}>
            <span className="person__avatar">{token.slice(0, 1)}</span>
            <span className="person__name">{token}</span>
          </span>
        ))}
        {tokens.length > 2 ? (
          <span className="person__more">+{tokens.length - 2}</span>
        ) : null}
      </span>
    );
  }

  if (field.type === "attachment") {
    const attachments = Array.isArray(value) ? value : [];
    const firstName = attachments.find(
      (item) => item && typeof item === "object" && "name" in item,
    ) as { name?: string } | undefined;
    return (
      <span className="attachment-cell">
        <Paperclip size={13} strokeWidth={1.7} />
        <span>{firstName?.name ?? "附件"}</span>
        {attachments.length > 1 ? (
          <span className="attachment-cell__count">+{attachments.length - 1}</span>
        ) : null}
      </span>
    );
  }

  if (field.type === "link") {
    return (
      <span className="link-cell">
        <Link2 size={13} strokeWidth={1.8} />
        已关联
      </span>
    );
  }

  if (isStatusField(field.name)) {
    const tokens = valueTokens(value);
    return (
      <span className="badge-cluster">
        {tokens.slice(0, 2).map((token) => (
          <Badge
            key={token}
            tone={toneForStatus(field.name, token)}
            dot={tokens.length === 1}
            subtle
          >
            {token.replace("✅", "")}
          </Badge>
        ))}
        {tokens.length > 2 ? (
          <span className="badge-cluster__more">+{tokens.length - 2}</span>
        ) : null}
      </span>
    );
  }

  if (field.name === "安全等级") {
    const label = displayValue(value);
    const tone = /高/.test(label) ? "high" : /中/.test(label) ? "medium" : "low";
    return (
      <span className="security-cell">
        <span className={`security-dot security-dot--${tone}`} />
        {label.replace(/[^\w\u4e00-\u9fa5]/g, "").trim() || label}
      </span>
    );
  }

  if (field.name.includes("月份")) {
    const label = displayValue(value);
    return <span className="month-cell">{monthLabel(label)}</span>;
  }

  const url = extractFirstUrl(value);
  if (url) {
    const host = safeHost(url);
    return (
      <a
        className="cell-link"
        href={url}
        target="_blank"
        rel="noreferrer"
        onClick={(event) => event.stopPropagation()}
        title={url}
      >
        {host}
        <ArrowUpRight size={12} strokeWidth={1.8} />
      </a>
    );
  }

  if (Array.isArray(value) && !valueTokens(value).length) {
    return <span className="cell-empty">—</span>;
  }

  const text = displayValue(value).replace(/\s+/g, " ").trim();
  if (!text) return <span className="cell-empty">—</span>;
  const truncated = text.length > 64 ? `${text.slice(0, 64)}…` : text;
  const emphasized = field.name === "应用名称" || field.name === "公司名称";
  return (
    <span
      className={`cell-text${emphasized ? " cell-text--strong" : ""}`}
      title={text}
    >
      {truncated}
    </span>
  );
}

function safeHost(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url.slice(0, 32);
  }
}

function formatSmartDate(value: unknown): string {
  const raw = String(value);
  const date = new Date(raw);
  if (Number.isNaN(date.getTime())) return formatDate(value);
  if (date.getHours() === 0 && date.getMinutes() === 0) return formatDate(value);
  return formatDateTime(value);
}

interface PaginationProps {
  page: number;
  totalPages: number;
  total: number;
  pageSize: number;
  onPageChange: (page: number) => void;
  onPageSizeChange: (pageSize: number) => void;
}

function Pagination({
  page,
  totalPages,
  total,
  pageSize,
  onPageChange,
  onPageSizeChange,
}: PaginationProps) {
  const rangeStart = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const rangeEnd = Math.min(page * pageSize, total);
  const pages = pageItems(page, totalPages);

  return (
    <div className="pagination">
      <div className="pagination__summary">
        <span>
          第 {rangeStart}–{rangeEnd} 条
        </span>
        <span className="pagination__dot">/</span>
        <span>共 {total} 条</span>
        <label className="page-size">
          <span>每页</span>
          <select
            value={pageSize}
            onChange={(event) => onPageSizeChange(Number(event.target.value))}
            aria-label="每页条数"
          >
            <option value={10}>10</option>
            <option value={20}>20</option>
            <option value={50}>50</option>
            <option value={100}>100</option>
          </select>
        </label>
      </div>

      <div className="pagination__controls">
        <button
          type="button"
          className="page-button"
          onClick={() => onPageChange(page - 1)}
          disabled={page <= 1}
          aria-label="上一页"
        >
          <ChevronLeft size={16} />
        </button>
        <div className="page-numbers">
          {pages.map((item, index) =>
            item === "ellipsis" ? (
              <span className="page-ellipsis" key={`ellipsis-${index}`}>
                …
              </span>
            ) : (
              <button
                type="button"
                key={item}
                className={`page-number${item === page ? " is-active" : ""}`}
                onClick={() => onPageChange(item)}
                aria-label={`第 ${item} 页`}
                aria-current={item === page ? "page" : undefined}
              >
                {item}
              </button>
            ),
          )}
        </div>
        <button
          type="button"
          className="page-button"
          onClick={() => onPageChange(page + 1)}
          disabled={page >= totalPages}
          aria-label="下一页"
        >
          <ChevronRight size={16} />
        </button>
      </div>
    </div>
  );
}

function pageItems(current: number, total: number): Array<number | "ellipsis"> {
  if (total <= 7) {
    return Array.from({ length: total }, (_, index) => index + 1);
  }
  const numbers = new Set<number>([1, total, current - 1, current, current + 1]);
  const sorted = [...numbers].filter((page) => page >= 1 && page <= total).sort((a, b) => a - b);
  const items: Array<number | "ellipsis"> = [];
  sorted.forEach((page, index) => {
    if (index > 0 && page - sorted[index - 1] > 1) {
      items.push("ellipsis");
    }
    items.push(page);
  });
  return items;
}
