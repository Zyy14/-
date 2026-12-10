import assert from "node:assert/strict";
import { existsSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { test, afterEach } from "node:test";
import { resolveConfigPath } from "./config.js";

const FIXTURE_ROOT = resolve(import.meta.dirname, "../../../.tmp-config-test");
const CONFIG_DIR = resolve(FIXTURE_ROOT, "config");

function writeFixtureConfig(name: string, env: string): void {
  mkdirSync(CONFIG_DIR, { recursive: true });
  writeFileSync(
    resolve(CONFIG_DIR, name),
    `env: ${env}\napi:\n  baseUrl: "https://example.com"\nauth:\n  username: "u"\n  password: "p"\npackage:\n  templatePkgCode: "pkg"\n  team:\n    - "t"\n  strategyNameContains:\n    - "s"\n`,
    "utf-8"
  );
  writeFileSync(
    resolve(FIXTURE_ROOT, "pnpm-workspace.yaml"),
    "packages: []\n",
    "utf-8"
  );
}

function cleanupFixture(): void {
  rmSync(FIXTURE_ROOT, { recursive: true, force: true });
}

afterEach(() => {
  delete process.env.BE_CONFIG;
  delete process.env.BE_CONFIG_FILE;
  cleanupFixture();
});

test("resolveConfigPath uses BE_CONFIG profile file", () => {
  writeFixtureConfig("config.test.yaml", "test-profile");
  process.env.BE_CONFIG = "test";

  const { configPath, configId } = resolveConfigPath(FIXTURE_ROOT);
  assert.equal(configPath, resolve(CONFIG_DIR, "config.test.yaml"));
  assert.equal(configId, "config.test");
});

test("resolveConfigPath uses BE_CONFIG_FILE override", () => {
  writeFixtureConfig("config.prod.yaml", "prod-profile");
  process.env.BE_CONFIG_FILE = "config/config.prod.yaml";

  const { configPath, configId } = resolveConfigPath(FIXTURE_ROOT);
  assert.equal(configPath, resolve(CONFIG_DIR, "config.prod.yaml"));
  assert.equal(configId, "config.prod");
});

test("resolveConfigPath prefers config.local.yaml without env vars", () => {
  writeFixtureConfig("config.local.yaml", "local");
  writeFixtureConfig("config.example.yaml", "example");

  const { configPath } = resolveConfigPath(FIXTURE_ROOT);
  assert.equal(configPath, resolve(CONFIG_DIR, "config.local.yaml"));
});

test("resolveConfigPath throws when BE_CONFIG profile is missing", () => {
  writeFixtureConfig("config.example.yaml", "example");
  process.env.BE_CONFIG = "prod";

  assert.throws(
    () => resolveConfigPath(FIXTURE_ROOT),
    /Config profile "prod" not found/
  );
});
