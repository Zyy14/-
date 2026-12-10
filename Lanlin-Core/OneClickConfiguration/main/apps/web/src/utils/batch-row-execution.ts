import type { RequestLogEntry, WorkflowStep } from "../api";

export function getBatchIndexFromStepId(stepId: string): number | null {
  const match = stepId.match(/^batch-(\d+)-/);
  return match ? Number(match[1]) : null;
}

export function getBatchRowStepPrefix(batchIndex: number): string {
  return `batch-${batchIndex}-`;
}

export function getBatchRowOverviewId(batchIndex: number): string {
  return `batch-${batchIndex}-overview`;
}

export function getStepsForBatchIndex(
  steps: WorkflowStep[],
  batchIndex: number
): WorkflowStep[] {
  const prefix = getBatchRowStepPrefix(batchIndex);
  return steps.filter((step) => step.id.startsWith(prefix));
}

export function getBatchRowDetailSteps(
  steps: WorkflowStep[],
  batchIndex: number
): WorkflowStep[] {
  return getStepsForBatchIndex(steps, batchIndex).filter(
    (step) => !step.id.endsWith("-overview")
  );
}

export function getBatchRowOverview(
  steps: WorkflowStep[],
  batchIndex: number
): WorkflowStep | undefined {
  return steps.find((step) => step.id === getBatchRowOverviewId(batchIndex));
}

export function getBatchRowStatus(
  steps: WorkflowStep[],
  batchIndex: number
): WorkflowStep["status"] | null {
  const overview = getBatchRowOverview(steps, batchIndex);
  if (overview) return overview.status;

  const rowSteps = getStepsForBatchIndex(steps, batchIndex);
  if (rowSteps.length === 0) return null;
  if (rowSteps.some((step) => step.status === "running")) return "running";
  if (rowSteps.some((step) => step.status === "fail")) return "fail";
  if (rowSteps.some((step) => step.status === "warn")) return "warn";
  if (rowSteps.some((step) => step.status === "pending")) return "pending";
  return "ok";
}

export function countBatchRowLogs(
  steps: WorkflowStep[],
  batchIndex: number,
  logsByStep: Map<string, RequestLogEntry[]>
): number {
  return getStepsForBatchIndex(steps, batchIndex).reduce(
    (sum, step) => sum + (logsByStep.get(step.id)?.length ?? 0),
    0
  );
}
