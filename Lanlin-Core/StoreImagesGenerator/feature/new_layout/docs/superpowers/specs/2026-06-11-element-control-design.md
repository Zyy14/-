# 设计：生成时的元素级控制 + 人物图本地覆盖

- 日期：2026-06-11
- 分支基线：`feat/multi-layout`（多布局 + 背景本地上传已提交，本设计叠加其上）
- 状态：待实现

## 背景与目标

当前生成流水线是「统一全量」的：背景、手机外壳、屏内换人、角落模特、前景贴纸、文案标题
一口气合成一张图，用户无法干预中间步骤。

目标是把视觉控制权交给设计师：**每个视觉元素都能在生成时被单独开关，且关键的人物图层能用本地图片覆盖
AI 自动选择**。同时**保留现有的「一键全量生成」入口不变**，逐页精调是叠加的高级能力，不是替代。

## 范围

### 要做

- **A. 元素显隐**：4 个元素在生成时可控，**每页独立**。
- **B. 人物图本地覆盖**：每页可上传一张人物图，顶替系统按性别自动挑的 `model_ref`；
  一张图同时供「角落模特」和「屏内换人」两步消费。
- **C. 参数透传与上传持久化**：显隐开关走 JSON 链路；人物图走 `/api/upload` 持久化；
  重试 `/api/retry` 携带相同参数。
- **F. 一键生成与逐页精调共存**：统一数据模型，一键 = 全用默认 = 不传 override。

### 不做（本轮）

- **贴纸的本地替换**：暂不支持。贴纸将来可能是「另一种形式」，本轮只保留「开/关」。
- **模板的配置化/设计师自助改模板**：仍由开发用布局类（`core/layouts/`）出。
  `compose()` 逃生通道已存在，不堵死，但本轮不动。
- **角落模特的本地图抠图**：明确**不抠图**（见 B）。

## 当前流水线（事实基线）

`core/orchestrator.py::generate_single` 一张图的步骤：

1. **背景底图** —— `background_source`：AI 生成 / 本地上传（已可选，`bg_1..4` + `bg_global`）。
2. **屏内换人**（replace）—— 仅当 `person_mode == "replace"` 且截图检测到人 + 有 `model_ref`，
   用 AI 把截图里的人换成 `model_ref` 指定的人物（`_ai_replace_in_screenshot` → `_merge_replace_only_people`）。
3. **AI 主题模特生成** —— 仅当 `force_corner_overlay` 为真（启发式 `should_force_corner_model`：
   截图人物占比不够大就强制补一个），调 `_ai_generate_corner_model` 生成右下角人物。
4. **PIL 图层合成** `_finalize_composite`（总是执行），内部：
   - 4a 画布归一化（缩放 1080×1920 底图）—— 必做
   - 4b 手机外壳合成（黑边/金属边/状态栏/灵动岛）—— 有截图就做，底座
   - 4c 右下角模特粘贴 —— 仅 `force_corner_overlay`，用 4c 的产物或回退 `model_ref` + BFS 抠图
   - 4d 前景贴纸/装饰（两枚主题贴纸）—— 有 product+page 就做
5. **文案标题叠加** `add_headline` —— 有 `title` 就做。

模特图选取（`core/prompt_builder.py`）：
- `_gender_for_index(index)`：图 1~3 女、图 4 男。
- `_pick_model_ref(index, variant)`：在该性别图库（`assets/{gender}_models/*.png`）里按 `(index-1+variant)` 轮换。
- **角落模特（步骤 3/4c）与屏内换人（步骤 2）共用同一个 `model_ref`**。

## A. 元素显隐（每页独立）

每页一组设置，控制 4 个元素：

| 元素 | 控制形式 | 默认 | 实现落点 |
|---|---|---|---|
| 文案标题 | 开 / 关 | 开 | 关 → 跳过 `add_headline` |
| 前景贴纸 | 开 / 关 | 开 | 关 → 跳过 `_overlay_foreground_elements` |
| 角落模特 | 自动 / 强制开 / 强制关 | 自动 | 覆盖 `force_corner_overlay` |
| 屏内换人 | 自动 / 强制开 / 强制关 | 自动 | 覆盖 `person_mode` |

**为什么模特/换人用三态**：现有行为是启发式自动判定，纯开/关会丢掉智能。
- `auto` = 保持现有 `should_force_corner_model` / `resolve_person_mode` 判定。
- `on` = 强制执行该步（即使启发式说不需要）。
- `off` = 强制跳过该步（即使启发式说需要）。

文案、贴纸现状是「有就做」，做成单纯开/关即可。

## B. 人物图本地覆盖

与背景上传完全平行的机制。

- **存储**：`model_1..4`（每页）+ `model_global`（全局兜底），存进 `uploads/<项目>/`，
  文件名形如 `model_1.png` / `model_global.webp`，写入 `meta.json`。
- **优先级**：页图（`model_<index>`）→ 全局（`model_global`）→ 系统自动挑（`_pick_model_ref`）。
  与背景的「页 → 全局 → AI」三级一致。
- **一张图、两处消费**（取决于该页哪步开着）：
  - 角落模特步骤生效 → 这张图**直接贴**右下角，**不抠图**。
  - 屏内换人步骤生效 → 这张图作为**参考图喂 AI** 换人，替代 `model_ref`。
