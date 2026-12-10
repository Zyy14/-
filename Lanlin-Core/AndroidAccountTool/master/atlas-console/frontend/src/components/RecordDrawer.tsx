import {
  ArrowUpRight,
  Check,
  Copy,
  FileText,
  Link2,
  X,
} from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import {
  displayValue,
  extractFirstUrl,
  formatDate,
  formatDateTime,
  isLongTextField,
  valueTokens,
} from "../lib/format";
import type { FieldMeta, ModuleMeta, RecordItem } from "../types";
import { Badge, type BadgeTone } from "./Badge";
import { SidePanel } from "./SidePanel";

interface RecordDrawerProps {
  meta: ModuleMeta;
  record: RecordItem;
  onClose: () => void;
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

function statusTone(value: string): BadgeTone {
  const label = value.replace("✅", "").trim();
  if (/失败|被拒|拒绝|异常/.test(label)) return "danger";
  if (/完成注册|过审|已部署|完成养号|已Android化/.test(label)) return "success";
  if (/下架|停用|暂停/.test(label)) return "dark";
  if (/完成/.test(label)) return "success";
  if (/进行中|已提审|待提审|验证中|开发完成/.test(label)) return "info";
  if (/待|准备|配置/.test(label)) return "warning";
  return "neutral";
}

function recordTitle(meta: ModuleMeta, record: RecordItem): string {
  const values = record.values;
  if (meta.module === "materials") {
    return String(
      values["应用名称"] || values["原料编号"] || values["账号"] || "未命名原料",
    );
  }
  return String(values["账号"] || values["公司名称"] || "未命名账号");
}

function recordKicker(meta: ModuleMeta, record: RecordItem): string {
  if (meta.module === "materials") {
    const parts = [
      record.values["原料编号"],
      record.values["账号"],
      record.values["包名"],
    ]
      .map((value) => displayValue(value))
      .filter(Boolean);
    return parts.join(" · ");
  }
  const parts = [
    record.values["公司名称"],
    record.values["Google邮箱"],
    record.values["用户信息"],
  ]
    .map((value) => displayValue(value))
    .filter(Boolean);
  return parts.join(" · ");
}

function statusValuesFor(meta: ModuleMeta, record: RecordItem): string[] {
  const materialStatusField = meta.fixed_filters.find((filter) =>
    ["审核状态", "审核状态2"].includes(filter.field),
  )?.field;
  const field =
    meta.module === "materials"
      ? materialStatusField ?? "审核状态"
      : "当前进度";
  return valueTokens(record.values[field]).map((value) => value.replace("✅", ""));
}

export function RecordDrawer({ meta, record, onClose }: RecordDrawerProps) {
  const [showEmpty, setShowEmpty] = useState(false);
  const [copied, setCopied] = useState(false);

  const groups = useMemo(() => {
    return meta.field_groups
      .map((group) => ({
        name: group,
        fields: meta.fields.filter((field) => field.group === group),
      }))
      .filter((group) => group.fields.length > 0);
  }, [meta.field_groups, meta.fields]);

  const emptyFields = meta.fields.filter((field) =>
    isEmptyValue(record.values[field.name]),
  );
  const statuses = statusValuesFor(meta, record);
  const feishuUrl = `${meta.source_url}&record=${encodeURIComponent(record.record_id)}`;

  const copyId = async () => {
    try {
      await navigator.clipboard.writeText(record.record_id);
      setCopied(true);
      toast.success("记录 ID 已复制");
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      toast.error("无法访问剪贴板");
    }
  };

  return (
    <SidePanel onClose={onClose} labelledBy="record-drawer-title" width="wide">
      <header className="record-drawer__top">
        <span className="eyebrow eyebrow--small">
          <span className="eyebrow__line" />
          RECORD / {meta.subtitle}
        </span>
        <button
          type="button"
          className="icon-button drawer-close"
          onClick={onClose}
          aria-label="关闭记录详情"
          autoFocus
        >
          <X size={19} />
        </button>
      </header>

      <div className="record-hero">
        <div className="record-hero__badges">
          {statuses.length ? (
            statuses.map((status) => (
              <Badge key={status} tone={statusTone(status)} dot>
                {status}
              </Badge>
            ))
          ) : (
            <Badge tone="neutral">状态未填写</Badge>
          )}
        </div>
        <h2 id="record-drawer-title">{recordTitle(meta, record)}</h2>
        <p className="record-hero__kicker">{recordKicker(meta, record) || "—"}</p>
        <div className="record-hero__actions">
          <a
            className="ghost-button"
            href={feishuUrl}
            target="_blank"
            rel="noreferrer"
          >
            在飞书中打开
            <ArrowUpRight size={14} strokeWidth={1.8} />
          </a>
          <button type="button" className="ghost-button" onClick={copyId}>
            {copied ? (
              <Check size={14} strokeWidth={2} />
            ) : (
              <Copy size={14} strokeWidth={1.8} />
            )}
            {record.record_id}
          </button>
        </div>
      </div>

      <div className="record-drawer__toolbar">
        <span>
          共 <strong>{meta.fields.length}</strong> 个字段
        </span>
        <button
          type="button"
          className="text-button"
          onClick={() => setShowEmpty((previous) => !previous)}
        >
          {showEmpty ? "隐藏" : "显示"} {emptyFields.length} 个空字段
        </button>
      </div>

      <div className="drawer-body record-drawer__body">
        {groups.map((group) => {
          const fields = group.fields.filter(
            (field) => showEmpty || !isEmptyValue(record.values[field.name]),
          );
          if (!fields.length) return null;
          return (
            <section className="record-group" key={group.name}>
              <div className="record-group__head">
                <span>{group.name}</span>
                <span className="record-group__line" />
                <span>{fields.length}</span>
              </div>
              <div className="record-fields">
                {fields.map((field) => (
                  <RecordField
                    key={field.name}
                    field={field}
                    value={record.values[field.name]}
                  />
                ))}
              </div>
            </section>
          );
        })}
      </div>
    </SidePanel>
  );
}

function RecordField({ field, value }: { field: FieldMeta; value: unknown }) {
  const empty = isEmptyValue(value);
  return (
    <div className={`record-field${empty ? " is-empty" : ""}`}>
      <div className="record-field__label">
        <span>{field.label}</span>
        {field.type === "attachment" ? (
          <FileText size={12} strokeWidth={1.7} />
        ) : null}
      </div>
      <div className="record-field__value">
        <FieldValue field={field} value={value} />
      </div>
    </div>
  );
}

function FieldValue({ field, value }: { field: FieldMeta; value: unknown }) {
  if (isEmptyValue(value)) return <span className="cell-empty">未填写</span>;

  if (field.type === "datetime") {
    const raw = String(value);
    const date = new Date(raw);
    if (!Number.isNaN(date.getTime()) && date.getHours() === 0 && date.getMinutes() === 0) {
      return <span>{formatDate(value)}</span>;
    }
    return <span>{formatDateTime(value)}</span>;
  }

  if (field.name === "安全等级") {
    const label =
      displayValue(value).replace(/[^\w\u4e00-\u9fa5]/g, "").trim() ||
      displayValue(value);
    const tone = /高/.test(label) ? "high" : /中/.test(label) ? "medium" : "low";
    return (
      <span className="security-cell">
        <span className={`security-dot security-dot--${tone}`} />
        {label}
      </span>
    );
  }

  if (STATUS_FIELDS.has(field.name)) {
    const tokens = valueTokens(value);
    return (
      <span className="badge-cluster">
        {tokens.map((token) => (
          <Badge key={token} tone={statusTone(token)} dot subtle={false}>
            {token.replace("✅", "")}
          </Badge>
        ))}
      </span>
    );
  }

  if (field.type === "user") {
    const tokens = valueTokens(value);
    return (
      <span className="person-list">
        {tokens.map((token) => (
          <span className="person" key={token}>
            <span className="person__avatar">{token.slice(0, 1)}</span>
            <span className="person__name">{token}</span>
          </span>
        ))}
      </span>
    );
  }

  if (field.type === "attachment") {
    const attachments = Array.isArray(value) ? value : [];
    return (
      <div className="attachment-list">
        {attachments.map((item, index) => {
          const file = item as { name?: string; size?: number };
          return (
            <span className="attachment-file" key={`${file.name}-${index}`}>
              <FileText size={14} strokeWidth={1.7} />
              <span>{file.name ?? "附件"}</span>
              {typeof file.size === "number" ? (
                <span className="attachment-file__size">
                  {formatFileSize(file.size)}
                </span>
              ) : null}
            </span>
          );
        })}
      </div>
    );
  }

  if (field.type === "link") {
    return (
      <span className="link-cell">
        <Link2 size={14} strokeWidth={1.8} />
        已关联
      </span>
    );
  }

  if (isLongTextField(field) || (typeof value === "string" && value.length > 160)) {
    return <div className="long-value">{displayValue(value)}</div>;
  }

  const text = displayValue(value);
  const url = extractFirstUrl(value);
  if (url) {
    const markdownMatch = typeof value === "string" ? value.match(/^\[([^\]]+)\]/) : null;
    return (
      <a className="record-link" href={url} target="_blank" rel="noreferrer">
        <span>{markdownMatch?.[1] ?? url}</span>
        <ArrowUpRight size={13} strokeWidth={1.8} />
      </a>
    );
  }

  if (Array.isArray(value)) {
    const tokens = valueTokens(value);
    return (
      <span className="tag-list">
        {tokens.map((token) => (
          <span className="quiet-tag" key={token}>
            {token}
          </span>
        ))}
      </span>
    );
  }

  return <span className="plain-value">{text}</span>;
}

function isEmptyValue(value: unknown): boolean {
  if (value === null || value === undefined || value === "") return true;
  if (Array.isArray(value)) return value.length === 0;
  if (typeof value === "string") return value.trim().length === 0;
  return false;
}

function formatFileSize(size: number): string {
  if (!Number.isFinite(size)) return "";
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(0)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}
