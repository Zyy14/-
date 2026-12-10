import type { FieldMeta, FilterCondition, FilterOperator } from "../types";

const dateFormatter = new Intl.DateTimeFormat("zh-CN", {
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  timeZone: "Asia/Shanghai",
});

const dateTimeFormatter = new Intl.DateTimeFormat("zh-CN", {
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
  timeZone: "Asia/Shanghai",
});

export function formatDate(value: unknown): string {
  if (value === null || value === undefined || value === "") return "";
  const date = new Date(String(value));
  if (Number.isNaN(date.getTime())) return String(value);
  return dateFormatter.format(date).replaceAll("/", ".");
}

export function formatDateTime(value: unknown): string {
  if (value === null || value === undefined || value === "") return "";
  const date = new Date(String(value));
  if (Number.isNaN(date.getTime())) return String(value);
  return dateTimeFormatter.format(date).replaceAll("/", ".");
}

export function formatSyncTime(value?: string | null): string {
  if (!value) return "尚未同步";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const now = new Date();
  const isToday =
    now.getFullYear() === date.getFullYear() &&
    now.getMonth() === date.getMonth() &&
    now.getDate() === date.getDate();
  if (isToday) {
    return `今天 ${String(date.getHours()).padStart(2, "0")}:${String(
      date.getMinutes(),
    ).padStart(2, "0")}`;
  }
  return `${String(date.getMonth() + 1).padStart(2, "0")}月${String(
    date.getDate(),
  ).padStart(2, "0")}日 ${String(date.getHours()).padStart(2, "0")}:${String(
    date.getMinutes(),
  ).padStart(2, "0")}`;
}

export function cleanLabel(value: string): string {
  return value
    .replace(/[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\uFE0F\u200D]/gu, "")
    .trim();
}

export function isRecordArray(value: unknown): value is Record<string, unknown>[] {
  return (
    Array.isArray(value) &&
    value.length > 0 &&
    value.every((item) => typeof item === "object" && item !== null)
  );
}

export function valueTokens(value: unknown): string[] {
  if (value === null || value === undefined) return [];
  if (Array.isArray(value)) {
    return value
      .flatMap((item) => {
        if (item && typeof item === "object") {
          const record = item as Record<string, unknown>;
          const token = record.name ?? record.text ?? record.title ?? record.id;
          return token ? [cleanLabel(String(token))] : [];
        }
        return item ? [cleanLabel(String(item))] : [];
      })
      .filter(Boolean);
  }
  if (typeof value === "object") {
    const record = value as Record<string, unknown>;
    const token = record.name ?? record.text ?? record.id;
    return token ? [cleanLabel(String(token))] : [];
  }
  return String(value)
    .split(",")
    .map((part) => cleanLabel(part))
    .filter(Boolean);
}

export function displayValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "";
  if (typeof value === "boolean") return value ? "是" : "否";
  if (Array.isArray(value)) {
    return valueTokens(value).join(" / ");
  }
  if (typeof value === "object") {
    return valueTokens(value).join(" / ");
  }
  return String(value).trim();
}

export function isUrl(value: unknown): value is string {
  return typeof value === "string" && /^https?:\/\//i.test(value.trim());
}

export function extractFirstUrl(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const markdownMatch = value.match(/\((https?:\/\/[^)\s]+)\)/);
  if (markdownMatch?.[1]) return markdownMatch[1];
  const rawMatch = value.match(/https?:\/\/[^\s]+/);
  return rawMatch?.[0] ?? null;
}

export function isLongTextField(field: FieldMeta): boolean {
  return (
    field.filter_type === "text" &&
    /简介|备注|说明|地址|文档|结果|协议|隐私/.test(field.name)
  );
}

export const operatorLabels: Record<FilterOperator, string> = {
  is_any: "包含任一",
  is_none: "不包含",
  contains: "文本包含",
  not_contains: "文本不含",
  is_empty: "为空",
  is_not_empty: "不为空",
  before: "早于",
  after: "晚于",
};

export function summarizeCondition(
  condition: FilterCondition,
  field?: FieldMeta,
): string {
  const label = field?.label ?? condition.field;
  const operator = operatorLabels[condition.operator];
  if (condition.operator === "is_empty" || condition.operator === "is_not_empty") {
    return `${label} ${operator}`;
  }
  const values = condition.values
    .map((value) => cleanLabel(String(value)))
    .filter(Boolean);
  const summary =
    values.length > 2
      ? `${values.slice(0, 2).join("、")} 等 ${values.length} 项`
      : values.join("、");
  return `${label} ${operator}${summary ? ` ${summary}` : ""}`;
}

export function monthLabel(value: string): string {
  const match = /^(\d{2})年(\d{1,2})月$/.exec(value);
  if (!match) return value;
  return `20${match[1]} 年 ${match[2]} 月`;
}
