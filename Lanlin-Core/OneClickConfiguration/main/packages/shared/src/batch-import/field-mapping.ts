/** Bitable 列名 / 英文别名 -> 原始行字段 key */
export const ONE_CLICK_FIELD_ALIASES: Record<string, string> = {
  包名: "pkgCode",
  pkgCode: "pkgCode",
  模板包名: "templatePkgCode",
  templatePkgCode: "templatePkgCode",
  GG账号: "ggAccount",
  ggAccount: "ggAccount",
  app名称: "appName",
  appName: "appName",
  账号下的第几个app: "ggAppIndex",
  账号下第几个app: "ggAppIndex",
  ggAppIndex: "ggAppIndex",
  appIndex: "ggAppIndex",
  域名信息: "formalDomains",
  正式域名: "formalDomains",
  正式域名列表: "formalDomains",
  formalDomains: "formalDomains",
  版本号: "version",
  version: "version",
  包一键策略匹配: "strategyNameContains",
  包一键配置策略: "strategyNameContains",
  strategyNameContains: "strategyNameContains",
  商品Code: "targetNormalGoodsRange",
  商品code: "targetNormalGoodsRange",
  配置普通商品code区间: "targetNormalGoodsRange",
  targetNormalGoodsRange: "targetNormalGoodsRange",
  订阅Code: "targetSubscriptionGoodsRange",
  订阅code: "targetSubscriptionGoodsRange",
  配置订阅商品code区间: "targetSubscriptionGoodsRange",
  targetSubscriptionGoodsRange: "targetSubscriptionGoodsRange",
  // —— 可选项编组（飞书表头） ——
  投放表名: "nickname",
  nickname: "nickname",
  应用名: "packageName",
  packageName: "packageName",
  模板普通商品code区间: "templateNormalGoodsRange",
  "模板普通商品 code 区间": "templateNormalGoodsRange",
  templateNormalGoodsRange: "templateNormalGoodsRange",
  模板订阅商品code区间: "templateSubscriptionGoodsRange",
  "模板订阅商品 code 区间": "templateSubscriptionGoodsRange",
  templateSubscriptionGoodsRange: "templateSubscriptionGoodsRange",
  "FBId / FBtoken": "fbIdToken",
  "FBId/FBtoken": "fbIdToken",
  "FBId / FBToken": "fbIdToken",
  "FBId / FB token": "fbIdToken",
  FBId: "fbId",
  fbId: "fbId",
  FBtoken: "fbToken",
  FBToken: "fbToken",
  fbToken: "fbToken",
  包限制策略备注: "limitStrategyRemark",
  limitStrategyRemark: "limitStrategyRemark",
};

/** 内部字段 key -> 飞书表格列名（用于错误提示） */
export const ONE_CLICK_FIELD_LABELS: Record<string, string> = {
  pkgCode: "包名",
  templatePkgCode: "模板包名",
  ggAccount: "GG账号",
  appName: "app名称",
  packageName: "应用名",
  nickname: "投放表名",
  appDomain: "域名信息（app）",
  logDomain: "域名信息（log）",
  version: "版本号",
  strategyNameContains: "包一键策略匹配",
  templateNormalGoodsRange: "模板普通商品code区间",
  templateSubscriptionGoodsRange: "模板订阅商品code区间",
  targetNormalGoodsRange: "商品Code",
  targetSubscriptionGoodsRange: "订阅Code",
  limitStrategyRemark: "包限制策略备注",
  ggAppIndex: "账号下的第几个app",
  fbId: "FBId",
  fbToken: "FBtoken",
};

export function getOneClickFieldLabel(key: string): string {
  return ONE_CLICK_FIELD_LABELS[key] ?? key;
}

/** 飞书「可选项」编组下的列（均为可选，未填时由 normalize-row 补全） */
export const FEISHU_OPTIONAL_FIELD_KEYS = [
  "nickname",
  "packageName",
  "templateNormalGoodsRange",
  "templateSubscriptionGoodsRange",
  "fbId",
  "fbToken",
  "limitStrategyRemark",
] as const;

function normalizeColumnName(columnName: string): string {
  return columnName.trim().replace(/\s+/g, " ");
}

/** 解包飞书 search API 返回的 { type, value } 字段结构 */
export function unwrapBitableFieldValue(value: unknown): unknown {
  if (value == null || typeof value !== "object" || Array.isArray(value)) {
    return value;
  }

  const obj = value as Record<string, unknown>;
  if (typeof obj.type === "number" && "value" in obj) {
    return obj.value;
  }

  return value;
}

export function resolveFieldAlias(columnName: string): string | undefined {
  const normalized = normalizeColumnName(columnName);
  return (
    ONE_CLICK_FIELD_ALIASES[normalized] ??
    ONE_CLICK_FIELD_ALIASES[columnName.trim()]
  );
}

/** 解析「FBId / FBtoken」合并列：支持 `/`、换行、逗号分隔 */
export function parseFbIdTokenField(
  value: unknown
): { fbId?: string; fbToken?: string } {
  const text = cellToString(value);
  if (!text) return {};

  const parts = text
    .split(/\s*\/\s*|[\n,，;；]+/)
    .map((s) => s.trim())
    .filter(Boolean);

  if (parts.length >= 2) {
    return { fbId: parts[0], fbToken: parts[1] };
  }
  if (parts.length === 1) {
    return { fbId: parts[0] };
  }
  return {};
}

export function bitableFieldsToRawRow(
  fields: Record<string, unknown>
): Record<string, unknown> {
  const row: Record<string, unknown> = {};

  for (const [columnName, value] of Object.entries(fields)) {
    const key = resolveFieldAlias(columnName);
    if (!key) continue;

    const normalizedValue = unwrapBitableFieldValue(value);

    if (
      (key === "formalDomains" || key === "targetSubscriptionGoodsRange") &&
      Array.isArray(normalizedValue)
    ) {
      row[key] = normalizedValue
        .map((item) => cellToString(item))
        .filter(Boolean)
        .join("\n");
      continue;
    }

    if (key === "fbIdToken") {
      const { fbId, fbToken } = parseFbIdTokenField(normalizedValue);
      if (fbId && !row.fbId) row.fbId = fbId;
      if (fbToken && !row.fbToken) row.fbToken = fbToken;
      continue;
    }

    if (key === "fbId" || key === "fbToken") {
      const text = cellToString(normalizedValue);
      if (text) row[key] = text;
      continue;
    }

    row[key] = cellToString(normalizedValue);
  }

  return row;
}

/** 将 Bitable 单元格值规范为字符串 */
export function cellToString(value: unknown): string {
  if (value == null) return "";
  if (typeof value === "string") return value.trim();
  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  if (Array.isArray(value)) {
    return value
      .map((item) => cellToString(item))
      .filter(Boolean)
      .join(", ");
  }
  if (typeof value === "object") {
    const obj = value as Record<string, unknown>;
    const unwrapped = unwrapBitableFieldValue(value);
    if (unwrapped !== value) {
      return cellToString(unwrapped);
    }
    if (typeof obj.text === "string") return obj.text.trim();
    if (typeof obj.link === "string") {
      return obj.link.trim().replace(/^https?:\/\//, "").split("/")[0];
    }
    if (typeof obj.name === "string") return obj.name.trim();
    if (Array.isArray(obj.users)) {
      return obj.users
        .map((u) => cellToString(u))
        .filter(Boolean)
        .join(", ");
    }
  }
  return String(value).trim();
}
