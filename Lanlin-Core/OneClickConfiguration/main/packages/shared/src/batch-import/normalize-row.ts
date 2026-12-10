import type { AppConfig } from "../config.js";
import {
  resolveFormalDomainsFromRaw,
} from "../formal-domains.js";
import {
  normalizeSimpleCodeRangeSpec,
  normalizeTargetSubscriptionGoodsRange,
} from "../code-range.js";
import {
  buildNickname,
  buildPackageName,
  normalizeGgAccount,
  normalizeNicknameValue,
  normalizePackageName,
  resolveLimitStrategyRemark,
  validateOneClickInput,
  type OneClickInput,
} from "../validate-input.js";

export interface NormalizeRowDefaults {
  templateNormalGoodsRange?: string;
  templateSubscriptionGoodsRange?: string;
}

export interface NormalizeRowResult {
  ok: boolean;
  input?: OneClickInput;
  error?: string;
  preview: Record<string, string>;
  formalDomains?: string;
}

function pickString(raw: Record<string, unknown>, key: string): string {
  const v = raw[key];
  if (v === undefined || v === null) return "";
  return String(v).trim();
}

export function normalizeOneClickRow(
  raw: Record<string, unknown>,
  config: AppConfig,
  defaults?: NormalizeRowDefaults
): NormalizeRowResult {
  const rawGgAccount = pickString(raw, "ggAccount");
  const ggAccount = normalizeGgAccount(rawGgAccount);
  const appName = pickString(raw, "appName");
  const ggAppIndex = pickString(raw, "ggAppIndex");

  let packageName = pickString(raw, "packageName");
  if (!packageName && ggAccount && appName && ggAppIndex) {
    packageName = buildPackageName(ggAccount, ggAppIndex, appName);
  } else if (packageName && rawGgAccount) {
    packageName = normalizePackageName(rawGgAccount, packageName);
  }

  let nickname = pickString(raw, "nickname");
  if (!nickname && ggAccount && appName) {
    nickname = buildNickname(ggAccount, appName);
  } else if (nickname && rawGgAccount) {
    nickname = normalizeNicknameValue(rawGgAccount, nickname);
  }

  const limitStrategyRemark = resolveLimitStrategyRemark(
    rawGgAccount,
    ggAccount,
    pickString(raw, "limitStrategyRemark")
  );

  const resolved = resolveFormalDomainsFromRaw(raw, (key) => pickString(raw, key));
  const formalDomainsText =
    resolved?.ok === true
      ? resolved.text
      : resolved?.rawText ?? pickString(raw, "formalDomains");

  const previewBase: Record<string, string> = {
    pkgCode: pickString(raw, "pkgCode"),
    ggAccount,
    appName,
    packageName,
    nickname,
    limitStrategyRemark,
    formalDomains: formalDomainsText,
  };

  if (!nickname) {
    return {
      ok: false,
      error:
        "缺少投放表名：请填写「投放表名」列，或确保已填写 GG账号 与 app名称 以自动生成（格式：GG账号-app名称）",
      preview: previewBase,
      formalDomains: formalDomainsText,
    };
  }

  if (!packageName) {
    return {
      ok: false,
      error:
        "缺少应用名：请填写「应用名」列，或填写「账号下的第几个app」以自动生成（格式：GG账号-序号-app名称）",
      preview: previewBase,
      formalDomains: formalDomainsText,
    };
  }

  if (!resolved) {
    return {
      ok: false,
      error: "缺少域名信息，请在表格「域名信息」列填写说明头 + 4 行有效域名（顺序 app/h5/im/log）",
      preview: previewBase,
    };
  }

  if (!resolved.ok) {
    return {
      ok: false,
      error: resolved.error,
      preview: previewBase,
      formalDomains: resolved.rawText,
    };
  }

  const appDomain = resolved.set.app;
  const logDomain = resolved.set.log;

  let targetNormalGoodsRange = "";
  let targetSubscriptionGoodsRange = "";
  try {
    targetNormalGoodsRange = normalizeSimpleCodeRangeSpec(
      pickString(raw, "targetNormalGoodsRange")
    );
    targetSubscriptionGoodsRange = normalizeTargetSubscriptionGoodsRange(
      pickString(raw, "targetSubscriptionGoodsRange")
    );
  } catch (err) {
    return {
      ok: false,
      error: err instanceof Error ? err.message : String(err),
      preview: previewBase,
      formalDomains: formalDomainsText,
    };
  }

  const input: OneClickInput = {
    pkgCode: pickString(raw, "pkgCode"),
    templatePkgCode:
      pickString(raw, "templatePkgCode") || config.package.templatePkgCode,
    ggAccount,
    appName,
    packageName,
    nickname,
    appDomain,
    logDomain,
    version: pickString(raw, "version"),
    strategyNameContains: pickString(raw, "strategyNameContains"),
    templateNormalGoodsRange:
      pickString(raw, "templateNormalGoodsRange") ||
      defaults?.templateNormalGoodsRange ||
      config.package.templateNormalGoodsRange,
    templateSubscriptionGoodsRange:
      pickString(raw, "templateSubscriptionGoodsRange") ||
      defaults?.templateSubscriptionGoodsRange ||
      config.package.templateSubscriptionGoodsRange,
    targetNormalGoodsRange,
    targetSubscriptionGoodsRange,
    limitStrategyRemark,
  };

  if (ggAppIndex) input.ggAppIndex = ggAppIndex;

  const fbId = pickString(raw, "fbId");
  const fbToken = pickString(raw, "fbToken");
  if (fbId) input.fbId = fbId;
  if (fbToken) input.fbToken = fbToken;

  const preview: Record<string, string> = {
    ...previewBase,
    appDomain,
    logDomain,
    targetNormalGoodsRange,
    targetSubscriptionGoodsRange,
  };

  if (
    input.strategyNameContains &&
    !config.package.strategyNameContains.includes(input.strategyNameContains)
  ) {
    return {
      ok: false,
      error: `包一键策略匹配「${input.strategyNameContains}」不在配置选项内: ${config.package.strategyNameContains.join(", ")}`,
      preview,
      formalDomains: formalDomainsText,
    };
  }

  try {
    validateOneClickInput(input);
    return {
      ok: true,
      input,
      preview,
      formalDomains: formalDomainsText,
    };
  } catch (err) {
    return {
      ok: false,
      error: err instanceof Error ? err.message : String(err),
      preview,
      formalDomains: formalDomainsText,
    };
  }
}
