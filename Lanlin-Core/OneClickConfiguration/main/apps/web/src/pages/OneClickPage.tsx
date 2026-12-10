import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  formalDomainsToAppLog,
  parseFormalDomainLines,
} from "@be-config/shared/formal-domains";
import { normalizeSimpleCodeRangeSpec } from "@be-config/shared/code-range";
import { buildPackageName, buildNickname, normalizeGgAccount } from "@be-config/shared/validate-input";
import {
  Alert,
  App,
  Button,
  Card,
  Checkbox,
  Col,
  Collapse,
  Form,
  Input,
  Row,
  Select,
  Space,
  Typography,
  message,
} from "antd";
import type {
  ConfigSummary,
  OneClickBatchRunOptions,
  OneClickFormInput,
  RequestLogEntry,
  WorkflowStep,
} from "../api";
import {
  getConfigSummary,
  runOneClickBatchJob,
  runOneClickJob,
  streamJob,
} from "../api";
import StepExecutionPanel from "../components/StepExecutionPanel";
import BatchFeishuPanel from "../components/BatchFeishuPanel";
import { deriveBatchProgress } from "../utils/batch-progress";
import {
  DEFAULT_ONE_CLICK_RUN_OPTIONS,
  patchRunOption,
  type OneClickRunOptionKey,
} from "../utils/one-click-run-options";
import { useJobContext } from "../context/JobContext";

function appendRequestLog(
  prev: Map<string, RequestLogEntry[]>,
  entry: RequestLogEntry
): Map<string, RequestLogEntry[]> {
  if (!entry.stepId) return prev;
  const next = new Map(prev);
  const list = [...(next.get(entry.stepId) ?? [])];
  const idx = list.findIndex((l) => l.id === entry.id);
  if (idx >= 0) list[idx] = entry;
  else list.push(entry);
  next.set(entry.stepId, list);
  return next;
}

const FORMAL_DOMAINS_PLACEHOLDER = `trail.careerpulse.life
iframewrap.careerpulse.life
stream.careerpulse.life
logtracker.careerpulse.life`;

const ONE_CLICK_FORM_KEY = "one-click-form";

type JobKind = "single" | "batch";

interface JobCompleteBanner {
  type: "success" | "warning" | "error";
  title: string;
  description?: string;
}

