# Logo Prompt v2 Completion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (lightweight variant: no dedicated worktree, controller performs task review directly instead of a separate reviewer subagent) to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把已经搭好骨架但两端未接通的 Logo Prompt v2「设计台」(`/logo-prompt-designer`) 与「生产页」(`/logo-production`) 补齐为端到端可用的功能：真正的示例分析、可用的候选方案审核/测试/发布五步流程、真实的已发布主题、生产页动态主题列表，并最终发布出至少一个真实的 active revision 验证全链路。

**Architecture:** 不引入新的存储抽象，全部在既有 `core/logo_prompt_v2/*` 服务与 `web/logo_prompt_v2.py` Blueprint 之上补缺口：新增一个复用现有 Vertex GenAI 客户端的 vision 适配器、两个只读的小接口（候选预览编译、已发布主题列表）、给种子导入脚本加一个主题标记开关，其余全部是把已经存在但从未接线的后端能力（candidates/promote/publish/compile）真正连到设计台前端，以及把生产页主题下拉从硬编码改成读接口。

**Tech Stack:** Python 3.13, Flask 3.1, google-genai (Vertex AI，`config.get_client()`), Pillow, vanilla JavaScript, CSS, pytest, Node `--check` 语法检查。

**Spec:** 本计划直接对应并补齐 `docs/superpowers/plans/2026-09-08-logo-prompt-designer-workflow.md` 与 `docs/superpowers/plans/2026-09-08-logo-production-page.md` 两份既有计划里从未真正接线的部分；设计约束沿用 `docs/superpowers/specs/2026-09-08-logo-prompt-production-pipeline-design.md`。

## Global Constraints

- Runtime reads must not import or launch `chatgpt-image`（保持既有基础设施约束：`core/logo_prompt_v2/*` 不依赖兄弟仓库的运行期代码；本计划只从兄弟仓库的**静态历史 JSON 数据**里一次性导入 Seed，不导入代码、不在运行期调用）。
- 已发布 revision 不可变；发布只能通过 `PromptPackageService.publish()` 产生新 revision，禁止手工写 `active.json`。
- 所有新路径解析必须落在 `PromptDataStore.root`（`LOGO_PROMPT_DATA_DIR`）之下，复用现有 `_target()` 校验，不新增越权路径。
- 生产页 (`/logo-production`) 不得暴露 Prompt 编辑；`tests/test_logo_production_api.py::test_production_page_does_not_expose_prompt_editing` 断言页面不含"编辑 Prompt 模板"文案，新代码不能破坏这条断言。
- 设计台页面 (`/logo-prompt-designer`) 必须保留 `tests/test_logo_prompt_v2_api.py::test_designer_page_exposes_the_five_stage_workflow` 断言的五个原样字符串：`选择优质 Prompt`、`上传示例 Logo`、`审核设计维度`、`测试 Prompt`、`发布版本`。
- Provider（生成）失败不得改变任何 Prompt 包/revision/候选/分析数据；本计划不改 `LogoGenerationService`/`OpenAILogoProvider` 的既有行为。
- 每个任务只运行本任务改动模块的直接测试 + 上游相关测试（CLAUDE.md 约定），不跑全量 `pytest`。
- 前端改动跑 `node --check`；纯前端文件改动不新增 pytest，用既有契约测试兜底。
- 本计划**不**把 `LogoGenerationService.start()` 从同步改成异步任务队列——这是已知的架构限制（Flask 请求线程内同步调用 Provider），出于范围控制本次不动；已记录在下方"Out of Scope"。

## Out of Scope（明确不做，避免范围蔓延）

- `LogoGenerationService` 同步执行改异步任务队列。
- 修复 `candidates.update()` 里 `disable_option` 操作设置的 `dimension["enabled"]` 从未被 `compile_prompt` 读取的既有不一致（这是本计划改动范围之外的既有代码问题，不在本次触碰的文件里，不做无关重构）。
- 老的 `logo_prompt_studio`（bridge 版工作台）与 `logo-integration` 子进程链路——两者都已各自完整可用，不属于本次范围。

---

### Task 1: Logo 示例分析适配器接入

**Files:**
- Create: `core/logo_prompt_v2/vision.py`
- Modify: `app.py`（挂载 `app.logo_prompt_v2_vision`）
- Modify: `web/logo_prompt_v2.py:52-62`（`analyze_asset` 补 `RuntimeError` → 502 的错误处理，与同文件 `start_production` 里 `except RuntimeError` 分支手法一致）
- Test: `tests/test_logo_prompt_v2_vision.py`

**Interfaces:**
- Consumes: `config.get_client()`（已存在，`config.py:369`，返回 Vertex GenAI `genai.Client`，`@lru_cache` 全局单例）；`core.logo_prompt_v2.analysis.AnalysisService.analyze(theme, asset_id, mode)`（已存在，期待被注入的 `vision` 对象有 `.analyze(image_bytes: bytes, instruction: str) -> dict`，返回值必须是 `{"dimensions": [...]}`，`dimensions` 是列表）。
- Produces: `GeminiLogoVisionAnalyzer`，一个无状态适配器类，构造签名 `GeminiLogoVisionAnalyzer(client=None)`，实例方法 `analyze(image_bytes: bytes, instruction: str) -> dict`，失败时抛 `RuntimeError`（不抛别的异常类型，方便上层统一捕获）。

- [ ] **Step 1: 写失败测试**

参考 `core/bg_prompt_infer.py` 里 `client.models.generate_content(model=..., contents=[prompt, image], config=types.GenerateContentConfig(...))` 的既有调用手法（同一个 Vertex GenAI 客户端），用一个 fake client 覆盖成功/无返回/非法 JSON/结构异常四种路径：

