import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  filterTeamsByPrefix,
  parseMarketTeamData,
} from "./market-team.js";

const SAMPLE_DATA = [
  "BeiSuo",
  "Blue_A",
  "Blue_B",
  "Blue_C",
  "CCCC_DT",
  "Cupid",
  "JuFeng",
];

describe("parseMarketTeamData", () => {
  it("parses string array from API data", () => {
    assert.deepEqual(parseMarketTeamData(SAMPLE_DATA), SAMPLE_DATA);
  });

  it("returns empty for non-array", () => {
    assert.deepEqual(parseMarketTeamData(null), []);
    assert.deepEqual(parseMarketTeamData({ records: [] }), []);
  });
});

describe("filterTeamsByPrefix", () => {
  it("keeps Blue-prefixed teams from sample response", () => {
    assert.deepEqual(
      filterTeamsByPrefix(parseMarketTeamData(SAMPLE_DATA), "Blue"),
      ["Blue_A", "Blue_B", "Blue_C"]
    );
  });

  it("deduplicates while preserving order", () => {
    assert.deepEqual(
      filterTeamsByPrefix(["Blue_A", "Blue_B", "Blue_A"], "Blue"),
      ["Blue_A", "Blue_B"]
    );
  });
});
