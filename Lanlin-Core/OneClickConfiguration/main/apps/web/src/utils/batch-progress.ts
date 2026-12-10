import type { WorkflowStep } from "../api";

export interface BatchProgress {
  current: number;
  total: number;
  pkgCode: string;
  completed: number;
  currentStepName?: string;
}

const BATCH_OVERVIEW_ID = /^batch-(\d+)-overview$/;
const BATCH_OVERVIEW_NAME =
  /^\[(\d+)\/(\d+)\]\s+(.+?)\s+(开始执行|完成|失败)$/;

function parseOverviewName(name: string) {
  const match = name.match(BATCH_OVERVIEW_NAME);
  if (!match) return null;
  return {
    current: Number(match[1]),
    total: Number(match[2]),
    pkgCode: match[3],
  };
}

export function deriveBatchProgress(
  steps: WorkflowStep[]
): BatchProgress | null {
  const overviewSteps = steps
    .filter((step) => BATCH_OVERVIEW_ID.test(step.id))
    .sort((a, b) => {
      const ai = Number(BATCH_OVERVIEW_ID.exec(a.id)?.[1] ?? 0);
      const bi = Number(BATCH_OVERVIEW_ID.exec(b.id)?.[1] ?? 0);
      return ai - bi;
    });

  if (overviewSteps.length === 0) return null;

  const total =
    parseOverviewName(overviewSteps[0].name)?.total ?? overviewSteps.length;
  const completed = overviewSteps.filter((step) => step.status === "ok").length;
  const runningOverview = overviewSteps.find((step) => step.status === "running");

  if (runningOverview) {
    const parsed = parseOverviewName(runningOverview.name);
    const batchIndex = Number(BATCH_OVERVIEW_ID.exec(runningOverview.id)?.[1]);
    const subSteps = steps.filter(
      (step) =>
        step.id.startsWith(`batch-${batchIndex}-`) &&
        step.id !== runningOverview.id &&
        step.status === "running"
    );
    const latestSubStep = subSteps.at(-1);
    const currentStepName = latestSubStep
      ? latestSubStep.name.replace(/^\[\d+\/\d+\]\s+\S+\s+/, "")
      : undefined;

    return {
      current: parsed?.current ?? completed + 1,
      total: parsed?.total ?? total,
      pkgCode: parsed?.pkgCode ?? "",
      completed,
      currentStepName,
    };
  }

  const lastOverview = overviewSteps.at(-1);
  const parsed = lastOverview ? parseOverviewName(lastOverview.name) : null;
  if (!parsed) return null;

  return {
    current: parsed.current,
    total: parsed.total,
    pkgCode: parsed.pkgCode,
    completed,
  };
}
