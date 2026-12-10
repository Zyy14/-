import { Hono } from "hono";
import { cors } from "hono/cors";
import { streamSSE } from "hono/streaming";
import {
  ApiClient,
  ApiError,
  autoLogin,
  FALLBACK_PACKAGE,
  loadConfig,
  getConfigPaths,
  listFeishuBitableGroups,
  previewFeishuBitable,
  resolveFeishuBitableTarget,
  runGiftWorkflow,
  runGoodsWorkflow,
  runLimitStrategyWorkflow,
  runLongTermGiftWorkflow,
  runOneClickWorkflow,
  runOneClickBatchWorkflow,
  runOperationsWorkflow,
  type OneClickInput,
  type WorkflowStep,
} from "@be-config/shared";
import {
  appendRequestLog,
  clearRequestLogs,
  getJobRequestLogs,
  getRequestLogs,
} from "./request-log-store.js";
import { runWithJobContext, getJobContext } from "./execution-context.js";
import {
  createJob,
  finishJob,
  getJob,
  notifyJobRequest,
  updateJobStep,
} from "./jobs.js";
import type { RequestLogEntry } from "@be-config/shared";
import {
  clearSessionToken,
  loadSessionToken,
  saveSessionToken,
} from "./session.js";

let apiClient: ApiClient | null = null;

function handleRequestLog(entry: RequestLogEntry): void {
  const ctx = getJobContext();
  const enriched: RequestLogEntry = {
    ...entry,
    jobId: ctx?.jobId,
    stepId: ctx?.stepId,
    stepName: ctx?.stepName,
  };
  appendRequestLog(enriched);
  if (enriched.jobId) {
    notifyJobRequest(enriched.jobId, enriched);
  }
}

function getClient(): ApiClient {
  if (!apiClient) {
    const config = loadConfig();
    apiClient = new ApiClient(config.api.baseUrl, handleRequestLog);
    const cached = loadSessionToken();
    if (cached) apiClient.setToken(cached);
  }
  return apiClient;
}

function errorPayload(err: unknown): {
  error: string;
  code?: number;
  detail?: unknown;
} {
  if (err instanceof ApiError) {
    return { error: err.message, code: err.code, detail: err.response };
  }
  return { error: err instanceof Error ? err.message : String(err) };
}

function resetClient(): void {
  apiClient = null;
}

export const app = new Hono();

app.use(
  "*",
  cors({
    origin: ["http://localhost:5173", "http://127.0.0.1:5173"],
    allowMethods: ["GET", "POST", "OPTIONS"],
    allowHeaders: ["Content-Type"],
  })
);

app.get("/api/health", (c) => c.json({ ok: true }));

app.get("/api/logs", (c) => {
  const limit = Number(c.req.query("limit") ?? 50);
  const jobId = c.req.query("jobId") || undefined;
  const stepId = c.req.query("stepId") || undefined;
  return c.json({ logs: getRequestLogs({ limit, jobId, stepId }) });
});

app.delete("/api/logs", (c) => {
  clearRequestLogs();
  return c.json({ ok: true });
});

app.get("/api/config/summary", (c) => {
  const config = loadConfig();
  const { configPath, configId } = getConfigPaths();
  return c.json({
    env: config.env,
    configId,
    configPath,
    baseUrl: config.api.baseUrl,
    templatePkgCode: config.package.templatePkgCode,
    templateNormalGoodsRange: config.package.templateNormalGoodsRange,
    templateSubscriptionGoodsRange: config.package.templateSubscriptionGoodsRange,
    defaultStrategyNameContains: config.package.defaultStrategyNameContains,
    team: config.package.team,
    longTermGift: {
      teamLabel:
        config.package.longTermGift?.teamLabel ??
        FALLBACK_PACKAGE.longTermGiftTeamLabel,
      title:
        config.package.longTermGift?.title ?? FALLBACK_PACKAGE.longTermGiftTitle,
    },
    overrides: config.package.overrides ?? {},
    strategyNameContains: config.package.strategyNameContains,
    prices: config.prices,
    feishu: config.feishu
      ? {
          configured: true,
          bitable: config.feishu.bitable
            ? {
                url: config.feishu.bitable.url,
                groupFieldName: config.feishu.bitable.groupFieldName,
                ...resolveFeishuBitableTarget(config.feishu.bitable),
              }
            : undefined,
        }
      : { configured: false },
  });
});

