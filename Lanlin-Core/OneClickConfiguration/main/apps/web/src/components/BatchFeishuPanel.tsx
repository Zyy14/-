import { useEffect, useMemo, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Checkbox,
  Input,
  Progress,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import type {
  ConfigSummary,
  FeishuBitableGroupOption,
  FeishuBitablePreviewRow,
  OneClickBatchRunOptions,
  OneClickFormInput,
  RequestLogEntry,
  WorkflowStep,
} from "../api";
import type { BatchProgress } from "../utils/batch-progress";
import {
  patchRunOption,
  type OneClickRunOptionKey,
} from "../utils/one-click-run-options";
import {
  countBatchRowLogs,
  getBatchRowStatus,
} from "../utils/batch-row-execution";
import { listFeishuBitableGroups, previewFeishuBitable } from "../api";
import BatchRowExecutionDetail from "./BatchRowExecutionDetail";

interface BatchFeishuPanelProps {
  config: ConfigSummary | null;
  onFillForm: (input: OneClickFormInput, formalDomains?: string) => void;
  onBatchRun: (
    rows: OneClickFormInput[],
    options: OneClickBatchRunOptions,
    recordIds: string[]
  ) => Promise<void>;
  batchRunning: boolean;
  batchProgress?: BatchProgress | null;
  batchSteps?: WorkflowStep[];
  batchLogsByStep?: Map<string, RequestLogEntry[]>;
  runOptions: OneClickBatchRunOptions;
  onRunOptionsChange: (options: OneClickBatchRunOptions) => void;
}

const BATCH_STATUS_LABEL: Record<string, string> = {
  pending: "等待",
  running: "执行中",
  ok: "完成",
  warn: "警告",
  fail: "失败",
};

const BATCH_STATUS_COLOR: Record<string, string> = {
  pending: "default",
  running: "processing",
  ok: "success",
  warn: "warning",
  fail: "error",
};

function rowToFormInput(row: FeishuBitablePreviewRow): OneClickFormInput {
  if (!row.input) {
    throw new Error("该行无可用的配置数据");
  }
  const input = row.input;
  return {
    pkgCode: input.pkgCode,
    templatePkgCode: input.templatePkgCode,
    ggAccount: input.ggAccount,
    appName: input.appName,
    packageName: input.packageName,
    nickname: input.nickname,
    appDomain: input.appDomain,
    logDomain: input.logDomain,
    version: input.version,
    strategyNameContains: input.strategyNameContains,
    templateNormalGoodsRange: input.templateNormalGoodsRange,
    templateSubscriptionGoodsRange: input.templateSubscriptionGoodsRange,
    targetNormalGoodsRange: input.targetNormalGoodsRange,
    targetSubscriptionGoodsRange: input.targetSubscriptionGoodsRange,
    limitStrategyRemark: input.limitStrategyRemark,
    ggAppIndex: input.ggAppIndex,
    fbId: input.fbId,
    fbToken: input.fbToken,
  };
}

function CellText({ value }: { value?: string | null }) {
  if (!value?.trim()) return <>—</>;
  return <span className="batch-feishu-cell-text">{value}</span>;
}

export default function BatchFeishuPanel({
  config,
  onFillForm,
  onBatchRun,
  batchRunning,
  batchProgress,
  batchSteps = [],
  batchLogsByStep = new Map(),
  runOptions,
  onRunOptionsChange,
}: BatchFeishuPanelProps) {
  const [bitableUrl, setBitableUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [groupsLoading, setGroupsLoading] = useState(false);
  const [rows, setRows] = useState<FeishuBitablePreviewRow[]>([]);
  const [groups, setGroups] = useState<FeishuBitableGroupOption[]>([]);
  const [groupFieldName, setGroupFieldName] = useState<string>();
  const [selectedGroupFilter, setSelectedGroupFilter] = useState<string>();
  const [selectedRowKeys, setSelectedRowKeys] = useState<string[]>([]);
  const [batchRunRecordIds, setBatchRunRecordIds] = useState<string[]>([]);
  const [expandedRowKeys, setExpandedRowKeys] = useState<string[]>([]);
  const [tablePage, setTablePage] = useState(1);
  const [tablePageSize, setTablePageSize] = useState(10);

  const feishuConfigured = config?.feishu?.configured ?? false;
  const selectableKeys = useMemo(
    () => rows.filter((row) => row.ok).map((row) => row.recordId),
    [rows]
  );

  const batchRecordIndex = useMemo(() => {
    const map = new Map<string, number>();
    batchRunRecordIds.forEach((recordId, index) => {
      map.set(recordId, index);
    });
    return map;
  }, [batchRunRecordIds]);

  useEffect(() => {
    if (!batchRunning || !batchProgress) return;
    const recordId = batchRunRecordIds[batchProgress.current - 1];
    if (!recordId) return;
    setExpandedRowKeys((prev) =>
      prev.includes(recordId) ? prev : [...prev, recordId]
    );
  }, [batchRunning, batchProgress, batchRunRecordIds]);

  const syncRequestBody = (includeGroupFilter = true) => ({
    bitableUrl: bitableUrl.trim() || undefined,
    groupFieldName,
    groupFilter:
      includeGroupFilter && selectedGroupFilter
        ? selectedGroupFilter
        : undefined,
  });

  const handleLoadGroups = async () => {
    if (!feishuConfigured) {
      message.error("请先在 config/config.local.yaml 配置 feishu.appId 与 feishu.appSecret");
      return;
    }

    setGroupsLoading(true);
    try {
      const result = await listFeishuBitableGroups(syncRequestBody(false));
      setGroups(result.groups);
      setGroupFieldName(result.groupFieldName);
      if (result.groups.length === 0) {
        message.info(
          result.groupFieldName
            ? "未找到任何分组值"
            : "表格中未识别到「分组 / 日期」列，可在配置中指定 feishu.bitable.groupFieldName"
        );
      } else {
        message.success(
          `已加载 ${result.groups.length} 个分组${result.groupFieldName ? `（列：${result.groupFieldName}）` : ""}`
        );
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : "加载分组失败");
    } finally {
      setGroupsLoading(false);
    }
  };

  const handleSync = async () => {
    if (!feishuConfigured) {
      message.error("请先在 config/config.local.yaml 配置 feishu.appId 与 feishu.appSecret");
      return;
    }

    setLoading(true);
    try {
      const result = await previewFeishuBitable(syncRequestBody());
      setRows(result.rows);
      // 按分组同步时 API 只返回当前分组，勿覆盖已加载的完整分组列表
      if (result.groups.length > 0 && !result.groupFilter) {
        setGroups(result.groups);
      }
      if (result.groupFieldName) {
        setGroupFieldName(result.groupFieldName);
      }
      setTablePage(1);
      setSelectedRowKeys(result.rows.filter((row) => row.ok).map((row) => row.recordId));
      const okCount = result.rows.filter((r) => r.ok).length;
      const failCount = result.rows.length - okCount;
      const selectedGroup = groups.find(
        (g) => g.filterValue === result.groupFilter
      );
      const groupHint = result.groupFilter
        ? `（分组：${selectedGroup?.display ?? result.groupFilter}）`
        : "";
      const summary = `已同步 ${result.rows.length} 条${groupHint}，${okCount} 条校验通过`;
      if (failCount > 0) {
        message.warning(`${summary}，${failCount} 条失败（见表格「错误」列）`);
      } else {
        message.success(summary);
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : "同步失败");
    } finally {
      setLoading(false);
    }
  };

  const handleFill = (row: FeishuBitablePreviewRow) => {
    try {
      onFillForm(rowToFormInput(row), row.formalDomains);
    } catch (err) {
      message.error(err instanceof Error ? err.message : "填入失败");
    }
  };

  const handleBatchRun = async () => {
    const selectedRows = rows.filter((row) => selectedRowKeys.includes(row.recordId));
    if (selectedRows.length === 0) {
      message.warning("请至少勾选 1 条校验通过的记录");
      return;
    }

    const invalid = selectedRows.find((row) => !row.ok || !row.input);
    if (invalid) {
      message.error(`第 ${invalid.rowIndex} 行校验未通过，无法批量执行`);
      return;
    }

    try {
      const recordIds = selectedRows.map((row) => row.recordId);
      setBatchRunRecordIds(recordIds);
      setExpandedRowKeys([]);
      await onBatchRun(
        selectedRows.map((row) => rowToFormInput(row)),
        runOptions,
        recordIds
      );
    } catch (err) {
      message.error(err instanceof Error ? err.message : "批量启动失败");
    }
  };

  const updateRunOption = (
    key: OneClickRunOptionKey,
    checked: boolean
  ) => {
    onRunOptionsChange(patchRunOption(runOptions, key, checked));
  };

  return (
    <Card title="飞书多维表格批量导入" size="small">
      <Typography.Paragraph type="secondary">
        从飞书多维表格拉取记录并校验（「域名信息」列可含说明头，后接 4 行 app/h5/im/log）。「商品Code」填
        start-end；「订阅Code」支持多行价格+code 文本并自动合并区间。表格中可添加「分组」或「日期」列，按分组筛选后同步；可勾选多条后串行执行一键配置，遇错即停。批量执行时可在表格行展开查看步骤与接口日志。
      </Typography.Paragraph>

      {!feishuConfigured && (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 16 }}
          message="未配置飞书应用"
          description="请在 config/config.local.yaml 中配置 feishu.appId、feishu.appSecret，并将应用添加为表格协作者。"
        />
      )}

      <Space direction="vertical" style={{ width: "100%" }} size="middle">
        <Space.Compact style={{ width: "100%" }}>
          <Input
            placeholder={
              config?.feishu?.bitable
                ? `可选：粘贴表格 URL；默认使用配置中的 appToken/tableId`
                : "粘贴飞书多维表格 URL（含 app_token 与 table_id）"
            }
            value={bitableUrl}
            onChange={(e) => setBitableUrl(e.target.value)}
            onPressEnter={() => void handleSync()}
            disabled={batchRunning}
          />
          <Button
            type="primary"
            loading={loading}
            disabled={batchRunning}
            onClick={() => void handleSync()}
          >
            同步
          </Button>
        </Space.Compact>

        <Space wrap align="start">
          <Select
            allowClear
            showSearch
            placeholder={
              groups.length > 0
                ? "按分组筛选（可选）"
                : "按分组筛选（请先加载分组）"
            }
            style={{ minWidth: 220 }}
            value={selectedGroupFilter}
            disabled={batchRunning || groups.length === 0}
            optionFilterProp="label"
            options={groups.map((group) => ({
              value: group.filterValue,
              label: group.display,
            }))}
            onChange={(value) => setSelectedGroupFilter(value)}
          />
          <Button
            loading={groupsLoading}
            disabled={batchRunning}
            onClick={() => void handleLoadGroups()}
          >
            加载分组
          </Button>
          {groupFieldName ? (
            <Typography.Text type="secondary">
              分组列：{groupFieldName}
            </Typography.Text>
          ) : null}
        </Space>

        {config?.feishu?.bitable && (
          <Typography.Text type="secondary">
            默认表格：
            {config.feishu.bitable.url ??
              `${config.feishu.bitable.appToken} / ${config.feishu.bitable.tableId}${
                config.feishu.bitable.viewId
                  ? ` / view ${config.feishu.bitable.viewId}`
                  : ""
              }`}
          </Typography.Text>
        )}

        {rows.length > 0 && (
          <>
            <Space wrap>
              <Checkbox
                checked={runOptions.skipCopy}
                disabled={batchRunning}
                onChange={(e) => updateRunOption("skipCopy", e.target.checked)}
              >
                跳过复制策略
              </Checkbox>
              <Checkbox
                checked={runOptions.runPackage !== false}
                disabled={batchRunning}
                onChange={(e) => updateRunOption("runPackage", e.target.checked)}
              >
                包配置
              </Checkbox>
              <Checkbox
                checked={runOptions.runGoods !== false}
                disabled={batchRunning}
                onChange={(e) => updateRunOption("runGoods", e.target.checked)}
              >
                商品
              </Checkbox>
              <Checkbox
                checked={runOptions.runOperations !== false}
                disabled={batchRunning}
                onChange={(e) => updateRunOption("runOperations", e.target.checked)}
              >
                运营
              </Checkbox>
              <Checkbox
                checked={runOptions.runLimitStrategy !== false}
                disabled={batchRunning}
                onChange={(e) => updateRunOption("runLimitStrategy", e.target.checked)}
              >
                包限制策略
              </Checkbox>
              <Checkbox
                checked={runOptions.runGift !== false}
                disabled={batchRunning}
                onChange={(e) => updateRunOption("runGift", e.target.checked)}
              >
                礼物
              </Checkbox>
              <Checkbox
                checked={runOptions.runLongTermGift !== false}
                disabled={batchRunning}
                onChange={(e) => updateRunOption("runLongTermGift", e.target.checked)}
              >
                长期礼物
              </Checkbox>
            </Space>

            <Space wrap>
              <Button
                type="primary"
                disabled={batchRunning || selectedRowKeys.length === 0}
                loading={batchRunning}
                onClick={() => void handleBatchRun()}
              >
                批量一键配置（{selectedRowKeys.length} 条）
              </Button>
              <Button
                disabled={batchRunning}
                onClick={() => setSelectedRowKeys(selectableKeys)}
              >
                全选可执行
              </Button>
              <Button
                disabled={batchRunning}
                onClick={() => setSelectedRowKeys([])}
              >
                清空选择
              </Button>
            </Space>

            {batchProgress && batchRunning && (
              <Alert
                type="info"
                showIcon
                message={
                  <Space wrap>
                    <span>
                      正在配置：
                      <Typography.Text strong>{batchProgress.pkgCode || "—"}</Typography.Text>
                    </span>
                    <Tag color="processing">
                      {batchProgress.current}/{batchProgress.total}
                    </Tag>
                  </Space>
                }
                description={
                  <Space direction="vertical" style={{ width: "100%" }} size="small">
                    {batchProgress.currentStepName ? (
                      <Typography.Text type="secondary">
                        当前步骤：{batchProgress.currentStepName}
                      </Typography.Text>
                    ) : null}
                    <Progress
                      percent={Math.round(
                        (batchProgress.completed / batchProgress.total) * 100
                      )}
                      status="active"
                      format={() =>
                        `${batchProgress.completed}/${batchProgress.total} 已完成，正在执行第 ${batchProgress.current} 个`
                      }
                    />
                  </Space>
                }
              />
            )}

            <div className="batch-feishu-table-wrap">
              <Table
                size="small"
                rowKey="recordId"
                tableLayout="auto"
                scroll={{ x: "max-content" }}
                expandable={
                  batchRunRecordIds.length > 0
                    ? {
                        expandedRowKeys,
                        onExpandedRowsChange: (keys) =>
                          setExpandedRowKeys(keys as string[]),
                        rowExpandable: (row) =>
                          batchRecordIndex.has(row.recordId),
                        expandedRowRender: (row) => {
                          const batchIndex = batchRecordIndex.get(row.recordId);
                          if (batchIndex === undefined) return null;
                          return (
                            <BatchRowExecutionDetail
                              batchIndex={batchIndex}
                              steps={batchSteps}
                              logsByStep={batchLogsByStep}
                            />
                          );
                        },
                      }
                    : undefined
                }
                pagination={{
                  current: tablePage,
                  pageSize: tablePageSize,
                  showSizeChanger: true,
                  pageSizeOptions: ["10", "20", "50", "100"],
                  onChange: (page, pageSize) => {
                    setTablePage(page);
                    setTablePageSize(pageSize);
                  },
                }}
                dataSource={rows}
                rowSelection={{
                  selectedRowKeys,
                  onChange: (keys) => setSelectedRowKeys(keys as string[]),
                  getCheckboxProps: (row) => ({
                    disabled: batchRunning || !row.ok,
                  }),
                }}
                columns={[
                  {
                    title: "#",
                    dataIndex: "rowIndex",
                    width: 48,
                    fixed: "left",
                  },
                  {
                    title: "包名",
                    dataIndex: ["preview", "pkgCode"],
                    minWidth: 200,
                    render: (value: string) => <CellText value={value} />,
                  },
                  {
                    title: "GG账号",
                    dataIndex: ["preview", "ggAccount"],
                    minWidth: 80,
                    render: (value: string) => <CellText value={value} />,
                  },
                  {
                    title: "app名称",
                    dataIndex: ["preview", "appName"],
                    minWidth: 100,
                    render: (value: string) => <CellText value={value} />,
                  },
                  {
                    title: "应用名",
                    dataIndex: ["preview", "packageName"],
                    minWidth: 160,
                    render: (value: string) => <CellText value={value} />,
                  },
                  {
                    title: "投放表名",
                    dataIndex: ["preview", "nickname"],
                    minWidth: 180,
                    render: (value: string) => <CellText value={value} />,
                  },
                  ...(groupFieldName
                    ? [
                        {
                          title: groupFieldName,
                          dataIndex: "syncGroup",
                          minWidth: 120,
                          render: (value: string) => <CellText value={value} />,
                        },
                      ]
                    : []),
                  {
                    title: "域名信息",
                    key: "formalDomains",
                    minWidth: 240,
                    render: (_, row) => {
                      const text =
                        row.formalDomains ?? row.preview.formalDomains ?? "";
                      if (!text.trim()) return "—";
                      return (
                        <div className="batch-feishu-cell-text batch-feishu-domains">
                          {text}
                        </div>
                      );
                    },
                  },
                  {
                    title: "状态",
                    key: "status",
                    width: 80,
                    render: (_, row) =>
                      row.ok ? (
                        <Tag color="success">可执行</Tag>
                      ) : (
                        <Tag color="error">失败</Tag>
                      ),
                  },
                  ...(batchRunRecordIds.length > 0
                    ? [
                        {
                          title: "执行",
                          key: "batchStatus",
                          width: 96,
                          render: (_: unknown, row: FeishuBitablePreviewRow) => {
                            const batchIndex = batchRecordIndex.get(row.recordId);
                            if (batchIndex === undefined) return "—";
                            const status = getBatchRowStatus(batchSteps, batchIndex);
                            if (!status) {
                              return <Tag>等待</Tag>;
                            }
                            const logCount = countBatchRowLogs(
                              batchSteps,
                              batchIndex,
                              batchLogsByStep
                            );
                            return (
                              <Space direction="vertical" size={2}>
                                <Tag color={BATCH_STATUS_COLOR[status] ?? "default"}>
                                  {BATCH_STATUS_LABEL[status] ?? status}
                                </Tag>
                                {logCount > 0 ? (
                                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                                    {logCount} 个接口
                                  </Typography.Text>
                                ) : null}
                              </Space>
                            );
                          },
                        },
                      ]
                    : []),
                  {
                    title: "错误",
                    dataIndex: "error",
                    width: 300,
                    render: (error: string | undefined) =>
                      error ? (
                        <Typography.Text type="danger" className="batch-feishu-cell-text">
                          {error}
                        </Typography.Text>
                      ) : (
                        "—"
                      ),
                  },
                  {
                    title: "操作",
                    key: "action",
                    width: 96,
                    fixed: "right",
                    render: (_, row) => (
                      <Button
                        type="link"
                        size="small"
                        disabled={batchRunning || !row.ok}
                        onClick={() => handleFill(row)}
                      >
                        填入表单
                      </Button>
                    ),
                  },
                ]}
              />
            </div>
          </>
        )}
      </Space>
    </Card>
  );
}
