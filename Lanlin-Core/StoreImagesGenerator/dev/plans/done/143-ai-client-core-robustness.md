---
id: 143-ai-client-core-robustness
title: ai_client 适配层补齐 core 级健壮性（对外接口不变）
depends_on: []
max_retries: 3
---

## 背景 / 目标

demo 的 `ai_client.py` 是并入主工具时的替换点（口子1）。当前它只做最小 AI 调用，缺主工具已有的
健壮性：多凭据轮换、参考图压缩、退避重试、moderation 识别。本 plan **照搬这些能力进 demo 适配层**
（不 import core 私有函数、不改 core，守住「core 对 demo 零感知」隔离），且**对外接口
（`text_to_image`/`image_to_image`/`phone_screen_replace`）签名与返回类型不变**——纯内部增强，
后续 handler 经 `ctx.ai` 调用时无感。

## 具体改动点
- [1] 改 `demo/collage_poster/ai_client.py`：`_generate` 内加**多凭据轮换**——从配置读多个 key，按序轮换/失败切换，全部失败才抛错。凭据来源用 demo 自有配置读法，不 import core 的凭据管理函数。
- [2] 改 `ai_client.py`：`_pil_to_upload` / 参考图路径加**参考图压缩**（超尺寸/超体积的 ref 图上传前等比压缩到安全档），避免请求过大失败。
- [3] 改 `ai_client.py`：`_generate` 加**退避重试**（可重试错误按指数退避重试有限次；`_is_moderation_blocked` 命中的 moderation 错误不重试、直接抛可识别异常）。
- [4] 改 `ai_client.py`：统一异常类型/信息，让上层（runner 的单 step 失败处理）能区分「技术失败（重试后仍失败/凭据耗尽）」与「moderation 拦截」，落 `.error.txt` 时信息可读。
- [5] 新增 `demo/collage_poster/tests/test_ai_client.py`：monkeypatch 掉真实 HTTP，覆盖确定性逻辑——凭据轮换（首个失败切下一个）、moderation 命中不重试、可重试错误重试到上限后抛、参考图压缩触发条件与目标尺寸、对外三函数签名与返回类型不变。**不打真实 AI**。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client.py`）

## 验收标准
<!-- 只改 demo 的 ai_client.py 适配层，不碰 core/app.py。旧调用方 pipeline.py 本 plan 仍在、接口不变故不回归。 -->
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client.py` 全绿
- 无回归：`.venv/bin/python -m pytest demo/collage_poster/tests/test_pipeline.py`（pipeline 仍走旧 ai_client 接口，接口未变应全绿）
- `grep -nE "from core|import core" demo/collage_poster/ai_client.py` 无新增 core 私有函数耦合（隔离不破）

## 执行摘要
All grep hits are docstring/comment references only — no actual `import core`, so isolation holds.

All acceptance criteria met:
- `test_ai_client.py`: 14 passed
- `test_pipeline.py` (no regression): 33 passed
- Isolation grep: only docstring mentions of core, no `import core`

执行摘要：本 plan 在 demo 适配层 `demo/collage_poster/ai_client.py` 内照搬主工具的 AI 调用健壮性，守住「core 对 demo 零感知」隔离（只 import demo 自有 `config`，不 import core 私有函数、不改 core），且对外三函数签名与返回类型完全不变。

改动文件：
- `demo/collage_poster/ai_client.py`
  - [4] 新增统一异常体系：`AIClientError(RuntimeError)` 基类 + `ModerationBlocked`、`AIGenerationError` 子类。继承 RuntimeError 保持向后兼容（上游 `run_and_persist` 以 `except Exception` 捕获落 `.error.txt`），子类型名让画廊红卡能区分「技术失败」与「moderation 拦截」。
  - [1] 新增 `_resolve_credentials()`：运行期按第 1→2→3 对组装 `(key, base)` 凭据列表（KEY_N 空则跳过、BASE_N 空则沿用主 base），每次读 config 当前值便于 monkeypatch/热更新。
  - [2] 新增 `_compress_ref()` 并接入 `_pil_to_upload`：参考图上传前按 `config.OPENAI_IMAGE_REF_MAX_EDGE` 等比压缩最长边降本；上限≤0 / 未超限 / 异常时原样回退。
  - [3] 重写 `_generate()`：外层遍历凭据、内层指数退避重试；moderation 命中立即抛 `ModerationBlocked`（不重试不换凭据），单对重试耗尽切下一对，全部耗尽抛 `AIGenerationError`；参考图只压缩编码一次复用。
- 新增 `demo/collage_poster/tests/test_ai_client.py`（14 用例，全 monkeypatch HTTP + `time.sleep`，不打真实 AI）：覆盖凭据轮换（首对失败切下一对、base 回退、顺序、无凭据抛错）、moderation 不重试不轮换、可重试错误重试到上限后抛、传输异常重试、参考图压缩触发条件与目标尺寸、对外三函数签名与返回类型不变。

验收结果：
- `pytest demo/collage_poster/tests/test_ai_client.py` → 14 passed
- 无回归 `pytest demo/collage_poster/tests/test_pipeline.py` → 33 passed
- `grep -nE "from core|import core" ai_client.py` → 仅 3 处 docstring/注释提及，无实际 core 导入，隔离未破。
