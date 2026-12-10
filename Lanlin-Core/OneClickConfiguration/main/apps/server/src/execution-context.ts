import { AsyncLocalStorage } from "node:async_hooks";
import type { WorkflowStep } from "@be-config/shared";

interface JobContext {
  jobId: string;
  stepId?: string;
  stepName?: string;
}

const storage = new AsyncLocalStorage<JobContext>();

export function runWithJobContext<T>(
  jobId: string,
  fn: () => Promise<T>
): Promise<T> {
  return storage.run({ jobId }, fn);
}

export function setCurrentStep(step: WorkflowStep): void {
  const ctx = storage.getStore();
  if (ctx) {
    ctx.stepId = step.id;
    ctx.stepName = step.name;
  }
}

export function getJobContext(): JobContext | undefined {
  return storage.getStore();
}
