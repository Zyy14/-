import { readFileSync, existsSync } from "node:fs";
import { resolve, dirname, basename, isAbsolute } from "node:path";
import { parse as parseYaml } from "yaml";
import { z } from "zod";
import {
  FALLBACK_PACKAGE,
  FALLBACK_PRICES,
} from "./config-defaults.js";

const LongTermGiftSchema = z
  .object({
    teamLabel: z.string().default(FALLBACK_PACKAGE.longTermGiftTeamLabel),
    title: z.string().default(FALLBACK_PACKAGE.longTermGiftTitle),
  })
  .default({
    teamLabel: FALLBACK_PACKAGE.longTermGiftTeamLabel,
    title: FALLBACK_PACKAGE.longTermGiftTitle,
  });

const ConfigSchema = z.object({
  env: z.string().default("test"),
  api: z.object({
    baseUrl: z.string().url(),
  }),
  auth: z.object({
    username: z.string().min(1),
    password: z.string().min(1),
  }),
  package: z.object({
    templatePkgCode: z.string().min(1),
    templateNormalGoodsRange: z
      .string()
      .default("com.qlive.thirdand 394200-394210"),
    templateSubscriptionGoodsRange: z
      .string()
      .default("com.jumpeight.android 131-133"),
    defaultStrategyNameContains: z
      .string()
      .default(FALLBACK_PACKAGE.defaultStrategyNameContains),
    team: z.array(z.string()).min(1),
    longTermGift: LongTermGiftSchema.optional(),
    overrides: z
      .object({
        launchTeam: z.string().optional(),
        /** 不填则从 getMarketTeam 拉取并以 agentNamesPrefix 筛选 */
        agentNames: z.array(z.string()).optional(),
        /** 筛选投放团队名前缀，默认 Blue */
        agentNamesPrefix: z.string().default("Blue"),
        attributionSdk: z.string().optional(),
        fbId: z.string().optional(),
        fbIdClientToken: z.string().optional(),
      })
      .optional(),
    strategyNameContains: z
      .union([
        z.array(z.string().min(1)).min(1),
        z.string().min(1),
      ])
      .transform((v) => (Array.isArray(v) ? v : [v])),
  }),
  prices: z
    .object({
      defaultPromotionPrice: z
        .number()
        .default(FALLBACK_PRICES.defaultPromotionPrice),
      activityProductPrice: z
        .number()
        .default(FALLBACK_PRICES.activityProductPrice),
      triggerProductPrice: z
        .number()
        .default(FALLBACK_PRICES.triggerProductPrice),
    })
    .default({ ...FALLBACK_PRICES }),
  feishu: z
    .object({
      appId: z.string().min(1),
      appSecret: z.string().min(1),
      bitable: z
        .object({
          /** 多维表格链接，含 app_token / table / view 参数 */
          url: z.string().url().optional(),
          appToken: z.string().min(1).optional(),
          tableId: z.string().min(1).optional(),
          viewId: z.string().optional(),
          /** 同步分组列名，默认自动识别「分组 / 日期」等列 */
          groupFieldName: z.string().optional(),
        })
        .optional()
        .refine(
          (bitable) => {
            if (!bitable) return true;
            if (bitable.url) return true;
            return Boolean(bitable.appToken && bitable.tableId);
          },
          {
            message:
              "feishu.bitable 需填写 url，或同时填写 appToken 与 tableId",
          }
        ),
    })
    .optional(),
});

export type AppConfig = z.infer<typeof ConfigSchema>;

export interface ResolvedConfigPaths {
  root: string;
  configPath: string;
  /** 配置文件名（不含扩展名），用于区分 session 缓存等 */
  configId: string;
}

function findRepoRoot(startDir: string): string {
  let dir = startDir;
  for (let i = 0; i < 6; i++) {
    if (
      existsSync(resolve(dir, "pnpm-workspace.yaml")) ||
      existsSync(resolve(dir, "config/config.example.yaml"))
    ) {
      return dir;
    }
    const parent = dirname(dir);
    if (parent === dir) break;
    dir = parent;
  }
  return startDir;
}

function configIdFromPath(configPath: string): string {
  const name = basename(configPath);
  if (name.endsWith(".yaml")) return name.slice(0, -".yaml".length);
  if (name.endsWith(".yml")) return name.slice(0, -".yml".length);
  return name;
}

function profileConfigPath(root: string, profile: string): string {
  return resolve(root, "config", `config.${profile}.yaml`);
}

function configNotFoundMessage(hint: string): string {
  return `${hint} See config/config.example.yaml for field reference.`;
}

/** 解析实际使用的配置文件路径（受 BE_CONFIG / BE_CONFIG_FILE 影响） */
export function resolveConfigPath(cwd?: string): ResolvedConfigPaths {
  const root = findRepoRoot(cwd ?? process.cwd());
  const explicitFile = process.env.BE_CONFIG_FILE?.trim();
  const profile = process.env.BE_CONFIG?.trim();

  if (explicitFile) {
    const configPath = isAbsolute(explicitFile)
      ? explicitFile
      : resolve(root, explicitFile);
    if (!existsSync(configPath)) {
      throw new Error(configNotFoundMessage(`Config file not found: ${configPath}`));
    }
    return {
      root,
      configPath,
      configId: configIdFromPath(configPath),
    };
  }

  if (profile) {
    const configPath = profileConfigPath(root, profile);
    if (!existsSync(configPath)) {
      throw new Error(
        configNotFoundMessage(
          `Config profile "${profile}" not found. Copy config/config.example.yaml to config/config.${profile}.yaml`
        )
      );
    }
    return { root, configPath, configId: `config.${profile}` };
  }

  const localPath = resolve(root, "config/config.local.yaml");
  const examplePath = resolve(root, "config/config.example.yaml");
  const configPath = existsSync(localPath) ? localPath : examplePath;

  if (!existsSync(configPath)) {
    throw new Error(
      configNotFoundMessage(
        "Config not found. Copy config/config.example.yaml to config/config.local.yaml, or set BE_CONFIG=test|prod"
      )
    );
  }

  return {
    root,
    configPath,
    configId: configIdFromPath(configPath),
  };
}

export function loadConfig(cwd?: string): AppConfig {
  const { configPath } = resolveConfigPath(cwd);
  const raw = parseYaml(readFileSync(configPath, "utf-8"));
  return ConfigSchema.parse(raw);
}

export function getConfigPaths(cwd?: string): ResolvedConfigPaths {
  return resolveConfigPath(cwd);
}
