import { useMemo } from "react";
import { Alert, Collapse, Space, Tag, Typography } from "antd";
import type { RequestLogEntry, WorkflowStep } from "../api";
import { RequestLogList } from "./RequestLogItem";
import {
  countBatchRowLogs,
  getBatchRowDetailSteps,
  getBatchRowOverview,
} from "../utils/batch-row-execution";

const STATUS_COLOR: Record<string, string> = {
  pending: "default",
  running: "processing",
  ok: "success",
  warn: "warning",
  fail: "error",
};

interface BatchRowExecutionDetailProps {
  batchIndex: number;
  steps: WorkflowStep[];
  logsByStep: Map<string, RequestLogEntry[]>;
}

export default function BatchRowExecutionDetail({
  batchIndex,
  steps,
  logsByStep,
}: BatchRowExecutionDetailProps) {
  const overview = getBatchRowOverview(steps, batchIndex);
  const detailSteps = useMemo(
    () => getBatchRowDetailSteps(steps, batchIndex),
    [steps, batchIndex]
  );
  const logCount = countBatchRowLogs(steps, batchIndex, logsByStep);

  if (!overview && detailSteps.length === 0) {
    return (
      <Typography.Text type="secondary">等待执行…</Typography.Text>
    );
  }

  const stepItems = detailSteps.map((step) => {
    const logs = logsByStep.get(step.id) ?? [];
    return {
      key: step.id,
      label: (
        <Space wrap size={[8, 4]}>
          <Tag color={STATUS_COLOR[step.status] ?? "default"}>{step.status}</Tag>
          <Typography.Text strong>{step.name.replace(/^\[\d+\/\d+\]\s+\S+\s+/, "")}</Typography.Text>
          {step.message ? (
            <Typography.Text type="secondary">{step.message}</Typography.Text>
          ) : null}
          <Typography.Text type="secondary">{logs.length} 个接口</Typography.Text>
        </Space>
      ),
      children: <RequestLogList logs={logs} />,
    };
  });

  return (
    <Space direction="vertical" style={{ width: "100%" }} size="small">
      {overview ? (
        <Alert
          type={
            overview.status === "fail"
              ? "error"
              : overview.status === "ok"
                ? "success"
                : overview.status === "warn"
                  ? "warning"
                  : "info"
          }
          showIcon
          message={overview.name}
          description={overview.message}
        />
      ) : null}
      <Typography.Text type="secondary">共 {logCount} 个接口调用</Typography.Text>
      {stepItems.length > 0 ? (
        <Collapse className="collapse-panel-stable" size="small" items={stepItems} />
      ) : (
        <Typography.Text type="secondary">步骤更新中…</Typography.Text>
      )}
    </Space>
  );
}
