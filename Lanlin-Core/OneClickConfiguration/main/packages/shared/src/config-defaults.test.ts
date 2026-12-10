import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  resolveDefaultStrategyName,
  resolvePrices,
} from "./config-defaults.js";

describe("resolveDefaultStrategyName", () => {
  it("prefers configured default when present in options", () => {
    assert.equal(
      resolveDefaultStrategyName(
        ["蓝麟测试策略", "激进策略"],
        "激进策略"
      ),
      "激进策略"
    );
  });

  it("falls back to first option when default not in list", () => {
    assert.equal(
      resolveDefaultStrategyName(["蓝麟测试策略"], "激进策略"),
      "蓝麟测试策略"
    );
  });
});

describe("resolvePrices", () => {
  it("uses code fallbacks when prices missing", () => {
    assert.deepEqual(resolvePrices(undefined), {
      defaultPromotionPrice: 1.99,
      activityProductPrice: 9.99,
      triggerProductPrice: 11.99,
    });
  });
});
