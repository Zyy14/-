import type { RequestLogEntry } from "@be-config/shared";

const MAX_LOGS = 200;
const MAX_JOB_LOGS = 500;
const logs: RequestLogEntry[] = [];
const jobLogs = new Map<string, RequestLogEntry[]>();

export function appendRequestLog(entry: RequestLogEntry): void {
  logs.unshift(entry);
  if (logs.length > MAX_LOGS) logs.length = MAX_LOGS;

  if (entry.jobId) {
    let arr = jobLogs.get(entry.jobId);
    if (!arr) {
      arr = [];
      jobLogs.set(entry.jobId, arr);
    }
    arr.unshift(entry);
    if (arr.length > MAX_JOB_LOGS) arr.length = MAX_JOB_LOGS;
  }
}

export function getRequestLogs(options?: {
  limit?: number;
  jobId?: string;
  stepId?: string;
}): RequestLogEntry[] {
  const limit = options?.limit ?? 50;
  const { jobId, stepId } = options ?? {};

  if (jobId) {
    let arr = jobLogs.get(jobId) ?? [];
    if (stepId) {
      arr = arr.filter((l) => l.stepId === stepId);
    }
    return arr.slice(0, limit);
  }

  let result = logs;
  if (stepId) {
    result = result.filter((l) => l.stepId === stepId);
  }
  return result.slice(0, limit);
}

export function getJobRequestLogs(jobId: string): RequestLogEntry[] {
  return jobLogs.get(jobId) ?? [];
}

export function clearRequestLogs(): void {
  logs.length = 0;
}
