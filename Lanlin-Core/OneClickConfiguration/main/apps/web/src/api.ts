export interface ConfigSummary {
  env: string;
  configId?: string;
  configPath?: string;
  baseUrl: string;
  templatePkgCode: string;
  templateNormalGoodsRange: string;
  templateSubscriptionGoodsRange: string;
  defaultStrategyNameContains: string;
  team: string[];
  strategyNameContains: string[];
  longTermGift: {
    teamLabel: string;
    title: string;
  };
  overrides: Record<string, string>;
  prices: {
    defaultPromotionPrice: number;
    activityProductPrice: number;
    triggerProductPrice: number;
  };
  feishu?: {
    configured: boolean;
    bitable?: {
      url?: string;
      appToken?: string;
      tableId?: string;
      viewId?: string;
    };
  };
}

export interface WorkflowStep {
  id: string;
  name: string;
  status: "pending" | "running" | "ok" | "warn" | "fail";
  message?: string;
}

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

async function json<T>(res: Response): Promise<T> {
  const data = await res.json();
  if (!res.ok) {
    const d = data as { error?: string; code?: number; detail?: unknown };
    let msg = d.error ?? res.statusText;
    if (d.code !== undefined) msg += ` (code=${d.code})`;
    if (d.detail !== undefined) {
      msg += `\n${JSON.stringify(d.detail, null, 2)}`;
    }
    throw new Error(msg);
  }
  return data as T;
}

export async function fetchRequestLogs(options?: {
  limit?: number;
  jobId?: string;
  stepId?: string;
}): Promise<{ logs: RequestLogEntry[] }> {
  const params = new URLSearchParams();
  params.set("limit", String(options?.limit ?? 50));
  if (options?.jobId) params.set("jobId", options.jobId);
  if (options?.stepId) params.set("stepId", options.stepId);
  return json(await fetch(`/api/logs?${params.toString()}`));
}

export async function getJob(jobId: string): Promise<{
  id: string;
  status: string;
  steps: WorkflowStep[];
  error?: string;
  requestLogs: RequestLogEntry[];
}> {
  return json(await fetch(`/api/package/jobs/${jobId}`));
}

export async function clearRequestLogs(): Promise<void> {
  await json(await fetch("/api/logs", { method: "DELETE" }));
}

export async function getConfigSummary(): Promise<ConfigSummary> {
  return json(await fetch("/api/config/summary"));
}

export async function getAuthStatus(): Promise<{ loggedIn: boolean }> {
  return json(await fetch("/api/auth/status"));
}

export async function login(): Promise<void> {
  await json(
    await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
    })
  );
}

export async function logout(): Promise<void> {
  await json(await fetch("/api/auth/logout", { method: "POST" }));
}

export interface OneClickFormInput {
  pkgCode: string;
  templatePkgCode: string;
  ggAccount: string;
  appName: string;
  packageName: string;
  nickname: string;
  appDomain: string;
  logDomain: string;
  version: string;
  strategyNameContains: string;
  templateNormalGoodsRange: string;
  templateSubscriptionGoodsRange: string;
  targetNormalGoodsRange: string;
  targetSubscriptionGoodsRange: string;
  limitStrategyRemark?: string;
  ggAppIndex?: string;
  fbId?: string;
  fbToken?: string;
  skipCopy?: boolean;
  runPackage?: boolean;
  runGoods?: boolean;
  runOperations?: boolean;
  runLimitStrategy?: boolean;
  runGift?: boolean;
  runLongTermGift?: boolean;
}

