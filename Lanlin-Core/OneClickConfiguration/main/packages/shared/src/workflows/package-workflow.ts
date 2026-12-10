import type { ApiClient } from "../api-client.js";
import type { AppConfig } from "../config.js";
import {
  FALLBACK_PACKAGE,
  resolveDefaultStrategyName,
} from "../config-defaults.js";
import { fetchAgentNamesByPrefix } from "../market-team.js";
import { mergePackageConfigForChange } from "../package-config.js";
import type {
  PackageWorkflowCallbacks,
  PackageWorkflowInput,
  PaginatedRecords,
  PackageRecord,
  StrategyRecord,
  WorkflowStep,
} from "../types.js";

function step(
  id: string,
  name: string,
  status: WorkflowStep["status"],
  message?: string
): WorkflowStep {
  return { id, name, status, message };
}

export async function runPackageWorkflow(
  client: ApiClient,
  config: AppConfig,
  input: PackageWorkflowInput,
  callbacks?: PackageWorkflowCallbacks
): Promise<WorkflowStep[]> {
  const steps: WorkflowStep[] = [];
  const emit = (s: WorkflowStep) => {
    const idx = steps.findIndex((x) => x.id === s.id);
    if (idx >= 0) steps[idx] = s;
    else steps.push(s);
    callbacks?.onStep?.(s);
  };

  const templatePkg =
    input.templatePkgCode ?? config.package.templatePkgCode;
  const { newPkgCode, packageName, nickname } = input;

  let packageId: number | undefined;

  try {
    if (!input.skipCopy) {
      emit(step("copy", "复制策略", "running"));
      const copyRes = await client.post<boolean>(
        "/app-setting/package/copy",
        {
          oldPkgCode: templatePkg,
          newPkgCode,
          packageName,
          nickname,
          team: config.package.team,
        }
      );
      client.assertSuccess(copyRes, "复制策略");
      emit(step("copy", "复制策略", "ok", "复制成功"));
    } else {
      emit(step("copy", "复制策略", "ok", "已跳过"));
    }

    emit(step("list", "获取包配置", "running"));
    const listRes = await client.post<PaginatedRecords<PackageRecord>>(
      "/app-setting/package/list",
      { packageCode: newPkgCode, limit: 50, page: 1 }
    );
    const listData = client.assertSuccess(listRes, "获取包配置");
    const record = listData.records?.[0];
    if (!record) {
      throw new Error(`未找到包配置: ${newPkgCode}`);
    }
    packageId = record.id;
    emit(step("list", "获取包配置", "ok", `id=${record.id}`));

    emit(step("marketTeam", "获取投放团队", "running"));
    const overrides = config.package.overrides;
    let agentNames: string[];
    if (overrides?.agentNames?.length) {
      agentNames = overrides.agentNames;
      emit(
        step("marketTeam", "获取投放团队", "ok", `配置指定: ${agentNames.join(", ")}`)
      );
    } else {
      const prefix =
        overrides?.agentNamesPrefix ?? FALLBACK_PACKAGE.agentNamesPrefix;
      agentNames = await fetchAgentNamesByPrefix(client, prefix);
      emit(
        step(
          "marketTeam",
          "获取投放团队",
          "ok",
          `${agentNames.length} 项 (${prefix}*): ${agentNames.join(", ")}`
        )
      );
    }

    emit(step("changeConfig", "修改配置", "running"));
    if (!input.appDomain?.trim() || !input.logDomain?.trim()) {
      throw new Error("缺少必填项: 域名信息（app / log）");
    }
    if (!input.version?.trim()) {
      throw new Error("缺少必填项: 版本号");
    }
    const domainInput = {
      appDomain: input.appDomain,
      logDomain: input.logDomain,
      version: input.version.trim(),
      fbId: input.fbId,
      fbIdClientToken: input.fbIdClientToken,
      agentNames,
    };
    const payload = mergePackageConfigForChange(record, config, domainInput);
    const changeRes = await client.post<boolean>(
      "/app-setting/package/changeConfig",
      payload
    );
    client.assertSuccess(changeRes, "修改配置");
    emit(step("changeConfig", "修改配置", "ok"));

    if (record.isEncrypt) {
      emit(step("encrypt", "开启加密", "ok", "已开启，跳过"));
    } else {
      emit(step("encrypt", "开启加密", "running"));
      const encryptRes = await client.post<boolean>(
        "/app-setting/package/encryptSwitch",
        { id: packageId }
      );
      client.assertSuccess(encryptRes, "开启加密");
      emit(step("encrypt", "开启加密", "ok"));
    }

    emit(step("strategy", "匹配一键策略", "running"));
    const strategyKeyword =
      input.strategyNameContains ??
      resolveDefaultStrategyName(
        config.package.strategyNameContains,
        config.package.defaultStrategyNameContains
      );
    const strategyId = await findStrategyId(client, strategyKeyword);
    emit(
      step("strategy", "匹配一键策略", "ok", `strategyId=${strategyId}`)
    );

    emit(step("unionCreate", "一键包配置", "running"));
    const unionRes = await client.post<string>(
      "/app-union-setting/create",
      {
        packageCode: newPkgCode,
        ver: input.version.trim(),
        appSettingStrategyId: strategyId,
      }
    );
    const unionData = unionRes.data;
    const isWarn =
      unionRes.success &&
      unionRes.code === 0 &&
      typeof unionData === "string" &&
      unionData.includes("错误");

    if (!unionRes.success || unionRes.code !== 0) {
      throw new Error(unionRes.msg || "一键包配置失败");
    }

    emit(
      step(
        "unionCreate",
        "一键包配置",
        isWarn ? "warn" : "ok",
        typeof unionData === "string" ? unionData : unionRes.msg
      )
    );
  } catch (err) {
    const running = steps.find((s) => s.status === "running");
    if (running) {
      emit({
        ...running,
        status: "fail",
        message: err instanceof Error ? err.message : String(err),
      });
    }
    throw err;
  }

  return steps;
}

async function findStrategyId(
  client: ApiClient,
  nameContains: string
): Promise<string> {
  const limit = 100;
  let page = 1;
  let totalPages = 1;
  const matches: StrategyRecord[] = [];

  while (page <= totalPages) {
    const res = await client.post<PaginatedRecords<StrategyRecord>>(
      "/app-union-setting/strategy/list",
      { page, limit }
    );
    const data = client.assertSuccess(res, "获取策略列表");
    totalPages = data.totalPages ?? 1;

    for (const rec of data.records ?? []) {
      if (rec.strategyName?.includes(nameContains)) {
        matches.push(rec);
      }
    }
    page += 1;
  }

  if (matches.length === 0) {
    throw new Error(
      `未找到包含「${nameContains}」的策略，请检查 config.package.strategyNameContains`
    );
  }
  if (matches.length > 1) {
    const names = matches.map((m) => m.strategyName).join(", ");
    throw new Error(
      `匹配到多个策略: ${names}，请缩小 strategyNameContains`
    );
  }

  return matches[0].id;
}