```python
# tests/test_logo_prompt_v2_vision.py
import json
from io import BytesIO

import pytest
from PIL import Image

from core.logo_prompt_v2.vision import GeminiLogoVisionAnalyzer


def _png_bytes():
    stream = BytesIO()
    Image.new("RGB", (4, 4), "white").save(stream, format="PNG")
    return stream.getvalue()


class _FakeResponse:
    def __init__(self, text):
        self.text = text


class _FakeModels:
    def __init__(self, text):
        self._text = text
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        return _FakeResponse(self._text)


class _FakeClient:
    def __init__(self, text):
        self.models = _FakeModels(text)


def test_analyze_parses_dimensions_and_forwards_instruction():
    payload = json.dumps({"dimensions": [{
        "id": "text_form", "name_zh": "文字造型", "observation_zh": "边角圆润",
        "prompt_fragment": "rounded lettering", "visible_evidence": "字角没有直角",
        "confidence": 0.9,
    }]})
    client = _FakeClient(payload)
    analyzer = GeminiLogoVisionAnalyzer(client=client)

    result = analyzer.analyze(_png_bytes(), "rediscover the dimensions")

    assert result["dimensions"][0]["id"] == "text_form"
    assert client.models.calls[0]["contents"][0] == "rediscover the dimensions"


def test_analyze_raises_runtime_error_on_empty_response():
    client = _FakeClient(None)
    analyzer = GeminiLogoVisionAnalyzer(client=client)
    with pytest.raises(RuntimeError, match="无有效返回"):
        analyzer.analyze(_png_bytes(), "instruction")


def test_analyze_raises_runtime_error_on_invalid_json():
    client = _FakeClient("not json")
    analyzer = GeminiLogoVisionAnalyzer(client=client)
    with pytest.raises(RuntimeError, match="非合法 JSON"):
        analyzer.analyze(_png_bytes(), "instruction")


def test_analyze_raises_runtime_error_on_missing_dimensions_key():
    client = _FakeClient(json.dumps({"foo": "bar"}))
    analyzer = GeminiLogoVisionAnalyzer(client=client)
    with pytest.raises(RuntimeError, match="结构异常"):
        analyzer.analyze(_png_bytes(), "instruction")
```

- [ ] **Step 2: 跑测试确认失败**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_vision.py -q`
Expected: FAIL，`ModuleNotFoundError: No module named 'core.logo_prompt_v2.vision'`。

- [ ] **Step 3: 实现 `core/logo_prompt_v2/vision.py`**

```python
"""Gemini 多模态 Logo 示例分析适配器。

复用 core/bg_prompt_infer.py 已验证的 Vertex GenAI 调用模式（同一全局客户端、
response_mime_type=application/json + response_schema），只是把「背景图反推配色」
换成「Logo 示例反推设计维度」。产出的字典形状必须匹配
core/logo_prompt_v2/analysis.py::AnalysisService.analyze() 的消费方式：
{"dimensions": [{"id","name_zh","observation_zh","prompt_fragment",
"visible_evidence","confidence"}, ...]}。
"""

from __future__ import annotations

import json
import logging
from io import BytesIO

from PIL import Image
from google.genai import types

import config

logger = logging.getLogger(__name__)

_MODEL = "gemini-3.5-flash"

_RESPONSE_SCHEMA = dict(
    type="OBJECT",
    properties=dict(
        dimensions=dict(
            type="ARRAY",
            items=dict(
                type="OBJECT",
                properties=dict(
                    id=dict(type="STRING"),
                    name_zh=dict(type="STRING"),
                    observation_zh=dict(type="STRING"),
                    prompt_fragment=dict(type="STRING"),
                    visible_evidence=dict(type="STRING"),
                    confidence=dict(type="NUMBER"),
                ),
                required=[
                    "id", "name_zh", "observation_zh",
                    "prompt_fragment", "visible_evidence", "confidence",
                ],
            ),
        ),
    ),
    required=["dimensions"],
)


