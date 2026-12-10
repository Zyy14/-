import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  prefixBatchStep,
  runOneClickBatchWorkflow,
} from "./one-click-batch-workflow.js";

describe("prefixBatchStep", () => {
  it("prefixes step id and name", () => {
    const prefixed = prefixBatchStep(1, 3, "pkg.test", {
      id: "copy",
      name: "复制策略",
      status: "ok",
    });
    assert.equal(prefixed.id, "batch-1-copy");
    assert.equal(prefixed.name, "[2/3] pkg.test 复制策略");
  });
});

describe("runOneClickBatchWorkflow", () => {
  it("rejects empty rows", async () => {
    await assert.rejects(
      () => runOneClickBatchWorkflow({} as never, {} as never, []),
      /至少需要 1 条记录/
    );
  });
});
