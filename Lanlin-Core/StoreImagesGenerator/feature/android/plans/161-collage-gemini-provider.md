---
id: 161-collage-gemini-provider
title: 新增 gemini 出图 provider（尺寸适配 + 失败映射 + 门面分派）
depends_on: [160-collage-openai-provider-facade]
max_retries: 3
---

## 背景 / 目标
在 160 的 provider 骨架上加入 **gemini（`gemini-3-pro-image`）作为第二个出图供应商**。gemini 只吃「宽高比 + 分辨率档」而非任意像素尺寸，这个规格差异要在 provider 内部消化：门面把精确像素目标 `W×H` 交给 gemini provider，provider 内部「选就近合法宽高比 → 选刚好覆盖的最小档并按 `COLLAGE_GEMINI_MAX_TIER` 封顶 → 出图后交门面 resize 回精确尺寸」。gemini provider 实现与 openai 同一组原语（`generate` / `generate_many`），并注册进 `ai_client` 的 backend 分派表。门面 5 函数的对外签名此 plan **仍不加 backend 形参**（留 162）——本 plan 通过在门面内部临时以「provider 选择点」验证 gemini 可被调用即可，backend 打通到 handler 在 162。

## 关键规格（已核实，`google-genai` 2.5.0）
- `aspect_ratio` 合法值：`1:1, 2:3, 3:2, 3:4, 4:3, 9:16, 16:9, 21:9`。
- `image_size` 合法档：`1K, 2K, 4K`，缺省 `1K`。
- 模型硬编码 `gemini-3-pro-image`（不读 `config.IMAGE_MODEL`、不做 config 项）。
- 复用 `config.get_client()`（Vertex）、`config.resolve_person_generation("gemini-3-pro-image")`。

## 具体改动点
- [1] 改根 `config.py`：新增 `COLLAGE_GEMINI_MAX_TIER = os.environ.get("COLLAGE_GEMINI_MAX_TIER", "2K").strip()`（分辨率档封顶，默认 `2K`，放开 4K 时改环境变量即可）。（验收：`.venv/bin/python -c "import config; assert config.COLLAGE_GEMINI_MAX_TIER=='2K'"`）
- [2] 新增 `demo/collage_poster/providers/gemini_image.py`：仿 core 各写一份**薄的**私有辅助（不 import core 私有）——`_extract_image(resp)`（取首段 `inline_data.data`）、`_diagnose_no_image(resp)`（判 `blocked`）、`_loosest_safety_settings()`（仿 `core/prompt_builder`，用 `google.genai.types` 组安全档）。
- [3] `gemini_image.py` 尺寸适配三步纯函数（可独立单测）：
  - `_pick_aspect_ratio(w, h) -> str`：在 8 个合法比里取比值 `w/h` 最接近的（`1290×2796`→`9:16`；方图→`1:1`）。
  - `_pick_image_size(w, h) -> str`：按最长边取刚好覆盖的最小档（`≤1024→1K`、`≤2048→2K`、否则 `4K`），再按 `config.COLLAGE_GEMINI_MAX_TIER` 封顶。
  - 二者组合成 provider 内部的 `_target_to_gemini(w, h) -> (aspect, tier)`。
- [4] `gemini_image.generate(prompt, target_wh, ref_ims=None, ref_bg=None) -> bytes`：
  - `client = config.get_client()`；`cfg = GenerateContentConfig(response_modalities=["IMAGE"], image_config=ImageConfig(aspect_ratio=aspect, image_size=tier, person_generation=config.resolve_person_generation("gemini-3-pro-image")), safety_settings=_loosest_safety_settings())`。
  - `contents = [prompt]`（无 ref）或 `[prompt, *ref_ims]`（有 ref）——gemini 不分文生/图生端点。ref 预处理复用门面已有的 `_compress_ref` / `_flatten_ref`（绿幕链路 `ref_bg` 铺纯绿是语义必需）：由门面在传入前处理，或 provider 调 `openai_image._compress_ref`/`_flatten_ref`（择一，避免重复实现，记在执行摘要）。
  - `resp = client.models.generate_content(model="gemini-3-pro-image", contents=..., config=cfg)`；`data = _extract_image(resp)`。
  - 失败映射：`_diagnose_no_image` 判 `blocked` → `ai_client.ModerationBlocked`；其余无图 / 客户端异常 → `ai_client.AIGenerationError`。
  - **注意**：`target_wh` 是精确像素 `(W,H)`，provider 返回的 bytes 是 gemini 固定档尺寸，**resize 回精确尺寸由门面做**（provider 不 resize）。
