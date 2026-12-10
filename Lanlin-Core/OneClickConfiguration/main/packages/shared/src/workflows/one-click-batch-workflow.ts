import type { ApiClient } from "../api-client.js";
import type { AppConfig } from "../config.js";
import {
  validateOneClickInput,
  type OneClickInput,
} from "../validate-input.js";
import type { WorkflowStep } from "../types.js";
import { runOneClickWorkflow } from "./one-click-workflow.js";

export interface OneClickRunOptions {
  skipCopy?: boolean;
  runPackage?: boolean;
  runGoods?: boolean;
  runOperations?: boolean;
  runLimitStrategy?: boolean;
  runGift?: boolean;
  runLongTermGift?: boolean;
}

export function prefixBatchStep(
  batchIndex: number,
  total: number,
  pkgCode: string,
  step: WorkflowStep
): WorkflowStep {
  const label = `[${batchIndex + 1}/${total}] ${pkgCode}`;
  return {
    ...step,
    id: `batch-${batchIndex}-${step.id}`,
    name: `${label} ${step.name}`,
  };
}

export async function runOneClickBatchWorkflow(
  client: ApiClient,
  config: AppConfig,
  rows: OneClickInput[],
  options?: OneClickRunOptions & {
    onStep?: (step: WorkflowStep) => void;
  }
): Promise<WorkflowStep[]> {
  if (rows.length === 0) {
    throw new Error("批量执行至少需要 1 条记录");
  }

  const allSteps: WorkflowStep[] = [];
  const total = rows.length;

  const emit = (step: WorkflowStep) => {
    allSteps.push(step);
    options?.onStep?.(step);
  };

  for (let i = 0; i < total; i++) {
    const input = rows[i];
    const label = `[${i + 1}/${total}] ${input.pkgCode}`;
    const overviewId = `batch-${i}-overview`;

    emit({
      id: overviewId,
      name: `${label} 开始执行`,
      status: "running",
    });

    try {
      validateOneClickInput(input);
      await runOneClickWorkflow(client, config, input, {
        skipCopy: options?.skipCopy,
        runPackage: options?.runPackage,
        runGoods: options?.runGoods,
        runOperations: options?.runOperations,
        runLimitStrategy: options?.runLimitStrategy,
        runGift: options?.runGift,
        runLongTermGift: options?.runLongTermGift,
        onStep: (step) => emit(prefixBatchStep(i, total, input.pkgCode, step)),
      });

      emit({
        id: overviewId,
        name: `${label} 完成`,
        status: "ok",
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      emit({
        id: overviewId,
        name: `${label} 失败`,
        status: "fail",
        message,
      });
      throw new Error(`${label} 失败: ${message}`);
    }
  }

  return allSteps;
}
