import { parseDomain } from "./domain.js";

export interface FormalDomainSet {
  app: string;
  h5: string;
  im: string;
  log: string;
}

const DOMAIN_ORDER_LABEL = "app/h5/im/log";

/** 判断是否为说明行（非域名） */
function isInstructionLine(line: string): boolean {
  if (!line.includes(".")) return true;
  if (/域名信息|正式域名|顺序/.test(line) && /app\s*[\/／]\s*h5/i.test(line)) {
    return true;
  }
  return false;
}

/** 从文本中提取有效域名行，跳过说明头 */
export function extractFormalDomainLines(text: string): string[] {
  const lines = text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);

  const domains: string[] = [];
  for (const line of lines) {
    if (isInstructionLine(line)) continue;
    parseDomain(line);
    domains.push(line);
  }
  return domains;
}

/** 解析域名信息，顺序 app / h5 / im / log；可含说明头行 */
export function parseFormalDomainLines(text: string): FormalDomainSet {
  const domains = extractFormalDomainLines(text);

  if (domains.length !== 4) {
    throw new Error(
      `域名信息须包含 4 个有效域名（顺序 ${DOMAIN_ORDER_LABEL}），解析到 ${domains.length} 个`
    );
  }

  const [app, h5, im, log] = domains;
  return { app, h5, im, log };
}

export function formatFormalDomainLines(set: FormalDomainSet): string {
  return [set.app, set.h5, set.im, set.log].join("\n");
}

export function formalDomainsToAppLog(set: FormalDomainSet): {
  appDomain: string;
  logDomain: string;
} {
  return { appDomain: set.app, logDomain: set.log };
}

export type FormalDomainsResolved =
  | { ok: true; set: FormalDomainSet; text: string }
  | { ok: false; error: string; rawText: string };

/** 从「域名信息」列解析 4 行域名（app/h5/im/log）；失败时返回错误而不抛异常 */
export function resolveFormalDomainsFromRaw(
  raw: Record<string, unknown>,
  pick: (key: string) => string
): FormalDomainsResolved | null {
  const multiline = pick("formalDomains");
  if (!multiline) return null;

  try {
    const set = parseFormalDomainLines(multiline);
    return { ok: true, set, text: formatFormalDomainLines(set) };
  } catch (err) {
    return {
      ok: false,
      error: err instanceof Error ? err.message : String(err),
      rawText: multiline,
    };
  }
}
