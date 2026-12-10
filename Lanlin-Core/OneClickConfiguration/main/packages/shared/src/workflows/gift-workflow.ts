import type { ApiClient } from "../api-client.js";
import type { PaginatedRecords, WorkflowStep } from "../types.js";

export interface GiftWorkflowInput {
  newPkgCode: string;
  version: string;
}

interface GiftListRecord {
  id: number;
  pkg: string;
  ver?: string;
  active?: boolean;
}

interface GiftConfigItem {
  giftMapCode: number;
  coinPrice: number;
  iconId: number;
  sort: number;
  iconUrl?: string;
  iconSource?: string;
}

interface GiftConfigGroup {
  giftType: number;
  desc?: string;
  items: GiftConfigItem[];
}

interface GiftDetail {
  id?: number;
  pkg: string;
  ver: string;
  active: boolean;
  configs?: GiftConfigGroup[];
}

function step(
  id: string,
  name: string,
  status: WorkflowStep["status"],
  message?: string
): WorkflowStep {
  return { id, name, status, message };
}

function configsNeedGenerate(configs?: GiftConfigGroup[]): boolean {
  if (!configs || configs.length === 0) return true;
  return configs.every((c) => !c.items || c.items.length === 0);
}

function sanitizeConfigs(configs: GiftConfigGroup[]): GiftConfigGroup[] {
  return configs.map((group) => ({
    giftType: group.giftType,
    items: (group.items ?? []).map((item) => ({
      coinPrice: item.coinPrice,
      giftMapCode: item.giftMapCode,
      iconId: item.iconId,
      sort: item.sort,
    })),
  }));
}

export async function runGiftWorkflow(
  client: ApiClient,
  input: GiftWorkflowInput,
  callbacks?: { onStep?: (step: WorkflowStep) => void }
): Promise<WorkflowStep[]> {
  const steps: WorkflowStep[] = [];
  const emit = (s: WorkflowStep) => {
    const idx = steps.findIndex((x) => x.id === s.id);
    if (idx >= 0) steps[idx] = s;
    else steps.push(s);
    callbacks?.onStep?.(s);
  };

  try {
    emit(step("gift-list", "获取礼物配置列表", "running"));
    const listRes = await client.post<PaginatedRecords<GiftListRecord>>(
      "/gift/config/list",
      { pkg: input.newPkgCode, limit: 50, page: 1 }
    );
    const listData = client.assertSuccess(listRes, "获取礼物配置列表");
    const records = listData.records ?? [];

    let giftId = "";
    let configs: GiftConfigGroup[] | undefined;

    if (records.length > 0) {
      const rec =
        records.find((r) => r.ver === input.version) ?? records[0];
      giftId = String(rec.id);
      emit(
        step(
          "gift-list",
          "获取礼物配置列表",
          "ok",
          `id=${giftId}, count=${records.length}`
        )
      );

      emit(step("gift-detail", "获取礼物配置详情", "running"));
      const detailRes = await client.get<GiftDetail>(
        `/gift/config/detail?id=${giftId}`
      );
      const detail = client.assertSuccess(detailRes, "获取礼物配置详情");
      configs = detail.configs;
      emit(step("gift-detail", "获取礼物配置详情", "ok"));
    } else {
      emit(step("gift-list", "获取礼物配置列表", "ok", "无记录，将新增"));
    }

    if (configsNeedGenerate(configs)) {
      emit(step("gift-generate", "生成礼物列表", "running"));
      const genRes = await client.get<GiftConfigGroup[]>("/gift/config/generate");
      configs = client.assertSuccess(genRes, "生成礼物列表");
      emit(
        step(
          "gift-generate",
          "生成礼物列表",
          "ok",
          `groups=${configs?.length ?? 0}`
        )
      );
    }

    emit(step("gift-edit", "保存礼物配置", "running"));
    const editRes = await client.post<boolean>("/gift/config/edit", {
      id: giftId,
      pkg: input.newPkgCode,
      ver: input.version,
      active: true,
      configs: sanitizeConfigs(configs ?? []),
    });
    client.assertSuccess(editRes, "保存礼物配置");
    emit(step("gift-edit", "保存礼物配置", "ok"));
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
