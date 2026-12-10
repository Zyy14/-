import type { ApiClient } from "./api-client.js";

const MARKET_TEAM_PATH = "/app-setting/package/getMarketTeam";

/** 解析 getMarketTeam 返回的 data（字符串数组） */
export function parseMarketTeamData(data: unknown): string[] {
  if (!Array.isArray(data)) return [];
  return data
    .filter((item): item is string => typeof item === "string")
    .map((name) => name.trim())
    .filter(Boolean);
}

/** 保留名称以 prefix 开头的团队（去重、保持原顺序） */
export function filterTeamsByPrefix(
  teams: string[],
  prefix: string
): string[] {
  const seen = new Set<string>();
  const result: string[] = [];
  for (const name of teams) {
    if (!name.startsWith(prefix)) continue;
    if (seen.has(name)) continue;
    seen.add(name);
    result.push(name);
  }
  return result;
}

export async function fetchAgentNamesByPrefix(
  client: ApiClient,
  prefix: string
): Promise<string[]> {
  const res = await client.get<string[]>(MARKET_TEAM_PATH);
  const data = client.assertSuccess(res, "获取投放团队");
  const teams = parseMarketTeamData(data);
  const matched = filterTeamsByPrefix(teams, prefix);

  if (matched.length === 0) {
    throw new Error(
      `未找到以「${prefix}」开头的投放团队（getMarketTeam 共 ${teams.length} 项）`
    );
  }

  return matched;
}
