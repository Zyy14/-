# 文档索引

本仓库文档按用途分为三类，按需阅读。

---

## 一、使用与配置（产品 / 运营）

| 文档 | 说明 |
|------|------|
| [../README.md](../README.md) | **主入口**：企业 GCP 准备、启动、示例/上传生成、结果区操作、调参、FAQ |
| [../.env.example](../.env.example) | 环境变量模板（`cp .env.example .env` 后填写企业 GCP 项目 ID 与服务账号 JSON 路径） |

---

## 二、开发与排查（研发）

| 文档 | 说明 |
|------|------|
| [程序执行流程.md](程序执行流程.md) | **开发指引**：每个按钮 → API → 后台任务 → 单图 10 步、AI `theme_stickers` 前景贴纸、批次/失败/重试 |
| [plan-runner使用文档.md](plan-runner使用文档.md) | **Plan Runner**：把人工 plan 队列交给 Claude Code 无人值守执行（lint/run/status、重试退避、断点续跑、飞书播报、/split-plans 技能） |
| [../config.py](../config.py) | 模型列表、`ref_modes`、`person_generation`、温度等运行时配置 |
| `../logs/generation.log` | 每次生成一行 JSON（非 Markdown，运行时产生） |
| `../logs/failures/*.json` | 失败快照（含完整 prompt，运行时产生） |

---

## 三、业务规格与原始素材（产品来源）

实现细节以 `generator.py` 与《程序执行流程》为准；下表为需求与设计来源，可能与代码有迭代差异。

| 文档 | 说明 |
|------|------|
| [../assets/docs/八级图生成详细步骤.md](../assets/docs/八级图生成详细步骤.md) | 八级图制作步骤（与 `assets/` 素材配套） |
| [../原始素材/八级图生成详细步骤.md](../原始素材/八级图生成详细步骤.md) | 同上（原始归档副本） |
| [../原始素材/Logo 商店图要求.md](../原始素材/Logo%20商店图要求.md) | Logo、版式、商店图设计与内容要求 |
| [../assets/references/最终产物解读.md](../assets/references/最终产物解读.md) | 最终产物布局参考说明 |

---

## 快速跳转

- 企业客户第一次跑通 → [README § 一、快速开始](../README.md#一-快速开始)（含 GCP 管理员清单与 `.env` 配置）
- 排查 `PROMPT_IMAGE_SAFETY` → [程序执行流程 §11](程序执行流程.md#11-生成日志与失败恢复)
- 改默认模型 / 温度 → [README § 四、质量调优](../README.md#四-质量调优与生成参数) + `.env.example`
