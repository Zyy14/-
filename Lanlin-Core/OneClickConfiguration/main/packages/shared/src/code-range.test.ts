import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  extractProductCodesFromLines,
  mapCodeRanges,
  normalizeSimpleCodeRangeSpec,
  normalizeTargetSubscriptionGoodsRange,
  parseCodeRangeFromProductLines,
  parseSimpleCodeRange,
  parseTemplateCodeRange,
} from "./code-range.js";

describe("code-range", () => {
  it("parses template range", () => {
    const r = parseTemplateCodeRange("com.test.android 394200-394202");
    assert.equal(r.pkgName, "com.test.android");
    assert.equal(r.range.start, 394200);
    assert.equal(r.range.end, 394202);
  });

  it("maps codes in order", () => {
    const m = mapCodeRanges(
      parseSimpleCodeRange("394200-394202"),
      parseSimpleCodeRange("7230-7232")
    );
    assert.equal(m.get("394200"), "7230");
    assert.equal(m.get("394202"), "7232");
  });

  it("strips spaces from simple code range", () => {
    assert.equal(normalizeSimpleCodeRangeSpec("7230 - 7240"), "7230-7240");
    const r = parseSimpleCodeRange("7230 - 7240");
    assert.equal(r.start, 7230);
    assert.equal(r.end, 7240);
  });

  it("accepts en-dash between codes", () => {
    assert.equal(normalizeSimpleCodeRangeSpec("8124540–8124550"), "8124540-8124550");
    const r = parseSimpleCodeRange("8124540–8124550");
    assert.equal(r.start, 8124540);
    assert.equal(r.end, 8124550);
  });

  it("extracts codes from subscription product lines", () => {
    const text = `订阅商品
9.99：8124551    ---- 新增
19.99：8124552   ----新增
59.99：8124553  ----新增`;
    assert.deepEqual(extractProductCodesFromLines(text), [
      8124551, 8124552, 8124553,
    ]);
    assert.equal(parseCodeRangeFromProductLines(text), "8124551-8124553");
    assert.equal(normalizeTargetSubscriptionGoodsRange(text), "8124551-8124553");
  });

  it("keeps existing start-end subscription range", () => {
    assert.equal(parseCodeRangeFromProductLines("8124551-8124553"), "8124551-8124553");
  });

  it("rejects non-contiguous subscription codes", () => {
    assert.throws(
      () =>
        parseCodeRangeFromProductLines(`9.99：8124551
59.99：8124553`),
      /不连续/
    );
  });
});
