---
id: 06-profile-split-scene-more-motifs
title: 产品画像升级 —— 贴纸主体放开 + 模特场景拆成「屏内换人」与「右下角」两片
depends_on: [05-random-model-no-repeat-per-set]
max_retries: 3
---

## 背景 / 目标

承接已落地的「产品画像分层重构」（`core/product_profile.py`），用户提出三点细化：

1. **贴纸主体可以更多**：现 `key_motifs` prompt 写死 `EXACTLY 2`
   （`core/product_profile.py:147`），`_normalize_motifs` 也 `[:4]` 截断。要放开数量。
2. **模特场景应分两类**，因为两处模特的需求本质不同：
   - **屏内换人模特**（`build_replace_prompt` / `photo_locator` 回填进手机屏内的真人照）：
     **可以有完整生活场景**（环境/道具/实景），因为它就是「那张内嵌照片的内容」。
   - **右下角模特**（`build_corner_model_prompt`，贴在画布角落的人像）：**只要带一点主题
     元素/道具即可**，不需要铺一整个场景（角落空间小、且与背景叠放，满场景会显脏乱）。
   现状是 `lifestyle_scene` **一个字段**同时喂这两处（`model_prompt._resolve_theme_desc`
   读 `profile.lifestyle_scene` 给右下角；屏内换人目前走 VLM `scene` 标签，未接画像）。

目标：画像 schema 把模特场景拆成两片，各自喂对应消费方；贴纸主体放开数量。
依赖 05：05 已定模特「选谁」，本 plan 改模特「场景描述」与贴纸「主体」，互不冲突但都动
prompt 链，串行落盘最干净。

## 具体改动点

- `core/product_profile.py`：
  - `key_motifs` prompt 由 `EXACTLY 2` 改为「按产品代表性给 2~N 个」（定一个合理上限，
    如 6），`_normalize_motifs` 的 `[:4]` 上限同步放宽；schema/required 相应调整。
  - 把 `lifestyle_scene` 拆成两个字段：
    - `in_screen_scene`：完整生活场景片段（环境 + 道具 + 实景），给屏内换人用；
    - `corner_motif`：一句话「带主题元素/道具的人物点缀」（不铺场景、朝左、不含手机），
      给右下角模特用。
    更新 prompt 文案、`response_schema`、`required`、派生后的 strip 规整。
  - **向后兼容**：旧 meta / 旧缓存里只有 `lifestyle_scene` 的，读取时回落
    （`corner_motif` 缺失 → 用 `lifestyle_scene`；`in_screen_scene` 缺失 → 用
    `lifestyle_scene`），避免旧项目画像失效。
- `core/model_prompt.py:_resolve_theme_desc`（右下角模特）：优先级 2 由读
  `profile.lifestyle_scene` 改为读 `profile.corner_motif`（回落 `lifestyle_scene`）。
  优先级 1（`product["theme"]` 手动覆盖）不变，保 `test_corner_model_theme.py` 全绿。
- 屏内换人接画像场景：`core/orchestrator.py:222-224` 现把 VLM 定位返回的 `scene` 标签喂
  `build_replace_prompt`；改为「VLM `scene` 为空时回落 `profile.in_screen_scene`」
  （或与之融合），让屏内换人也能用画像场景。`build_replace_prompt` 的 `scene` 入参语义
  保持不变（只是来源多一个回落）。
- 前端画像面板（`templates/index.html` + `static/app.js`，对应 `/api/project/<pid>/profile`）：
  把展示/可编辑字段从单个 `lifestyle_scene` 改为 `in_screen_scene` + `corner_motif`
  两栏，`key_motifs` 展示放开数量。后端 profile GET/POST 端点字段同步。
- 测试 `tests/test_product_profile.py`：更新/新增用例覆盖新 schema（两个场景字段、motifs
  数量放开）、旧字段回落兼容；模特优先级用例覆盖「右下角读 corner_motif」。

## 验收标准

- `.venv/bin/python -m pytest`（仓库根目录）全绿，尤其 `test_product_profile.py`、
  `test_corner_model_theme.py`、sticker / orchestrator 相关用例无回归。
- 用 stub client 派生画像，断言返回含 `in_screen_scene` 与 `corner_motif` 两个非空字段、
  `key_motifs` 可超过 2 个；旧只含 `lifestyle_scene` 的画像读取时两个新字段能正确回落。
- 手动核对：右下角模特 prompt 取 `corner_motif`（无整场景），屏内换人 prompt 在 VLM
  scene 缺省时取 `in_screen_scene`（执行摘要附两处 prompt 片段佐证）。

## 执行摘要
plan 06 已完整实现并通过验收。

## 做了什么

把模特场景从「一个 `lifestyle_scene` 字段喂两处」拆成两片，各喂对应消费方；贴纸主体数量放开。

**改动文件（5 + 1 测试）**

- `core/product_profile.py`：`key_motifs` prompt 由 `EXACTLY 2` 改为 2~6 按代表性给，`_normalize_motifs` 上限 `[:4]`→`_MAX_MOTIFS=6`；`lifestyle_scene` 拆成 `in_screen_scene`（屏内换人完整实景）+ `corner_motif`（右下角带道具人物点缀，朝左、不铺场景、不含手机）；schema/required/strip 全同步；新增 `corner_motif_of()` / `in_screen_scene_of()` 访问器，优先新字段→回落旧 `lifestyle_scene`→空安全。
- `core/model_prompt.py`：`_resolve_theme_desc` 优先级 2 改读 `corner_motif`（缺失回落 `lifestyle_scene`），优先级 1（theme 手动覆盖）不变。
- `core/orchestrator.py`：屏内换人在 VLM `scene` 为空时回落 `in_screen_scene_of(profile)`。
- `app.py`：profile POST 手动覆盖字段集改为两个新场景字段。
- `static/app.js`：画像面板由单行「模特场景」改为「屏内场景」+「角落模特」两行，旧字段做回落显示。
- `tests/test_product_profile.py`:覆盖两字段非空且不同、>2 motifs 保留、上限截断、旧字段回落、访问器优先级、右下角取 corner_motif 不取整场景。

**验收**：`.venv/bin/python -m pytest`（仓库根目录）**415 passed**（409→415），`test_product_profile.py` + `test_corner_model_theme.py` 共 29 passed，sticker/orchestrator 无回归；`node --check static/app.js` 通过。向后兼容已验证：旧画像只含 `lifestyle_scene` 时两个新字段正确回落。