- [5] `gemini_image.generate_many(prompt, target_wh, ref_ims=None, n=1, ref_bg=None) -> list[bytes]`：gemini 单次只出 1 张，故并发逐张调 `generate` n 次（仿 core `_gen_one` 并发形态），聚合成 `list[bytes]`；实得可少于 n（坏项跳过），一张都没有才抛 `AIGenerationError`。
- [6] 改 `ai_client.py`：加 backend→provider 分派表（如 `_PROVIDERS = {"chatgpt_image": openai_image, "gemini": gemini_image}`）与解析函数 `_resolve_backend(backend) -> provider`（缺省读 `getattr(config,"COLLAGE_DEFAULT_IMAGE_BACKEND",None) or "chatgpt_image"`）。5 门面函数内部改为「`prov = _resolve_backend(backend_local)` 取 provider 调原语」，其中 `backend_local` 此 plan 仍恒为默认（对外签名不加参数，留 162）。**关键**：openai provider 原语吃 `size: str`（像素档字符串），gemini 吃 `target_wh: (W,H)`——门面需按 provider 决定传形态：给 openai 传 `canvas_to_size(...)` 档字符串，给 gemini 传 `(W,H)` 元组并在收到 bytes 后 resize 到精确尺寸。统一两者的调用契约（建议门面统一持有精确 `(W,H)`，openai 分支内部再折算 `canvas_to_size`），把差异藏在门面分支里。记在执行摘要。

<!--
说明：resize/抠绿/铺底后处理全部留门面，对 handler 透明。gemini 出图视觉验收交画廊人眼，本 plan 单测只用假 Vertex client 验确定性逻辑，不打真实 Vertex。
-->

## 验收标准
<!-- 改动模块：providers/gemini_image + ai_client 门面分派 + config。禁止裸全量。 -->
- 新增 `.venv/bin/python -m pytest demo/collage_poster/tests/test_provider_gemini_image.py` 全绿，覆盖：
  - 尺寸映射：`_pick_aspect_ratio(1290,2796)=="9:16"`、方图 `=="1:1"`；`_pick_image_size` 按最长边取档且被 `COLLAGE_GEMINI_MAX_TIER` 封顶（monkeypatch config 到 `1K`/`4K` 各验一次）。
  - 假 Vertex client（stub `client.models.generate_content` 返回带 `inline_data` 的假 resp）：有/无 ref 分别走 `[prompt,*refs]`/`[prompt]`。
  - 无图 → `AIGenerationError`；`_diagnose_no_image` 判 blocked → `ModerationBlocked`。
  - `generate_many(n=3)` 并发逐张调 `generate` 3 次、聚合 3 张。
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client.py` 全绿，加/扩用例：门面 backend 分派——monkeypatch 两 provider 原语，断言默认走 openai、`_resolve_backend("gemini")` 取 gemini、后处理（resize / 抠绿）两边都跑。
- 无回归：`.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client.py demo/collage_poster/tests/test_ai_client_analyze.py demo/collage_poster/tests/test_provider_gemini_image.py` 全绿
- `.venv/bin/python -c "import config; assert config.COLLAGE_GEMINI_MAX_TIER"` 通过

## 执行摘要
All six change points are implemented and every acceptance command passes.

## 执行摘要

在 160 的 provider 骨架上加入了 gemini（`gemini-3-pro-image`）作为第二出图供应商，与 openai 暴露同一组原语（`generate` / `generate_many`），并接入 `ai_client` 门面的 backend 分派表。`core/` 零改动。

改了 4 个文件：
- **`config.py`** — 新增 `COLLAGE_GEMINI_MAX_TIER`（默认 `2K`）。
- **新增 `providers/gemini_image.py`** — 薄私有辅助（`_extract_image`/`_diagnose_no_image`/`_loosest_safety_settings`，仿 core 精简、不 import core 私有）+ 尺寸适配三步纯函数（`_pick_aspect_ratio`/`_pick_image_size`/`_target_to_gemini`）+ `generate`/`generate_many`（provider 不 resize，失败映射到 `ModerationBlocked`/`AIGenerationError`）。ref 预处理复用 `openai_image._flatten_ref`/`_compress_ref`。
- **`ai_client.py`** — `_PROVIDERS` 分派表 + `_resolve_backend` + `_dispatch_rgba`/`_dispatch_rgba_many`，把「openai 吃档字符串、gemini 吃 (W,H) 元组并 resize 回精确尺寸」的差异藏进门面分支；5 门面函数对外签名逐字不变。
- **测试** — 新增 `test_provider_gemini_image.py`（17 例）+ 扩 `test_ai_client.py`（+6 例 backend 分派）。

验收全绿：gemini provider 17 passed、test_ai_client 34 passed、三文件无回归合计 60 passed、config 断言通过、`core/` diff 为空。

三处决策记在了 plan 执行摘要里：ref 预处理由 provider 调 openai 私有函数（避免重复实现）；openai 分支门面不 resize（保持历史契约，只 gemini 消化尺寸差异）；门面统一持档字符串、gemini 分支 `_parse_size` 折回精确目标（不持两份尺寸真源）。
