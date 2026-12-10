import { randomUUID } from "node:crypto";
import type { ApiResponse } from "./types.js";
import {
  sanitizeForLog,
  type RequestLogEntry,
  type RequestLogListener,
} from "./request-log.js";

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly code?: number,
    public readonly response?: unknown
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export class ApiClient {
  private token: string | null = null;

  constructor(
    private readonly baseUrl: string,
    private readonly onLog?: RequestLogListener
  ) {}

  setToken(token: string | null): void {
    this.token = token;
  }

  getToken(): string | null {
    return this.token;
  }

  private buildUrl(path: string): string {
    const base = this.baseUrl.replace(/\/$/, "");
    const p = path.startsWith("/") ? path : `/${path}`;
    return `${base}${p}`;
  }

  private emitLog(partial: Omit<RequestLogEntry, "id" | "ts">): void {
    const entry: RequestLogEntry = {
      id: randomUUID(),
      ts: new Date().toISOString(),
      ...partial,
    };
    this.onLog?.(entry);
    const tag = entry.ok ? "OK" : "FAIL";
    console.log(
      `[后台API][${tag}] ${entry.method} ${entry.url} ${entry.durationMs}ms` +
        (entry.error ? ` | ${entry.error}` : "")
    );
  }

  private async execute<T>(
    method: string,
    path: string,
    init: RequestInit,
    requestBody?: unknown
  ): Promise<ApiResponse<T>> {
    const url = this.buildUrl(path);
    const start = Date.now();

    try {
      const res = await fetch(url, init);
      const durationMs = Date.now() - start;
      let json: ApiResponse<T>;

      try {
        json = (await res.json()) as ApiResponse<T>;
      } catch {
        const text = await res.text().catch(() => "");
        const err = `响应非 JSON: HTTP ${res.status} ${text.slice(0, 200)}`;
        this.emitLog({
          method,
          url,
          requestBody: sanitizeForLog(requestBody),
          status: res.status,
          durationMs,
          ok: false,
          error: err,
        });
        throw new ApiError(err, undefined, { status: res.status, body: text });
      }

      const ok = res.ok && json.success !== false && json.code === 0;

      this.emitLog({
        method,
        url,
        requestBody: sanitizeForLog(requestBody),
        status: res.status,
        responseBody: json,
        durationMs,
        ok,
        error: ok
          ? undefined
          : json.msg || `HTTP ${res.status} code=${json.code}`,
      });

      if (!res.ok) {
        throw new ApiError(
          json?.msg ?? `HTTP ${res.status}`,
          json?.code,
          json
        );
      }

      return json;
    } catch (err) {
      if (!(err instanceof ApiError)) {
        const durationMs = Date.now() - start;
        const message = err instanceof Error ? err.message : String(err);
        this.emitLog({
          method,
          url,
          requestBody: sanitizeForLog(requestBody),
          durationMs,
          ok: false,
          error: message,
        });
      }
      throw err;
    }
  }

  async request<T>(
    method: string,
    path: string,
    body?: unknown
  ): Promise<ApiResponse<T>> {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
    };
    if (this.token) {
      headers["Authorization"] = `Bearer ${this.token}`;
    }

    return this.execute<T>(method, path, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    }, body);
  }

  async get<T>(path: string): Promise<ApiResponse<T>> {
    return this.request<T>("GET", path);
  }

  async post<T>(path: string, body?: unknown): Promise<ApiResponse<T>> {
    return this.request<T>("POST", path, body);
  }

  async postForm<T>(
    path: string,
    params: Record<string, string>
  ): Promise<ApiResponse<T>> {
    const headers: Record<string, string> = {
      "Content-Type": "application/x-www-form-urlencoded",
    };
    if (this.token) {
      headers["Authorization"] = `Bearer ${this.token}`;
    }

    const formBody = new URLSearchParams(params).toString();
    return this.execute<T>("POST", path, {
      method: "POST",
      headers,
      body: formBody,
    }, formBody);
  }

  assertSuccess<T>(res: ApiResponse<T>, context: string): T {
    if (!res.success || res.code !== 0) {
      throw new ApiError(
        res.msg || `${context} failed`,
        res.code,
        res
      );
    }
    return res.data;
  }
}
