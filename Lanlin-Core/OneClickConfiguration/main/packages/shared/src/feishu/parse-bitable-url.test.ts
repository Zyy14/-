import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { parseBitableUrl, resolveFeishuBitableTarget } from "./parse-bitable-url.js";

describe("parseBitableUrl", () => {
  it("parses feishu base URL", () => {
    const parsed = parseBitableUrl(
      "https://example.feishu.cn/base/bascnABCDEF?table=tblXYZ&view=vew123"
    );
    assert.equal(parsed.appToken, "bascnABCDEF");
    assert.equal(parsed.tableId, "tblXYZ");
    assert.equal(parsed.viewId, "vew123");
  });

  it("returns empty for invalid input", () => {
    assert.deepEqual(parseBitableUrl(""), {});
    assert.deepEqual(parseBitableUrl("not-a-url"), {});
  });
});

describe("resolveFeishuBitableTarget", () => {
  it("resolves ids from config url", () => {
    assert.deepEqual(
      resolveFeishuBitableTarget({
        url: "https://example.feishu.cn/base/app123?table=tbl456&view=vew789",
      }),
      {
        appToken: "app123",
        tableId: "tbl456",
        viewId: "vew789",
      }
    );
  });

  it("prefers override bitableUrl over config url", () => {
    assert.deepEqual(
      resolveFeishuBitableTarget(
        {
          url: "https://example.feishu.cn/base/app123?table=tbl456",
        },
        {
          bitableUrl:
            "https://example.feishu.cn/base/override?table=tblOverride&view=vew1",
        }
      ),
      {
        appToken: "override",
        tableId: "tblOverride",
        viewId: "vew1",
      }
    );
  });
});
