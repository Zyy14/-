import { Collapse, Space, Tag, Typography } from "antd";
import type { RequestLogEntry } from "../api";

const STATUS_COLOR: Record<string, string> = {
  true: "success",
  false: "error",
};

type Props = {
  log: RequestLogEntry;
  showStepTag?: boolean;
};

export function RequestLogLabel({ log, showStepTag = false }: Props) {
  return (
    <Space wrap size={[8, 4]} style={{ maxWidth: "100%" }}>
      <Tag color={STATUS_COLOR[String(log.ok)]}>{log.ok ? "成功" : "失败"}</Tag>
      {showStepTag && log.stepName && (
        <Tag color="blue">{log.stepName}</Tag>
      )}
      <Typography.Text code>{log.method}</Typography.Text>
      <Typography.Text
        code
        style={{ wordBreak: "break-all", whiteSpace: "normal" }}
      >
        {log.url}
      </Typography.Text>
      <Typography.Text type="secondary">{log.durationMs}ms</Typography.Text>
      <Typography.Text type="secondary">{log.ts}</Typography.Text>
    </Space>
  );
}

export function RequestLogBody({ log }: { log: RequestLogEntry }) {
  return (
    <div style={{ fontSize: 12 }}>
      {log.error && (
        <Typography.Paragraph type="danger">
          错误: {log.error}
        </Typography.Paragraph>
      )}
      {log.requestBody !== undefined && (
        <>
          <Typography.Text strong>请求</Typography.Text>
          <pre style={{ overflow: "auto", maxHeight: 160 }}>
            {formatBody(log.requestBody)}
          </pre>
        </>
      )}
      {log.responseBody !== undefined && (
        <>
          <Typography.Text strong>响应</Typography.Text>
          <pre style={{ overflow: "auto", maxHeight: 240 }}>
            {formatBody(log.responseBody)}
          </pre>
        </>
      )}
      {log.status !== undefined && (
        <Typography.Text type="secondary">HTTP {log.status}</Typography.Text>
      )}
    </div>
  );
}

export function requestLogCollapseItem(
  log: RequestLogEntry,
  showStepTag = false
) {
  return {
    key: log.id,
    label: <RequestLogLabel log={log} showStepTag={showStepTag} />,
    children: <RequestLogBody log={log} />,
  };
}

export function RequestLogList({
  logs,
  showStepTag = false,
}: {
  logs: RequestLogEntry[];
  showStepTag?: boolean;
}) {
  if (logs.length === 0) {
    return (
      <Typography.Text type="secondary">该步骤暂无接口调用</Typography.Text>
    );
  }
  return (
    <Collapse
      className="collapse-panel-stable"
      size="small"
      items={logs.map((log) => requestLogCollapseItem(log, showStepTag))}
    />
  );
}

function formatBody(body: unknown): string {
  if (typeof body === "string") {
    try {
      const parsed = JSON.parse(body);
      return JSON.stringify(parsed, null, 2);
    } catch {
      return body;
    }
  }
  return JSON.stringify(body, null, 2);
}
