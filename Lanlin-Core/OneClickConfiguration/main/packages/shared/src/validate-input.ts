import { parseDomain } from "./domain.js";
import { getOneClickFieldLabel } from "./batch-import/field-mapping.js";
import {
  mapCodeRanges,
  normalizeSimpleCodeRangeSpec,
  parseSimpleCodeRange,
  parseTemplateCodeRange,
} from "./code-range.js";

export interface OneClickInput {
  pkgCode: string;
  templatePkgCode: string;
  ggAccount: string;
  appName: string;
  packageName: string;
  nickname: string;
  appDomain: string;
  logDomain: string;
  version: string;
  strategyNameContains: string;
  templateNormalGoodsRange: string;
  templateSubscriptionGoodsRange: string;
  targetNormalGoodsRange: string;
  targetSubscriptionGoodsRange: string;
  limitStrategyRemark: string;
  /** 填写「账号下的第几个app」时用于自动生成应用名 */
  ggAppIndex?: string;
  fbId?: string;
  fbToken?: string;
}

/** GG账号：去除其中的「-」等连字符，如 GG-49 → GG49 */
export function normalizeGgAccount(ggAccount: string): string {
  return ggAccount.trim().replace(/[\u2010-\u2015\u2212-]/g, "");
}

function replaceGgPrefix(
  value: string,
  rawGg: string,
  normalizedGg: string
): string {
  const trimmed = value.trim();
  const raw = rawGg.trim();
  if (!raw || raw === normalizedGg) return trimmed;
  if (trimmed.startsWith(`${normalizedGg}-`) || trimmed === normalizedGg) {
    return trimmed;
  }
  const rawPrefix = `${raw}-`;
  if (trimmed.startsWith(rawPrefix)) {
    return `${normalizedGg}-${trimmed.slice(rawPrefix.length)}`;
  }
  if (trimmed === raw) return normalizedGg;
  return trimmed;
}

/** 应用名：{GG账号}-{账号下的第几个app}-{app名称} */
export function buildPackageName(
  ggAccount: string,
  appIndex: string | number,
  appName: string
): string {
  return `${normalizeGgAccount(ggAccount)}-${String(appIndex).trim()}-${appName.trim()}`;
}

/** 规范化已填写的应用名（将前缀中的 GG账号 统一为无连字符形式） */
export function normalizePackageName(
  rawGgAccount: string,
  packageName: string
): string {
  const normalizedGg = normalizeGgAccount(rawGgAccount);
  return replaceGgPrefix(packageName, rawGgAccount, normalizedGg);
}

/** 投放表名：{GG账号}-{app名称} */
export function buildNickname(ggAccount: string, appName: string): string {
  return `${normalizeGgAccount(ggAccount)}-${appName.trim()}`;
}

/** 规范化已填写的投放表名（将前缀中的 GG账号 统一为无连字符形式） */
export function normalizeNicknameValue(
  rawGgAccount: string,
  nickname: string
): string {
  const normalizedGg = normalizeGgAccount(rawGgAccount);
  return replaceGgPrefix(nickname, rawGgAccount, normalizedGg);
}

/** 包限制策略备注：未填或与原始 GG账号 相同时，使用规范化后的 GG账号 */
export function resolveLimitStrategyRemark(
  rawGgAccount: string,
  normalizedGgAccount: string,
  limitStrategyRemark: string
): string {
  const remark = limitStrategyRemark.trim();
  if (!remark) return normalizedGgAccount;
  if (remark === rawGgAccount.trim()) return normalizedGgAccount;
  return remark;
}

export function validateOneClickInput(input: OneClickInput): void {
  const required: (keyof OneClickInput)[] = [
    "pkgCode",
    "templatePkgCode",
    "ggAccount",
    "appName",
    "packageName",
    "nickname",
    "appDomain",
    "logDomain",
    "version",
    "strategyNameContains",
    "templateNormalGoodsRange",
    "templateSubscriptionGoodsRange",
    "targetNormalGoodsRange",
    "targetSubscriptionGoodsRange",
  ];
  for (const key of required) {
    const v = input[key];
    if (v === undefined || String(v).trim() === "") {
      throw new Error(`缺少必填项：${getOneClickFieldLabel(key)}`);
    }
  }

  parseDomain(input.appDomain);
  parseDomain(input.logDomain);

  input.targetNormalGoodsRange = normalizeSimpleCodeRangeSpec(
    input.targetNormalGoodsRange
  );
  input.targetSubscriptionGoodsRange = normalizeSimpleCodeRangeSpec(
    input.targetSubscriptionGoodsRange
  );

  const tplNormal = parseTemplateCodeRange(input.templateNormalGoodsRange);
  const tplSub = parseTemplateCodeRange(input.templateSubscriptionGoodsRange);
  const tgtNormal = parseSimpleCodeRange(input.targetNormalGoodsRange);
  const tgtSub = parseSimpleCodeRange(input.targetSubscriptionGoodsRange);

  mapCodeRanges(tplNormal.range, tgtNormal);
  mapCodeRanges(tplSub.range, tgtSub);

  const rawGgAccount = input.ggAccount;
  input.ggAccount = normalizeGgAccount(rawGgAccount);
  input.packageName = normalizePackageName(rawGgAccount, input.packageName);
  input.nickname = normalizeNicknameValue(rawGgAccount, input.nickname);
  input.limitStrategyRemark = resolveLimitStrategyRemark(
    rawGgAccount,
    input.ggAccount,
    input.limitStrategyRemark ?? ""
  );
}
