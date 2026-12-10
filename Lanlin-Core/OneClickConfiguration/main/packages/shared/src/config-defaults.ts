/** 配置文件缺失或未配好时的代码兜底（与 config.ts Zod default 保持一致） */
export const FALLBACK_PRICES = {
  defaultPromotionPrice: 1.99,
  activityProductPrice: 9.99,
  triggerProductPrice: 11.99,
} as const;

export const FALLBACK_PACKAGE = {
  agentNames: ["Blue"],
  agentNamesPrefix: "Blue",
  attributionSdk: "AJ",
  appExtDataShowInvite: "0",
  defaultStrategyNameContains: "激进策略",
  longTermGiftTeamLabel: "蓝麟安卓",
  longTermGiftTitle: "Special Offer",
} as const;

export function resolvePrices(prices?: {
  defaultPromotionPrice?: number;
  activityProductPrice?: number;
  triggerProductPrice?: number;
}) {
  return {
    defaultPromotionPrice:
      prices?.defaultPromotionPrice ?? FALLBACK_PRICES.defaultPromotionPrice,
    activityProductPrice:
      prices?.activityProductPrice ?? FALLBACK_PRICES.activityProductPrice,
    triggerProductPrice:
      prices?.triggerProductPrice ?? FALLBACK_PRICES.triggerProductPrice,
  };
}

export function resolveDefaultStrategyName(
  strategyOptions: string[],
  configuredDefault?: string
): string {
  const preferred =
    configuredDefault ?? FALLBACK_PACKAGE.defaultStrategyNameContains;
  if (strategyOptions.includes(preferred)) return preferred;
  return strategyOptions[0] ?? preferred;
}
