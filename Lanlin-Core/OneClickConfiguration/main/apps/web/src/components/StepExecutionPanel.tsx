import { Button, Card, Collapse, Space, Tag, Typography } from "antd";
import type { RequestLogEntry, WorkflowStep } from "../api";
import { RequestLogList } from "./RequestLogItem";
import { useJobContext } from "../context/JobContext";

const STATUS_COLOR: Record<string, string> = {
  pending: "default",
  running: "processing",
  ok: "success",
  warn: "warning",
  fail: "error",
};

type Props = {
  steps: WorkflowStep[];
  logsByStep: Map<string, RequestLogEntry[]>;
};

type FlowKey =
  | "package"
  | "goods"
  | "operations"
  | "limitStrategy"
  | "gift"
  | "longTermGift"
  | "other";

const FLOW_LABEL: Record<FlowKey, string> = {
  package: "包管理",
  goods: "商品配置",
  operations: "运营配置",
  limitStrategy: "包限制策略",
  gift: "礼物配置",
  longTermGift: "长期礼物配置",
  other: "其他",
};

const FLOW_ORDER: FlowKey[] = [
  "package",
  "goods",
  "operations",
  "limitStrategy",
  "gift",
  "longTermGift",
  "other",
];

function stripBatchPrefix(stepId: string): string {
  return stepId.replace(/^batch-\d+-/, "");
}

function getBatchRowKey(stepId: string): string | null {
  const match = stepId.match(/^batch-(\d+)-/);
  return match ? `batch-row-${match[1]}` : null;
}

function isBatchJob(steps: WorkflowStep[]): boolean {
  return steps.some((step) => step.id.startsWith("batch-"));
}

function resolveFlow(stepId: string): FlowKey {
  const id = stripBatchPrefix(stepId);
  if (id === "overview") return "other";
  if (
    ["copy", "list", "changeConfig", "encrypt", "strategy", "unionCreate"].includes(
      id
    )
  ) {
    return "package";
  }
  if (id.startsWith("normal-") || id.startsWith("subscription-")) {
    return "goods";
  }
  if (id.startsWith("ops-")) return "operations";
  if (id.startsWith("limit-")) return "limitStrategy";
  if (id.startsWith("gift-")) return "gift";
  if (id.startsWith("lt-")) return "longTermGift";
  return "other";
}

function pickGroupStatus(steps: WorkflowStep[]): WorkflowStep["status"] {
  if (steps.some((step) => step.status === "running")) return "running";
  if (steps.some((step) => step.status === "fail")) return "fail";
  if (steps.some((step) => step.status === "warn")) return "warn";
  if (steps.some((step) => step.status === "pending")) return "pending";
  return "ok";
}

function buildStepItems(
  groupSteps: WorkflowStep[],
  logsByStep: Map<string, RequestLogEntry[]>,
  viewStepLogs: (stepId: string) => void
) {
  return groupSteps.map((step) => {
    const logs = logsByStep.get(step.id) ?? [];
    return {
      key: step.id,
      label: (
        <div className="collapse-panel-label">
          <div className="collapse-panel-label-main">
            <Space wrap size={[8, 4]}>
              <Tag color={STATUS_COLOR[step.status] ?? "default"}>
                {step.status}
              </Tag>
              <Typography.Text strong>{step.name}</Typography.Text>
              {step.message && (
                <Typography.Text type="secondary">{step.message}</Typography.Text>
              )}
            </Space>
          </div>
          <div
            className="collapse-panel-label-extra"
            onClick={(e) => e.stopPropagation()}
          >
            <Space wrap size={[8, 4]}>
              <Typography.Text type="secondary">{logs.length} 个接口</Typography.Text>
              {logs.length > 0 && (
                <Button
                  type="link"
                  size="small"
                  onClick={() => viewStepLogs(step.id)}
                >
                  在接口日志中查看
                </Button>
              )}
            </Space>
          </div>
        </div>
      ),
      children: <RequestLogList logs={logs} />,
    };
  });
}

function buildGroupItem(
  key: string,
  title: string,
  groupSteps: WorkflowStep[],
  logsByStep: Map<string, RequestLogEntry[]>,
  viewStepLogs: (stepId: string) => void
) {
  const groupStatus = pickGroupStatus(groupSteps);
  const totalLogs = groupSteps.reduce(
    (sum, step) => sum + (logsByStep.get(step.id)?.length ?? 0),
    0
  );

  return {
    key,
    label: (
      <div className="collapse-panel-label">
        <div className="collapse-panel-label-main">
          <Space wrap size={[8, 4]}>
            <Tag color={STATUS_COLOR[groupStatus] ?? "default"}>{groupStatus}</Tag>
            <Typography.Text strong>{title}</Typography.Text>
          </Space>
        </div>
        <div className="collapse-panel-label-extra">
          <Typography.Text type="secondary">
            {groupSteps.length} 步，{totalLogs} 个接口
          </Typography.Text>
        </div>
      </div>
    ),
    children: (
      <Collapse
        className="collapse-panel-stable"
        size="small"
        items={buildStepItems(groupSteps, logsByStep, viewStepLogs)}
      />
    ),
  };
}

export default function StepExecutionPanel({ steps, logsByStep }: Props) {
  const { viewStepLogs } = useJobContext();

  let topLevelItems;

  if (isBatchJob(steps)) {
    const rowMap = new Map<string, WorkflowStep[]>();
    for (const step of steps) {
      const rowKey = getBatchRowKey(step.id) ?? "batch-row-other";
      const list = rowMap.get(rowKey);
      if (list) list.push(step);
      else rowMap.set(rowKey, [step]);
    }

    topLevelItems = [...rowMap.entries()]
      .sort(([a], [b]) => {
        const ai = Number(a.replace("batch-row-", ""));
        const bi = Number(b.replace("batch-row-", ""));
        return ai - bi;
      })
      .map(([rowKey, rowSteps]) => {
        const overview = rowSteps.find((step) => step.id.endsWith("-overview"));
        const title = overview?.name.replace(/ (开始执行|完成|失败)$/, "") ?? rowKey;
        return buildGroupItem(rowKey, title, rowSteps, logsByStep, viewStepLogs);
      });
  } else {
    const flowMap = new Map<FlowKey, WorkflowStep[]>();
    for (const step of steps) {
      const key = resolveFlow(step.id);
      const list = flowMap.get(key);
      if (list) list.push(step);
      else flowMap.set(key, [step]);
    }

    topLevelItems = FLOW_ORDER.filter((key) => flowMap.has(key)).map((key) =>
      buildGroupItem(
        key,
        FLOW_LABEL[key],
        flowMap.get(key) ?? [],
        logsByStep,
        viewStepLogs
      )
    );
  }

  return (
    <Card title="执行日志">
      <Collapse className="collapse-panel-stable" items={topLevelItems} />
    </Card>
  );
}
