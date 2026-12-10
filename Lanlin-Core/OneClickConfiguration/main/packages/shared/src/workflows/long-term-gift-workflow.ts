import type { ApiClient } from "../api-client.js";
import { FALLBACK_PACKAGE, resolvePrices } from "../config-defaults.js";
import { findGoodsCodeByPrice } from "../goods-price.js";
import type { PaginatedRecords, WorkflowStep } from "../types.js";

export interface LongTermGiftWorkflowInput {
  newPkgCode: string;
  appName: string;
  activityProductPrice?: number;
  triggerProductPrice?: number;
  teamLabel?: string;
  title?: string;
}

interface LongTermGiftRecord {
  tacticsId?: string;
  tacticsName?: string;
  pkgs?: { pkgName: string; ver?: string | null }[];
  isOpen?: boolean;
  title?: string;
  conditionCode?: string;
  promotionCode?: string;
  promotionConfigs?: unknown[];
}

function step(
  id: string,
  name: string,
  status: WorkflowStep["status"],
  message?: string
): WorkflowStep {
  return { id, name, status, message };
}

export async function runLongTermGiftWorkflow(
  client: ApiClient,
  input: LongTermGiftWorkflowInput,
  callbacks?: { onStep?: (step: WorkflowStep) => void }
): Promise<WorkflowStep[]> {
  const steps: WorkflowStep[] = [];
  const emit = (s: WorkflowStep) => {
    const idx = steps.findIndex((x) => x.id === s.id);
    if (idx >= 0) steps[idx] = s;
    else steps.push(s);
    callbacks?.onStep?.(s);
  };

  const prices = resolvePrices({
    activityProductPrice: input.activityProductPrice,
    triggerProductPrice: input.triggerProductPrice,
  });
  const activityPrice = prices.activityProductPrice;
  const triggerPrice = prices.triggerProductPrice;
  const team = input.teamLabel ?? FALLBACK_PACKAGE.longTermGiftTeamLabel;
  const defaultTitle = input.title ?? FALLBACK_PACKAGE.longTermGiftTitle;

  try {
    emit(step("lt-list", "获取长期礼物配置", "running"));
    const listRes = await client.post<PaginatedRecords<LongTermGiftRecord>>(
      "/product/func/longTimeNotRecharge/list",
      {
        funcCode: "longTimeNotRecharge",
        limit: 100,
        page: 1,
        pkgName: input.newPkgCode,
      }
    );
    const listData = client.assertSuccess(listRes, "获取长期礼物配置");
    const existing = listData.records?.[0];

    emit(
      step(
        "lt-list",
        "获取长期礼物配置",
        "ok",
        existing ? `tacticsId=${existing.tacticsId}` : "new"
      )
    );

    emit(step("lt-codes", "匹配活动/触发商品 code", "running"));
    const promotionCode = await findGoodsCodeByPrice(
      client,
      input.newPkgCode,
      activityPrice,
      false
    );
    const conditionCode = await findGoodsCodeByPrice(
      client,
      input.newPkgCode,
      triggerPrice,
      true
    );
    if (!promotionCode) {
      throw new Error(
        `未找到活动商品(originalPrice=${activityPrice})，请先完成商品配置`
      );
    }
    if (!conditionCode) {
      throw new Error(
        `未找到触发条件商品(originalPrice=${triggerPrice})，请先完成商品配置`
      );
    }
    emit(
      step(
        "lt-codes",
        "匹配活动/触发商品 code",
        "ok",
        `promotion=${promotionCode}, condition=${conditionCode}`
      )
    );

    const isUpdate = Boolean(existing?.tacticsId);
    const tacticsName =
      existing?.tacticsName ?? `${team}-${input.appName}`;

    emit(step("lt-update", "更新长期礼物配置", "running"));
    const updateRes = await client.post<boolean>(
      "/product/func/longTimeNotRecharge/update",
      {
        tacticsId: existing?.tacticsId ?? "",
        tacticsName,
        title: existing?.title ?? defaultTitle,
        pkgs: [{ pkgName: input.newPkgCode, ver: null }],
        isOpen: true,
        conditionCode,
        promotionCode,
        promotionConfigs: existing?.promotionConfigs ?? [],
        type: isUpdate ? 2 : 1,
      }
    );
    client.assertSuccess(updateRes, "更新长期礼物配置");
    emit(step("lt-update", "更新长期礼物配置", "ok"));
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
