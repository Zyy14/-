import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  bitableFieldsToRawRow,
  parseFbIdTokenField,
  resolveFieldAlias,
} from "./field-mapping.js";

describe("resolveFieldAlias", () => {
  it("maps optional group column names", () => {
    assert.equal(resolveFieldAlias("投放表名"), "nickname");
    assert.equal(resolveFieldAlias("应用名"), "packageName");
    assert.equal(resolveFieldAlias("模板普通商品 code 区间"), "templateNormalGoodsRange");
    assert.equal(resolveFieldAlias("模板订阅商品 code 区间"), "templateSubscriptionGoodsRange");
    assert.equal(resolveFieldAlias("包限制策略备注"), "limitStrategyRemark");
    assert.equal(resolveFieldAlias("FBId / FBtoken"), "fbIdToken");
    assert.equal(resolveFieldAlias("商品Code"), "targetNormalGoodsRange");
    assert.equal(resolveFieldAlias("订阅Code"), "targetSubscriptionGoodsRange");
  });
});

describe("parseFbIdTokenField", () => {
  it("splits slash-separated values", () => {
    assert.deepEqual(parseFbIdTokenField("123456 / abc-token"), {
      fbId: "123456",
      fbToken: "abc-token",
    });
  });

  it("splits newline-separated values", () => {
    assert.deepEqual(parseFbIdTokenField("123\nabc"), {
      fbId: "123",
      fbToken: "abc",
    });
  });
});

describe("bitableFieldsToRawRow", () => {
  it("reads optional group columns from feishu", () => {
    const row = bitableFieldsToRawRow({
      投放表名: "GG49-1-Moki Live",
      应用名: "GG49-Moki Live",
      "模板普通商品 code 区间": "com.custom.android 100-110",
      "模板订阅商品 code 区间": "com.custom.sub 200-202",
      "FBId / FBtoken": "fb123 / secret",
      包限制策略备注: "测试备注",
    });
    assert.equal(row.nickname, "GG49-1-Moki Live");
    assert.equal(row.packageName, "GG49-Moki Live");
    assert.equal(row.templateNormalGoodsRange, "com.custom.android 100-110");
    assert.equal(row.templateSubscriptionGoodsRange, "com.custom.sub 200-202");
    assert.equal(row.fbId, "fb123");
    assert.equal(row.fbToken, "secret");
    assert.equal(row.limitStrategyRemark, "测试备注");
  });

  it("joins 订阅Code array cells with newlines", () => {
    const row = bitableFieldsToRawRow({
      订阅Code: ["订阅商品", "9.99：8124551", "19.99：8124552", "59.99：8124553"],
    });
    assert.match(String(row.targetSubscriptionGoodsRange), /8124551/);
    assert.match(String(row.targetSubscriptionGoodsRange), /8124553/);
  });

  it("unwraps search API field wrapper for text and rich-text columns", () => {
    const row = bitableFieldsToRawRow({
      包名: {
        type: 1,
        value: [{ text: "dev.prismgate.android", type: "text" }],
      },
      域名信息: {
        type: 1,
        value: [
          { text: "正式域名：顺序 app/h5/im/log\n", type: "text" },
          { link: "http://nexus.example.com", text: "nexus.example.com", type: "url" },
          { text: "\n", type: "text" },
          { link: "http://enclose.example.com", text: "enclose.example.com", type: "url" },
          { text: "\n", type: "text" },
          { link: "http://fling.example.com", text: "fling.example.com", type: "url" },
          { text: "\n", type: "text" },
          { link: "http://logtracker.example.com", text: "logtracker.example.com", type: "url" },
        ],
      },
    });

    assert.equal(row.pkgCode, "dev.prismgate.android");
    assert.match(String(row.formalDomains), /nexus\.example\.com/);
    assert.match(String(row.formalDomains), /logtracker\.example\.com/);
  });

  it("unwraps search API string value wrapper for text columns", () => {
    const row = bitableFieldsToRawRow({
      域名信息: {
        type: 1,
        value: "trail.a.com\nwrap.a.com\nim.a.com\nlog.a.com",
      },
    });
    assert.match(String(row.formalDomains), /trail\.a\.com/);
    assert.match(String(row.formalDomains), /log\.a\.com/);
  });

  it("reads url segments without text from link field", () => {
    const row = bitableFieldsToRawRow({
      域名信息: [
        { link: "http://nexus.example.com", type: "url" },
        { link: "http://enclose.example.com", type: "url" },
        { link: "http://fling.example.com", type: "url" },
        { link: "http://logtracker.example.com", type: "url" },
      ],
    });
    assert.equal(
      row.formalDomains,
      "nexus.example.com\nenclose.example.com\nfling.example.com\nlogtracker.example.com"
    );
  });
});