app.post("/api/feishu/bitable/groups", async (c) => {
  try {
    const config = loadConfig();
    const body = await c.req.json<{
      appToken?: string;
      tableId?: string;
      viewId?: string;
      bitableUrl?: string;
      groupFieldName?: string;
    }>();

    const result = await listFeishuBitableGroups(config, body);
    return c.json(result);
  } catch (err) {
    return c.json(errorPayload(err), 500);
  }
});

app.post("/api/feishu/bitable/preview", async (c) => {
  try {
    const config = loadConfig();
    const body = await c.req.json<{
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
    }>();

    const result = await previewFeishuBitable(config, body);
    return c.json(result);
  } catch (err) {
    return c.json(errorPayload(err), 500);
  }
});

app.get("/api/auth/status", (c) => {
  const client = getClient();
  return c.json({ loggedIn: Boolean(client.getToken()) });
});

app.post("/api/auth/login", async (c) => {
  try {
    const config = loadConfig();
    const client = getClient();
    const token = await autoLogin(client, config.auth);
    saveSessionToken(token);
    return c.json({ ok: true });
  } catch (err) {
    return c.json(errorPayload(err), 500);
  }
});

app.post("/api/auth/logout", (c) => {
  clearSessionToken();
  resetClient();
  return c.json({ ok: true });
});

function startJob(
  runner: (job: ReturnType<typeof createJob>) => Promise<void>
): string {
  const job = createJob();
  void runWithJobContext(job.id, async () => {
    try {
      const client = getClient();
      if (!client.getToken()) throw new Error("请先登录");
      await runner(job);
      finishJob(job);
    } catch (err) {
      finishJob(job, err instanceof Error ? err.message : String(err));
    }
  });
  return job.id;
}

app.post("/api/goods/run", async (c) => {
  const body = await c.req.json<{
    newPkgCode: string;
    templateNormalGoodsRange: string;
    templateSubscriptionGoodsRange: string;
    targetNormalGoodsRange: string;
    targetSubscriptionGoodsRange: string;
  }>();

  const jobId = startJob(async (job) => {
    await runGoodsWorkflow(getClient(), body, {
      onStep: (step) => updateJobStep(job, step),
    });
  });

  return c.json({ jobId });
});

app.post("/api/operations/run", async (c) => {
  const body = await c.req.json<{ newPkgCode: string }>();
  const config = loadConfig();

  const jobId = startJob(async (job) => {
    await runOperationsWorkflow(
      getClient(),
      {
        newPkgCode: body.newPkgCode,
        defaultPromotionPrice: config.prices.defaultPromotionPrice,
      },
      {
        onStep: (step) => updateJobStep(job, step),
      }
    );
  });

  return c.json({ jobId });
});

app.post("/api/one-click/run", async (c) => {
  const body = await c.req.json<
    OneClickInput & {
      skipCopy?: boolean;
      runPackage?: boolean;
      runGoods?: boolean;
      runOperations?: boolean;
      runLimitStrategy?: boolean;
      runGift?: boolean;
      runLongTermGift?: boolean;
    }
  >();

  const config = loadConfig();
  const jobId = startJob(async (job) => {
    await runOneClickWorkflow(getClient(), config, body, {
      skipCopy: body.skipCopy,
      runPackage: body.runPackage,
      runGoods: body.runGoods,
      runOperations: body.runOperations,
      runLimitStrategy: body.runLimitStrategy,
      runGift: body.runGift,
      runLongTermGift: body.runLongTermGift,
      onStep: (step) => updateJobStep(job, step),
    });
  });

  return c.json({ jobId });
});

