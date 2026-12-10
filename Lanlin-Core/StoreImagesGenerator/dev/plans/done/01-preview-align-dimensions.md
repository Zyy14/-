---
id: 01-preview-align-dimensions
title: 背景池预览对齐主流程——preview_bg_prompt 随机叠加明度/光纹理维度
depends_on: []
max_retries: 3
---

## 背景 / 目标
背景描述池管理页的「生成预览」(`core/orchestrator.py` 的 `preview_bg_prompt`) 目前只把
fragment 传进 `build_background_prompt`，不传 `bg_lightness` / `bg_light_texture`，所以预览
永远是 `bright` + `none` 基线。而正式流程 (`generate_single`) 会由 `_pick_variant_styles`
每套随机抽一档明度(9档) + 一档光纹理(5档)叠加上去。结果：预览看到的背景与正式产出不一致，
用户无法在预览里看到真实效果。

目标：让预览像主流程那样**随机抽一档明度 + 一档光纹理**再生成，使预览所见即主流程所得
（同一条 fragment 的一种真实组合）。本 plan 只做后端 + API + 共享标签常量；前端展示见 plan 02。

## 具体改动点
- [1] 改 `core/prompt_builder.py`：暴露两个 id→中文名映射常量 `BG_LIGHTNESS_LABELS`、
      `BG_LIGHT_TEXTURE_LABELS`（键与 `BG_LIGHTNESS_IDS` / `BG_LIGHT_TEXTURE_IDS` 一一对应，
      作单一真源供 API/前端展示）。放在对应 IDS 常量附近。
- [2] 改 `core/orchestrator.py` 的 `preview_bg_prompt`：
      - 新增可选入参 `bg_lightness: str | None = None`、`bg_light_texture: str | None = None`。
      - None 时**随机抽一档**：`random.choice(BG_LIGHTNESS_IDS)` /
        `random.choice(BG_LIGHT_TEXTURE_IDS)`（含默认档 bright/none，等概率，与主流程无调度器
        偏好时的全池等概率一致）；显式传入且合法则用传入值（供复现/将来指定）。
      - 把抽定的两档透传给 `build_background_prompt(..., bg_lightness=, bg_light_texture=)`。
      - **缓存键纳入这两档**：filename 的 sha1 输入从 `model|aspect_ratio|fragment` 改为
        `model|aspect_ratio|fragment|lightness|light_texture`，避免随机档被首图永久缓存。
      - 返回 dict 补 `bg_lightness` / `bg_light_texture`（无论命中缓存与否都带上），供前端展示。
- [3] 改 `app.py` 的 `api_bg_prompts_preview`：
      - 从请求体读可选 `bg_lightness` / `bg_light_texture`（前端不传即 None → 后端随机）。
      - 非法值（不在对应 IDS 内）回退 None（随机），不报错（防脏输入）。
      - 透传给 `generator.preview_bg_prompt(...)`；返回体自然带上后端回填的档位。
- [4] 新增 `tests/test_preview_bg_prompt.py` 覆盖上述行为（mock 掉真实 AI 调用与落盘，只验
      参数装配 / 缓存键 / 返回值 / 回退语义）：
      - 不传维度 → 返回值含合法 bg_lightness/bg_light_texture（在 IDS 内）。
      - 显式传合法维度 → 原样使用，且不同档 → 不同缓存 filename。
      - 经 app 层传非法维度 → 回退随机、不抛、返回合法档位。
      （验收：`.venv/bin/python -m pytest tests/test_preview_bg_prompt.py`）

## 验收标准
<!-- 改动触及 core/orchestrator.py(preview_bg_prompt)、core/prompt_builder.py(常量)、
     app.py(api_bg_prompts_preview)；窄化到这些模块 + 直接依赖的测试。 -->
- `.venv/bin/python -m pytest tests/test_preview_bg_prompt.py` 全绿（新增用例）
- 无回归：`.venv/bin/python -m pytest tests/test_preview_bg_prompt.py tests/test_bg_prompt.py tests/test_bg_lightness_dimension.py tests/test_background_prompt_decor.py` 全绿
- 手动可选：`/bg-prompts` 页点某条「预览」，多次「重新生成」能看到不同明度组合的背景。

## 执行摘要
All changes are scoped to the plan's target modules plus the directly-dependent test that had to be updated.

## 执行摘要

实现了「背景预览随机抽一档明度 + 一档光纹理」，使 `/bg-prompts` 页预览与主流程 (`generate_single`) 所见即所得。

改动文件：
- `core/prompt_builder.py`：新增 `BG_LIGHTNESS_LABELS`、`BG_LIGHT_TEXTURE_LABELS` 两个 id→中文名映射常量（键与对应 IDS 一一对应，作单一真源供 API/前端展示），放在各自 IDS 常量旁。
- `core/orchestrator.py`：`preview_bg_prompt` 新增可选入参 `bg_lightness` / `bg_light_texture`——为 None 或非法值时 `random.choice` 全池等概率抽（含默认档 bright/none，与主流程无调度器偏好时一致），合法值原样使用；抽定档位透传给 `build_background_prompt`；缓存键从 `model|aspect_ratio|fragment` 扩为 `model|aspect_ratio|fragment|lightness|light_texture`（避免随机档被首图永久缓存）；返回体无论是否命中缓存都带上这两档。
- `app.py`：`api_bg_prompts_preview` 从请求体读可选两档，非法值（不在 IDS 内）回退 None 交后端随机（不报错），透传给 generator，返回体自然带回填档位。
- `tests/test_preview_bg_prompt.py`（新增）：覆盖不传维度→合法随机+透传、命中缓存带档位、显式合法值原样用、不同档不同 filename、app 层非法值回退随机不抛。
- `tests/test_bg_preview_cache.py`（更新）：原有跨调用缓存断言依赖同一缓存键，因随机抽档会漂移，故把相关用例显式钉住 `bright/none` 保持原意（缓存命中/force 重跑/模板解耦）。

验收结果：
- `tests/test_preview_bg_prompt.py` 5 passed
- 无回归套件 `test_preview_bg_prompt + test_bg_prompt + test_bg_lightness_dimension + test_background_prompt_decor + test_bg_preview_cache` 共 44 passed
