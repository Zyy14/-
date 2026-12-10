import type { ApiClient } from "../api-client.js";
import type { AppConfig } from "../config.js";
import { validateOneClickInput, type OneClickInput } from "../validate-input.js";
import { resolvePrices, FALLBACK_PACKAGE } from "../config-defaults.js";
import type { OneClickWorkflowInput, WorkflowStep } from "../types.js";
import { runGiftWorkflow } from "./gift-workflow.js";
import { runGoodsWorkflow } from "./goods-workflow.js";
import { runLimitStrategyWorkflow } from "./limit-strategy-workflow.js";
import { runLongTermGiftWorkflow } from "./long-term-gift-workflow.js";
import { runOperationsWorkflow } from "./operations-workflow.js";
import { runPackageWorkflow } from "./package-workflow.js";

export async function runOneClickWorkflow(
  client: ApiClient,
  config: AppConfig,
  rawInput: OneClickInput,
  options?: {
    runPackage?: boolean;
    runGoods?: boolean;
    runOperations?: boolean;
    runLimitStrategy?: boolean;
    runGift?: boolean;
    runLongTermGift?: boolean;
    skipCopy?: boolean;
    onStep?: (step: WorkflowStep) => void;
  }
): Promise<WorkflowStep[]> {
  validateOneClickInput(rawInput);

  const prices = resolvePrices(config.prices);
  const longTermGift = config.package.longTermGift ?? {
    teamLabel: FALLBACK_PACKAGE.longTermGiftTeamLabel,
    title: FALLBACK_PACKAGE.longTermGiftTitle,
  };

  const allSteps: WorkflowStep[] = [];
  const onStep = (step: WorkflowStep) => {
    allSteps.push(step);
    options?.onStep?.(step);
  };

  const workflowInput: OneClickWorkflowInput = {
    package: {
      newPkgCode: rawInput.pkgCode,
      templatePkgCode: rawInput.templatePkgCode,
      packageName: rawInput.packageName,
      nickname: rawInput.nickname,
      appDomain: rawInput.appDomain,
      logDomain: rawInput.logDomain,
      version: rawInput.version,
      fbId: rawInput.fbId,
      fbIdClientToken: rawInput.fbToken,
      strategyNameContains: rawInput.strategyNameContains,
      skipCopy: options?.skipCopy,
    },
    goods: {
      newPkgCode: rawInput.pkgCode,
      templateNormalGoodsRange: rawInput.templateNormalGoodsRange,
      templateSubscriptionGoodsRange: rawInput.templateSubscriptionGoodsRange,
      targetNormalGoodsRange: rawInput.targetNormalGoodsRange,
      targetSubscriptionGoodsRange: rawInput.targetSubscriptionGoodsRange,
    },
    operations: {
      newPkgCode: rawInput.pkgCode,
      defaultPromotionPrice: prices.defaultPromotionPrice,
    },
  };

  if (options?.runPackage !== false) {
    await runPackageWorkflow(client, config, workflowInput.package, {
      onStep,
    });
  }

  if (options?.runGoods !== false) {
    await runGoodsWorkflow(client, workflowInput.goods, { onStep });
  }

  if (options?.runOperations !== false) {
    await runOperationsWorkflow(client, workflowInput.operations, {
      onStep,
    });
  }

  if (options?.runLimitStrategy !== false) {
    await runLimitStrategyWorkflow(
      client,
      {
        newPkgCode: rawInput.pkgCode,
        limitStrategyRemark: rawInput.limitStrategyRemark,
      },
      { onStep }
    );
  }

  if (options?.runGift !== false) {
    await runGiftWorkflow(
      client,
      { newPkgCode: rawInput.pkgCode, version: rawInput.version },
      { onStep }
    );
  }

  if (options?.runLongTermGift !== false) {
    await runLongTermGiftWorkflow(
      client,
      {
        newPkgCode: rawInput.pkgCode,
        appName: rawInput.appName,
        activityProductPrice: prices.activityProductPrice,
        triggerProductPrice: prices.triggerProductPrice,
        teamLabel: longTermGift.teamLabel,
        title: longTermGift.title,
      },
      { onStep }
    );
  }

  return allSteps;
}
