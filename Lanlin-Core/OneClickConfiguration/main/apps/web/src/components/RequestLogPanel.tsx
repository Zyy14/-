import { useCallback, useEffect, useState } from "react";
import {
  Button,
  Card,
  Collapse,
  Select,
  Space,
  Switch,
  Typography,
  message,
} from "antd";
import { clearRequestLogs, fetchRequestLogs } from "../api";
import { requestLogCollapseItem } from "./RequestLogItem";
import { useJobContext } from "../context/JobContext";

type Props = {
  /** 当前是否处于接口日志 Tab（用于控制自动刷新） */
  active?: boolean;
};

export default function RequestLogPanel({ active = true }: Props) {
  const {
    currentJobId,
    jobSteps,
    activeStepFilter,
    setActiveStepFilter,
  } = useJobContext();
  const [logs, setLogs] = useState<Awaited<ReturnType<typeof fetchRequestLogs>>["logs"]>([]);
  const [loading, setLoading] = useState(false);
  const [autoRefresh, setAutoRefresh] = useState(false);
  const [onlyCurrentJob, setOnlyCurrentJob] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await fetchRequestLogs({
        limit: 80,
        jobId: onlyCurrentJob && currentJobId ? currentJobId : undefined,
        stepId: activeStepFilter ?? undefined,
      });
      setLogs(data.logs);
    } catch {
      // 静默
    }
  }, [onlyCurrentJob, currentJobId, activeStepFilter]);

  useEffect(() => {
    if (active) void load();
  }, [active, load]);

  useEffect(() => {
    if (!autoRefresh || !active) return;
    const timer = setInterval(() => void load(), 2000);
    return () => clearInterval(timer);
  }, [autoRefresh, active, load]);

  const handleClear = async () => {
    setLoading(true);
    try {
      await clearRequestLogs();
      setLogs([]);
      message.success("已清空全局日志");
    } catch (err) {
      message.error(err instanceof Error ? err.message : "清空失败");
    } finally {
      setLoading(false);
    }
  };

  const stepOptions = jobSteps.map((step) => ({
    value: step.id,
    label: step.name,
  }));

  const items = logs.map((log) => requestLogCollapseItem(log, !onlyCurrentJob));

  return (
    <Card
      title="接口调用日志（测试后台）"
      extra={
        <Space wrap>
          <span>
            仅当前任务
            <Switch
              size="small"
              style={{ marginLeft: 8 }}
              checked={onlyCurrentJob}
              disabled={!currentJobId}
              onChange={setOnlyCurrentJob}
            />
          </span>
          <Select
            allowClear
            placeholder="按步骤筛选"
            style={{ minWidth: 180 }}
            value={activeStepFilter ?? undefined}
            options={stepOptions}
            disabled={!onlyCurrentJob || jobSteps.length === 0}
            onChange={(value) => setActiveStepFilter(value ?? null)}
          />
          <span>
            自动刷新
            <Switch
              size="small"
              style={{ marginLeft: 8 }}
              checked={autoRefresh}
              onChange={setAutoRefresh}
            />
          </span>
          <Button onClick={() => void load()}>刷新</Button>
          <Button loading={loading} onClick={handleClear}>
            清空
          </Button>
        </Space>
      }
    >
      <Typography.Paragraph type="secondary">
        记录本工具代理发出的每一次后台 API 请求。执行一键配置时可打开「仅当前任务」并按步骤筛选；
        也可在「执行日志」中展开步骤查看接口，或点击「在接口日志中查看」跳转至此。
        离开本 Tab 后自动刷新会停止。终端也会打印 <Typography.Text code>[后台API]</Typography.Text>。
      </Typography.Paragraph>
      {logs.length === 0 ? (
        <Typography.Text type="secondary">
          暂无记录，请先执行登录或包配置。
        </Typography.Text>
      ) : (
        <Collapse className="collapse-panel-stable" items={items} />
      )}
    </Card>
  );
}
