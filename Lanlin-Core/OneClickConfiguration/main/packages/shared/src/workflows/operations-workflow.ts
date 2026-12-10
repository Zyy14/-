import type { ApiClient } from "../api-client.js";
import { resolvePrices } from "../config-defaults.js";
import type {
  GoodsRecord,
  OperationsWorkflowInput,
  PaginatedRecords,
  UserTacticsListRecord,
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

async function fetchGoodsCodes(
  client: ApiClient,
  pkgCode: string,
  isPromotion: boolean
): Promise<string[]> {
  const res = await client.post<PaginatedRecords<GoodsRecord>>(
    "/coin/goods/list",
    {
      authPkgNames: [pkgCode],
      isDisabled: false,
      isPromotion,
      limit: 10000,
      page: 1,
    }
  );
  const data = client.assertSuccess(res, "获取商品列表");
  return (data.records ?? []).map((r) => String(r.code));
}

export async function runOperationsWorkflow(
  client: ApiClient,
  input: OperationsWorkflowInput,
  callbacks?: { onStep?: (step: WorkflowStep) => void }
): Promise<WorkflowStep[]> {
  const steps: WorkflowStep[] = [];
  const emit = (s: WorkflowStep) => {
    const idx = steps.findIndex((x) => x.id === s.id);
    if (idx >= 0) steps[idx] = s;
    else steps.push(s);
    callbacks?.onStep?.(s);
  };

  const defaultPromoPrice = resolvePrices({
    defaultPromotionPrice: input.defaultPromotionPrice,
  }).defaultPromotionPrice;

  try {
    emit(step("ops-list", "获取运营配置列表", "running"));
    const listRes = await client.post<PaginatedRecords<UserTacticsListRecord>>(
      "/user-tactics/list",
      {
        limit: 50,
        page: 1,
        tacticsName: "",
        pkgName: input.newPkgCode,
      }
    );
    const listData = client.assertSuccess(listRes, "获取运营配置列表");
    const records = listData.records ?? [];
    if (records.length === 0) {
      throw new Error(`未找到包 ${input.newPkgCode} 的运营配置`);
    }
    const record =
      records.find((r) => r.isDefault) ?? records[0];
    const userTacticsId = record.userTacticsId;
    emit(
      step("ops-list", "获取运营配置列表", "ok", `userTacticsId=${userTacticsId}`)
    );

    emit(step("ops-get", "获取运营配置详情", "running"));
    const getRes = await client.post<Record<string, unknown>>(
      `/user-tactics/get/${userTacticsId}`,
      {}
    );
    const detail = client.assertSuccess(getRes, "获取运营配置详情");
    emit(step("ops-get", "获取运营配置详情", "ok"));

    emit(step("ops-goods", "拉取新包商品 code", "running"));
    const rechargeCodes = await fetchGoodsCodes(
      client,
      input.newPkgCode,
      false
    );
    const promotionRecordsRes = await client.post<PaginatedRecords<GoodsRecord>>(
      "/coin/goods/list",
      {
        authPkgNames: [input.newPkgCode],
        isDisabled: false,
        isPromotion: true,
        limit: 10000,
        page: 1,
      }
    );
    const promotionData = client.assertSuccess(
      promotionRecordsRes,
      "获取促销商品"
    );
    const promotionRecords = promotionData.records ?? [];
    const promotionCodes = promotionRecords.map((r) => String(r.code));

    let defaultPromotionCode = "";
    for (const g of promotionRecords) {
      if (g.originalPrice === defaultPromoPrice) {
        defaultPromotionCode = String(g.code);
        break;
      }
    }
    if (!defaultPromotionCode && promotionCodes.length > 0) {
      defaultPromotionCode = promotionCodes[0];
    }

    emit(
      step(
        "ops-goods",
        "拉取新包商品 code",
        "ok",
        `recharge=${rechargeCodes.length}, promotion=${promotionCodes.length}`
      )
    );

    emit(step("ops-update", "更新运营配置", "running"));
    const updateBody: Record<string, unknown> = {
      ...flattenTacticsForUpdate(detail),
      userTacticsId,
      pkgNames: [input.newPkgCode],
      rechargeGoodsCodes: rechargeCodes.join(","),
      promotionGoodsCodes: promotionCodes.join(","),
      defaultPromotionCode,
    };

    const updateRes = await client.post<boolean>(
      `/user-tactics/update/${userTacticsId}`,
      updateBody
    );
    client.assertSuccess(updateRes, "更新运营配置");
    emit(
      step(
        "ops-update",
        "更新运营配置",
        "ok",
        `defaultPromotionCode=${defaultPromotionCode}`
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

function flattenTacticsForUpdate(
  detail: Record<string, unknown>
): Record<string, unknown> {
  const out: Record<string, unknown> = { ...detail };
  const enumFields = [
    "initTab",
    "matchMode",
    "matchTactics",
    "broadcasterWallTactics",
    "broadcasterRecommendTactics",
  ];
  for (const key of enumFields) {
    const val = out[key];
    if (val && typeof val === "object" && "code" in (val as object)) {
      out[key] = (val as { code: number }).code;
    }
  }
  delete out.id;
  delete out.createTime;
  delete out.rechargeGoodsCodes;
  delete out.promotionGoodsCodes;
  return out;
}
