import { randomUUID } from "node:crypto";
import type { RequestLogEntry, WorkflowStep } from "@be-config/shared";
import { setCurrentStep } from "./execution-context.js";

export interface JobState {
  id: string;
  status: "running" | "done" | "error";
  steps: WorkflowStep[];
  error?: string;
  listeners: Set<(step: WorkflowStep) => void>;
  requestListeners: Set<(entry: RequestLogEntry) => void>;
}

const jobs = new Map<string, JobState>();

export function createJob(): JobState {
  const job: JobState = {
    id: randomUUID(),
    status: "running",
    steps: [],
    listeners: new Set(),
    requestListeners: new Set(),
  };
  jobs.set(job.id, job);
  return job;
}

export function getJob(id: string): JobState | undefined {
  return jobs.get(id);
}

export function updateJobStep(job: JobState, step: WorkflowStep): void {
  setCurrentStep(step);
  const idx = job.steps.findIndex((s) => s.id === step.id);
  if (idx >= 0) job.steps[idx] = step;
  else job.steps.push(step);
  for (const listener of job.listeners) {
    listener(step);
  }
}

export function notifyJobRequest(jobId: string, entry: RequestLogEntry): void {
  const job = jobs.get(jobId);
  if (!job) return;
  for (const listener of job.requestListeners) {
    listener(entry);
  }
}

export function finishJob(job: JobState, error?: string): void {
  job.status = error ? "error" : "done";
  job.error = error;
}
