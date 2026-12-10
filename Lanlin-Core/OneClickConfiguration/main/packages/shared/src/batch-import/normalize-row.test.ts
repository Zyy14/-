import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { bitableFieldsToRawRow, cellToString } from "./field-mapping.js";
import { normalizeOneClickRow } from "./normalize-row.js";
import type { AppConfig } from "../config.js";

const baseConfig = {
  env: "test",
  api: { baseUrl: "https://example.com" },
  auth: { username: "u", password: "p" },
  package: {
    templatePkgCode: "test.bigegg.android",
    templateNormalGoodsRange: "com.qlive.thirdand 394200-394210",
    templateSubscriptionGoodsRange: "com.jumpeight.android 131-133",
    team: ["蓝麟"],
    strategyNameContains: ["蓝麟测试策略"],
  },
  prices: {
    defaultPromotionPrice: 1.99,
    activityProductPrice: 9.99,
    triggerProductPrice: 11.99,
  },
} as AppConfig;

const FORMAL_DOMAINS_SAMPLE = `trail.careerpulse.life
iframewrap.careerpulse.life
stream.careerpulse.life
logtracker.careerpulse.life`;

const validRow = {
  pkgCode: "safe.flowfourn.android",
  ggAccount: "GG49",
  appName: "FlowFour",
  ggAppIndex: "1",
  formalDomains: FORMAL_DOMAINS_SAMPLE,
  version: "1.0.0",
  strategyNameContains: "蓝麟测试策略",
  targetNormalGoodsRange: "7230-7240",
  targetSubscriptionGoodsRange: "131-133",
};

describe("cellToString", () => {
  it("handles primitives and select objects", () => {
    assert.equal(cellToString("abc"), "abc");
    assert.equal(cellToString(1.99), "1.99");
    assert.equal(cellToString({ text: "hello" }), "hello");
  });
});

describe("bitableFieldsToRawRow", () => {
  it("joins 域名信息 array cells with newlines", () => {
    const row = bitableFieldsToRawRow({
      域名信息: [
        "trail.careerpulse.life",
        "iframewrap.careerpulse.life",
        "stream.careerpulse.life",
        "logtracker.careerpulse.life",
      ],
    });
    assert.equal(row.formalDomains, FORMAL_DOMAINS_SAMPLE);
  });
});

