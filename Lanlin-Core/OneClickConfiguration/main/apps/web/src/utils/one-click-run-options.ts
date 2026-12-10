import type { OneClickBatchRunOptions } from "../api";

export const DEFAULT_ONE_CLICK_RUN_OPTIONS: OneClickBatchRunOptions = {
  skipCopy: false,
  runPackage: true,
  runGoods: true,
  runOperations: true,
  runLimitStrategy: true,
  runGift: true,
  runLongTermGift: true,
};

export const ONE_CLICK_RUN_OPTION_KEYS = [
  "skipCopy",
  "runPackage",
  "runGoods",
  "runOperations",
  "runLimitStrategy",
  "runGift",
  "runLongTermGift",
] as const;

export type OneClickRunOptionKey = (typeof ONE_CLICK_RUN_OPTION_KEYS)[number];

export function patchRunOption(
  prev: OneClickBatchRunOptions,
  key: OneClickRunOptionKey,
  checked: boolean
): OneClickBatchRunOptions {
  return { ...prev, [key]: checked };
}
