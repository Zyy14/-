import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import type { WorkflowStep } from "../api";

interface JobContextValue {
  currentJobId: string | null;
  setCurrentJobId: (id: string | null) => void;
  jobSteps: WorkflowStep[];
  setJobSteps: (steps: WorkflowStep[]) => void;
  activeStepFilter: string | null;
  setActiveStepFilter: (stepId: string | null) => void;
  activeTab: string;
  setActiveTab: (tab: string) => void;
  viewStepLogs: (stepId: string) => void;
}

const JobContext = createContext<JobContextValue | null>(null);

export function JobProvider({ children }: { children: ReactNode }) {
  const [currentJobId, setCurrentJobId] = useState<string | null>(null);
  const [jobSteps, setJobSteps] = useState<WorkflowStep[]>([]);
  const [activeStepFilter, setActiveStepFilter] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState("main");

  const viewStepLogs = useCallback((stepId: string) => {
    setActiveStepFilter(stepId);
    setActiveTab("logs");
  }, []);

  const value = useMemo(
    () => ({
      currentJobId,
      setCurrentJobId,
      jobSteps,
      setJobSteps,
      activeStepFilter,
      setActiveStepFilter,
      activeTab,
      setActiveTab,
      viewStepLogs,
    }),
    [
      currentJobId,
      jobSteps,
      activeStepFilter,
      activeTab,
      viewStepLogs,
    ]
  );

  return <JobContext.Provider value={value}>{children}</JobContext.Provider>;
}

export function useJobContext(): JobContextValue {
  const ctx = useContext(JobContext);
  if (!ctx) {
    throw new Error("useJobContext must be used within JobProvider");
  }
  return ctx;
}
