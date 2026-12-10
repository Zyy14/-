import type { AppConfig } from "../config.js";
import type { BitableRecordFilter } from "../feishu/bitable.js";
import { listBitableRecords } from "../feishu/bitable.js";
import { getTenantAccessToken } from "../feishu/client.js";
import { parseBitableUrl, resolveFeishuBitableTarget } from "../feishu/parse-bitable-url.js";
import { bitableFieldsToRawRow } from "./field-mapping.js";
import {
  normalizeOneClickRow,
  type NormalizeRowDefaults,
} from "./normalize-row.js";
import {
  collectBitableGroups,
  getSyncGroupFromFields,
  resolveSyncGroupFieldName,
  toFeishuGroupFilterValue,
  type BitableGroupOption,
} from "./sync-group.js";
import type { OneClickInput } from "../validate-input.js";

export interface FeishuBitablePreviewRow {
  recordId: string;
  rowIndex: number;
  ok: boolean;
  input?: OneClickInput;
  error?: string;
  preview: Record<string, string>;
  formalDomains?: string;
  syncGroup?: string;
}

export interface PreviewFeishuBitableOptions {
  appToken?: string;
  tableId?: string;
  viewId?: string;
  bitableUrl?: string;
  groupFieldName?: string;
  /** 按分组筛选；传 filterValue（日期字段为毫秒时间戳字符串） */
  groupFilter?: string;
  /** 飞书 API 筛选 value，不传则根据 groupFilter 自动推断 */
  groupApiFilterValue?: string[];
  defaults?: NormalizeRowDefaults;
}

export interface FeishuBitablePreviewResult {
  rows: FeishuBitablePreviewRow[];
  groups: BitableGroupOption[];
  groupFieldName?: string;
  groupFilter?: string;
}

export function resolveBitableTarget(
  config: AppConfig,
  options: PreviewFeishuBitableOptions
): { appToken: string; tableId: string; viewId?: string } {
  if (!config.feishu) {
    throw new Error(
      "未配置飞书应用，请在 config/config.local.yaml 中设置 feishu.appId / feishu.appSecret"
    );
  }

  const fromUrl = options.bitableUrl
    ? parseBitableUrl(options.bitableUrl)
    : {};

  const resolved = resolveFeishuBitableTarget(config.feishu.bitable, {
    appToken: options.appToken || fromUrl.appToken,
    tableId: options.tableId || fromUrl.tableId,
    viewId: options.viewId || fromUrl.viewId,
  });

  const { appToken, tableId, viewId } = resolved;

  if (!appToken || !tableId) {
    throw new Error(
      "缺少多维表格 appToken 或 tableId，请在配置中填写 feishu.bitable.url，或粘贴完整表格 URL"
    );
  }

  return { appToken, tableId, viewId };
}

function buildGroupFilter(
  groupFieldName: string,
  groupFilter: string,
  apiFilterValue?: string[]
): BitableRecordFilter {
  return {
    conjunction: "and",
    conditions: [
      {
        field_name: groupFieldName,
        operator: "is",
        value: apiFilterValue ?? toFeishuGroupFilterValue(groupFilter),
      },
    ],
  };
}

async function fetchBitableRecordsForPreview(
  config: AppConfig,
  options: PreviewFeishuBitableOptions
) {
  const { appToken, tableId, viewId } = resolveBitableTarget(config, options);
  const accessToken = await getTenantAccessToken(
    config.feishu!.appId,
    config.feishu!.appSecret
  );

  const preferredGroupFieldName =
    options.groupFieldName || config.feishu?.bitable?.groupFieldName;
  const groupFilter = options.groupFilter?.trim();
  const useApiFilter = Boolean(preferredGroupFieldName && groupFilter);

  let records = await listBitableRecords(accessToken, {
    appToken,
    tableId,
    viewId,
    filter:
      useApiFilter && preferredGroupFieldName
        ? buildGroupFilter(
            preferredGroupFieldName,
            groupFilter!,
            options.groupApiFilterValue
          )
        : undefined,
  });

  const resolvedGroupFieldName = resolveSyncGroupFieldName(
    records.flatMap((record) => Object.keys(record.fields)),
    preferredGroupFieldName
  );

  if (groupFilter && resolvedGroupFieldName && !useApiFilter) {
    records = records.filter(
      (record) =>
        getSyncGroupFromFields(record.fields, resolvedGroupFieldName)
          .filterValue === groupFilter
    );
  }

  if (groupFilter && !resolvedGroupFieldName) {
    throw new Error(
      "已指定分组筛选，但未找到分组列。请在配置中设置 feishu.bitable.groupFieldName，或在表格中添加「分组 / 日期」列"
    );
  }

  return {
    records,
    resolvedGroupFieldName,
    groupFilter,
  };
}

export async function listFeishuBitableGroups(
  config: AppConfig,
  options: PreviewFeishuBitableOptions = {}
): Promise<{ groups: BitableGroupOption[]; groupFieldName?: string }> {
  const { records, resolvedGroupFieldName } =
    await fetchBitableRecordsForPreview(config, options);

  if (!resolvedGroupFieldName) {
    return { groups: [], groupFieldName: undefined };
  }

  return {
    groups: collectBitableGroups(records, resolvedGroupFieldName),
    groupFieldName: resolvedGroupFieldName,
  };
}

export async function previewFeishuBitable(
  config: AppConfig,
  options: PreviewFeishuBitableOptions = {}
): Promise<FeishuBitablePreviewResult> {
  const { records, resolvedGroupFieldName, groupFilter } =
    await fetchBitableRecordsForPreview(config, options);

  const groups = resolvedGroupFieldName
    ? collectBitableGroups(records, resolvedGroupFieldName)
    : [];

  const rows = records.map((record, index) => {
    const raw = bitableFieldsToRawRow(record.fields);
    const rowDefaults: NormalizeRowDefaults = {
      templateNormalGoodsRange: config.package.templateNormalGoodsRange,
      templateSubscriptionGoodsRange:
        config.package.templateSubscriptionGoodsRange,
      ...options.defaults,
    };
    const result = normalizeOneClickRow(raw, config, rowDefaults);
    const syncGroup = resolvedGroupFieldName
      ? getSyncGroupFromFields(record.fields, resolvedGroupFieldName).display
      : undefined;
    return {
      recordId: record.record_id,
      rowIndex: index + 1,
      ok: result.ok,
      input: result.input,
      error: result.error,
      preview: result.preview,
      formalDomains: result.formalDomains,
      syncGroup,
    };
  });

  return {
    rows,
    groups,
    groupFieldName: resolvedGroupFieldName,
    groupFilter: groupFilter || undefined,
  };
}
