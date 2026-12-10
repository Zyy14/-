import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  formatFormalDomainLines,
  formalDomainsToAppLog,
  parseFormalDomainLines,
  resolveFormalDomainsFromRaw,
} from "./formal-domains.js";

const SAMPLE = `trail.careerpulse.life
iframewrap.careerpulse.life
stream.careerpulse.life
logtracker.careerpulse.life`;

const SAMPLE_WITH_HEADER = `域名信息：顺序 app/h5/im/log
trail.careerpulse.life
iframewrap.careerpulse.life
stream.careerpulse.life
logtracker.careerpulse.life`;

describe("parseFormalDomainLines", () => {
  it("parses 4 lines in app/h5/im/log order", () => {
    const set = parseFormalDomainLines(SAMPLE);
    assert.equal(set.app, "trail.careerpulse.life");
    assert.equal(set.h5, "iframewrap.careerpulse.life");
    assert.equal(set.im, "stream.careerpulse.life");
    assert.equal(set.log, "logtracker.careerpulse.life");
  });

  it("skips instruction header line", () => {
    const set = parseFormalDomainLines(SAMPLE_WITH_HEADER);
    assert.equal(set.app, "trail.careerpulse.life");
    assert.equal(set.log, "logtracker.careerpulse.life");
    assert.equal(formatFormalDomainLines(set), SAMPLE);
  });

  it("maps app and log for changeConfig", () => {
    const { appDomain, logDomain } = formalDomainsToAppLog(
      parseFormalDomainLines(SAMPLE)
    );
    assert.equal(appDomain, "trail.careerpulse.life");
    assert.equal(logDomain, "logtracker.careerpulse.life");
  });

  it("rejects wrong domain count", () => {
    assert.throws(
      () => parseFormalDomainLines("only.one.line"),
      /须包含 4 个有效域名/
    );
  });

  it("returns null when formalDomains column is empty", () => {
    assert.equal(resolveFormalDomainsFromRaw({}, () => ""), null);
  });

  it("returns error result instead of throwing on invalid domains", () => {
    const raw = { formalDomains: "域名信息：顺序 app/h5/im/log" };
    const result = resolveFormalDomainsFromRaw(raw, (key) =>
      String(raw[key as keyof typeof raw] ?? "")
    );
    assert.equal(result?.ok, false);
    if (result && !result.ok) {
      assert.match(result.error, /解析到 0 个/);
      assert.equal(result.rawText, "域名信息：顺序 app/h5/im/log");
    }
  });

  it("round-trips format", () => {
    const set = parseFormalDomainLines(SAMPLE);
    assert.equal(formatFormalDomainLines(set), SAMPLE);
  });
});
