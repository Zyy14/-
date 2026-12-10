import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { validateOneClickInput, type OneClickInput } from "./validate-input.js";

const baseInput: OneClickInput = {
  pkgCode: "safe.flowfourn.android",
  templatePkgCode: "test.bigegg.android",
  ggAccount: "GG49",
  appName: "FlowFour",
  packageName: "GG49-1-FlowFour",
  nickname: "GG49-FlowFour",
  appDomain: "trail.careerpulse.life",
  logDomain: "logtracker.careerpulse.life",
  version: "1.0.0",
  strategyNameContains: "蓝麟测试策略",
  templateNormalGoodsRange: "com.qlive.thirdand 394200-394210",
  templateSubscriptionGoodsRange: "com.jumpeight.android 131-133",
  targetNormalGoodsRange: "7230-7240",
  targetSubscriptionGoodsRange: "131-133",
  limitStrategyRemark: "GG49",
  ggAppIndex: "1",
};

describe("validateOneClickInput naming rules", () => {
  it("accepts auto-generated packageName and nickname", () => {
    assert.doesNotThrow(() => validateOneClickInput({ ...baseInput }));
  });

  it("accepts custom packageName", () => {
    assert.doesNotThrow(() =>
      validateOneClickInput({
        ...baseInput,
        packageName: "CustomPackageName",
      })
    );
  });

  it("defaults empty limitStrategyRemark to normalized GG account", () => {
    const input: OneClickInput = {
      ...baseInput,
      limitStrategyRemark: "",
    };
    validateOneClickInput(input);
    assert.equal(input.limitStrategyRemark, "GG49");
  });

  it("keeps explicit limitStrategyRemark from feishu", () => {
    const input: OneClickInput = {
      ...baseInput,
      limitStrategyRemark: "自定义备注",
    };
    validateOneClickInput(input);
    assert.equal(input.limitStrategyRemark, "自定义备注");
  });

  it("strips hyphens from GG account in packageName and nickname", () => {
    const input: OneClickInput = {
      ...baseInput,
      ggAccount: "GG-49",
      packageName: "GG-49-1-FlowFour",
      nickname: "GG-49-FlowFour",
      limitStrategyRemark: "GG-49",
      ggAppIndex: "1",
    };
    validateOneClickInput(input);
    assert.equal(input.ggAccount, "GG49");
    assert.equal(input.packageName, "GG49-1-FlowFour");
    assert.equal(input.nickname, "GG49-FlowFour");
    assert.equal(input.limitStrategyRemark, "GG49");
  });

  it("accepts custom nickname", () => {
    assert.doesNotThrow(() =>
      validateOneClickInput({
        ...baseInput,
        nickname: "CustomLaunchTable",
      })
    );
  });

  it("reports missing required fields with Chinese labels", () => {
    assert.throws(
      () => validateOneClickInput({ ...baseInput, pkgCode: "" }),
      /缺少必填项：包名/
    );
    assert.throws(
      () => validateOneClickInput({ ...baseInput, version: "" }),
      /缺少必填项：版本号/
    );
  });

  it("accepts custom nickname without ggAppIndex", () => {
    const { ggAppIndex: _, ...input } = baseInput;
    assert.doesNotThrow(() =>
      validateOneClickInput({
        ...input,
        nickname: "AnyCustomNickname",
      })
    );
  });
});
