---
id: 160-collage-openai-provider-facade
title: 抽出 openai provider，ai_client 改门面（provider 可插拔骨架）
depends_on: []
max_retries: 3
---

## 背景 / 目标
`demo/collage_poster/ai_client.py` 现在把 OpenAI gpt-image httpx 实现和「供应商无关的后处理」揉在一起，无法加第二家出图供应商。本 plan 只做**结构化重构、不引入 gemini、不改任何对外行为**：把 OpenAI 实现整体搬进 `providers/openai_image.py`，`ai_client.py` 的 5 个出图函数改成「门面」——按 backend（此阶段恒为 openai）选 provider 调底层原语，供应商无关的后处理（`convert("RGBA")` / `resize` / `_fit_cover` 相关归一 / `_chroma_key_green` 抠绿 / `_flatten_ref` 铺底）留在门面两供应商共用。对外 5 函数（`text_to_image` / `text_to_images` / `image_to_image` / `phone_screen_replace` / `foreground_on_greenscreen`）签名、返回类型、产物**逐字不变**；`analyze_images` 完全不动。

## 具体改动点
- [1] 新增 `demo/collage_poster/providers/__init__.py`（空包声明）。
- [2] 新增 `demo/collage_poster/providers/openai_image.py`：把现有 OpenAI 实现整体搬入——`_TIMEOUT`、`_extract_image_bytes_list` / `_extract_image_bytes`、`_is_moderation_blocked`、`_resolve_credentials`、`_compress_ref`、`_flatten_ref`、`_pil_to_upload`、`_generate_many`、`_generate`、`canvas_to_size`。对外暴露两个原语：`generate(prompt, size, ref_ims=None, ref_bg=None) -> bytes` 与 `generate_many(prompt, size, ref_ims=None, n=1, ref_bg=None) -> list[bytes]`（即现有 `_generate` / `_generate_many` 的公开封装）。异常类型仍从 `ai_client` 引入或迁至 provider 后由 `ai_client` re-export（见 [4]），保证 `ai_client.ModerationBlocked` / `AIGenerationError` 名称对外不变。`_flatten_ref` 依赖的 `GREENSCREEN_RGB` 常量随门面保留（见 [3]），provider 用参数 `ref_bg` 接收、不自持业务常量。
- [3] 改 `demo/collage_poster/ai_client.py`：保留异常类（`AIClientError` / `ModerationBlocked` / `AIGenerationError`）、`GREENSCREEN_RGB`、`_chroma_key_green`、`_KEEP_PHONE_MOCKUP`、`analyze_images` 及其私有依赖（`_ANALYZE_MODEL` 等）。删掉已搬走的 OpenAI 私有函数，改为 `from .providers import openai_image`。为 `canvas_to_size` 保留对外可调用（`ctx.ai.canvas_to_size` 被多个 handler 用）——门面直接 re-export `openai_image.canvas_to_size`。
- [4] 改 `ai_client.py` 5 个出图门面函数：内部改为「选 provider（此阶段固定 `openai_image`）→ 调 `generate`/`generate_many` 取 bytes → 门面做后处理」。逐一核对：
  - `text_to_image`：`openai_image.generate(prompt, canvas_to_size(w,h))` → `convert("RGBA")`。
  - `text_to_images`：`openai_image.generate_many(prompt, canvas_to_size(w,h), n=n)` → 逐张 `convert("RGBA")`。
  - `image_to_image`：size 缺省按首张 ref 取档 → `generate(prompt, size, ref_ims=ims)` → `convert("RGBA")`。
  - `phone_screen_replace`：拼 `_KEEP_PHONE_MOCKUP` → `generate(..., ref_ims=[mockup,shot], ref_bg=GREENSCREEN_RGB)` → `convert("RGBA")` → `_chroma_key_green`。
  - `foreground_on_greenscreen`：无 ref/有 ref 两路分别 `generate(..., ref_bg=GREENSCREEN_RGB)` → `convert("RGBA")` → `_chroma_key_green`（`keep_raw` 逻辑原样）。
  抠绿 / 铺底 / resize 归一等后处理留门面，provider 只吐 bytes。
- [5] 全局搜引用修正：`grep -rn "ai_client._generate\|ai_client._resolve_credentials\|ai_client._compress_ref\|ai_client._pil_to_upload\|ai_client._extract_image" demo/collage_poster` 把测试/其它模块里指向已搬走私有函数的引用改到 `providers.openai_image`（若测试直接 monkeypatch 这些私有名，见 [6]）。

