export interface ParsedDomain {
  subDomain: string;
  topLevelDomain: string;
}

/** 解析 `{子域名}.{顶级域名}`，顶级域名取最后两段 */
export function parseDomain(host: string): ParsedDomain {
  const trimmed = host.trim().replace(/^https?:\/\//, "").split("/")[0];
  const parts = trimmed.split(".").filter(Boolean);
  if (parts.length < 2) {
    throw new Error(`域名格式无效: ${host}，需要至少两段如 sub.example.com`);
  }
  const subDomain = parts[0];
  const topLevelDomain = parts.slice(-2).join(".");
  return { subDomain, topLevelDomain };
}
