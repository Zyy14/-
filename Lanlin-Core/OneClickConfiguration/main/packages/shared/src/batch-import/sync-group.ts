import { cellToString } from "./field-mapping.js";

/** 飞书表格中用于同步分组的列名别名 */
export const SYNC_GROUP_FIELD_ALIASES = new Set([
  "分组",
  "group",
  "Group",
  "日期",
  "date",
  "Date",
  "同步分组",
  "syncGroup",
]);

export interface BitableGroupOption {
  display: string;
  filterValue: string;
  /** 飞书 API filter 使用的 value 数组（日期字段为 ExactDate + 时间戳） */
  apiFilterValue: string[];
}

function normalizeColumnName(columnName: string): string {
  return columnName.trim().replace(/\s+/g, " ");
}

export function isSyncGroupColumn(columnName: string): boolean {
  const normalized = normalizeColumnName(columnName);
  return (
    SYNC_GROUP_FIELD_ALIASES.has(normalized) ||
    SYNC_GROUP_FIELD_ALIASES.has(columnName.trim())
  );
}

export function resolveSyncGroupFieldName(
  fieldNames: Iterable<string>,
  preferred?: string
): string | undefined {
  if (preferred?.trim()) {
    return preferred.trim();
  }

  for (const name of fieldNames) {
    if (isSyncGroupColumn(name)) {
      return name;
    }
  }
  return undefined;
}

/** 将分组筛选值转为飞书 filter.value 格式 */
export function toFeishuGroupFilterValue(filterValue: string): string[] {
  if (/^\d{12,}$/.test(filterValue)) {
    return ["ExactDate", filterValue];
  }
  return [filterValue];
}

/** 将 Bitable 单元格值规范为分组展示值与筛选值（日期字段保留毫秒时间戳） */
export function formatBitableGroupValue(value: unknown): BitableGroupOption {
  if (value == null || value === "") {
    return { display: "", filterValue: "", apiFilterValue: [] };
  }

  if (typeof value === "number" && Number.isFinite(value)) {
    const date = new Date(value);
    if (!Number.isNaN(date.getTime())) {
      const filterValue = String(value);
      return {
        display: date.toISOString().slice(0, 10),
        filterValue,
        apiFilterValue: toFeishuGroupFilterValue(filterValue),
      };
    }
  }

  const text = cellToString(value);
  return {
    display: text,
    filterValue: text,
    apiFilterValue: toFeishuGroupFilterValue(text),
  };
}

export function getSyncGroupFromFields(
  fields: Record<string, unknown>,
  groupFieldName?: string
): BitableGroupOption {
  if (!groupFieldName) {
    return { display: "", filterValue: "", apiFilterValue: [] };
  }
  return formatBitableGroupValue(fields[groupFieldName]);
}

export function collectBitableGroups(
  records: Array<{ fields: Record<string, unknown> }>,
  groupFieldName?: string
): BitableGroupOption[] {
  if (!groupFieldName) return [];

  const seen = new Map<string, BitableGroupOption>();
  for (const record of records) {
    const group = getSyncGroupFromFields(record.fields, groupFieldName);
    if (!group.display) continue;
    if (!seen.has(group.filterValue)) {
      seen.set(group.filterValue, group);
    }
  }

  return [...seen.values()].sort((a, b) =>
    a.display.localeCompare(b.display, "zh-CN")
  );
}