export default function OneClickPage() {
  const { notification } = App.useApp();
  const { setCurrentJobId, setJobSteps } = useJobContext();
  const [config, setConfig] = useState<ConfigSummary | null>(null);
  const [steps, setSteps] = useState<WorkflowStep[]>([]);
  const [logsByStep, setLogsByStep] = useState<Map<string, RequestLogEntry[]>>(
    () => new Map()
  );
  const [running, setRunning] = useState(false);
  const [batchRunTotal, setBatchRunTotal] = useState(0);
  const [oneClickFormExpanded, setOneClickFormExpanded] = useState(false);
  const [runOptions, setRunOptions] = useState(DEFAULT_ONE_CLICK_RUN_OPTIONS);
  const [jobCompleteBanner, setJobCompleteBanner] =
    useState<JobCompleteBanner | null>(null);
  const [form] = Form.useForm();
  const streamCleanupRef = useRef<(() => void) | null>(null);
  const stepsRef = useRef<WorkflowStep[]>([]);
  const jobKindRef = useRef<JobKind>("single");
  const batchTotalRef = useRef(1);
  const lastAutoLimitRemarkRef = useRef<string | null>(null);
  const lastAutoPackageNameRef = useRef<string | null>(null);
  const lastAutoNicknameRef = useRef<string | null>(null);
  const oneClickFormSectionRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    return () => {
      streamCleanupRef.current?.();
    };
  }, []);

  useEffect(() => {
    stepsRef.current = steps;
  }, [steps]);

  useEffect(() => {
    setJobSteps(steps);
  }, [steps, setJobSteps]);

  useEffect(() => {
    void getConfigSummary()
      .then((c) => {
        setConfig(c);
        form.setFieldsValue({
          templatePkgCode: c.templatePkgCode,
          strategyNameContains:
            c.strategyNameContains.includes(c.defaultStrategyNameContains)
              ? c.defaultStrategyNameContains
              : c.strategyNameContains[0],
          templateNormalGoodsRange: c.templateNormalGoodsRange,
          templateSubscriptionGoodsRange: c.templateSubscriptionGoodsRange,
        });
      })
      .catch((err) =>
        message.error(err instanceof Error ? err.message : "加载配置失败")
      );
  }, [form]);

  const syncLimitStrategyRemark = (gg: string) => {
    const trimmed = gg.trim();
    if (!trimmed) return;
    const current = form.getFieldValue("limitStrategyRemark") as string | undefined;
    const currentTrimmed = current?.trim() ?? "";
    const lastAuto = lastAutoLimitRemarkRef.current;
    if (!currentTrimmed || currentTrimmed === lastAuto) {
      form.setFieldValue("limitStrategyRemark", trimmed);
      lastAutoLimitRemarkRef.current = trimmed;
    }
  };

  const syncDerivedNames = () => {
    const rawGg = form.getFieldValue("ggAccount") as string | undefined;
    const app = form.getFieldValue("appName") as string | undefined;
    const appIndex = form.getFieldValue("ggAppIndex") as string | undefined;
    if (rawGg?.trim()) {
      const normalizedGg = normalizeGgAccount(rawGg);
      if (normalizedGg !== rawGg.trim()) {
        form.setFieldValue("ggAccount", normalizedGg);
      }
      syncLimitStrategyRemark(normalizedGg);
    }
    const gg = normalizeGgAccount(String(rawGg ?? ""));
    if (gg && app?.trim()) {
      const nextNickname = buildNickname(gg, app);
      const current = form.getFieldValue("nickname") as string | undefined;
      const currentTrimmed = current?.trim() ?? "";
      const lastAuto = lastAutoNicknameRef.current;
      if (!currentTrimmed || currentTrimmed === lastAuto) {
        form.setFieldValue("nickname", nextNickname);
        lastAutoNicknameRef.current = nextNickname;
      }
    }
    if (gg && app?.trim() && appIndex?.trim()) {
      const nextPackageName = buildPackageName(gg, appIndex, app);
      const currentPackageName = form.getFieldValue("packageName") as
        | string
        | undefined;
      const packageNameTrimmed = currentPackageName?.trim() ?? "";
      const lastAutoPackageName = lastAutoPackageNameRef.current;
      if (!packageNameTrimmed || packageNameTrimmed === lastAutoPackageName) {
        form.setFieldValue("packageName", nextPackageName);
        lastAutoPackageNameRef.current = nextPackageName;
      }
    }
  };

  const updateStep = useCallback((step: WorkflowStep) => {
    setSteps((prev) => {
      const next = [...prev];
      const idx = next.findIndex((s) => s.id === step.id);
      if (idx >= 0) next[idx] = step;
      else next.push(step);
      stepsRef.current = next;
      return next;
    });
  }, []);

  const updateRequest = useCallback((entry: RequestLogEntry) => {
    setLogsByStep((prev) => appendRequestLog(prev, entry));
  }, []);

  const handleRunFailed = () => {
    message.warning("请完善表单必填项后再提交");
  };

  const showJobCompleteNotice = useCallback(
    (status: string, error?: string) => {
      const currentSteps = stepsRef.current;
      const hasFail = currentSteps.some((s) => s.status === "fail");
      const hasWarn = currentSteps.some((s) => s.status === "warn");
      const isBatch = jobKindRef.current === "batch";
      const total = batchTotalRef.current;
      const taskLabel = isBatch ? "批量一键配置" : "一键配置";

      if (status === "error") {
        const msg = error ?? "执行失败";
        notification.error({
          message: `${taskLabel}已结束`,
          description: msg,
          duration: 8,
        });
        setJobCompleteBanner({
          type: "error",
          title: `${taskLabel}失败`,
          description: msg,
        });
        return;
      }

      if (hasFail) {
        const description = isBatch
          ? `共 ${total} 条，存在失败步骤，请查看执行日志`
          : "存在失败步骤，请查看执行日志";
        notification.error({
          message: `${taskLabel}已完成`,
          description,
          duration: 8,
        });
        setJobCompleteBanner({
          type: "error",
          title: `${taskLabel}完成（有失败）`,
          description,
        });
        return;
      }

      if (hasWarn) {
        const description = isBatch
          ? `共 ${total} 条已全部执行，部分步骤有警告`
          : "所有步骤已执行，部分步骤有警告";
        notification.warning({
          message: `${taskLabel}已完成`,
          description,
          duration: 8,
        });
        setJobCompleteBanner({
          type: "warning",
          title: `${taskLabel}完成（有警告）`,
          description,
        });
        return;
      }

      const description = isBatch
        ? `共 ${total} 条已全部执行完成`
        : "所有步骤已成功执行";
      notification.success({
        message: `${taskLabel}已完成`,
        description,
        duration: 5,
      });
      setJobCompleteBanner({
        type: "success",
        title: `${taskLabel}完成`,
        description,
      });
    },
    [notification]
  );

  const handleJobDone = useCallback(
    ({ status, error }: { status: string; error?: string }) => {
      setRunning(false);
      streamCleanupRef.current = null;
      window.setTimeout(() => {
        if (status === "error") {
          showJobCompleteNotice(status, error ?? "执行失败");
          return;
        }
        showJobCompleteNotice(status, error);
      }, 0);
    },
    [showJobCompleteNotice]
  );

  const batchProgress = useMemo(() => {
    if (!running || batchRunTotal <= 0) return null;
    const derived = deriveBatchProgress(steps);
    if (derived) return derived;
    return {
      current: 1,
      total: batchRunTotal,
      pkgCode: "",
      completed: 0,
    };
  }, [running, batchRunTotal, steps]);

  const updateRunOption = useCallback(
    (key: OneClickRunOptionKey, checked: boolean) => {
      setRunOptions((prev) => patchRunOption(prev, key, checked));
    },
    []
  );

  const handleRun = async (values: Record<string, unknown>) => {
    streamCleanupRef.current?.();
    jobKindRef.current = "single";
    batchTotalRef.current = 1;
    setBatchRunTotal(0);
    setRunning(true);
    setJobCompleteBanner(null);
    setSteps([]);
    setJobSteps([]);
    setLogsByStep(new Map());
    try {
      const { appDomain, logDomain } = formalDomainsToAppLog(
        parseFormalDomainLines(String(values.formalDomains).trim())
      );

      const { jobId } = await runOneClickJob({
        pkgCode: String(values.pkgCode).trim(),
        templatePkgCode: String(values.templatePkgCode).trim(),
        ggAccount: String(values.ggAccount).trim(),
        appName: String(values.appName).trim(),
        packageName: String(values.packageName).trim(),
        nickname: String(values.nickname).trim(),
        appDomain,
        logDomain,
        version: String(values.version).trim(),
        strategyNameContains: String(values.strategyNameContains).trim(),
        templateNormalGoodsRange: String(values.templateNormalGoodsRange).trim(),
        templateSubscriptionGoodsRange: String(
          values.templateSubscriptionGoodsRange
        ).trim(),
        targetNormalGoodsRange: normalizeSimpleCodeRangeSpec(
          String(values.targetNormalGoodsRange)
        ),
        targetSubscriptionGoodsRange: normalizeSimpleCodeRangeSpec(
          String(values.targetSubscriptionGoodsRange)
        ),
        limitStrategyRemark: values.limitStrategyRemark
          ? String(values.limitStrategyRemark).trim()
          : "",
        ggAppIndex: values.ggAppIndex
          ? String(values.ggAppIndex).trim()
          : undefined,
        fbId: values.fbId ? String(values.fbId).trim() : undefined,
        fbToken: values.fbToken ? String(values.fbToken).trim() : undefined,
        skipCopy: Boolean(runOptions.skipCopy),
        runPackage: runOptions.runPackage !== false,
        runGoods: runOptions.runGoods !== false,
        runOperations: runOptions.runOperations !== false,
        runLimitStrategy: runOptions.runLimitStrategy !== false,
        runGift: runOptions.runGift !== false,
        runLongTermGift: runOptions.runLongTermGift !== false,
      });

      setCurrentJobId(jobId);

      streamCleanupRef.current = streamJob(
        jobId,
        updateStep,
        handleJobDone,
        updateRequest
      );
    } catch (err) {
      setRunning(false);
      streamCleanupRef.current = null;
      message.error(err instanceof Error ? err.message : "启动失败");
    }
  };

  const handleFillFromFeishu = useCallback(
    (input: OneClickFormInput, formalDomains?: string) => {
      form.setFieldsValue({
        ...input,
        formalDomains:
          formalDomains ??
          [input.appDomain, "", "", input.logDomain].join("\n"),
      });
      lastAutoLimitRemarkRef.current = input.limitStrategyRemark ?? null;
      lastAutoPackageNameRef.current = input.packageName;
      lastAutoNicknameRef.current = input.nickname;
      setOneClickFormExpanded(true);
      window.requestAnimationFrame(() => {
        oneClickFormSectionRef.current?.scrollIntoView({
          behavior: "smooth",
          block: "start",
        });
      });
      message.success("已从飞书表格填入表单");
    },
    [form]
  );

  const handleBatchRun = useCallback(
    async (
      rows: OneClickFormInput[],
      options: OneClickBatchRunOptions,
      _recordIds: string[]
    ) => {
      streamCleanupRef.current?.();
      jobKindRef.current = "batch";
      batchTotalRef.current = rows.length;
      setBatchRunTotal(rows.length);
      setRunning(true);
      setJobCompleteBanner(null);
      setSteps([]);
      setJobSteps([]);
      setLogsByStep(new Map());

      try {
        const { jobId } = await runOneClickBatchJob({ rows, ...options });
        setCurrentJobId(jobId);
        streamCleanupRef.current = streamJob(
          jobId,
          updateStep,
          handleJobDone,
          updateRequest
        );
        message.info(`已启动批量任务，共 ${rows.length} 条`);
      } catch (err) {
        setRunning(false);
        streamCleanupRef.current = null;
        throw err;
      }
    },
    [handleJobDone, setCurrentJobId, setJobSteps, updateRequest, updateStep]
  );

  const isFeishuBatchJob = steps.some((step) => step.id.startsWith("batch-"));

  return (
    <Space direction="vertical" size="large" style={{ width: "100%" }}>
      <BatchFeishuPanel
        config={config}
        onFillForm={handleFillFromFeishu}
        onBatchRun={handleBatchRun}
        batchRunning={running}
        batchProgress={batchProgress}
        batchSteps={steps}
        batchLogsByStep={logsByStep}
        runOptions={runOptions}
        onRunOptionsChange={setRunOptions}
      />
      <div ref={oneClickFormSectionRef}>
        <Collapse
          bordered
          size="small"
          activeKey={oneClickFormExpanded ? [ONE_CLICK_FORM_KEY] : []}
          onChange={(keys) => {
            const nextKeys = Array.isArray(keys) ? keys : [keys];
            setOneClickFormExpanded(nextKeys.includes(ONE_CLICK_FORM_KEY));
          }}
          items={[
            {
              key: ONE_CLICK_FORM_KEY,
              label: "一键配置（全流程）",
              children: (
                <>
                  <Typography.Paragraph type="secondary">
                    提交前会自动校验数据源；GG账号会自动去除「-」（如 GG-49 → GG49）。应用名、投放表名可自定义；未填时会按 GG账号 与 app名称 自动生成建议值。
                    {config?.prices ? (
                      <>
                        {" "}
                        商品价格（默认促销 / 活动 / 触发条件）与模板商品 code 区间从配置文件读取。
                        促销 / 活动 / 触发：
                        {config.prices.defaultPromotionPrice} / {config.prices.activityProductPrice} /{" "}
                        {config.prices.triggerProductPrice}；模板普通 / 订阅：
                        {config.templateNormalGoodsRange} / {config.templateSubscriptionGoodsRange}。
                      </>
                    ) : null}
                  </Typography.Paragraph>
                  <Form
                    form={form}
                    layout="vertical"
                    scrollToFirstError
                    onFinish={handleRun}
                    onFinishFailed={handleRunFailed}
                  >
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item name="templatePkgCode" label="模板包名" rules={[{ required: true }]}>
                <Input placeholder={config?.templatePkgCode ?? "test.bigegg.android"} />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="pkgCode" label="包名" rules={[{ required: true }]}>
                <Input placeholder="safe.flowfourn.android" />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col span={6}>
              <Form.Item name="ggAccount" label="GG账号" rules={[{ required: true }]}>
                <Input onBlur={syncDerivedNames} />
              </Form.Item>
            </Col>
            <Col span={6}>
              <Form.Item name="appName" label="app名称" rules={[{ required: true }]}>
                <Input onBlur={syncDerivedNames} />
              </Form.Item>
            </Col>
            <Col span={6}>
              <Form.Item name="ggAppIndex" label="账号下的第几个app">
                <Input placeholder="1" onBlur={syncDerivedNames} />
              </Form.Item>
            </Col>
            <Col span={6}>
              <Form.Item name="packageName" label="应用名" rules={[{ required: true }]}>
                <Input />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item name="nickname" label="投放表名" rules={[{ required: true }]}>
                <Input />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item
            name="formalDomains"
            label="域名信息"
            extra="可含说明头；有效域名为 4 行，顺序 app / h5 / im / log；第 1 行作为 app 域名，第 4 行作为 log 域名"
            rules={[
              { required: true, message: "请填写域名信息" },
              {
                validator: async (_, value: string | undefined) => {
                  if (!value?.trim()) return;
                  parseFormalDomainLines(String(value));
                },
              },
            ]}
          >
            <Input.TextArea
              rows={4}
              placeholder={FORMAL_DOMAINS_PLACEHOLDER}
              style={{ fontFamily: "monospace" }}
            />
          </Form.Item>
          <Row gutter={16}>
            <Col span={8}>
              <Form.Item name="version" label="版本号" rules={[{ required: true }]}>
                <Input />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="strategyNameContains" label="包一键策略匹配" rules={[{ required: true }]}>
                <Select
                  placeholder="请选择"
                  options={(config?.strategyNameContains ?? []).map((name) => ({
                    label: name,
                    value: name,
                  }))}
                />
              </Form.Item>
            </Col>
            <Col span={4}>
              <Form.Item name="fbId" label="FBId">
                <Input />
              </Form.Item>
            </Col>
            <Col span={4}>
              <Form.Item name="fbToken" label="FBtoken">
                <Input />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="templateNormalGoodsRange" label="模板普通商品 code 区间" rules={[{ required: true }]}>
            <Input placeholder="com.qlive.thirdand 394200-394210" />
          </Form.Item>
          <Form.Item name="templateSubscriptionGoodsRange" label="模板订阅商品 code 区间" rules={[{ required: true }]}>
            <Input placeholder="com.jumpeight.android 131-133" />
          </Form.Item>
          <Form.Item name="targetNormalGoodsRange" label="配置普通商品 code 区间" rules={[{ required: true }]}>
            <Input placeholder="7230-7240" />
          </Form.Item>
          <Form.Item name="targetSubscriptionGoodsRange" label="配置订阅商品 code 区间" rules={[{ required: true }]}>
            <Input placeholder="131-133" />
          </Form.Item>
          <Form.Item
            name="limitStrategyRemark"
            label="包限制策略备注"
            extra="可选；未填时默认使用 GG 账号（飞书「可选项」列「包限制策略备注」）"
          >
            <Input placeholder="留空则使用 GG 账号" />
          </Form.Item>
          <Space wrap>
            <Checkbox
              checked={runOptions.skipCopy}
              disabled={running}
              onChange={(e) => updateRunOption("skipCopy", e.target.checked)}
            >
              跳过复制策略
            </Checkbox>
            <Checkbox
              checked={runOptions.runPackage !== false}
              disabled={running}
              onChange={(e) => updateRunOption("runPackage", e.target.checked)}
            >
              包配置
            </Checkbox>
            <Checkbox
              checked={runOptions.runGoods !== false}
              disabled={running}
              onChange={(e) => updateRunOption("runGoods", e.target.checked)}
            >
              商品
            </Checkbox>
            <Checkbox
              checked={runOptions.runOperations !== false}
              disabled={running}
              onChange={(e) => updateRunOption("runOperations", e.target.checked)}
            >
              运营
            </Checkbox>
            <Checkbox
              checked={runOptions.runLimitStrategy !== false}
              disabled={running}
              onChange={(e) =>
                updateRunOption("runLimitStrategy", e.target.checked)
              }
            >
              包限制策略
            </Checkbox>
            <Checkbox
              checked={runOptions.runGift !== false}
              disabled={running}
              onChange={(e) => updateRunOption("runGift", e.target.checked)}
            >
              礼物
            </Checkbox>
            <Checkbox
              checked={runOptions.runLongTermGift !== false}
              disabled={running}
              onChange={(e) => updateRunOption("runLongTermGift", e.target.checked)}
            >
              长期礼物
            </Checkbox>
          </Space>
          <Form.Item style={{ marginTop: 16 }}>
            <Button
              type="primary"
              htmlType="submit"
              loading={running}
              disabled={running}
              block
              size="large"
            >
              一键配置
            </Button>
          </Form.Item>
                  </Form>
                </>
              ),
            },
          ]}
        />
      </div>

      {jobCompleteBanner && (
        <Alert
          type={jobCompleteBanner.type}
          showIcon
          closable
          message={jobCompleteBanner.title}
          description={jobCompleteBanner.description}
          onClose={() => setJobCompleteBanner(null)}
        />
      )}

      {running && steps.length === 0 && batchRunTotal === 0 && (
        <Card title="执行日志" loading>
          <Typography.Text type="secondary">任务已启动，等待步骤更新…</Typography.Text>
        </Card>
      )}
      {steps.length > 0 && !isFeishuBatchJob && (
        <StepExecutionPanel steps={steps} logsByStep={logsByStep} />
      )}
    </Space>
  );
}