class GeminiLogoVisionAnalyzer:
    """core.logo_prompt_v2.analysis.AnalysisService 需要的 vision 适配器。"""

    def __init__(self, client=None) -> None:
        self._client = client

    def _get_client(self):
        return self._client if self._client is not None else config.get_client()

    def analyze(self, image_bytes: bytes, instruction: str) -> dict:
        client = self._get_client()
        try:
            with Image.open(BytesIO(image_bytes)) as im:
                image = im.convert("RGB")
                resp = client.models.generate_content(
                    model=_MODEL,
                    contents=[instruction, image],
                    config=types.GenerateContentConfig(
                        thinking_config=types.ThinkingConfig(thinking_level="low"),
                        response_mime_type="application/json",
                        response_schema=_RESPONSE_SCHEMA,
                    ),
                )
        except Exception as exc:  # noqa: BLE001 - 统一转成 RuntimeError 给上层捕获
            raise RuntimeError(f"Logo 示例分析调用失败: {type(exc).__name__}: {exc}") from exc

        text = getattr(resp, "text", None)
        if not text:
            raise RuntimeError("Logo 示例分析无有效返回（可能被安全策略拦截）")
        try:
            data = json.loads(text)
        except (ValueError, TypeError) as exc:
            raise RuntimeError(f"Logo 示例分析返回非合法 JSON: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("dimensions"), list):
            raise RuntimeError("Logo 示例分析返回结构异常")

        logger.info(f"Logo 示例分析成功: {len(data['dimensions'])} 个维度")
        return data
```

- [ ] **Step 4: 挂到 `app.py`**

在 `app.py` 里找到 `app = Flask(__name__)` 之后、注册 `logo_prompt_v2_bp` 附近（`app.register_blueprint(logo_prompt_v2_bp)` 那一行之后），追加：

```python
# Logo Prompt v2 示例分析：仅在配置了 GCP 凭证时挂真实适配器，未配置时保持
# current_app.logo_prompt_v2_vision 为 None，/api/logo-prompts/v2/analyses 走既有
# 503 vision_unavailable 分支优雅降级，不在导入期抛异常。
from core.logo_prompt_v2.vision import GeminiLogoVisionAnalyzer

app.logo_prompt_v2_vision = GeminiLogoVisionAnalyzer() if config.GCP_PROJECT_ID else None
```

- [ ] **Step 5: 给 `analyze_asset` 补 502 错误处理**

`web/logo_prompt_v2.py` 里 `analyze_asset()` 当前直接调用 `AnalysisService(...).analyze(...)`，`vision.analyze()` 失败时会抛未捕获的 `RuntimeError`（Flask 会转成裸 500 HTML，而不是 JSON 错误体）。改成：

```python
@bp.post("/api/logo-prompts/v2/analyses")
def analyze_asset():
    payload = request.get_json(silent=True) or {}
    if not payload.get("theme") or not payload.get("asset_id"):
        return _error("invalid_request", "theme and asset_id are required")
    analyzer = getattr(current_app, "logo_prompt_v2_vision", None)
    if analyzer is None:
        return _error("vision_unavailable", "当前环境未配置 Logo 示例分析服务", 503)
    try:
        result = AnalysisService(store, assets, analyzer).analyze(
            payload["theme"], payload["asset_id"], payload.get("mode", "rediscover")
        )
    except FileNotFoundError:
        return _error("asset_not_found", "示例图片不存在", 404)
    except RuntimeError as exc:
        return _error("analysis_failed", str(exc), 502)
    return jsonify(result), 202
```

- [ ] **Step 6: 跑测试确认通过**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_vision.py tests/test_logo_prompt_v2_analysis.py tests/test_logo_prompt_v2_api.py -q`
Expected: 全部 PASS。

- [ ] **Step 7: Commit**

```bash
git add core/logo_prompt_v2/vision.py app.py web/logo_prompt_v2.py tests/test_logo_prompt_v2_vision.py
git commit -m "feat: wire real vision analyzer into logo prompt v2 designer"
```

---

### Task 2: 候选方案 Prompt 预览接口 + 已发布主题列表接口

**Files:**
- Modify: `core/logo_prompt_v2/packages.py`（新增 `list_published()`）
- Modify: `web/logo_prompt_v2.py`（新增两个只读 GET/POST 路由）
- Test: `tests/test_logo_prompt_v2_candidates.py`（追加预览用例）
- Test: `tests/test_logo_prompt_v2_packages.py`（追加已发布列表用例）

**Interfaces:**
- Consumes: `core.logo_prompt_v2.candidates.CandidateBatchService.promote_to_draft(batch_id, option_ids) -> dict`（已存在，纯函数、无副作用，返回 `{"theme","base_prompt","dimensions","rules","template",...}` 形状的 package）；`core.logo_prompt_v2.compiler.compile_prompt(package, inputs, selections) -> CompileResult`（已存在）。
- Produces: `PromptPackageService.list_published() -> list[dict]`，每项 `{"theme": str, "revision_id": str, "package_hash": str}`，按 `theme` 字母序排列；新增路由 `POST /api/logo-prompts/v2/candidates/<batch_id>/preview`（请求体 `{"option_ids": [...], "inputs": {...}}`，返回 `{"prompt","selected_options","applied_rules","source_trace"}`，不写任何存储）与 `GET /api/logo-prompts/v2/themes`（返回 `{"themes": [...]}`，供设计台/生产页下拉动态取值）。

- [ ] **Step 1: 写失败测试**

```python
# 追加到 tests/test_logo_prompt_v2_packages.py
def test_list_published_returns_active_themes_sorted(tmp_path):
    store = PromptDataStore(tmp_path)
    service = PromptPackageService(store)
    assert service.list_published() == []

    for theme, note in (("word", "first"), ("beauty", "second")):
        draft = service.create_draft(theme, None)
        saved = service.save_draft(theme, draft["version"], {
            "theme": theme, "base_prompt": "logo", "dimensions": [],
            "template": ["base_prompt"],
        })
        service.publish(theme, saved["version"], "designer", note)

    published = service.list_published()
    assert [item["theme"] for item in published] == ["beauty", "word"]
    assert published[0]["revision_id"].startswith("rev_")
```

```python
# 追加到 tests/test_logo_prompt_v2_candidates.py（复用文件里已有的 tmp_path/store 构造方式）
def test_preview_compiles_without_persisting_draft(tmp_path):
    store = PromptDataStore(tmp_path)
    candidates = CandidateBatchService(store)
    analysis = {"analysis_id": "analysis_1", "dimensions": [{
        "id": "text_form", "name_zh": "文字造型", "prompt_fragment": "rounded lettering",
        "sources": [],
    }]}
    batch = candidates.create("word", analysis, [])

    package = candidates.promote_to_draft(batch["batch_id"], ["default"])
    from core.logo_prompt_v2.compiler import compile_prompt
    result = compile_prompt(package, {"app_name": "Momo"}, {})

    assert "rounded lettering" in result.prompt
    assert "Momo" not in "".join(store.root.glob("**/*"))  # 未落盘任何以 Momo 命名的文件
    with pytest.raises(FileNotFoundError):
        store.read_json(("packages", "word", "draft.json"))
```

- [ ] **Step 2: 跑测试确认失败**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_packages.py::test_list_published_returns_active_themes_sorted -q`
Expected: FAIL，`AttributeError: 'PromptPackageService' object has no attribute 'list_published'`。

- [ ] **Step 3: 实现 `PromptPackageService.list_published`**

在 `core/logo_prompt_v2/packages.py` 的 `active()` 方法后追加：

```python
    def list_published(self) -> list[dict]:
        root = self.store.root / "packages"
        if not root.is_dir():
            return []
        published = []
        for theme_dir in sorted(p for p in root.iterdir() if p.is_dir()):
            active_path = theme_dir / "active.json"
            if not active_path.is_file():
                continue
            active = self.store.read_json(("packages", theme_dir.name, "active.json"))
            published.append({
                "theme": active["theme"],
                "revision_id": active["revision_id"],
                "package_hash": active.get("package_hash"),
            })
        return published
```

- [ ] **Step 4: 在 `web/logo_prompt_v2.py` 新增两个路由**

紧跟 `active(theme)` 路由之后新增（`compile_prompt` 已在文件顶部导入，无需重复导入）：

```python
@bp.get("/api/logo-prompts/v2/themes")
def list_published_themes():
    return jsonify({"themes": packages.list_published()})


@bp.post("/api/logo-prompts/v2/candidates/<batch_id>/preview")
def preview_candidate(batch_id: str):
    payload = request.get_json(silent=True) or {}
    try:
        package = candidates.promote_to_draft(batch_id, list(payload.get("option_ids") or []))
        result = compile_prompt(package, payload.get("inputs") or {}, payload.get("selections") or {})
        return jsonify({
            "prompt": result.prompt,
            "selected_options": result.selected_options,
            "applied_rules": result.applied_rules,
            "source_trace": result.source_trace,
        })
    except FileNotFoundError:
        return _error("candidate_not_found", "候选方案不存在", 404)
    except (KeyError, TypeError, ValueError) as exc:
        return _error("invalid_request", str(exc))
```

- [ ] **Step 5: 跑测试确认通过**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_packages.py tests/test_logo_prompt_v2_candidates.py tests/test_logo_prompt_v2_api.py -q`
Expected: 全部 PASS。

- [ ] **Step 6: Commit**

```bash
git add core/logo_prompt_v2/packages.py web/logo_prompt_v2.py tests/test_logo_prompt_v2_packages.py tests/test_logo_prompt_v2_candidates.py
git commit -m "feat: add candidate prompt preview and published themes list endpoints"
```

---

### Task 3: Seed 导入器主题标记 + 导入真实历史 Prompt 库

**Files:**
- Modify: `scripts/import_logo_prompt_seeds.py`
- Test: `tests/test_logo_prompt_v2_seeds.py`（追加 `--theme` 标记行为用例；脚本本身用集成方式验收，见 Step 4）

**Interfaces:**
- Consumes: `core.logo_prompt_v2.seeds.import_seed_records(paths) -> list[dict]`（已存在，纯函数，不改签名）。
- Produces: `scripts/import_logo_prompt_seeds.py` 新增可选参数 `--theme TEXT`：对本次 `--source` 里解析出的记录，若记录自身没有 `themes`（即列表为空），把 `--theme` 的值补进 `themes`；已有 `themes` 的记录不覆盖。

**背景（写给实现者，测试无法验证，必须知悉）：** 兄弟仓库历史 Prompt 数据在 `.worktrees/chatgpt-image/refer/logo_prompts_{word,beauty,fruit,cartoon_logo4}.json`，形状是 `{"logos": [{"prompt": "...", "brand_name": "...", ...}]}`，每条记录**没有** `themes`/`theme` 字段，全靠文件名区分主题。所以 `import_seed_records()` 本身不用改（它已经支持 `{"logos": [...]}` 形状），但导入时需要用 `--theme` 把主题信息补上，否则设计台按主题筛选 Seed 时会看不到任何结果。

- [ ] **Step 1: 写失败测试**

```python
# 追加到 tests/test_logo_prompt_v2_seeds.py
def test_import_script_tags_missing_theme(tmp_path, monkeypatch, capsys):
    import config
    import scripts.import_logo_prompt_seeds as importer

    source = tmp_path / "prompts.json"
    source.write_text(json.dumps({"logos": [{"prompt": "rounded rubber letters"}]}))
    data_dir = tmp_path / "data"
    monkeypatch.setattr(config, "LOGO_PROMPT_DATA_DIR", data_dir)
    monkeypatch.setattr(importer.sys, "argv", [
        "import_logo_prompt_seeds.py", "--source", str(source), "--theme", "word",
    ])

    importer.main()

    catalog = PromptSeedCatalog(PromptDataStore(data_dir))
    seeds = catalog.list(SeedFilters(theme="word"))
    assert len(seeds) == 1
    assert seeds[0]["prompt"] == "rounded rubber letters"
```

- [ ] **Step 2: 跑测试确认失败**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_seeds.py::test_import_script_tags_missing_theme -q`
Expected: FAIL（`--theme` 参数不存在，`argparse` 报 `SystemExit(2)` 或 unrecognized arguments）。

- [ ] **Step 3: 改 `scripts/import_logo_prompt_seeds.py`**

```python
#!/usr/bin/env python3
"""Import legacy Logo Prompt JSON files into the local v2 Seed catalog."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config
from core.logo_prompt_v2.seeds import PromptSeedCatalog, import_seed_records
from core.logo_prompt_v2.store import PromptDataStore


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", action="append", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--theme", default="",
        help="源文件里的记录若没有 themes，用这个主题名补上（如历史文件按文件名分主题、条目内没有 theme 字段）。",
    )
    args = parser.parse_args()
    records = import_seed_records(args.source)
    if args.theme:
        for record in records:
            if not record.get("themes"):
                record["themes"] = [args.theme]
    print(f"发现 {len(records)} 条 Seed")
    if not args.dry_run:
        catalog = PromptSeedCatalog(PromptDataStore(config.LOGO_PROMPT_DATA_DIR))
        for record in records:
            catalog.create(record)
        print(f"已写入 {config.LOGO_PROMPT_DATA_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: 跑测试确认通过，然后对真实历史数据做一次真实导入（非 dry-run）**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_seeds.py -q`
Expected: 全部 PASS。

Run（这四行是真实写入 `logo_prompt_data/seeds/`，不是 dry-run，是本任务的交付物之一——没有这一步，设计台的"选择优质 Prompt"步骤永远是空的）：

```bash
.venv/bin/python scripts/import_logo_prompt_seeds.py --source .worktrees/chatgpt-image/refer/logo_prompts_word.json --theme word
.venv/bin/python scripts/import_logo_prompt_seeds.py --source .worktrees/chatgpt-image/refer/logo_prompts_beauty.json --theme beauty
.venv/bin/python scripts/import_logo_prompt_seeds.py --source .worktrees/chatgpt-image/refer/logo_prompts_fruit.json --theme fruit
.venv/bin/python scripts/import_logo_prompt_seeds.py --source .worktrees/chatgpt-image/refer/logo_prompts_cartoon_logo4.json --theme cartoon
```

Expected: 每条打印 "发现 N 条 Seed" 和 "已写入 <LOGO_PROMPT_DATA_DIR>"；之后 `logo_prompt_data/seeds/*.json` 应该有几十到上百个文件（四个主题合计）。

- [ ] **Step 5: Commit（代码与真实导入产物分两次提交，产物是运行期数据不是源码，但项目当前把 `logo_prompt_data/` 当作可提交的运行态数据目录处理——沿用现有 `git status` 里已经把该目录列为未跟踪新增文件的做法）**

```bash
git add scripts/import_logo_prompt_seeds.py tests/test_logo_prompt_v2_seeds.py
git commit -m "feat: tag legacy seed imports with an explicit theme"
git add logo_prompt_data/seeds
git commit -m "chore: import legacy word/beauty/fruit/cartoon logo prompt seeds"
```

---

### Task 4: 设计台前端完整改造（五步工作流）

**Files:**
- Modify: `templates/logo_prompt_designer.html`
- Modify: `static/logo_prompt_designer.js`
- Modify: `static/logo_prompt_designer.css`

**Interfaces（本任务只消费既有/Task 1-2 新增的接口，不再新增后端）：**
- `GET /api/logo-prompts/v2/seeds?theme=<theme>` → `{"seeds": [{"id","name","prompt","tags","themes","dimensions","quality_score","notes","enabled",...}, ...]}`
- `POST /api/logo-prompts/v2/assets`（`multipart/form-data`，字段名 `file`）→ `201 {"asset_id","media_type","size","extension"}`
- `POST /api/logo-prompts/v2/analyses`（JSON `{"theme","asset_id","mode":"rediscover"}`）→ `202 {"analysis_id","theme","asset_id","mode","status","dimensions":[{"id","name_zh","observation_zh","prompt_fragment","visible_evidence","confidence","action"}],"created_at"}`；失败 `503 {"error":{"code":"vision_unavailable",...}}` 或 `502 {"error":{"code":"analysis_failed",...}}`。
- `POST /api/logo-prompts/v2/candidates`（JSON `{"theme","analysis": <analysis_id 字符串或完整对象>,"seed_ids":[...]}`）→ `201 {"batch_id","theme","version":1,"analysis_id","seed_ids","dimensions":[...同上，但可能有 options 数组...],"created_at"}`
- `GET /api/logo-prompts/v2/candidates/<batch_id>` → 同上形状（`current.json`）
- `PATCH /api/logo-prompts/v2/candidates/<batch_id>`（JSON `{"expected_version": int, "operations": [...]}`）→ `200` 更新后的候选对象（`version` 自增）；`409 {"error":{"code":"version_conflict"}}` 需要重新 GET 拿最新 version 再重试。支持的 `operations`（一次可传多个）：
  - `{"op":"replace_fragment","dimension_id":str,"prompt_fragment":str}` — 改该维度的默认英文表达
  - `{"op":"rename_dimension","dimension_id":str,"name_zh":str}` — 改中文名
  - `{"op":"add_option","dimension_id":str,"option_id":str,"prompt_fragment":str}` — 给该维度加一个备选表达（`option_id` 前端生成，格式需能通过 `^[a-z][a-z0-9_-]{0,127}$`，用 `opt-` + 8 位随机十六进制即可）
  - `{"op":"delete_option","dimension_id":str,"option_id":str}` — 删掉一个备选表达（只能删 `add_option` 加过的，不能删 `default`）
  - `{"op":"keep_variant","dimension_id":str,"option_id":str}` — 在该维度的多个 options 里只保留这一个 enabled
- `POST /api/logo-prompts/v2/candidates/<batch_id>/preview`（JSON `{"option_ids":[...],"inputs":{"app_name","description","logo_requirement"}}`）→ `200 {"prompt","selected_options","applied_rules","source_trace"}`。`option_ids` 留空时每个维度取第一个 enabled 的选项（与 `promote_to_draft` 行为一致）。
- `POST /api/logo-prompts/v2/candidates/<batch_id>/promote`（JSON `{"option_ids":[...],"expected_version": <draft 当前 version，可先 `GET /api/logo-prompts/v2/themes/<theme>/draft` 拿>}`）→ `201` 保存后的 draft `{"theme","version","package"}`
- `POST /api/logo-prompts/v2/themes/<theme>/publish`（JSON `{"expected_version": <上一步返回的 draft version>,"publisher":str,"change_note":str}`）→ `200` revision 对象 `{"revision_id","theme","package","package_hash","publisher","change_note","published_at"}`；`409 version_conflict` 同样要求重新读 draft version。

**页面结构约束（硬性）：**
- 保留 `<nav class="steps">` 里原样的五个中文短语：`选择优质 Prompt`、`上传示例 Logo`、`审核设计维度`、`测试 Prompt`、`发布版本`（`tests/test_logo_prompt_v2_api.py::test_designer_page_exposes_the_five_stage_workflow` 逐字断言）。
- 页面不得出现"编辑 Prompt 模板"字样以外的限制（该限制只存在于生产页测试里，设计台不受影响，但也不需要写这句话）。

- [ ] **Step 1: 改 `templates/logo_prompt_designer.html` —— 五步的真实容器**

在 `<nav class="steps">` 保持五个 `<span>` 原文不变的前提下，把 `<main class="designer">` 内部展开成五个可折叠的 `<section>`（第 1 步默认展开，其余默认可见但内容为空态提示），骨架：

```html
<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Logo Prompt 设计台</title><link rel="stylesheet" href="/static/logo_prompt_designer.css"></head><body><main class="designer">
  <header><h1>Logo Prompt 设计台</h1><p>把优质 Prompt、Logo 示例和设计规则整理成可发布的生产版本。</p></header>
  <nav class="steps"><span>1 选择优质 Prompt</span><span>2 上传示例 Logo</span><span>3 审核设计维度</span><span>4 测试 Prompt</span><span>5 发布版本</span></nav>

  <section id="step-theme">
    <h2>主题</h2>
    <label>主题 ID<input id="theme-input" value="word"></label>
    <p class="field-note">主题决定发布后哪个生产页主题会更新；用小写英文（如 word / beauty / fruit / cartoon）。</p>
  </section>

  <section id="step-seeds">
    <h2>1 选择优质 Prompt</h2>
    <p>从历史沉淀的高质量 Prompt 里挑选参考素材（可多选，仅作为候选方案的溯源标记，不直接决定生成内容）。</p>
    <div id="seed-list" class="seed-list"><p class="empty-state">按上方主题加载中…</p></div>
  </section>

  <section id="step-upload">
    <h2>2 上传示例 Logo</h2>
    <p>上传单个 Logo，系统会生成新的设计维度，不会直接覆盖当前主题。</p>
    <form id="analysis-form">
      <label>示例图<input name="file" type="file" accept="image/png,image/jpeg,image/webp"></label>
      <button type="submit">开始分析</button>
    </form>
    <p id="analysis-status" role="status" aria-live="polite"></p>
  </section>

  <section id="step-review">
    <h2>3 审核设计维度</h2>
    <div id="dimension-list" class="dimension-list"><p class="empty-state">完成第 2 步分析后，这里会显示可编辑的设计维度。</p></div>
  </section>

  <section id="step-test">
    <h2>4 测试 Prompt</h2>
    <form id="preview-form">
      <label>App 名称<input name="app_name" placeholder="例如：Momo"></label>
      <label>产品描述<input name="description" placeholder="一句话描述产品气质"></label>
      <label>Logo 要求<input name="logo_requirement" placeholder="例如：适合小尺寸图标使用"></label>
      <button type="submit">预览生成 Prompt</button>
    </form>
    <pre id="preview-output" class="preview-output"></pre>
  </section>

  <section id="step-publish">
    <h2>5 发布版本</h2>
    <form id="publish-form">
      <label>发布人<input name="publisher" placeholder="你的名字" required></label>
      <label>变更说明<input name="change_note" placeholder="这次改了什么" required></label>
      <button type="submit">发布为生产版本</button>
    </form>
    <p id="publish-status" role="status" aria-live="polite"></p>
  </section>
</main><script src="/static/logo_prompt_designer.js"></script></body></html>
```

- [ ] **Step 2: 改 `static/logo_prompt_designer.js` —— 完整状态机**

实现要点（供实现者对照自查，不是可跳过的建议）：
1. 模块级状态：`state = { theme, seedIds: new Set(), assetId: null, analysisId: null, batchId: null, batchVersion: null, dimensions: [], draftVersion: null }`。
2. `theme-input` 变化时（`change` 事件）重新拉取 `GET /api/logo-prompts/v2/seeds?theme=<theme>`，渲染 `#seed-list` 为一组 checkbox（每项显示 `name` + `prompt` 前 80 字 + `quality_score`），勾选/取消维护 `state.seedIds`；无结果时渲染 `<p class="empty-state">该主题暂无 Seed，可直接跳过本步。</p>`（不阻塞后续流程）。
3. `#analysis-form` submit：上传文件 → `POST /api/logo-prompts/v2/assets` 拿 `asset_id` 存入 `state.assetId` → 立即 `POST /api/logo-prompts/v2/analyses`（`theme: state.theme, asset_id, mode: 'rediscover'`）；分析成功后**立即自动**调 `POST /api/logo-prompts/v2/candidates`（`theme, analysis: analysisId, seed_ids: [...state.seedIds]`），把返回的 `batch_id`/`version`/`dimensions` 存入 state，然后调用统一的 `renderDimensions()` 渲染第 3 步；503/502 错误要把 `error.message` 原文显示在 `#analysis-status`，不静默失败。
4. `renderDimensions()`：对 `state.dimensions` 每一项渲染一张卡片：
   - 中文名文本框（默认值 `name_zh`）+「重命名」按钮 → 组装 `{op:'rename_dimension', dimension_id, name_zh}` 调 `patchCandidate([...])`
   - 默认表达文本域（默认值 `prompt_fragment`）+「保存表达」按钮 → `{op:'replace_fragment', dimension_id, prompt_fragment}`
   - 已有的 `options`（如果有）逐条列出 `prompt_fragment` + 「设为使用」（`keep_variant`）+ 「删除」（`delete_option`，`option_id !== 'default'` 才显示删除）
   - 新增备选表达的输入框 + 「新增」按钮 → 生成 `option_id = 'opt-' + crypto.randomUUID().replace(/-/g,'').slice(0,8)`，调 `{op:'add_option', dimension_id, option_id, prompt_fragment}`
   - `patchCandidate(operations)` 统一实现：`PATCH /api/logo-prompts/v2/candidates/<batchId>` 带 `expected_version: state.batchVersion`；成功后用响应体整体替换 `state.dimensions`/`state.batchVersion` 并重新 `renderDimensions()`；`409` 时先 `GET` 最新候选对象刷新 `state.batchVersion` 再提示"内容已更新，请重试刚才的操作"。
5. `#preview-form` submit：收集当前每个维度里"当前生效"的 option id（有 `options` 时取被 `keep_variant` 选中或第一个 enabled 的；只有默认表达时用 `'default'`）拼成 `option_ids` 数组，调 `POST /api/logo-prompts/v2/candidates/<batchId>/preview`，把返回的 `prompt` 写进 `#preview-output`；无候选（`state.batchId` 为空）时提示"请先完成第 2-3 步"。
6. `#publish-form` submit：
   - 先 `GET /api/logo-prompts/v2/themes/<theme>/draft` 拿当前 draft version；
   - `POST /api/logo-prompts/v2/candidates/<batchId>/promote`（`option_ids` 同上一步的算法，`expected_version: <刚拿到的 draft version>`）得到新的 draft，记 `state.draftVersion = 返回体.version`；
   - 再 `POST /api/logo-prompts/v2/themes/<theme>/publish`（`expected_version: state.draftVersion, publisher, change_note`）；
   - 成功后 `#publish-status` 显示"已发布 revision <revision_id>"；失败（`409`/`400`/`404`）把 `error.message` 原文显示。
7. 所有 fetch 失败路径都要把 `response.json()` 里的 `error.message`（存在时）展示给用户，不能只留 `undefined`；网络级异常（`fetch` 本身 reject）兜底文案"网络异常，请重试"。

不要求逐字复刻上面的函数名，但要覆盖列出的每一条行为；文件末尾自查一遍：五个 `<section>` 每个都有对应的事件绑定和渲染函数，没有遗留 step 3/4/5 完全无反应的情况。

- [ ] **Step 3: 补 `static/logo_prompt_designer.css`**

在现有基础上补：`.seed-list`（checkbox 列表，纵向滚动 `max-height:260px;overflow:auto`）、`.dimension-list .dimension-card`（`border:1px solid var(--border);border-radius:8px;padding:14px;margin-bottom:12px`）、`.preview-output`（`white-space:pre-wrap;background:#111416;padding:12px;border-radius:6px;max-height:240px;overflow:auto`）、`.empty-state`（`color:var(--muted)`）。保持文件为压缩单行风格与现有文件一致（非必须但保持项目风格一致）。

- [ ] **Step 4: 语法与契约自查**

Run: `node --check static/logo_prompt_designer.js`
Expected: 无输出、退出码 0。

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_api.py tests/test_logo_production_rollout.py -q`
Expected: 全部 PASS（这两个文件唯一约束了本页面必须满足的服务端可断言行为：五步文案存在 + 关闭 flag 时 404）。

- [ ] **Step 5: 手动过一遍真实流程（用运行中的开发服务器）自检，记录到本次任务报告，不用写成自动化测试**

启动一次本地服务器（如尚未运行），依次：填主题 `word` → 勾选 1-2 个刚导入的 Seed → 上传任意一张 PNG 触发分析 → 在第 3 步改一个维度的中文名并保存 → 在第 4 步点"预览生成 Prompt"确认能看到英文 prompt 文本 → 第 5 步填发布人/变更说明并发布，确认返回 `revision_id`。截图或终端响应作为本任务报告的证据。

- [ ] **Step 6: Commit**

```bash
git add templates/logo_prompt_designer.html static/logo_prompt_designer.js static/logo_prompt_designer.css
git commit -m "feat: implement full five-step logo prompt designer workflow"
```

---

### Task 5: 生产页主题下拉动态化

**Files:**
- Modify: `templates/logo_production.html`
- Modify: `static/logo_production.js`

**Interfaces:**
- Consumes: Task 2 新增的 `GET /api/logo-prompts/v2/themes` → `{"themes": [{"theme","revision_id","package_hash"}]}`。

- [ ] **Step 1: 改 `templates/logo_production.html`**

把硬编码的：

```html
<label>已发布主题<select name="theme"><option value="word">文字主题</option></select></label>
```

改成一个空的、由 JS 填充的 select（保留 `name="theme"`，去掉硬编码 option）：

```html
<label>已发布主题<select name="theme" id="production-theme"></select></label>
```

- [ ] **Step 2: 改 `static/logo_production.js`**

在文件最前面（`const form = ...` 之后，`loadPreferences` 定义之前）新增一段初始化逻辑，页面加载时先拉主题列表再填充下拉、再触发一次 `loadPreferences()`；`loadPreferences` 内部逻辑不用改，它已经用 `form.elements.theme.value` 读当前选中值：

```javascript
const themeSelect = document.querySelector('#production-theme');
const loadThemes = async () => {
  const response = await fetch('/api/logo-prompts/v2/themes');
  const payload = await response.json();
  const themes = (payload.themes || []);
  themeSelect.innerHTML = themes.length
    ? themes.map((item) => `<option value="${item.theme}">${item.theme}</option>`).join('')
    : '<option value="" disabled selected>暂无已发布主题</option>';
};
```

在文件末尾（原来 `loadPreferences().catch(...)` 那一行）之前，改成先 `await loadThemes()` 再 `loadPreferences()`：把原来这两行

```javascript
form.elements.theme.addEventListener('change', () => { loadPreferences().catch(() => { preferenceFields.innerHTML = '<p class="field-note">方向加载失败，将使用默认设置。</p>'; }); });
loadPreferences().catch(() => { preferenceFields.innerHTML = '<p class="field-note">方向加载失败，将使用默认设置。</p>'; });
```

改成：

```javascript
form.elements.theme.addEventListener('change', () => { loadPreferences().catch(() => { preferenceFields.innerHTML = '<p class="field-note">方向加载失败，将使用默认设置。</p>'; }); });
loadThemes().then(loadPreferences).catch(() => { preferenceFields.innerHTML = '<p class="field-note">主题或方向加载失败，请刷新重试。</p>'; });
```

（`loadPreferences` 内部读 `form.elements.theme.value`，`themeSelect` 就是 `form.elements.theme`——同一个元素，用 `id` 只是为了在 JS 里精确取引用，不引入第二份状态。）

- [ ] **Step 3: 语法与既有契约自查**

Run: `node --check static/logo_production.js`
Expected: 无输出，退出码 0。

Run: `.venv/bin/python -m pytest tests/test_logo_production_api.py tests/test_logo_production_rollout.py -q`
Expected: 全部 PASS（尤其 `test_production_page_does_not_expose_prompt_editing`，改动不能引入"编辑 Prompt 模板"字样）。

- [ ] **Step 4: Commit**

```bash
git add templates/logo_production.html static/logo_production.js
git commit -m "feat: populate logo production theme select from published themes"
```

---

### Task 6: 端到端引导发布 + 全量验收

**Files:** 无新文件；本任务是验证与数据引导，不产生代码 diff（若发现前面任务有遗漏，在本任务里直接小范围修补并说明）。

**Interfaces:** 消费 Task 1-5 全部产出。

- [ ] **Step 1: 跑一次真实的候选 → draft → publish，让 "word" 主题产出真实 `active.json`**

用 Task 4 已经跑通的设计台页面（或直接用 `curl`/Python `requests` 打本地 Flask 测试服务器）完成一次真实发布：

```bash
.venv/bin/python - <<'PY'
import app as app_module
app_module.app.config.update(TESTING=True)
client = app_module.app.test_client()

candidate = client.post("/api/logo-prompts/v2/candidates", json={
    "theme": "word",
    "analysis": {"analysis_id": "bootstrap", "dimensions": [{
        "id": "text_form", "name_zh": "文字造型",
        "prompt_fragment": "rounded bubbly sans-serif wordmark lettering",
        "sources": [],
    }]},
    "seed_ids": [],
}).get_json()
batch_id = candidate["batch_id"]

draft = client.get("/api/logo-prompts/v2/themes/word/draft").get_json()
promoted = client.post(f"/api/logo-prompts/v2/candidates/{batch_id}/promote", json={
    "option_ids": ["default"], "expected_version": draft["version"],
}).get_json()

published = client.post("/api/logo-prompts/v2/themes/word/publish", json={
    "expected_version": promoted["version"], "publisher": "bootstrap", "change_note": "首个可用生产版本",
}).get_json()
print("published revision:", published["revision_id"])
PY
```

Expected: 打印出 `published revision: rev_...`，并且 `logo_prompt_data/packages/word/active.json` 文件出现。

- [ ] **Step 2: 用真实发布的主题打一次生产页生成接口，确认闭环**

```bash
.venv/bin/python - <<'PY'
import app as app_module
app_module.app.config.update(TESTING=True)
client = app_module.app.test_client()
response = client.post("/api/logo-production/jobs", json={
    "theme": "word", "app_name": "Momo", "description": "冥想 App", "count": 1,
})
print(response.status_code, response.get_json())
PY
```

Expected: `200`/`202`，`status` 为 `completed` 或 `failed`（若当前 `.env` 未配置可用的 OpenAI Image 供应商凭证，允许是 `failed` 并给出供应商错误——这一步验证的是**主题不再 404**，不是验证图片生成一定成功；若失败，把返回体记入报告供用户判断是否需要补供应商凭证）。

- [ ] **Step 3: 跑本计划触及模块的完整回归（不跑全量 pytest，只跑相关模块）**

Run:
```bash
.venv/bin/python -m pytest \
  tests/test_logo_prompt_v2_vision.py \
  tests/test_logo_prompt_v2_analysis.py \
  tests/test_logo_prompt_v2_candidates.py \
  tests/test_logo_prompt_v2_packages.py \
  tests/test_logo_prompt_v2_seeds.py \
  tests/test_logo_prompt_v2_compiler.py \
  tests/test_logo_prompt_v2_provider.py \
  tests/test_logo_prompt_v2_generation.py \
  tests/test_logo_prompt_v2_generation_contract.py \
  tests/test_logo_prompt_v2_api.py \
  tests/test_logo_production_api.py \
  tests/test_logo_production_rollout.py \
  tests/test_logo_prompt_frontend_contract.py \
  -q
```
Expected: 全部 PASS，总数应 ≥ Task 0 基线的 43（新增了 Task 1-2 的测试）。

Run: `node --check static/logo_prompt_designer.js && node --check static/logo_production.js`
Expected: 两者都无输出、退出码 0。

- [ ] **Step 4: 写总结报告（不是代码交付物，是给用户看的收尾说明）**

在最终回复里列出：本轮修复的 6 个缺口、每个缺口对应的 commit、Step 1-2 的真实发布/生成验证结果（含返回体或截图）、仍然存在的已知限制（Out of Scope 里的同步生成架构）。

- [ ] **Step 5: 无需 Commit（本任务不产生新文件变更；若 Step 1 的引导发布产生了 `logo_prompt_data/` 下的新文件，随手 `git add logo_prompt_data && git commit -m "chore: bootstrap a published word theme revision"`）**
