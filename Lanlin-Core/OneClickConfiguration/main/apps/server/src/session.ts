import { mkdirSync, readFileSync, writeFileSync, existsSync } from "node:fs";
import { resolve } from "node:path";
import { getConfigPaths } from "@be-config/shared";

function sessionFileName(configId: string): string {
  return `session-${configId}.json`;
}

interface SessionData {
  token: string;
  savedAt: string;
}

export function getSessionPath(): string {
  const { root, configId } = getConfigPaths();
  return resolve(root, ".cache", sessionFileName(configId));
}

export function loadSessionToken(): string | null {
  const path = getSessionPath();
  if (!existsSync(path)) return null;
  try {
    const data = JSON.parse(readFileSync(path, "utf-8")) as SessionData;
    return data.token ?? null;
  } catch {
    return null;
  }
}

export function saveSessionToken(token: string): void {
  const path = getSessionPath();
  const dir = resolve(path, "..");
  mkdirSync(dir, { recursive: true });
  const data: SessionData = { token, savedAt: new Date().toISOString() };
  writeFileSync(path, JSON.stringify(data, null, 2), "utf-8");
}

export function clearSessionToken(): void {
  const path = getSessionPath();
  if (existsSync(path)) {
    writeFileSync(path, "{}", "utf-8");
  }
}
