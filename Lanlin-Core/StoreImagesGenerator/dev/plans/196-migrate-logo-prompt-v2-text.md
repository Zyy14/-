---
id: 196-migrate-logo-prompt-v2-text
title: Logo Prompt v2 视觉分析/建议/翻译接入统一文本入口
depends_on: [185-ai-providers-text-fallback]
max_retries: 3
---

## 背景 / 目标
`core/logo_prompt_v2/vision.py`（图片视觉分析）与 `core/logo_prompt_v2/suggest.py`
（`suggest`/`refine`/`translate` 三个方法）迁移到 `analyze_with_fallback`。

## 具体改动点
- [1] 改 `core/logo_prompt_v2/vision.py`：删除 `_get_client` 方法（`self._client if
  self._client is not None else config.get_client()`），`analyze(self, image_bytes,
  instruction, max_retries=2)` 内部改为
  `analyze_with_fallback(Image.open(BytesIO(image_bytes)).convert("RGB"), instruction,
  response_schema（沿用现有 schema）, prefer="gemini")`。**注意**：该类构造函数原本
  支持依赖注入 `client` 参数（供测试传入假客户端）——迁移后这个依赖注入点失效
  （`analyze_with_fallback` 不接受外部 client），本 plan 需要同步改造该类现有测试的假
  client 方式为 `monkeypatch` `core.ai_providers.gemini_text._client_for` 或直接
  `monkeypatch` `analyze_with_fallback` 本身，具体选择记入执行摘要。
- [2] 改 `core/logo_prompt_v2/suggest.py` 的三个类（`suggest`/`refine`/`translate` 方法
  所在类，line ~100-245）：同样删除各自的 `_get_client`，改为调
  `analyze_with_fallback`（`translate` 是纯文本返回字符串而非 dict 的场景——若现有
  `response_schema` 用法是"返回单字段 dict 再取值"，保留该模式不改变对外方法返回类型
  `str`；否则记入执行摘要说明实际适配方式）。

## 验收标准
- 用 `grep -rln "logo_prompt_v2.vision\|logo_prompt_v2.suggest" tests/` 反查确认实际测试文件名（含 `tests/test_logo_prompt_v2_provider.py` 及可能存在的独立视觉分析/建议测试文件），对所有命中文件运行 `.venv/bin/python -m pytest <命中文件列表>` 全绿

## 执行摘要

### 改动
- `core/logo_prompt_v2/vision.py::GeminiLogoVisionAnalyzer`：删除 `_get_client`；
  `analyze()` 改为 `analyze_with_fallback(image, instruction, _RESPONSE_SCHEMA,
  prefer="gemini")`，`AIClientError` 转 `RuntimeError`（保持对外契约）；原先自己
  维护的重试循环（连同专门兜的 SSL EOF 一次性网络瞬断注释）整段删除——重试已下沉
  到 provider/RelayPool 层。`client`/`max_retries` 形参保留但已弃用。
- `core/logo_prompt_v2/suggest.py`：`DimensionSuggester.suggest` 与
  `FragmentRefiner.refine`/`translate`（合并 `_call` 辅助方法）同构迁移，都删除
  `_get_client` 与各自的重试循环，改走 `analyze_with_fallback`。`translate`/`refine`
  返回类型不变（`translate` 仍是 `str`，从 `_TRANSLATE_SCHEMA` 结果里取
  `"translation"` 字段——现有 schema 设计已经是"返回单字段 dict 再取值"模式，
  照旧沿用，未改造）。
- **依赖注入点选择（plan 要求记录）**：测试的假 client 方式改为直接 monkeypatch
  各模块的 `analyze_with_fallback`（而非 `core.ai_providers.gemini_text._client_for`）
  ——更贴近"业务代码只认 analyze_with_fallback 这一个入口"的既定架构，且与
  193/194/195 已建立的测试模式一致。
- **必要连带修复（构造函数依赖注入点失效的直接后果，若不修会在请求期抛
  `AttributeError`，超出 plan 列出的两个文件但是删除 `_get_client` 的直接后果）**：
  - `web/logo_prompt_v2.py` 的 `suggest_dimensions`/`refine_fragment`/
    `translate_fragment` 三个路由原先都是 `client = vision._get_client(); X =
    Cls(client=client)`——`_get_client` 已删除，改为直接 `Cls()`（`client` 形参
    仍存在但不再需要显式传值）。
  - `app.py`：`app.logo_prompt_v2_vision = GeminiLogoVisionAnalyzer() if
    config.GCP_PROJECT_ID else None` 的旧闸门与"是否配置了 GEMINI_TEXT_*/
    OPENAI_TEXT_* 中转站凭据"这个新的真实可用性条件已经脱钩（迁移后该分析器
    完全不读 `GCP_PROJECT_ID`）——改为无条件构造
    `app.logo_prompt_v2_vision = GeminiLogoVisionAnalyzer()`，凭据缺失/全站失败
    的失败路径下沉到调用期的 `RuntimeError`（三个路由已有 502 分支兜底）。
    与 193 迁移里修 `app.py::_derive` 的性质一致：都是"迁移后旧的前置可用性闸门
    读错了信号源"的连带修复。

### 新增测试
- `tests/test_logo_prompt_v2_vision.py`：全量改写为 monkeypatch
  `vision.analyze_with_fallback`。删除原「网络瞬断重试后成功」/「重试耗尽仍
  失败」两个用例——它们测的是旧实现自己维护的重试循环，迁移后重试下沉到
  provider/RelayPool 层（已有 `tests/test_ai_providers_relay_pool.py` 覆盖），
  vision.py 不再自己重试，用例随实现一并移除。
- `tests/test_logo_prompt_v2_suggest_api.py`（新文件）：`suggest.py`
  本身此前无任何专属测试文件，也没有任何测试覆盖
  `web/logo_prompt_v2.py` 的 suggest-dimensions/refine-fragment/
  translate-fragment 三个路由（`grep -rln "suggest-dimensions\|refine-fragment\|
  translate-fragment" tests/` 零命中）。既然本次改动直接触及这三个路由的
  client 取值逻辑（否则会在请求期抛 `AttributeError`——这是不修就会炸的真实
  回归风险，不是"顺手加测"），新增该文件覆盖：三路由在无 client 注入下正常调用
  `DimensionSuggester`/`FragmentRefiner`、`RuntimeError` 正确转 502、
  `logo_prompt_v2_vision` 未注册时正确转 503。

### 验收结果
- 按 `grep -rln "logo_prompt_v2.vision\|logo_prompt_v2.suggest" tests/` 反查：
  仅命中 `tests/test_logo_prompt_v2_vision.py`（`suggest.py` 无命中，证实上面
  "无专属测试"的判断）。
- `.venv/bin/python -m pytest tests/test_logo_prompt_v2_vision.py
  tests/test_logo_prompt_v2_provider.py tests/test_logo_prompt_v2_suggest_api.py
  tests/test_logo_prompt_v2_api.py tests/test_logo_prompt_v2_analysis.py
  tests/test_logo_prompt_v2_generation.py tests/test_logo_prompt_v2_generation_contract.py
  tests/test_logo_prompt_v2_generation_retry.py` → 38 passed。
- `python -c "import app"` 正常（`app.logo_prompt_v2_vision` 无条件构造不影响
  导入期）。
