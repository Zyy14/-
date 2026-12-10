import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { mergePackageConfigForChange } from "./package-config.js";
import type { AppConfig } from "./config.js";

const baseConfig = {
  env: "test",
  api: { baseUrl: "https://example.com" },
  auth: { username: "u", password: "p" },
  package: {
    templatePkgCode: "test.bigegg.android",
    team: ["蓝麟"],
    overrides: {
      attributionSdk: "AJ",
    },
    strategyNameContains: ["test"],
  },
} as AppConfig;

describe("mergePackageConfigForChange", () => {
  it("parses app and log domains from input", () => {
    const record = {
      id: 1,
      packageCode: "pkg.test",
      packageName: "Test",
    };
    const merged = mergePackageConfigForChange(record, baseConfig, {
      appDomain: "primenode.hilltrack.agency",
      logDomain: "logfeeder.example.com",
      version: "2.0.0",
      agentNames: ["Blue", "Blue-2"],
    });
    assert.equal(merged.domain, "hilltrack.agency");
    assert.equal(merged.encryptedSubDomain, "primenode");
    assert.equal(merged.encryptedLogSubDomain, "logfeeder");
    assert.equal(merged.attributionSdkPkgLatestVer, "2.0.0");
  });

  it("uses agentNames from domain input", () => {
    const merged = mergePackageConfigForChange(
      { id: 1, packageCode: "x", packageName: "y" },
      baseConfig,
      {
        appDomain: "primenode.hilltrack.agency",
        logDomain: "logfeeder.example.com",
        version: "1.0.0",
        agentNames: ["Blue", "BlueAsia"],
      }
    );
    assert.equal(merged.privateRongcloudKey, "");
    assert.deepEqual(merged.appExtDataJsonValue, { showInvite_1_0_0: "0" });
    assert.deepEqual(merged.agentNames, ["Blue", "BlueAsia"]);
  });

  it("uses code defaults when overrides absent and template record missing fields", () => {
    const merged = mergePackageConfigForChange(
      { id: 1, packageCode: "x", packageName: "y" },
      {
        ...baseConfig,
        package: {
          ...baseConfig.package,
          overrides: {},
        },
      } as AppConfig,
      {
        appDomain: "primenode.hilltrack.agency",
        logDomain: "logfeeder.example.com",
        version: "1.0.0",
      }
    );
    assert.deepEqual(merged.agentNames, ["Blue"]);
    assert.equal(merged.attributionSdk, "AJ");
    assert.deepEqual(merged.appExtDataJsonValue, { showInvite_1_0_0: "0" });
  });
});
