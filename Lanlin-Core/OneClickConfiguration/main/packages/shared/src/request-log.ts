export interface RequestLogEntry {
  id: string;
  ts: string;
  method: string;
  url: string;
  requestBody?: unknown;
  status?: number;
  responseBody?: unknown;
  error?: string;
  durationMs: number;
  ok: boolean;
  jobId?: string;
  stepId?: string;
  stepName?: string;
}

export type RequestLogListener = (entry: RequestLogEntry) => void;

export function sanitizeForLog(body: unknown): unknown {
  if (body === undefined || body === null) return body;

  if (typeof body === "string") {
    return body
      .replace(/password=[^&]*/gi, "password=***")
      .replace(/passWord=[^&]*/gi, "passWord=***");
  }

  if (typeof body !== "object") return body;

  const obj = body as Record<string, unknown>;
  const out: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(obj)) {
    if (/password/i.test(key)) {
      out[key] = "***";
    } else {
      out[key] = value;
    }
  }
  return out;
}
