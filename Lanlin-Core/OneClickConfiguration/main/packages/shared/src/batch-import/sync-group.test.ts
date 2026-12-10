import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  collectBitableGroups,
  formatBitableGroupValue,
  isSyncGroupColumn,
  resolveSyncGroupFieldName,
  toFeishuGroupFilterValue,
} from "./sync-group.js";

describe("sync-group", () => {
  it("recognizes group column aliases", () => {
    assert.equal(isSyncGroupColumn("分组"), true);
    assert.equal(isSyncGroupColumn("日期"), true);
    assert.equal(isSyncGroupColumn("包名"), false);
  });

  it("formats date timestamps for display and filter", () => {
    const ts = Date.parse("2025-06-08T00:00:00.000Z");
    assert.deepEqual(formatBitableGroupValue(ts), {
      display: "2025-06-08",
      filterValue: String(ts),
      apiFilterValue: ["ExactDate", String(ts)],
    });
  });

  it("prefers configured group field name", () => {
    assert.equal(
      resolveSyncGroupFieldName(["日期", "分组"], "批次"),
      "批次"
    );
  });

  it("auto-detects group field from column names", () => {
    assert.equal(
      resolveSyncGroupFieldName(["包名", "分组", "日期"]),
      "分组"
    );
  });

  it("collects unique sorted groups from records", () => {
    const groups = collectBitableGroups(
      [
        { fields: { 分组: "2025-06-07" } },
        { fields: { 分组: "2025-06-08" } },
        { fields: { 分组: "2025-06-07" } },
      ],
      "分组"
    );
    assert.deepEqual(groups, [
      {
        display: "2025-06-07",
        filterValue: "2025-06-07",
        apiFilterValue: ["2025-06-07"],
      },
      {
        display: "2025-06-08",
        filterValue: "2025-06-08",
        apiFilterValue: ["2025-06-08"],
      },
    ]);
  });

  it("converts millisecond timestamps for feishu date filter", () => {
    assert.deepEqual(toFeishuGroupFilterValue("1780416000000"), [
      "ExactDate",
      "1780416000000",
    ]);
    assert.deepEqual(toFeishuGroupFilterValue("2025-06-07"), ["2025-06-07"]);
  });
});
