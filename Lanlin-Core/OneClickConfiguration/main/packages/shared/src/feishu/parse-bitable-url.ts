export interface ParsedBitableUrl {
  appToken?: string;
  tableId?: string;
  viewId?: string;
}

export interface FeishuBitableConfigInput {
  url?: string;
  appToken?: string;
  tableId?: string;
  viewId?: string;
}

export interface ResolvedFeishuBitableTarget {
  appToken?: string;
  tableId?: string;
  viewId?: string;
}

/** 从飞书多维表格 URL 解析 app_token / table_id / view_id */
export function parseBitableUrl(input: string): ParsedBitableUrl {
  const trimmed = input.trim();
  if (!trimmed) return {};

  try {
    const url = new URL(trimmed);
    const pathMatch = url.pathname.match(/\/(?:base|wiki)\/([A-Za-z0-9]+)/);
    return {
      appToken: pathMatch?.[1] ?? url.searchParams.get("app") ?? undefined,
      tableId: url.searchParams.get("table") ?? undefined,
      viewId: url.searchParams.get("view") ?? undefined,
    };
  } catch {
    return {};
  }
}

/** 合并配置与请求参数中的多维表格 URL / ID */
export function resolveFeishuBitableTarget(
  configBitable?: FeishuBitableConfigInput,
  overrides?: FeishuBitableConfigInput & { bitableUrl?: string }
): ResolvedFeishuBitableTarget {
  const fromOverrideUrl = overrides?.bitableUrl
    ? parseBitableUrl(overrides.bitableUrl)
    : {};
  const fromConfigUrl = configBitable?.url
    ? parseBitableUrl(configBitable.url)
    : {};

  return {
    appToken:
      overrides?.appToken ||
      fromOverrideUrl.appToken ||
      configBitable?.appToken ||
      fromConfigUrl.appToken,
    tableId:
      overrides?.tableId ||
      fromOverrideUrl.tableId ||
      configBitable?.tableId ||
      fromConfigUrl.tableId,
    viewId:
      overrides?.viewId ||
      fromOverrideUrl.viewId ||
      configBitable?.viewId ||
      fromConfigUrl.viewId,
  };
}