app.post("/api/one-click/batch/run", async (c) => {
  const body = await c.req.json<{
    rows: OneClickInput[];
    skipCopy?: boolean;
    runPackage?: boolean;
    runGoods?: boolean;
    runOperations?: boolean;
    runLimitStrategy?: boolean;
    runGift?: boolean;
    runLongTermGift?: boolean;
  }>();

  if (!Array.isArray(body.rows) || body.rows.length === 0) {
    return c.json({ error: "批量执行至少需要 1 条记录" }, 400);
  }

  const config = loadConfig();
  const jobId = startJob(async (job) => {
    await runOneClickBatchWorkflow(getClient(), config, body.rows, {
      skipCopy: body.skipCopy,
      runPackage: body.runPackage,
      runGoods: body.runGoods,
      runOperations: body.runOperations,
      runLimitStrategy: body.runLimitStrategy,
      runGift: body.runGift,
      runLongTermGift: body.runLongTermGift,
      onStep: (step) => updateJobStep(job, step),
    });
  });

  return c.json({ jobId });
});

app.post("/api/limit-strategy/run", async (c) => {
  const body = await c.req.json<{
    newPkgCode: string;
    limitStrategyRemark: string;
  }>();
  const jobId = startJob(async (job) => {
    await runLimitStrategyWorkflow(getClient(), body, {
      onStep: (step) => updateJobStep(job, step),
    });
  });
  return c.json({ jobId });
});

app.post("/api/gift/run", async (c) => {
  const body = await c.req.json<{ newPkgCode: string; version: string }>();
  const jobId = startJob(async (job) => {
    await runGiftWorkflow(getClient(), body, {
      onStep: (step) => updateJobStep(job, step),
    });
  });
  return c.json({ jobId });
});

app.post("/api/long-term-gift/run", async (c) => {
  const body = await c.req.json<{
    newPkgCode: string;
    appName: string;
  }>();
  const config = loadConfig();
  const jobId = startJob(async (job) => {
    await runLongTermGiftWorkflow(
      getClient(),
      {
        newPkgCode: body.newPkgCode,
        appName: body.appName,
        activityProductPrice: config.prices.activityProductPrice,
        triggerProductPrice: config.prices.triggerProductPrice,
      },
      {
        onStep: (step) => updateJobStep(job, step),
      }
    );
  });
  return c.json({ jobId });
});

app.get("/api/package/jobs/:id", (c) => {
  const job = getJob(c.req.param("id"));
  if (!job) return c.json({ error: "Job not found" }, 404);
  return c.json({
    id: job.id,
    status: job.status,
    steps: job.steps,
    error: job.error,
    requestLogs: getJobRequestLogs(job.id),
  });
});

app.get("/api/package/jobs/:id/stream", (c) => {
  const job = getJob(c.req.param("id"));
  if (!job) return c.json({ error: "Job not found" }, 404);

  return streamSSE(c, async (stream) => {
    for (const log of getJobRequestLogs(job.id)) {
      await stream.writeSSE({
        event: "request",
        data: JSON.stringify(log),
      });
    }

    for (const step of job.steps) {
      await stream.writeSSE({
        event: "step",
        data: JSON.stringify(step),
      });
    }

    if (job.status !== "running") {
      await stream.writeSSE({
        event: "done",
        data: JSON.stringify({
          status: job.status,
          error: job.error,
        }),
      });
      return;
    }

    await new Promise<void>((resolve) => {
      const stepListener = async (step: WorkflowStep) => {
        await stream.writeSSE({
          event: "step",
          data: JSON.stringify(step),
        });
      };
      const requestListener = async (entry: RequestLogEntry) => {
        await stream.writeSSE({
          event: "request",
          data: JSON.stringify(entry),
        });
      };
      job.listeners.add(stepListener);
      job.requestListeners.add(requestListener);

      const interval = setInterval(async () => {
        if (job.status !== "running") {
          clearInterval(interval);
          job.listeners.delete(stepListener);
          job.requestListeners.delete(requestListener);
          await stream.writeSSE({
            event: "done",
            data: JSON.stringify({
              status: job.status,
              error: job.error,
            }),
          });
          resolve();
        }
      }, 300);
    });
  });
});
