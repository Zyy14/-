import type { ApiClient } from "../api-client.js";
import {
  codeInRange,
  mapCodeRanges,
  parseSimpleCodeRange,
  parseTemplateCodeRange,
} from "../code-range.js";
import type {
  GoodsRecord,
  GoodsWorkflowInput,
  PaginatedRecords,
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

async function fetchTemplateGoods(
  client: ApiClient,
  pkgName: string
): Promise<GoodsRecord[]> {
  const res = await client.post<PaginatedRecords<GoodsRecord>>(
    "/coin/goods/config/list",
    {
      page: 1,
      limit: 500,
      authPkgNames: [pkgName],
      price: "",
      payChannel: "GP",
      teamId: "",
      type: "",
      subType: "",
      isPromotion: "",
      isDisabled: false,
    }
  );
  const data = client.assertSuccess(res, "获取模板商品");
  return data.records ?? [];
}

function buildAddPayload(
  template: GoodsRecord,
  newCode: string,
  newPkgCode: string
): Record<string, unknown> {
  const { goodsId: _gid, ...rest } = template;
  return {
    ...rest,
    goodsId: "",
    code: newCode,
    authPkgNames: [newPkgCode],
  };
}

async function copyGoodsBatch(
  client: ApiClient,
  templatePkg: string,
  templateRangeSpec: string,
  targetRangeSpec: string,
  newPkgCode: string,
  emit: (s: WorkflowStep) => void,
  stepPrefix: string
): Promise<void> {
  const tpl = parseTemplateCodeRange(templateRangeSpec);
  const tgt = parseSimpleCodeRange(targetRangeSpec);
  const codeMap = mapCodeRanges(tpl.range, tgt);

  emit(
    step(
      `${stepPrefix}-fetch`,
      `获取模板商品(${templatePkg})`,
      "running"
    )
  );
  const allGoods = await fetchTemplateGoods(client, templatePkg);
  const filtered = allGoods.filter((g) =>
    codeInRange(g.code, tpl.range)
  );

  if (filtered.length === 0) {
    emit(
      step(
        `${stepPrefix}-fetch`,
        `获取模板商品(${templatePkg})`,
        "warn",
        `区间内无商品: ${templateRangeSpec}`
      )
    );
    return;
  }

  emit(
    step(
      `${stepPrefix}-fetch`,
      `获取模板商品(${templatePkg})`,
      "ok",
      `共 ${filtered.length} 条`
    )
  );

  let ok = 0;
  let warn = 0;
  for (const item of filtered) {
    const newCode = codeMap.get(String(item.code));
    if (!newCode) continue;

    emit(
      step(
        `${stepPrefix}-add-${newCode}`,
        `新增商品 ${newCode}`,
        "running"
      )
    );

    try {
      const res = await client.post<boolean>(
        "/coin/goods/add",
        buildAddPayload(item, newCode, newPkgCode)
      );
      client.assertSuccess(res, `新增商品 ${newCode}`);
      emit(
        step(
          `${stepPrefix}-add-${newCode}`,
          `新增商品 ${newCode}`,
          "ok"
        )
      );
      ok += 1;
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      const isDup =
        msg.includes("重复") ||
        msg.includes("已存在") ||
        msg.includes("exist");
      emit(
        step(
          `${stepPrefix}-add-${newCode}`,
          `新增商品 ${newCode}`,
          isDup ? "warn" : "fail",
          msg
        )
      );
      if (isDup) warn += 1;
      else throw err;
    }
  }

  emit(
    step(
      `${stepPrefix}-done`,
      `商品批次完成(${stepPrefix})`,
      "ok",
      `成功 ${ok}，跳过 ${warn}`
    )
  );
}

export async function runGoodsWorkflow(
  client: ApiClient,
  input: GoodsWorkflowInput,
  callbacks?: { onStep?: (step: WorkflowStep) => void }
): Promise<WorkflowStep[]> {
  const steps: WorkflowStep[] = [];
  const emit = (s: WorkflowStep) => {
    const idx = steps.findIndex((x) => x.id === s.id);
    if (idx >= 0) steps[idx] = s;
    else steps.push(s);
    callbacks?.onStep?.(s);
  };

  const tplNormal = parseTemplateCodeRange(input.templateNormalGoodsRange);
  const tplSub = parseTemplateCodeRange(input.templateSubscriptionGoodsRange);

  const uniquePkgs = new Map<string, { normal?: string; sub?: string }>();
  uniquePkgs.set(tplNormal.pkgName, {
    normal: input.templateNormalGoodsRange,
    sub: undefined,
  });
  const subEntry = uniquePkgs.get(tplSub.pkgName);
  if (subEntry) {
    subEntry.sub = input.templateSubscriptionGoodsRange;
  } else {
    uniquePkgs.set(tplSub.pkgName, {
      sub: input.templateSubscriptionGoodsRange,
    });
  }

  try {
    for (const [pkgName, specs] of uniquePkgs) {
      if (specs.normal) {
        await copyGoodsBatch(
          client,
          pkgName,
          specs.normal,
          input.targetNormalGoodsRange,
          input.newPkgCode,
          emit,
          "normal"
        );
      }
      if (specs.sub) {
        await copyGoodsBatch(
          client,
          pkgName,
          specs.sub,
          input.targetSubscriptionGoodsRange,
          input.newPkgCode,
          emit,
          "subscription"
        );
      }
    }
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