<!--
说明：本 plan 是纯重构，判据是「对外行为零漂移」。provider 原语签名此阶段仍用 openai 的 `size: str`（像素档字符串），门面不动 backend 概念——backend 形参和分派表留到 161/162。
-->

## 验收标准
<!-- 只列改动模块（ai_client + 新 providers）+ 直接上游测试，禁止裸全量。 -->
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client.py` 全绿（现有 openai 健壮性用例：多凭据轮换/压缩/退避/moderation。若用例 monkeypatch 的私有名随搬家改了位置，同步改 import 路径，逻辑断言不变）
- 无回归：`.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client.py demo/collage_poster/tests/test_ai_client_analyze.py` 全绿（analyze_images 未改，防搬家误伤）
- `grep -rn "ai_client\._generate\|ai_client\._resolve_credentials\|ai_client\._compress_ref\|ai_client\._pil_to_upload" demo/collage_poster` 无残留指向已删私有名的引用
- `.venv/bin/python -c "from demo.collage_poster import ai_client; assert all(hasattr(ai_client, f) for f in ['text_to_image','text_to_images','image_to_image','phone_screen_replace','foreground_on_greenscreen','canvas_to_size','analyze_images','ModerationBlocked','AIGenerationError'])"` 通过（对外符号未丢）

## 执行摘要
All acceptance criteria pass. The plan's structural changes ([1]–[4]) were already on disk from a prior run; this run's actual work was step [5]: the test file still monkeypatched/referenced the moved private symbols via `ai_client.*`, which broke 24 tests. I repointed `httpx`/`time` and the 8 moved private functions to `providers.openai_image` (leaving `config`, `GREENSCREEN_RGB`, `_chroma_key_green`, and the exception classes on the facade), keeping every logic assertion unchanged.


## 执行摘要

本 plan 的结构性重构（改动点 [1]–[4]）在本轮开始前**已落地在磁盘上**：`providers/__init__.py`（空包声明）、`providers/openai_image.py`（OpenAI 实现整体搬入，对外暴露 `generate` / `generate_many` 原语，并 re-export `canvas_to_size`）、`ai_client.py`（改为门面：`from .providers import openai_image`，5 个出图函数调原语取 bytes、供应商无关后处理 `convert("RGBA")` / `_chroma_key_green` 抠绿 / `GREENSCREEN_RGB` 铺底留门面，`analyze_images` 未动）均已复核确认到位、签名与返回类型逐字不变。

**本轮实际改动**（改动点 [5]，仅一个文件）：

- `demo/collage_poster/tests/test_ai_client.py` — 搬家后测试仍按旧位置引用/monkeypatch 私有名，导致 24 例 `AttributeError` 失败。修正：
  - 新增 `from demo.collage_poster.providers import openai_image`。
  - `_install_client` 的 `monkeypatch.setattr` 从 `ai_client.httpx` / `ai_client.time` 改到 `openai_image.httpx` / `openai_image.time`（这两个模块已随实现搬走）。
  - 8 个已搬走的私有函数引用（`_generate` / `_generate_many` / `_resolve_credentials` / `_compress_ref` / `_pil_to_upload` / `_extract_image_bytes_list` / `_extract_image_bytes` / `_flatten_ref`）从 `ai_client.*` 重指到 `openai_image.*`。
  - `test_foreground_on_greenscreen_empty_refs_with_size_ok` 原 monkeypatch `ai_client._generate`，门面现改调 `openai_image.generate`，故改为 patch `openai_image.generate` 并把 lambda 签名对齐门面实际传参（`prompt, size, ref_ims=None, ref_bg=None`）。
  - `config`（两模块共享）、`GREENSCREEN_RGB` / `_chroma_key_green` / 异常类（仍在门面）保持指向 `ai_client`，**所有逻辑断言一字未改**。

**验收结果**（全部实跑通过）：

- `pytest test_ai_client.py` — **28 passed**。
- 无回归 `test_ai_client.py + test_ai_client_analyze.py` — **37 passed**（analyze_images 未被搬家误伤）。
- `grep` 已删私有名残留 — 无（`ai_client._generate` 等在整个 `demo/collage_poster` 包内零命中）。
- 对外符号存在性 `python -c "..."` — 通过（9 个对外符号 `text_to_image` / `text_to_images` / `image_to_image` / `phone_screen_replace` / `foreground_on_greenscreen` / `canvas_to_size` / `analyze_images` / `ModerationBlocked` / `AIGenerationError` 全在）。
