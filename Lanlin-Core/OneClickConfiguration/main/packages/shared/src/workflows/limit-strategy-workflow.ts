import type { ApiClient } from "../api-client.js";
import type { PaginatedRecords, WorkflowStep } from "../types.js";

export interface LimitStrategyWorkflowInput {
  newPkgCode: string;
  limitStrategyRemark: string;
}

interface LimitStrategyRecord {
  id: number;
  pkgName: string;
  limitFlowType?: number;
  limitEntrance?: number;
  limitTimePeriodVO?: Record<string, unknown>;
  isNotLatestLimitFlow?: boolean;
  latestLimitEntrance?: number;
  [key: string]: unknown;
}

function step(
  id: string,
  name: string,
  status: WorkflowStep["status"],
  message?: string
): WorkflowStep {
  return { id, name, status, message };
}

export async function runLimitStrategyWorkflow(
  client: ApiClient,
  input: LimitStrategyWorkflowInput,
  callbacks?: { onStep?: (step: WorkflowStep) => void }
): Promise<WorkflowStep[]> {
  const steps: WorkflowStep[] = [];
  const emit = (s: WorkflowStep) => {
    const idx = steps.findIndex((x) => x.id === s.id);
    if (idx >= 0) steps[idx] = s;
    else steps.push(s);
    callbacks?.onStep?.(s);
  };

  try {
    emit(step("limit-list", "获取包限制策略", "running"));
    const listRes = await client.post<PaginatedRecords<LimitStrategyRecord>>(
      "/app-setting/review/limit/list",
      { limit: 20, page: 1, pkgName: [input.newPkgCode] }
    );
    const listData = client.assertSuccess(listRes, "获取包限制策略");
    const record = listData.records?.[0];
    if (!record) {
      throw new Error(`未找到包 ${input.newPkgCode} 的限制策略，请先完成包配置`);
    }
    emit(step("limit-list", "获取包限制策略", "ok", `id=${record.id}`));

    emit(step("limit-change", "更新限制策略", "running"));
    const changeRes = await client.post<boolean>(
      "/app-setting/review/limit/change",
      {
        id: record.id,
        pkgName: input.newPkgCode,
        exceptionRuleVO: [0, 1],
        limitFlowType: record.limitFlowType ?? 0,
        limitEntrance: record.limitEntrance ?? 0,
        isNotLatestLimitFlow: record.isNotLatestLimitFlow ?? false,
        latestLimitEntrance: record.latestLimitEntrance ?? 0,
        memo: input.limitStrategyRemark,
        limitTimePeriodVO: record.limitTimePeriodVO ?? { type: "all" },
      }
    );
    client.assertSuccess(changeRes, "更新限制策略");
    emit(
      step("limit-change", "更新限制策略", "ok", `memo=${input.limitStrategyRemark}`)
    );
  } catch (err) {
    const running = steps.find((s) => s.status === "running");
    if (running) {
      emit({
        ...running,
        status: "fail",
        message: err instanceof Error ? err.message : String(err),
      });
    }
    throw err;
  }

  return steps;
}