export async function runOneClickJob(
  body: OneClickFormInput
): Promise<{ jobId: string }> {
  return json(
    await fetch("/api/one-click/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    })
  );
}

export interface FeishuBitablePreviewRow {
  recordId: string;
  rowIndex: number;
  ok: boolean;
  input?: OneClickFormInput;
  error?: string;
  formalDomains?: string;
  syncGroup?: string;
  preview: Record<string, string>;
}

export interface FeishuBitableGroupOption {
  display: string;
  filterValue: string;
}

export interface FeishuBitablePreviewResult {
  rows: FeishuBitablePreviewRow[];
  groups: FeishuBitableGroupOption[];
  groupFieldName?: string;
  groupFilter?: string;
}

export async function listFeishuBitableGroups(body: {
  appToken?: string;
  tableId?: string;
  viewId?: string;
  bitableUrl?: string;
  groupFieldName?: string;
}): Promise<{ groups: FeishuBitableGroupOption[]; groupFieldName?: string }> {
  return json(
    await fetch("/api/feishu/bitable/groups", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    })
  );
}

export async function previewFeishuBitable(body: {
  appToken?: string;
  tableId?: string;
  viewId?: string;
  bitableUrl?: string;
  groupFieldName?: string;
  groupFilter?: string;
  defaults?: {
    templateNormalGoodsRange?: string;
    templateSubscriptionGoodsRange?: string;
  };
}): Promise<FeishuBitablePreviewResult> {
  return json(
    await fetch("/api/feishu/bitable/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    })
  );
}

export interface OneClickBatchRunOptions {
  skipCopy?: boolean;
  runPackage?: boolean;
  runGoods?: boolean;
  runOperations?: boolean;
  runLimitStrategy?: boolean;
  runGift?: boolean;
  runLongTermGift?: boolean;
}

export async function runOneClickBatchJob(body: {
  rows: OneClickFormInput[];
} & OneClickBatchRunOptions): Promise<{ jobId: string }> {
  return json(
    await fetch("/api/one-click/batch/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    })
  );
}

export function streamJob(
  jobId: string,
  onStep: (step: WorkflowStep) => void,
  onDone: (payload: { status: string; error?: string }) => void,
  onRequest?: (entry: RequestLogEntry) => void
): () => void {
  let finished = false;
  const finish = (payload: { status: string; error?: string }) => {
    if (finished) return;
    finished = true;
    es.close();
    clearInterval(fallbackTimer);
    onDone(payload);
  };

  const es = new EventSource(`/api/package/jobs/${jobId}/stream`);

  es.addEventListener("step", (e) => {
    onStep(JSON.parse(e.data) as WorkflowStep);
  });

  es.addEventListener("request", (e) => {
    onRequest?.(JSON.parse(e.data) as RequestLogEntry);
  });

  es.addEventListener("done", (e) => {
    finish(JSON.parse(e.data) as { status: string; error?: string });
  });

  es.onerror = () => {
    if (finished) return;
    es.close();
    void pollJob(jobId, onStep, finish, onRequest).catch((err) => {
      finish({
        status: "error",
        error: err instanceof Error ? err.message : "任务进度获取失败",
      });
    });
  };

  // SSE 偶发收不到 done 时，轮询兜底
  const fallbackTimer = setInterval(() => {
    if (finished) return;
    void getJob(jobId)
      .then((job) => {
        if (finished || job.status === "running") return;
        for (const step of job.steps) onStep(step);
        if (onRequest) {
          for (const log of job.requestLogs) onRequest(log);
        }
        finish({ status: job.status, error: job.error });
      })
      .catch(() => {
        // 静默，等待 SSE 或 pollJob 处理
      });
  }, 800);

  return () => {
    finished = true;
    clearInterval(fallbackTimer);
    es.close();
  };
}

async function pollJob(
  jobId: string,
  onStep: (step: WorkflowStep) => void,
  onDone: (payload: { status: string; error?: string }) => void,
  onRequest?: (entry: RequestLogEntry) => void
): Promise<void> {
  const poll = async (): Promise<void> => {
    try {
      const job = await getJob(jobId);

      for (const step of job.steps) onStep(step);
      if (onRequest) {
        for (const log of job.requestLogs) onRequest(log);
      }

      if (job.status !== "running") {
        onDone({ status: job.status, error: job.error });
        return;
      }
      setTimeout(() => void poll(), 500);
    } catch (err) {
      onDone({
        status: "error",
        error: err instanceof Error ? err.message : "任务进度获取失败",
      });
    }
  };
  await poll();
}