- **不抠图的确切含义**：尊重上传图自带的 alpha 通道——透明 PNG 干净贴上；
  不透明图就贴成矩形。程序**绝不**自动去背 / BFS 抠图。
  - 落点：`_paste_corner_model` 当 `model_path` 为用户上传图时，走「保留 alpha、不调用
    `_remove_white_background` / `_extract_model_subject`」的分支。

## C. 参数透传与上传持久化

### 显隐开关（JSON 链路，仿 `color_family`/`layout`）

每页 override 以「页号 → 设置」的字典随生成请求传入。设置字段：

```
{
  "headline": "on" | "off",          // 缺省 on
  "stickers": "on" | "off",          // 缺省 on
  "corner_model": "auto" | "on" | "off",   // 缺省 auto
  "screen_replace": "auto" | "on" | "off"  // 缺省 auto
}
```

- 链路：前端 → `/api/generate` JSON（新增 `page_overrides` 字段）→ job dict → `_run_job`
  → `generate_single(..., overrides=None)`。
- `generate_single` 取本页 override（无则全默认），在对应步骤前应用。
- 重试：`/api/retry` 同样接收该页的 override，保证重试与原图一致。

### 人物图（`/api/upload` 持久化，生成请求保持纯 JSON）

- 复用背景上传的 Plan B：人物图先经 `/api/upload` 落盘到 `uploads/<项目>/`，
  生成请求只带开关、不带文件。重试可复用已落盘的人物图。
- `api_upload` 新增字段：`model_1..4`、`model_global`（与 `bg_*` 并列处理）。
- `_project_to_product` 把存储的人物图文件名解析成绝对路径：
  每页 `page["model_override"]`，项目级 `product["model_global"]`。
- `generate_single` 解析人物图覆盖：`page.get("model_override")` → `product.get("model_global")`
  → `_pick_model_ref(...)`，结果即本页最终 `model_ref`，供步骤 2 与 4c 共用。

## F. 一键生成与逐页精调共存

- **一键生成（默认，保留现状）**：用户不碰精调，点「🚀 生成商店图」——所有页用默认值
  （文案开、贴纸开、模特 auto、换人 auto、背景/人物图走 AI/自动）。行为与当前完全一致。
- **逐页精调（新增，可选）**：展开某页控件，单独设三态/开关 + 上传人物图。
  未触碰的页继续走默认。
- **统一数据模型**：每页设置的默认值 = 当前一键行为；逐页精调只是覆盖部分页的部分字段。
  一键生成 ≡ 所有页无 override ≡ 不传 `page_overrides`。两模式同一套代码路径，重试复用。
- **UI**：精调控件默认折叠/隐藏，不打扰只想一键出图的用户；需要时展开。

## 前端（`static/app.js` + `templates/index.html`）

- 每页槽位下新增可折叠的「高级」区：
  - 文案 开/关、贴纸 开/关、角落模特 自动/开/关、屏内换人 自动/开/关
  - 人物图上传 `model_<i>`（仅一处入口，供两步共用）
- 项目级新增「全局人物图」上传 `model_global`（仿 `bg_global` 入口与显隐联动）。
- 收集每页 override → `page_overrides` 字典；全默认的页可省略，减小载荷。
- `saveProject()` 的 FormData 追加 `model_1..4` / `model_global`（仿 `bg_*`）。
- 生成 / 重试 payload 带上 `page_overrides`。

## 数据结构

`meta.json` 每页扩展（沿用背景的 `background` 风格）：

```json
{
  "index": 1,
  "page": "图1",
  "title": "...",
  "file": "src_1.png",
  "background": "bg_1.png",       // 已有
  "model_override": "model_1.png" // 新增（可选）
}
```

项目级新增（与 `background_global` 并列）：

```json
{ "model_global": "model_global.webp" }
```

## 错误处理与回退

- 人物图文件不存在 / 损坏 → 记录日志，回退系统自动 `model_ref`（不中断生成）。
- `corner_model = "on"` 但无任何可用人物图 → 回退现有 AI 生成路径；仍无则跳过该步并记日志。
- `screen_replace = "on"` 但截图无法换人（无人物或 AI 失败）→ 回退原始截图（与现状一致）。
- override 字段值非法（不在枚举内）→ 当作缺省值处理。

## 测试

- 单元：override 解析（缺省/部分/全量）、人物图三级优先级解析、三态映射到
  `force_corner_overlay`/`person_mode`。
- 回归：无 `page_overrides` + 无人物图覆盖时，`generate_single` 的判定值
  （`force_corner_overlay`、`person_mode`、`model_ref`）与现状逐一致，保证一键生成零漂移。
- 端到端冒烟：合成截图分别跑「文案关」「贴纸关」「模特强制关」「上传人物图贴角落不抠图」，确认不抛错。

## 实现顺序（概要，细节交给 writing-plans）

1. 人物图三级解析 + 三态映射（纯函数，先测试）。
2. `_paste_corner_model` 新增「上传图不抠图」分支。
3. `generate_single` 接 `overrides` + 人物图覆盖，按页应用显隐与三态。
4. `app.py`：`api_upload` 收 `model_*`；`_project_to_product` 解析；
   `/api/generate`、`/api/retry`、`_run_job`、`_run_retry_job` 透传 `page_overrides`。
5. 前端：每页高级折叠区 + 人物图上传 + payload。
6. 回归 + 端到端验证。