describe("normalizeOneClickRow", () => {
  it("fills derived fields and validates", () => {
    const result = normalizeOneClickRow(validRow, baseConfig, {
      templateNormalGoodsRange: "com.qlive.thirdand 394200-394210",
      templateSubscriptionGoodsRange: "com.jumpeight.android 131-133",
    });
    assert.equal(result.ok, true);
    assert.equal(result.input?.packageName, "GG49-1-FlowFour");
    assert.equal(result.input?.nickname, "GG49-FlowFour");
    assert.equal(result.input?.limitStrategyRemark, "GG49");
    assert.equal(result.input?.templatePkgCode, "test.bigegg.android");
    assert.equal(result.input?.appDomain, "trail.careerpulse.life");
    assert.equal(result.input?.logDomain, "logtracker.careerpulse.life");
    assert.equal(result.formalDomains, FORMAL_DOMAINS_SAMPLE);
  });

  it("parses formal domains with instruction header", () => {
    const result = normalizeOneClickRow(
      {
        ...validRow,
        formalDomains: `域名信息：顺序 app/h5/im/log\n${FORMAL_DOMAINS_SAMPLE}`,
      },
      baseConfig,
      {
        templateNormalGoodsRange: "com.qlive.thirdand 394200-394210",
        templateSubscriptionGoodsRange: "com.jumpeight.android 131-133",
      }
    );
    assert.equal(result.ok, true);
    assert.equal(result.input?.appDomain, "trail.careerpulse.life");
    assert.equal(result.formalDomains, FORMAL_DOMAINS_SAMPLE);
  });

  it("rejects missing formal domains", () => {
    const result = normalizeOneClickRow(
      {
        ...validRow,
        formalDomains: "",
      },
      baseConfig,
      {
        templateNormalGoodsRange: "com.qlive.thirdand 394200-394210",
        templateSubscriptionGoodsRange: "com.jumpeight.android 131-133",
      }
    );
    assert.equal(result.ok, false);
    assert.match(result.error ?? "", /域名信息/);
  });

  it("returns row error for instruction header without domains", () => {
    const result = normalizeOneClickRow(
      {
        ...validRow,
        formalDomains: "域名信息：顺序 app/h5/im/log",
      },
      baseConfig,
      {
        templateNormalGoodsRange: "com.qlive.thirdand 394200-394210",
        templateSubscriptionGoodsRange: "com.jumpeight.android 131-133",
      }
    );
    assert.equal(result.ok, false);
    assert.match(result.error ?? "", /解析到 0 个/);
    assert.equal(result.formalDomains, "域名信息：顺序 app/h5/im/log");
  });

  it("rejects invalid strategy option", () => {
    const result = normalizeOneClickRow(
      { ...validRow, strategyNameContains: "不存在策略" },
      baseConfig,
      {
        templateNormalGoodsRange: "com.qlive.thirdand 394200-394210",
        templateSubscriptionGoodsRange: "com.jumpeight.android 131-133",
      }
    );
    assert.equal(result.ok, false);
    assert.match(result.error ?? "", /不在配置选项内/);
  });

  it("strips spaces from target code ranges", () => {
    const result = normalizeOneClickRow(
      {
        ...validRow,
        targetNormalGoodsRange: "7230 - 7240",
        targetSubscriptionGoodsRange: "131 - 133",
      },
      baseConfig,
      {
        templateNormalGoodsRange: "com.qlive.thirdand 394200-394210",
        templateSubscriptionGoodsRange: "com.jumpeight.android 131-133",
      }
    );
    assert.equal(result.ok, true);
    assert.equal(result.input?.targetNormalGoodsRange, "7230-7240");
    assert.equal(result.input?.targetSubscriptionGoodsRange, "131-133");
  });

  it("uses explicit packageName and nickname when provided", () => {
    const result = normalizeOneClickRow(
      {
        ...validRow,
        packageName: "GG49-2-FlowFour",
        nickname: "GG49-FlowFour",
        ggAppIndex: "2",
      },
      baseConfig,
      {
        templateNormalGoodsRange: "com.qlive.thirdand 394200-394210",
        templateSubscriptionGoodsRange: "com.jumpeight.android 131-133",
      }
    );
    assert.equal(result.ok, true);
    assert.equal(result.input?.packageName, "GG49-2-FlowFour");
    assert.equal(result.input?.nickname, "GG49-FlowFour");
  });

  it("rejects missing packageName when ggAppIndex absent", () => {
    const { ggAppIndex: _, ...rowWithoutIndex } = validRow;
    const result = normalizeOneClickRow(rowWithoutIndex, baseConfig, {
      templateNormalGoodsRange: "com.qlive.thirdand 394200-394210",
      templateSubscriptionGoodsRange: "com.jumpeight.android 131-133",
    });
    assert.equal(result.ok, false);
    assert.match(result.error ?? "", /缺少应用名/);
  });

  it("uses template goods ranges from feishu when provided", () => {
    const result = normalizeOneClickRow(
      {
        ...validRow,
        templateNormalGoodsRange: "com.custom.android 100-110",
        templateSubscriptionGoodsRange: "com.custom.sub 200-202",
      },
      baseConfig,
      {}
    );
    assert.equal(result.ok, true);
    assert.equal(
      result.input?.templateNormalGoodsRange,
      "com.custom.android 100-110"
    );
    assert.equal(
      result.input?.templateSubscriptionGoodsRange,
      "com.custom.sub 200-202"
    );
  });

  it("falls back to config defaults when template goods ranges empty", () => {
    const result = normalizeOneClickRow(validRow, baseConfig, {});
    assert.equal(result.ok, true);
    assert.equal(
      result.input?.templateNormalGoodsRange,
      "com.qlive.thirdand 394200-394210"
    );
    assert.equal(
      result.input?.templateSubscriptionGoodsRange,
      "com.jumpeight.android 131-133"
    );
  });

  it("uses explicit limitStrategyRemark from feishu", () => {
    const result = normalizeOneClickRow(
      { ...validRow, limitStrategyRemark: "自定义备注" },
      baseConfig,
      {
        templateNormalGoodsRange: "com.qlive.thirdand 394200-394210",
        templateSubscriptionGoodsRange: "com.jumpeight.android 131-133",
      }
    );
    assert.equal(result.ok, true);
    assert.equal(result.input?.limitStrategyRemark, "自定义备注");
  });

  it("strips hyphens from GG account when auto-generating names", () => {
    const result = normalizeOneClickRow(
      { ...validRow, ggAccount: "GG-49" },
      baseConfig,
      {
        templateNormalGoodsRange: "com.qlive.thirdand 394200-394210",
        templateSubscriptionGoodsRange: "com.jumpeight.android 131-133",
      }
    );
    assert.equal(result.ok, true);
    assert.equal(result.input?.ggAccount, "GG49");
    assert.equal(result.input?.packageName, "GG49-1-FlowFour");
    assert.equal(result.input?.nickname, "GG49-FlowFour");
    assert.equal(result.input?.limitStrategyRemark, "GG49");
  });

  it("allows custom packageName from feishu optional fields", () => {
    const result = normalizeOneClickRow(
      {
        ...validRow,
        packageName: "GG49-Wrong",
      },
      baseConfig,
      {
        templateNormalGoodsRange: "com.qlive.thirdand 394200-394210",
        templateSubscriptionGoodsRange: "com.jumpeight.android 131-133",
      }
    );
    assert.equal(result.ok, true);
    assert.equal(result.input?.packageName, "GG49-Wrong");
  });

  it("parses 订阅Code multiline text into code range", () => {
    const result = normalizeOneClickRow(
      {
        ...validRow,
        targetSubscriptionGoodsRange: `订阅商品
9.99：8124551    ---- 新增
19.99：8124552   ----新增
59.99：8124553  ----新增`,
      },
      baseConfig,
      {
        templateNormalGoodsRange: "com.qlive.thirdand 394200-394210",
        templateSubscriptionGoodsRange: "com.jumpeight.android 131-133",
      }
    );
    assert.equal(result.ok, true);
    assert.equal(result.input?.targetSubscriptionGoodsRange, "8124551-8124553");
    assert.equal(result.preview.targetSubscriptionGoodsRange, "8124551-8124553");
  });

  it("maps 商品Code and 订阅Code columns", () => {
    const raw = bitableFieldsToRawRow({
      包名: validRow.pkgCode,
      GG账号: validRow.ggAccount,
      app名称: validRow.appName,
      账号下的第几个app: validRow.ggAppIndex,
      域名信息: FORMAL_DOMAINS_SAMPLE.split("\n"),
      版本号: validRow.version,
      包一键策略匹配: validRow.strategyNameContains,
      商品Code: "7230-7240",
      订阅Code: `订阅商品
9.99：8124551
19.99：8124552
59.99：8124553`,
    });
    const result = normalizeOneClickRow(raw, baseConfig, {
      templateNormalGoodsRange: "com.qlive.thirdand 394200-394210",
      templateSubscriptionGoodsRange: "com.jumpeight.android 131-133",
    });
    assert.equal(result.ok, true);
    assert.equal(result.input?.targetNormalGoodsRange, "7230-7240");
    assert.equal(result.input?.targetSubscriptionGoodsRange, "8124551-8124553");
  });

  it("allows custom nickname from feishu optional fields", () => {
    const result = normalizeOneClickRow(
      {
        ...validRow,
        nickname: "GG49-9-FlowFour",
      },
      baseConfig,
      {
        templateNormalGoodsRange: "com.qlive.thirdand 394200-394210",
        templateSubscriptionGoodsRange: "com.jumpeight.android 131-133",
      }
    );
    assert.equal(result.ok, true);
    assert.equal(result.input?.nickname, "GG49-9-FlowFour");
  });
});
