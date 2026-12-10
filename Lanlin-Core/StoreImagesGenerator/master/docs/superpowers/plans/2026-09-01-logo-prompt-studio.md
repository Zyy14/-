# Logo Prompt Studio Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立一套面向设计人员的 Logo 主题编辑、分析、版本、局部恢复与生成效果对比工具，并让调试页、CLI 和生产任务最终共享 `chatgpt-image` 中唯一的 Prompt Compiler。

**Architecture:** `chatgpt-image` 持有声明式主题、内容寻址资产、不可变 revision、统一 Compiler、Analyzer、Comparison 和发布逻辑；StoreImagesGenerator 只通过独立文件协议 bridge 调用这些能力，并提供 Flask API、后台任务和独立的 Schema-driven 页面。上线按“Compiler 并轨 → 初始 revision → 调试页 → feature flag 生产切换”推进，运行中任务固定 revision，任何恢复都创建新 draft 和新 revision。

**Tech Stack:** Python 3、dataclasses/typing/标准库 JSON 与原子文件操作、pytest、Flask Blueprint、Pillow、现有 `ImageGenerator`/Provider Registry、Vanilla JavaScript、CSS、Node.js contract tests、Playwright 人工视觉验收。

**Spec:** `docs/superpowers/specs/2026-09-01-logo-prompt-studio-design.md`

## Global Constraints

- `chatgpt-image` 是主题定义、draft、revision、active pointer、分析、Prompt 编译、比较记录和发布的唯一事实源；StoreImagesGenerator 不 import 兄弟仓库模块，也不直接写其数据目录。
- Prompt Studio 使用独立 `logo_prompt_bridge.py`；现有生产 `logo_bridge.py` 的 request/result 协议保持兼容。
- CLI、`generate_logo_programmatic`、生产 bridge 与调试 bridge 最终只能调用同一个 `PromptCompiler.compile(request: CompileRequest) -> CompileResult`。
- 首期生产主题仅为 `cartoon`、`beauty`、`fruit`、`word`；`flat_social` 只用于扩展性测试，不写入 `active.json`。
- 所有 revision 不可变；整体回滚、模块恢复和单维度恢复都从当前 active 创建 draft，再发布为新 revision。
- reference asset 默认用途为 `analysis_only`；任何 `generation_input` 资产都必须由支持图片输入的服务器配置 Provider 接收，不能静默丢弃或降级。
- 每个生成任务在启动时固定 `revision_id`、`snapshot_hash` 和 compiler seed；后续发布不改变运行中任务。
- Prompt Studio 默认只显示设计语言；稳定 ID、数值权重、原始 JSON、模板和 compiler trace 只出现在“高级详情”。
- 页面由模块 Schema 驱动；新增已支持模块类型或维度不改前端，未知模块类型必须阻止发布。
- 首期不建设复杂 RBAC；读写分别由 `LOGO_PROMPT_STUDIO_READ_ENABLED`、`LOGO_PROMPT_STUDIO_WRITE_ENABLED` 控制，发布必须提供 `publisher_name` 和 `change_note`，并保留 `actor_provider` 扩展接口。
- StoreImagesGenerator 禁止裸跑全量 pytest；每个任务只运行所改模块及直接上游测试。纯前端任务使用 Node contract、`node --check` 和 Playwright 可观察行为验收。
- `chatgpt-image` 的 `logo_workflow.py`、`logo_workflow/cartoon/styles.json` 与 `tests/test_cartoon_prompt_constraints.py` 在计划编写时含用户未提交改动。执行时先记录 `git status --short` 与这些文件的 diff；绝不 reset、checkout、stash、覆盖或把用户改动混入自动提交。Task 6 首次需要修改 `logo_workflow.py` 前，如它仍有未提交基线改动，暂停并请用户先提交该文件，或明确授权合并提交。
- 新增或移动 `chatgpt-image` 函数、类和模块职责时，同步更新 `docs/code-map.md`；协议与数据流变化同步更新 `docs/architecture.md`、`docs/logo-workflow-guide.md`、`docs/theme-setup-guide.md`。
- 两个仓库分别提交；每次只 `git add` 该任务列出的文件。不得从 StoreImagesGenerator 根目录用一次提交跨越兄弟仓库。

## File Map

### `chatgpt-image`

| 文件 | 单一职责 |
|---|---|
| `logo_prompt_studio/contracts.py` | 所有跨模块 dataclass、Literal、序列化协议与结构化错误 |
| `logo_prompt_studio/schema.py` | 模块类型注册、Schema 1.0 校验、未知模块拒绝和迁移入口 |
| `logo_prompt_studio/storage.py` | JSON blob、图片 asset 的 SHA-256 内容寻址和原子写入 |
| `logo_prompt_studio/repository.py` | draft/revision/active、乐观锁、主题锁、diff、发布和恢复 |
| `logo_prompt_studio/legacy_export.py` | 把执行时真实四主题 Python/JSON 规则导出为初始 snapshot |
| `logo_prompt_studio/selector.py` | 固定 seed 的类别、style、recipe、维度选择与兼容处理 |
| `logo_prompt_studio/compiler.py` | 唯一 Prompt Compiler，输出 prompt、references 和 selection trace |
| `logo_prompt_studio/adapters/*.py` | 四主题 hard constraint、branch 与模板渲染适配器 |
| `logo_prompt_studio/analyzer.py` | 动态维度多模态分析、候选匹配和中文描述转英文片段 |
| `core/gemini_vision.py` | 复用现有 Vertex 配置执行严格 JSON 多模态分析，不向设计人员暴露模型选择 |
| `logo_prompt_studio/providers.py` | 文本/图片输入 Provider 能力检查与安全路由 |
| `logo_prompt_studio/comparison.py` | A/B manifest、两侧执行、部分结果保存和失败侧重试 |
| `logo_prompt_studio/service.py` | bridge action 对应的应用服务门面和 actor provider |
| `logo_prompt_bridge.py` | Prompt Studio 独立 JSON 文件/JSONL 事件协议 |
| `scripts/export_logo_prompt_themes.py` | 显式导出或检查初始 r1，不在 import 时隐式迁移 |
| `logo_workflow.py` | CLI/programmatic 接入统一 Compiler；不再自行拼 Prompt |
| `logo_bridge.py` | 生产 bridge 固定 revision 并持久化 trace metadata |
| `core/image_generator.py`、`core/providers/factory.py` | 暴露 Provider capability 查询并路由 production references |

### StoreImagesGenerator

| 文件 | 单一职责 |
|---|---|
| `core/logo_prompt_runtime.py` | Studio bridge 部署校验、受控 job 目录和命令构造 |
| `core/logo_prompt_bridge_client.py` | 同步短 action、长 action 子进程、事件/result 校验与错误映射 |
| `core/logo_prompt_jobs.py` | Analyzer/Comparison 后台任务状态、部分结果和失败步骤重试 |
| `web/logo_prompt_studio.py` | 独立 Blueprint、页面、显式 API Schema、上传与资产代理 |
| `templates/logo_prompt_studio.html` | 设计人员工作区的语义结构与无障碍基础 |
| `static/logo_prompt_studio_contract.js` | 可独立测试的前端状态转换与 payload 构建 |
| `static/logo_prompt_studio.js` | API 调用、Schema renderer、自动保存、分析/比较/历史交互 |
| `static/logo_prompt_studio.css` | 紧凑工作台、响应式布局和状态样式 |
| `app.py`、`templates/index.html` | Blueprint 注册和现有 Logo 工作台入口 |

## Test Fixture Conventions

Every helper referenced in a test snippet is created in that task's test file, so an implementer does not depend on hidden shared fixtures:

| Task | Local helper contract |
|---|---|
| 1 | `make_snapshot(modules)` returns the smallest valid Schema 1.0 theme; `make_invalid_snapshot()` changes only the three asserted invalid relationships. |
| 2 | `make_png_bytes()` returns a decoded 2x2 RGB PNG created with Pillow. |
| 3 | `make_repo(tmp_path)` injects a no-op successful compiler smoke; `changed_dimension()`, `rules_module()`, and `make_two_revisions()` build valid records solely through public repository methods. |
| 4 | `workflow_module` loads the working-copy `logo_workflow.py` by file path; `REPO_ROOT` is the repository root; `make_repo` is Task 3's local shape repeated in this test file. |
| 5 | `word_snapshot()` and `recipe_snapshot()` are complete resolved snapshots built with Task 1 modules; `required_dimension_ids()` derives IDs from modules rather than hard-coding the result. |
| 6 | `revision_repo` bootstraps the four exported fixtures in a temporary directory; `serialize_compile_result()` uses the public `to_dict`; `load_fixture()` reads the named checked-in JSON; `request_for_mixed_references()` contains exactly one reference of each usage; `fake_llm` returns a deterministic final prompt. |
| 7 | `make_compile_request`, `compile_for_cli`, `FakeGenerator`, `existing_v1_request`, and `run_bridge` use only temporary directories and never call a network Provider. |
| 8 | `invoke_bridge` launches the script with absolute temporary IO paths; `publish_request` returns a complete request and overrides only its named arguments. |
| 9 | `repo` contains a Word revision with every applicable dimension; `asset_store` is temporary; `PNG` is a valid 2x2 image; `FakeVisionModel`, `FakeVertexClient`, `make_analyzer`, `applicable_dimension_ids`, and `fake_registry` are deterministic test doubles with no network access. |
| 10 | `make_comparison_service` uses a deterministic fake compiler/generator/store; `make_one_side_failing_service` fails only the right side once; request and manifest helpers serialize through public contracts. |
| 11-12 | Fake bridge runtimes are executable temporary Python scripts that write the exact protocol envelope/events and record the copied upload payload; `make_png_bytes` repeats Task 2's 2x2 image helper; `wait_until_terminal` polls only the in-memory fake job with a bounded test timeout. |
| 13 | `client` registers only this Blueprint; fake bridge/jobs record calls; `upload` builds multipart data; `make_png_bytes` uses the Task 2 local shape. |
| 14-15 | `run_contract` invokes Node with `require(static/logo_prompt_studio_contract.js)`; the JS `fixtures` object is embedded in the expression and returns valid modules/revisions/analysis objects. |
| 16 | Repository helpers repeat Task 3's local setup; `item_with_revision_metadata()` builds a v1-compatible fake bridge item with the asserted allowlisted metadata. |

---

### Task 1: Define Theme Schema and Cross-Module Contracts

**Files:**
- Create: `../chatgpt-image/logo_prompt_studio/__init__.py`
- Create: `../chatgpt-image/logo_prompt_studio/contracts.py`
- Create: `../chatgpt-image/logo_prompt_studio/schema.py`
- Create: `../chatgpt-image/tests/test_logo_prompt_schema.py`

**Interfaces:**
- Consumes: 标准库 `dataclasses`, `typing`, `json`。
- Produces: `ReferenceAsset`, `CompileRequest`, `CompileResult`, `SelectionTrace`, `ValidationIssue`, `StudioError`；`validate_theme_snapshot(snapshot: Mapping[str, Any], registry: ModuleRegistry = DEFAULT_MODULE_REGISTRY) -> list[ValidationIssue]`；`migrate_snapshot(snapshot: Mapping[str, Any]) -> dict[str, Any]`。

- [ ] **Step 1: Write the failing Schema contract tests**

```python
def test_schema_accepts_dynamic_dimension_and_rejects_unknown_module_type():
    snapshot = make_snapshot(modules={
        "identity": {"module_type": "identity", "schema_version": "1.0", "theme": "word"},
        "dimension/letter_style": {
            "module_type": "dimension", "schema_version": "1.0",
            "id": "letter_style", "label": "文字造型", "required": True,
            "options": [{"id": "bubble", "label": "果冻气泡字", "description_zh": "圆润充气",
                         "prompt_fragment": "rounded inflated jelly lettering", "weight": 1.0,
                         "enabled": True, "references": []}],
        },
    })
    assert validate_theme_snapshot(snapshot) == []
    snapshot["modules"]["layout_magic"] = {"module_type": "layout_magic", "schema_version": "1.0"}
    assert [issue.code for issue in validate_theme_snapshot(snapshot)] == ["unknown_module_type"]

def test_schema_rejects_reused_ids_broken_recipe_and_empty_required_dimension():
    issues = validate_theme_snapshot(make_invalid_snapshot())
    assert {issue.code for issue in issues} == {
        "duplicate_option_id", "missing_recipe_option", "required_dimension_empty"
    }
```

- [ ] **Step 2: Run the focused test and confirm the missing package failure**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_schema.py -v`

Expected: FAIL during collection with `ModuleNotFoundError: No module named 'logo_prompt_studio.schema'`.

- [ ] **Step 3: Implement the exact contracts and validator registry**

```python
@dataclass(frozen=True)
class CompileRequest:
    theme: str
    mode: Literal["direct", "llm", "img2img"]
    app_name: str
    description: str = ""
    logo_requirement: str = ""
    include_name: bool = True
    include_product_description: bool = True
    revision_id: str | None = None
    draft_id: str | None = None
    seed: int = 0
    category_id: str | None = None
    recipe_id: str | None = None
    fixed_options: Mapping[str, str] = field(default_factory=dict)

@dataclass(frozen=True)
class ReferenceAsset:
    asset_id: str
    media_type: str
    usage: Literal["analysis_only", "generation_input"] = "analysis_only"

@dataclass(frozen=True)
class CompileResult:
    revision_id: str | None
    snapshot_hash: str
    seed: int
    llm_instruction: str
    image_prompt: str
    production_reference_asset_ids: tuple[str, ...]
    trace: SelectionTrace

class ModuleRegistry:
    def register(self, module_type: str, validator: ModuleValidator) -> None: ...
    def validate(self, module_key: str, module: Mapping[str, Any]) -> list[ValidationIssue]: ...
```

Register exactly `identity`, `categories`, `dimension`, `styles`, `references`, `rules`, `recipes`, `direct_template`, and `llm_template`. Validate stable IDs, unique option IDs across a dimension, required enabled options, recipe references, allowed reference usages, normalized non-negative weights, module key/type agreement, template field allowlists, and schema version `1.0`. `StudioError` serializes as `{code, message, retryable, details}` and never carries traceback or credentials.

- [ ] **Step 4: Run Schema tests**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_schema.py -v`

Expected: PASS.

- [ ] **Step 5: Commit the isolated package foundation**

```bash
cd ../chatgpt-image
git add logo_prompt_studio/__init__.py logo_prompt_studio/contracts.py logo_prompt_studio/schema.py tests/test_logo_prompt_schema.py
git commit -m "feat: define logo prompt theme schema"
```

### Task 2: Add Content-Addressed Blob and Asset Storage

**Files:**
- Create: `../chatgpt-image/logo_prompt_studio/storage.py`
- Create: `../chatgpt-image/tests/test_logo_prompt_storage.py`
- Modify: `../chatgpt-image/config/settings.py`
- Modify: `../chatgpt-image/.env.example`

**Interfaces:**
- Consumes: `ReferenceAsset`, canonical JSON objects, decoded PNG/JPEG/WebP bytes.
- Produces: `ContentStore(root: Path)`; `put_json(value: Mapping[str, Any]) -> str`; `get_json(blob_id: str) -> dict[str, Any]`; `put_asset(data: bytes, media_type: str) -> ReferenceAsset`; `resolve_asset(asset_id: str) -> Path`; `snapshot_hash(modules: Mapping[str, str]) -> str`.

- [ ] **Step 1: Write failing deduplication and traversal tests**

```python
def test_content_store_deduplicates_canonical_json_and_assets(tmp_path):
    store = ContentStore(tmp_path)
    first = store.put_json({"b": 2, "a": 1})
    second = store.put_json({"a": 1, "b": 2})
    asset = store.put_asset(make_png_bytes(), "image/png")
    assert first == second
    assert len(list((tmp_path / "blobs").glob("*.json"))) == 1
    assert store.resolve_asset(asset.asset_id).read_bytes() == make_png_bytes()

def test_content_store_rejects_bad_media_invalid_decode_and_arbitrary_paths(tmp_path):
    store = ContentStore(tmp_path)
    with pytest.raises(StudioError, match="图片格式"):
        store.put_asset(b"not-an-image", "image/png")
    with pytest.raises(StudioError, match="asset_id"):
        store.resolve_asset("../../secret")

def test_settings_reads_logo_prompt_studio_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("LOGO_PROMPT_STUDIO_DATA_DIR", str(tmp_path / "studio-data"))
    configured = Settings(_env_file=None)
    assert configured.logo_prompt_studio_data_dir == tmp_path / "studio-data"
```

- [ ] **Step 2: Run the focused test and confirm storage is missing**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_storage.py -v`

Expected: FAIL during collection because `logo_prompt_studio.storage` does not exist.

- [ ] **Step 3: Implement canonical hashing and atomic persistence**

```python
class ContentStore:
    def __init__(self, root: Path, *, max_asset_bytes: int = 10 * 1024 * 1024) -> None: ...
    def put_json(self, value: Mapping[str, Any]) -> str: ...
    def get_json(self, blob_id: str) -> dict[str, Any]: ...
    def put_asset(self, data: bytes, media_type: str) -> ReferenceAsset: ...
    def resolve_asset(self, asset_id: str) -> Path: ...

def atomic_write_json(path: Path, value: Mapping[str, Any]) -> None: ...
def canonical_json_bytes(value: Mapping[str, Any]) -> bytes: ...
```

Use SHA-256 over UTF-8 canonical JSON (`sort_keys=True`, compact separators, `ensure_ascii=False`) and raw decoded image bytes. Accept only actual PNG, JPEG, or WebP verified by Pillow; derive extension from decoded format, not the upload filename. Write to a same-directory temporary file, `flush`, `fsync`, then `os.replace`. Add `Settings.logo_prompt_studio_data_dir`, defaulting to `output/logo_prompt_studio`, sourced from `LOGO_PROMPT_STUDIO_DATA_DIR`.

- [ ] **Step 4: Run storage and Settings tests**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_storage.py -v`

Expected: PASS.

- [ ] **Step 5: Commit storage without touching current theme files**

```bash
cd ../chatgpt-image
git add logo_prompt_studio/storage.py tests/test_logo_prompt_storage.py config/settings.py .env.example
git commit -m "feat: add content addressed logo prompt storage"
```

### Task 3: Implement Drafts, Immutable Revisions, Publish, Diff, and Restore

**Files:**
- Create: `../chatgpt-image/logo_prompt_studio/repository.py`
- Create: `../chatgpt-image/tests/test_logo_prompt_repository.py`

**Interfaces:**
- Consumes: `ContentStore`, `validate_theme_snapshot`, `CompileRequest` smoke callback.
- Produces: `ThemeRepository`; `DraftRecord`; `RevisionRecord`; `bootstrap(theme: str, snapshot: Mapping[str, Any]) -> RevisionRecord`; `get_active_revision(theme: str) -> RevisionRecord`; `list_revisions(theme: str) -> list[RevisionRecord]`; `create_draft(theme: str, base_revision_id: str | None = None) -> DraftRecord`; `update_module(draft_id: str, module_key: str, module: Mapping[str, Any], expected_version: int) -> DraftRecord`; `discard_draft(draft_id: str) -> None`; `validate_draft(draft_id: str) -> ValidationReport`; `publish_draft(draft_id: str, validation_token: str, publisher_name: str, change_note: str, evidence_ids: Sequence[str]) -> RevisionRecord`; `restore_to_draft(theme: str, source_revision_id: str, module_keys: Sequence[str] | None) -> DraftRecord`; `diff_revisions(left: SnapshotRef, right: SnapshotRef) -> list[ModuleDiff]`.

- [ ] **Step 1: Write failing repository lifecycle tests**

```python
def test_publish_is_atomic_immutable_and_detects_stale_draft(tmp_path):
    repo = make_repo(tmp_path)
    initial = repo.bootstrap("word", make_snapshot())
    draft = repo.create_draft("word", initial.revision_id)
    changed = repo.update_module(draft.draft_id, "dimension/letter_style",
                                 changed_dimension(), expected_version=1)
    report = repo.validate_draft(changed.draft_id)
    published = repo.publish_draft(changed.draft_id, report.validation_token,
                                   "小林", "新增果冻字", ["cmp-1"])
    assert repo.get_active_revision("word").revision_id == published.revision_id
    assert repo.get_revision(initial.revision_id).modules != published.modules
    with pytest.raises(StudioError) as error:
        repo.update_module(draft.draft_id, "rules", rules_module(), expected_version=1)
    assert error.value.code == "draft_version_conflict"

def test_dimension_restore_creates_draft_from_active_and_never_mutates_history(tmp_path):
    repo, old_revision, active_revision = make_two_revisions(tmp_path)
    restored = repo.restore_to_draft("word", old_revision.revision_id,
                                     ["dimension/letter_style"])
    assert restored.base_revision_id == active_revision.revision_id
    assert restored.modules["dimension/letter_style"] == old_revision.modules["dimension/letter_style"]
    assert restored.modules["rules"] == active_revision.modules["rules"]
```

- [ ] **Step 2: Run the focused test and confirm repository is missing**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_repository.py -v`

Expected: FAIL during collection because `logo_prompt_studio.repository` does not exist.

- [ ] **Step 3: Implement repository records and locking semantics**

```python
class ThemeRepository:
    def __init__(self, root: Path, *, compiler_smoke: Callable[[Mapping[str, Any]], None]) -> None: ...
    def bootstrap(self, theme: str, snapshot: Mapping[str, Any]) -> RevisionRecord: ...
    def get_active_revision(self, theme: str) -> RevisionRecord: ...
    def list_revisions(self, theme: str) -> list[RevisionRecord]: ...
    def resolve_snapshot(self, *, theme: str, revision_id: str | None = None,
                         draft_id: str | None = None) -> ResolvedSnapshot: ...
    def create_draft(self, theme: str, base_revision_id: str | None = None) -> DraftRecord: ...
    def update_module(self, draft_id: str, module_key: str, module: Mapping[str, Any],
                      expected_version: int) -> DraftRecord: ...
    def discard_draft(self, draft_id: str) -> None: ...
    def validate_draft(self, draft_id: str) -> ValidationReport: ...
    def publish_draft(self, draft_id: str, validation_token: str,
                      publisher_name: str, change_note: str,
                      evidence_ids: Sequence[str]) -> RevisionRecord: ...
    def restore_to_draft(self, theme: str, source_revision_id: str,
                         module_keys: Sequence[str] | None = None) -> DraftRecord: ...
```

Draft JSON stores `draft_id`, `theme`, `base_revision_id`, module blob IDs, `version`, and `updated_at`. `ValidationReport.validation_token` is the SHA-256 of draft ID, version, snapshot hash, issue list, and validation timestamp; publish recomputes and rejects a stale token. Publish validates non-empty publisher/note, validation evidence rules, active/base equality, all module references, compiler smoke, and production-reference capability callback. Hold `locks/<theme>.lock` with an exclusive OS file lock across re-check, revision write, active update, readback, and smoke. Revision IDs use `<theme>-r<6-digit-sequence>-<snapshot-hash-prefix>`. Treat manifests and blobs as immutable: existing same-content file is reused; existing different-content revision raises `revision_collision`.

- [ ] **Step 4: Run repository, storage, and Schema tests**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_repository.py tests/test_logo_prompt_storage.py tests/test_logo_prompt_schema.py -v`

Expected: PASS.

- [ ] **Step 5: Commit version repository**

```bash
cd ../chatgpt-image
git add logo_prompt_studio/repository.py tests/test_logo_prompt_repository.py
git commit -m "feat: add immutable logo theme revisions"
```

### Task 4: Export the Current Four Themes into Initial Declarative Revisions

**Files:**
- Create: `../chatgpt-image/logo_prompt_studio/legacy_export.py`
- Create: `../chatgpt-image/scripts/export_logo_prompt_themes.py`
- Create: `../chatgpt-image/tests/test_logo_prompt_legacy_export.py`
- Modify: `../chatgpt-image/docs/theme-setup-guide.md`

**Interfaces:**
- Consumes: execution-time contents of `logo_workflow.py`, `logo_workflow/<theme>/styles.json`, `prompt_library.json`, `feedback_library.json`, and `output/good_prompts_<theme>.json` when present.
- Produces: `export_legacy_theme(theme: str, workflow_module: ModuleType, root: Path) -> dict[str, Any]`; `bootstrap_initial_revisions(repo: ThemeRepository, workflow_module: ModuleType, source_commit: str, themes: Sequence[str] = PRODUCTION_THEMES) -> dict[str, str]`; CLI `python scripts/export_logo_prompt_themes.py --data-dir <path> --check|--write`.

- [ ] **Step 1: Write failing export completeness tests**

```python
@pytest.mark.parametrize("theme,dimension_count", [
    ("cartoon", 13), ("beauty", 11), ("fruit", 6), ("word", 8),
])
def test_export_contains_dynamic_modules_and_round_trips(theme, dimension_count, workflow_module):
    snapshot = export_legacy_theme(theme, workflow_module, REPO_ROOT)
    dimensions = [key for key in snapshot["modules"] if key.startswith("dimension/")]
    assert len(dimensions) >= dimension_count
    assert validate_theme_snapshot(snapshot) == []
    assert snapshot["metadata"]["source_commit"]
    assert snapshot["metadata"]["exported_source_hashes"]

def test_bootstrap_is_idempotent_and_excludes_flat_social(tmp_path, workflow_module):
    first = bootstrap_initial_revisions(make_repo(tmp_path), workflow_module, "abc123")
    second = bootstrap_initial_revisions(make_repo(tmp_path), workflow_module, "abc123")
    assert first == second
    assert set(first) == {"cartoon", "beauty", "fruit", "word"}
```

- [ ] **Step 2: Run the focused test and confirm exporter is missing**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_legacy_export.py -v`

Expected: FAIL during collection because `logo_prompt_studio.legacy_export` does not exist.

- [ ] **Step 3: Implement explicit mappings from current rules to Schema modules**

```python
PRODUCTION_THEMES = ("cartoon", "beauty", "fruit", "word")

def export_legacy_theme(theme: str, workflow_module: ModuleType, root: Path) -> dict[str, Any]: ...

def bootstrap_initial_revisions(repo: ThemeRepository, workflow_module: ModuleType,
                                source_commit: str,
                                themes: Sequence[str] = PRODUCTION_THEMES) -> dict[str, str]: ...
```

Map every category/branch, matrix dimension, enabled style, prompt/feedback/good reference, category compatibility rule, hard rule text, direct assembly field, and LLM output constraint into its named module. Preserve duplicate legacy matrix entries as explicit numeric weights while assigning one stable option ID per semantic value. Beauty exports branch applicability for anime/silhouette; fruit exports suggestive/playful applicability; cartoon exports subject/category/style/framing compatibility; word exports all typography dimensions, including outline and text backdrop when present in the execution-time source. `--check` builds and validates snapshots without writing. `--write` bootstraps only missing themes and records source commit plus SHA-256 for every source file, thereby preserving the current dirty working copy as the actual migration input without modifying it.

- [ ] **Step 4: Run export tests and a no-write inspection**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_legacy_export.py tests/test_logo_prompt_schema.py -v`

Expected: PASS.

Run: `cd ../chatgpt-image && .venv/bin/python scripts/export_logo_prompt_themes.py --data-dir "$(mktemp -d)/logo-prompt-check" --check`

Expected: exits 0 and reports four validated themes with no files changed under the repository.

- [ ] **Step 5: Commit exporter and guide**

```bash
cd ../chatgpt-image
git add logo_prompt_studio/legacy_export.py scripts/export_logo_prompt_themes.py tests/test_logo_prompt_legacy_export.py docs/theme-setup-guide.md
git commit -m "feat: export legacy logo themes to revisions"
```

### Task 5: Build Deterministic Selection and Recipe Resolution

**Files:**
- Create: `../chatgpt-image/logo_prompt_studio/selector.py`
- Create: `../chatgpt-image/tests/test_logo_prompt_selector.py`

**Interfaces:**
- Consumes: validated resolved snapshot, `seed`, optional category/recipe/fixed option IDs.
- Produces: `select_theme(snapshot: ResolvedSnapshot, request: CompileRequest) -> SelectionTrace`; `resolve_recipe(recipe: Mapping[str, Any], dimensions: Mapping[str, Any], rng: random.Random) -> Mapping[str, SelectedOption]`; no module-global random state.

- [ ] **Step 1: Write failing deterministic recipe tests**

```python
def test_same_seed_produces_same_complete_trace_without_touching_global_random():
    random.seed(999)
    before = random.getstate()
    left = select_theme(word_snapshot(), CompileRequest(theme="word", mode="direct",
                         app_name="Ping", seed=42))
    right = select_theme(word_snapshot(), CompileRequest(theme="word", mode="direct",
                          app_name="Ping", seed=42))
    assert left == right
    assert random.getstate() == before
    assert set(left.option_ids) == set(required_dimension_ids(word_snapshot()))

def test_recipe_applies_hard_preferred_and_free_dimensions():
    trace = select_theme(recipe_snapshot(), CompileRequest(
        theme="word", mode="direct", app_name="Ping", seed=7, recipe_id="jelly-pop"))
    assert trace.option_ids["letter_style"] == "bubble"
    assert trace.binding_modes["letter_style"] == "hard"
    assert trace.option_ids["color_fill"] == "candy"
    assert trace.binding_modes["background_style"] == "free"

def test_missing_fixed_option_is_explicitly_incompatible():
    with pytest.raises(StudioError) as error:
        select_theme(word_snapshot(), CompileRequest(
            theme="word", mode="direct", app_name="Ping", fixed_options={"letter_style": "gone"}))
    assert error.value.code == "fixed_option_not_found"
```

- [ ] **Step 2: Run the focused test and confirm selector is missing**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_selector.py -v`

Expected: FAIL during collection because `logo_prompt_studio.selector` does not exist.

- [ ] **Step 3: Implement local-RNG weighted selection and compatibility resolution**

```python
def select_theme(snapshot: ResolvedSnapshot, request: CompileRequest) -> SelectionTrace: ...

def weighted_choice(items: Sequence[Mapping[str, Any]], rng: random.Random,
                    *, id_field: str = "id") -> Mapping[str, Any]: ...

def resolve_recipe(recipe: Mapping[str, Any], dimensions: Mapping[str, Any],
                   rng: random.Random) -> Mapping[str, SelectedOption]: ...
```

Selection order is branch/category, compatible style, recipe draw or explicit recipe, hard bindings, preferred bindings when compatible, fixed options, then free required/optional dimensions. Reject disabled IDs, branch-inapplicable options, impossible hard bindings, and explicit fixed options absent from the snapshot. `SelectionTrace` contains branch/category/style/recipe IDs, every selected option ID and binding mode, rejected candidates with machine-readable reason, and seed; it contains no asset filesystem path or secret.

- [ ] **Step 4: Run selector and Schema tests**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_selector.py tests/test_logo_prompt_schema.py -v`

Expected: PASS.

- [ ] **Step 5: Commit deterministic selection**

```bash
cd ../chatgpt-image
git add logo_prompt_studio/selector.py tests/test_logo_prompt_selector.py
git commit -m "feat: resolve logo theme recipes deterministically"
```

### Task 6: Implement the Unified Prompt Compiler and Four Theme Adapters

**Files:**
- Create: `../chatgpt-image/logo_prompt_studio/compiler.py`
- Create: `../chatgpt-image/logo_prompt_studio/adapters/__init__.py`
- Create: `../chatgpt-image/logo_prompt_studio/adapters/cartoon.py`
- Create: `../chatgpt-image/logo_prompt_studio/adapters/beauty.py`
- Create: `../chatgpt-image/logo_prompt_studio/adapters/fruit.py`
- Create: `../chatgpt-image/logo_prompt_studio/adapters/word.py`
- Create: `../chatgpt-image/tests/test_logo_prompt_compiler.py`
- Create: `../chatgpt-image/tests/fixtures/logo_prompt_compiler/*.json`

**Interfaces:**
- Consumes: `ThemeRepository.resolve_snapshot`, `CompileRequest`, `select_theme`, asset IDs, injectable `llm_complete(instruction: str) -> str`.
- Produces: `PromptCompiler(repository: ThemeRepository, llm_complete: Callable[[str], str])`; `compile(request: CompileRequest) -> CompileResult`; `smoke_snapshot(snapshot: Mapping[str, Any]) -> None`; adapter protocol `render_direct(context: CompilerContext) -> str`, `render_llm_instruction(context: CompilerContext) -> str`, `validate(snapshot: ResolvedSnapshot) -> list[ValidationIssue]`.

- [ ] **Step 1: Write failing fixed-seed compiler fixtures**

```python
@pytest.mark.parametrize("theme,mode", [
    ("cartoon", "direct"), ("cartoon", "llm"),
    ("beauty", "direct"), ("beauty", "llm"),
    ("fruit", "direct"), ("fruit", "llm"),
    ("word", "direct"), ("word", "llm"),
])
def test_compiler_matches_checked_in_fixture(theme, mode, revision_repo):
    compiler = PromptCompiler(revision_repo, llm_complete=lambda instruction: "MODEL:" + instruction)
    result = compiler.compile(CompileRequest(
        theme=theme, mode=mode, app_name="Momo", description="轻量社交工具",
        logo_requirement="清晰、友好", seed=20260901))
    assert serialize_compile_result(result) == load_fixture(theme, mode)

def test_compiler_returns_only_generation_input_references(revision_repo):
    result = PromptCompiler(revision_repo, fake_llm).compile(request_for_mixed_references())
    assert result.production_reference_asset_ids == ("asset-generation",)
    assert "asset-analysis" not in result.production_reference_asset_ids
```

- [ ] **Step 2: Run the focused test and confirm compiler is missing**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_compiler.py -v`

Expected: FAIL during collection because `logo_prompt_studio.compiler` does not exist.

- [ ] **Step 3: Implement one compiler entry and explicit adapter registry**

```python
class ThemeAdapter(Protocol):
    def validate(self, snapshot: ResolvedSnapshot) -> list[ValidationIssue]: ...
    def render_direct(self, context: CompilerContext) -> str: ...
    def render_llm_instruction(self, context: CompilerContext) -> str: ...

class PromptCompiler:
    def __init__(self, repository: ThemeRepository,
                 llm_complete: Callable[[str], str],
                 adapters: Mapping[str, ThemeAdapter] = DEFAULT_ADAPTERS) -> None: ...
    def compile(self, request: CompileRequest) -> CompileResult: ...
    def smoke_snapshot(self, snapshot: Mapping[str, Any]) -> None: ...
```

The compiler resolves exactly one revision or draft, validates its module types, calls the selector once, renders all selected prompt fragments through the theme adapter and declarative template, optionally calls the injected LLM only in `llm` mode, deduplicates `generation_input` references in stable order, and returns a serialization-safe trace. Cartoon must retain subject-first category/style/framing compatibility and limb/gesture rules. Beauty must retain anime/silhouette matrices and hard constraints. Fruit must retain suggestive/playful branches. Word must retain typography, outline, fill, effect, composition, decoration, and background semantics. `img2img` uses its declarative template and explicit references. No adapter reads legacy matrices or random globals.

- [ ] **Step 4: Record reviewed fixtures and run compiler stack**

Generate each fixture once from the exported execution-time r1, inspect that category, dimensions, constraints, app-name switches, description switches, and reference usages are present, then add the exact JSON files. Run:

`cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_compiler.py tests/test_logo_prompt_selector.py tests/test_logo_prompt_legacy_export.py tests/test_cartoon_prompt_constraints.py -v`

Expected: PASS, including the user's existing cartoon constraint test.

- [ ] **Step 5: Commit compiler and reviewed fixtures**

```bash
cd ../chatgpt-image
git add logo_prompt_studio/compiler.py logo_prompt_studio/adapters tests/test_logo_prompt_compiler.py tests/fixtures/logo_prompt_compiler
git commit -m "feat: compile all logo themes from revisions"
```

### Task 7: Route CLI and Production Programmatic Generation through the Compiler

**Files:**
- Modify: `../chatgpt-image/logo_workflow.py`
- Modify: `../chatgpt-image/logo_bridge.py`
- Modify: `../chatgpt-image/config/settings.py`
- Modify: `../chatgpt-image/.env.example`
- Modify: `../chatgpt-image/tests/test_logo_bridge.py`
- Create: `../chatgpt-image/tests/test_logo_compiler_integration.py`

**Interfaces:**
- Consumes: `PromptCompiler.compile`, `ThemeRepository.get_active_revision`, existing `ImageGenerator.generate` and splash flow.
- Produces: `compile_logo_prompt(*, theme: str, mode: str, app_name: str, description: str, logo_requirement: str, include_name: bool, include_product_description: bool, seed: int, revision_id: str | None = None, draft_id: str | None = None, fixed_options: Mapping[str, str] | None = None) -> CompileResult`; extended `generate_logo_programmatic(..., compiler_seed: int | None = None, revision_id: str | None = None) -> dict` metadata; flags `LOGO_UNIFIED_COMPILER_ENABLED` and `LOGO_UNIFIED_COMPILER_SHADOW`.

- [ ] **Step 1: Protect the existing dirty working copy before editing**

Run: `cd ../chatgpt-image && git status --short && git diff -- logo_workflow.py logo_workflow/cartoon/styles.json tests/test_cartoon_prompt_constraints.py`

Expected: the executor records the exact pre-task output. If `logo_workflow.py` is still modified, stop this task without changing it and ask the user to commit that file or explicitly authorize a combined commit. Continue only after its ownership boundary is clear; never discard the recorded changes.

- [ ] **Step 2: Write failing parity, metadata, and feature-flag tests**

```python
def test_cli_and_programmatic_compile_the_same_trace(monkeypatch, revision_repo):
    request = make_compile_request(theme="word", mode="direct", seed=88)
    cli_result = compile_for_cli(request, repository=revision_repo)
    programmatic = generate_logo_programmatic(
        project_id="p1", variant=1, app_name=request.app_name, theme="word",
        mode="direct", work_dir=tmp_path, compiler_seed=88,
        generator=FakeGenerator(), repository=revision_repo)
    assert programmatic["prompt"] == cli_result.image_prompt
    assert programmatic["metadata"]["selection_trace"] == cli_result.trace.to_dict()

def test_logo_bridge_preserves_new_revision_metadata_without_breaking_v1_request(tmp_path):
    result = run_bridge(existing_v1_request(tmp_path))
    metadata = result["items"][0]["metadata"]
    assert metadata["revision_id"].startswith("word-r")
    assert metadata["snapshot_hash"]
    assert metadata["compiler_seed"] >= 0
    assert metadata["selection_trace"]["option_ids"]
```

- [ ] **Step 3: Run focused tests and confirm new signatures/metadata fail**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_compiler_integration.py tests/test_logo_bridge.py -v`

Expected: FAIL because the existing CLI/programmatic path does not expose compiler seed, revision, or trace.

- [ ] **Step 4: Add compiler delegation, shadow diff, and pinned revision metadata**

```python
def compile_logo_prompt(*, theme: str, mode: str, app_name: str,
                        description: str, logo_requirement: str,
                        include_name: bool, include_product_description: bool,
                        seed: int, revision_id: str | None = None,
                        draft_id: str | None = None,
                        fixed_options: Mapping[str, str] | None = None) -> CompileResult: ...
```

At task start, resolve and pin active `revision_id`; derive a cryptographically random integer seed only when the caller omitted one, then persist it. With `LOGO_UNIFIED_COMPILER_SHADOW=true`, run the unified compiler without changing the production image prompt and persist a redacted prompt/trace diff. With `LOGO_UNIFIED_COMPILER_ENABLED=true`, use `CompileResult.image_prompt` and resolve its production asset IDs before calling `ImageGenerator`; never silently fall back on compiler or active-read failure. Preserve existing v1 request fields and splash behavior. Extend bridge metadata rather than moving existing fields.

- [ ] **Step 5: Run direct upstream regression tests**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_compiler_integration.py tests/test_logo_bridge.py tests/test_logo_prompt_compiler.py tests/test_cartoon_prompt_constraints.py tests/test_base_prompt.py -v`

Expected: PASS.

- [ ] **Step 6: Update code map and workflow docs, then Commit only owned changes**

Update `docs/code-map.md`, `docs/architecture.md`, and `docs/logo-workflow-guide.md` with the new compiler entry, feature flags, pinned revision flow, and metadata fields.

```bash
cd ../chatgpt-image
git add logo_workflow.py logo_bridge.py config/settings.py .env.example tests/test_logo_bridge.py tests/test_logo_compiler_integration.py docs/code-map.md docs/architecture.md docs/logo-workflow-guide.md
git diff --cached --check
git commit -m "feat: unify production logo prompt compilation"
```

### Task 8: Add the Prompt Studio Service and Independent Bridge Protocol

**Files:**
- Create: `../chatgpt-image/logo_prompt_studio/service.py`
- Create: `../chatgpt-image/logo_prompt_bridge.py`
- Create: `../chatgpt-image/tests/test_logo_prompt_bridge.py`
- Modify: `../chatgpt-image/docs/architecture.md`
- Modify: `../chatgpt-image/docs/code-map.md`

**Interfaces:**
- Consumes: `ThemeRepository`, `PromptCompiler`, later-injected analyzer/comparison services; absolute request/events/result paths.
- Produces: `LogoPromptStudioService.execute(action: str, payload: Mapping[str, Any], emit: Callable[[dict], None]) -> dict[str, Any]`; bridge actions `catalog`, `get_theme`, `list_revisions`, `get_revision`, `diff_revisions`, `create_draft`, `get_draft`, `update_module`, `discard_draft`, `compile_prompt`, `validate_draft`, `publish_draft`, `restore_to_draft`, `resolve_asset`; exit codes 0/2/3 and error envelope `{ok:false,error:{code,message,retryable,details}}`.

- [ ] **Step 1: Write failing bridge validation and action tests**

```python
def test_bridge_catalog_and_draft_update_return_structured_results(tmp_path):
    result = invoke_bridge(tmp_path, {"schema_version": "1.0", "action": "catalog", "payload": {}})
    assert result["ok"] is True
    assert [theme["id"] for theme in result["data"]["themes"]] == ["cartoon", "beauty", "fruit", "word"]

def test_bridge_rejects_unknown_fields_paths_and_actions(tmp_path):
    result = invoke_bridge(tmp_path, {"schema_version": "1.0", "action": "resolve_asset",
                                      "payload": {"asset_id": "../../secret", "path": "/etc/passwd"}})
    assert result == {"ok": False, "error": {
        "code": "invalid_request", "message": "请求参数不合法", "retryable": False,
        "details": {"fields": ["payload.path", "payload.asset_id"]}}}

def test_bridge_publish_requires_write_mode_publisher_note_and_current_base(tmp_path, monkeypatch):
    monkeypatch.setenv("LOGO_PROMPT_STUDIO_WRITE_ENABLED", "false")
    result = invoke_bridge(tmp_path, publish_request(publisher_name="", change_note=""))
    assert result["error"]["code"] == "write_disabled"
```

- [ ] **Step 2: Run bridge tests and confirm the script is missing**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_bridge.py -v`

Expected: FAIL because `logo_prompt_bridge.py` and `LogoPromptStudioService` do not exist.

- [ ] **Step 3: Implement strict action Schemas and the service facade**

```python
class ActorProvider(Protocol):
    def current_actor(self, supplied_name: str | None) -> str: ...

class ManualActorProvider:
    def current_actor(self, supplied_name: str | None) -> str: ...

class LogoPromptStudioService:
    def execute(self, action: str, payload: Mapping[str, Any],
                emit: Callable[[dict[str, Any]], None]) -> dict[str, Any]: ...
```

Each action has an explicit required/optional field allowlist and type/range validation. Short actions write only result JSON. Long-action event capability is present now, but `analyze_logo` and `compare` are registered in Tasks 9 and 10. The bridge accepts only absolute IO paths, opens no caller-provided repository path, writes result atomically, flushes JSONL events, and maps `StudioError` to exit 2 only for invalid request and exit 0 for recoverable domain failures returned in the envelope; unhandled internal failures use exit 3 with a generic message.

- [ ] **Step 4: Run bridge plus repository tests**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_bridge.py tests/test_logo_prompt_repository.py -v`

Expected: PASS.

- [ ] **Step 5: Update bridge documentation and Commit**

```bash
cd ../chatgpt-image
git add logo_prompt_studio/service.py logo_prompt_bridge.py tests/test_logo_prompt_bridge.py docs/architecture.md docs/code-map.md
git commit -m "feat: expose logo prompt studio bridge"
```

### Task 9: Add Multidimensional Logo Analysis, Option Matching, and Reference Capability Routing

**Files:**
- Create: `../chatgpt-image/logo_prompt_studio/analyzer.py`
- Create: `../chatgpt-image/logo_prompt_studio/providers.py`
- Create: `../chatgpt-image/core/gemini_vision.py`
- Create: `../chatgpt-image/tests/test_logo_prompt_analyzer.py`
- Create: `../chatgpt-image/tests/test_logo_prompt_providers.py`
- Create: `../chatgpt-image/tests/test_gemini_vision.py`
- Modify: `../chatgpt-image/core/providers/factory.py`
- Modify: `../chatgpt-image/core/image_generator.py`
- Modify: `../chatgpt-image/logo_prompt_studio/service.py`
- Modify: `../chatgpt-image/logo_prompt_bridge.py`
- Modify: `../chatgpt-image/tests/test_logo_prompt_bridge.py`

**Interfaces:**
- Consumes: resolved theme snapshot, safe asset IDs, injectable `VisionModel.analyze(image: ImageInput, instruction: str) -> Mapping[str, Any]`, `ProviderRegistry.names/get`.
- Produces: `LogoAnalyzer.analyze(theme_ref: SnapshotRef, asset_id: str) -> AnalysisResult`; `LogoAnalyzer.suggest_prompt_fragment(description_zh: str, asset_ids: Sequence[str]) -> str`; `ProviderCapabilities.supports_reference_images(name: str) -> bool`; `select_generation_provider(preferred: str | None, reference_asset_ids: Sequence[str], registry: ProviderRegistry) -> str`; bridge actions `ingest_asset`, `analyze_logo`, `suggest_prompt_fragment`, `resolve_asset`.

- [ ] **Step 1: Write failing analysis and Provider tests**

```python
def test_analyzer_uses_all_applicable_dimensions_and_matches_existing_options(repo, asset_store):
    analyzer = LogoAnalyzer(repo, asset_store, vision_model=FakeVisionModel({
        "letter_style": {"observation_zh": "圆润充气字", "name_zh": "果冻泡泡",
                         "prompt_fragment": "inflated jelly bubble letters", "confidence": 0.93},
        "outline_system": {"observation_zh": "双层白色描边", "name_zh": "双层白边",
                           "prompt_fragment": "double white outline", "confidence": 0.81},
    }))
    result = analyzer.analyze(SnapshotRef(theme="word"), asset_store.put_asset(PNG, "image/png").asset_id)
    assert set(item.dimension_id for item in result.dimensions) == set(applicable_dimension_ids(repo, "word"))
    assert result.by_dimension("letter_style").matched_option_id == "bubble"
    assert result.by_dimension("letter_style").suggested_action == "use_existing"

def test_low_confidence_duplicate_requires_human_confirmation(repo, asset_store):
    asset_id = asset_store.put_asset(PNG, "image/png").asset_id
    item = make_analyzer(repo, asset_store, confidence=0.42, similarity=0.91).analyze(
        SnapshotRef(theme="word"), asset_id).dimensions[0]
    assert item.requires_confirmation is True
    assert item.suggested_action == "review_duplicate"

def test_generation_references_require_capable_provider(fake_registry):
    assert select_generation_provider(None, [], fake_registry) == "text-provider"
    assert select_generation_provider(None, ["asset-1"], fake_registry) == "image-provider"
    with pytest.raises(StudioError) as error:
        select_generation_provider("text-provider", ["asset-1"], fake_registry)
    assert error.value.code == "reference_provider_unavailable"

def test_vertex_vision_sends_image_and_requires_json(monkeypatch):
    client = FakeVertexClient(response_text='{"letter_style":{"confidence":0.9}}')
    monkeypatch.setattr(gemini_vision, "_get_text_client", lambda: client)
    result = gemini_vision.call_vertex_vision(PNG, "image/png", "分析所有维度")
    assert result["letter_style"]["confidence"] == 0.9
    assert client.last_contents[0].inline_data.mime_type == "image/png"
```

- [ ] **Step 2: Run focused tests and confirm analyzer/capability API is missing**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_analyzer.py tests/test_logo_prompt_providers.py tests/test_gemini_vision.py -v`

Expected: FAIL during collection because analyzer/providers modules do not exist.

- [ ] **Step 3: Implement schema-driven analysis and server-only routing**

```python
class VisionModel(Protocol):
    def analyze(self, image: ImageInput, instruction: str) -> Mapping[str, Any]: ...

class VertexVisionModel:
    def analyze(self, image: ImageInput, instruction: str) -> Mapping[str, Any]: ...

class LogoAnalyzer:
    def analyze(self, theme_ref: SnapshotRef, asset_id: str) -> AnalysisResult: ...
    def suggest_prompt_fragment(self, description_zh: str,
                                asset_ids: Sequence[str]) -> str: ...

def select_generation_provider(preferred: str | None,
                               reference_asset_ids: Sequence[str],
                               registry: ProviderRegistry) -> str: ...
```

Build the analyzer instruction from the selected revision's branch/category/dimension labels and enabled options. `core/gemini_vision.py` reuses `gemini_text._get_text_client`, `settings.gemini_text_model`, and current Vertex credentials, sends one `types.Part.from_bytes(data=image.image_bytes, mime_type=image.media_type)` plus the instruction, requests JSON output, disables thinking as the current text helper does, and raises a structured error instead of returning an empty fallback. Parse only a strict object keyed by applicable `dimension_id`; reject invented dimensions, clamp confidence/similarity to 0..1, and include observation, Chinese name, English fragment, existing match, visible evidence, confidence, and suggested action. The model chooses among the supplied stable option IDs; an injectable deterministic matcher verifies exact/near-duplicate name and prompt fragments with explicit thresholds for `use_existing`, `review_duplicate`, and `create_new`. No result mutates a draft automatically. Asset ingestion defaults to `analysis_only`; usage changes happen only inside option/recipe module updates. Add `ProviderRegistry.capabilities(name) -> {supports_reference_images: bool}` and keep both analyzer and image-generation Provider/model selection server-side.

- [ ] **Step 4: Register actions and validate production references during publish**

`ingest_asset` accepts only a basename `upload_name`, resolves it against the request JSON's parent directory, rejects separators/symlinks/outside resolution, reads and validates it once, stores by hash, and returns asset metadata without a path. `analyze_logo` emits `analysis_started`, one `dimension_analyzed` per dimension, then `analysis_completed`. `suggest_prompt_fragment` accepts a Chinese description plus safe asset IDs and returns one trimmed English fragment without mutating a draft. Draft validation resolves every referenced asset and blocks enabled `generation_input` options/recipes if no configured image-input Provider exists.

- [ ] **Step 5: Run analyzer, Provider, bridge, and generator tests**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_analyzer.py tests/test_logo_prompt_providers.py tests/test_gemini_vision.py tests/test_logo_prompt_bridge.py tests/test_generate.py -v`

Expected: PASS.

- [ ] **Step 6: Commit analysis and safe reference routing**

```bash
cd ../chatgpt-image
git add logo_prompt_studio/analyzer.py logo_prompt_studio/providers.py logo_prompt_studio/service.py logo_prompt_bridge.py core/gemini_vision.py core/providers/factory.py core/image_generator.py tests/test_logo_prompt_analyzer.py tests/test_logo_prompt_providers.py tests/test_gemini_vision.py tests/test_logo_prompt_bridge.py
git commit -m "feat: analyze logos across theme dimensions"
```

### Task 10: Execute and Persist Reproducible A/B Comparisons

**Files:**
- Create: `../chatgpt-image/logo_prompt_studio/comparison.py`
- Create: `../chatgpt-image/tests/test_logo_prompt_comparison.py`
- Modify: `../chatgpt-image/logo_prompt_studio/service.py`
- Modify: `../chatgpt-image/logo_prompt_bridge.py`
- Modify: `../chatgpt-image/tests/test_logo_prompt_bridge.py`

**Interfaces:**
- Consumes: two `SnapshotRef` values, common `CompileRequest` inputs, `PromptCompiler`, `ImageGenerator`, `ContentStore`, `select_generation_provider`.
- Produces: `ComparisonService.create(request: ComparisonRequest, emit: EventSink) -> ComparisonManifest`; `retry_side(comparison_id: str, side: Literal["left", "right"], emit: EventSink) -> ComparisonManifest`; `record_evaluation(comparison_id: str, evaluation: Mapping[str, Any]) -> ComparisonManifest`; bridge actions `compare`, `record_comparison_evaluation`, with optional `retry_side` for compare.

- [ ] **Step 1: Write failing comparison evidence tests**

```python
def test_comparison_persists_both_prompts_inputs_outputs_and_evaluation(tmp_path):
    service = make_comparison_service(tmp_path)
    manifest = service.create(make_comparison_request(seed=71, count_per_side=2), emit=lambda event: None)
    assert manifest.seed == 71
    assert manifest.left.compile_result.trace.option_ids
    assert manifest.right.compile_result.trace.option_ids
    assert len(manifest.left.output_asset_ids) == 2
    assert len(manifest.right.output_asset_ids) == 2
    assert manifest.left.provider_metadata["model"] == "fake-image-model"
    assert read_manifest(tmp_path, manifest.comparison_id) == manifest.to_dict()

def test_failed_side_can_retry_without_regenerating_successful_side(tmp_path):
    service, generator = make_one_side_failing_service(tmp_path)
    first = service.create(make_comparison_request(seed=9), emit=lambda event: None)
    left_assets = first.left.output_asset_ids
    generator.fail_right = False
    retried = service.retry_side(first.comparison_id, "right", emit=lambda event: None)
    assert retried.left.output_asset_ids == left_assets
    assert retried.right.status == "completed"
    assert generator.calls_by_side == {"left": 1, "right": 2}

def test_fixed_option_missing_on_one_side_is_not_silently_replaced(tmp_path):
    with pytest.raises(StudioError) as error:
        make_comparison_service(tmp_path).create(incompatible_fixed_option_request(), emit=lambda event: None)
    assert error.value.code == "comparison_option_incompatible"
```

- [ ] **Step 2: Run focused tests and confirm comparison module is missing**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_comparison.py -v`

Expected: FAIL during collection because `logo_prompt_studio.comparison` does not exist.

- [ ] **Step 3: Implement manifests, side isolation, and explicit selection policy**

```python
@dataclass(frozen=True)
class ComparisonRequest:
    left: SnapshotRef
    right: SnapshotRef
    compile_input: CompileRequest
    selection_policy: Literal["fixed_common", "per_snapshot_defaults"]
    count_per_side: int
    size: str
    evaluation: Mapping[str, Any] = field(default_factory=dict)

class ComparisonService:
    def create(self, request: ComparisonRequest, emit: EventSink) -> ComparisonManifest: ...
    def retry_side(self, comparison_id: str, side: Literal["left", "right"],
                   emit: EventSink) -> ComparisonManifest: ...
    def record_evaluation(self, comparison_id: str,
                          evaluation: Mapping[str, Any]) -> ComparisonManifest: ...
```

Allow 1..4 images per side. Persist snapshot/revision or draft hash, exact common inputs, seed, category/recipe/option IDs, LLM instruction, image prompt, production reference IDs, selected Provider/model/size, outputs, timestamps, per-side errors, retry attempts, and design evaluation. `record_evaluation` accepts only winner `left/right/tie/unset`, bounded score fields, and a plain-text note, then atomically updates the manifest without changing generation evidence. Store generated images as content-addressed assets and manifest at `comparisons/<comparison_id>/manifest.json`. Emit `comparison_started`, `side_started`, `side_compiled`, one `image_generated` per output, `side_failed` when needed, and `comparison_completed`; save after every event-bearing transition so a crash retains the successful side.

- [ ] **Step 4: Register compare action and run focused stack**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_comparison.py tests/test_logo_prompt_bridge.py tests/test_logo_prompt_compiler.py tests/test_logo_prompt_providers.py -v`

Expected: PASS.

- [ ] **Step 5: Commit comparison evidence support**

```bash
cd ../chatgpt-image
git add logo_prompt_studio/comparison.py logo_prompt_studio/service.py logo_prompt_bridge.py tests/test_logo_prompt_comparison.py tests/test_logo_prompt_bridge.py
git commit -m "feat: persist logo prompt comparisons"
```

### Task 11: Add StoreImagesGenerator Prompt Studio Runtime and Bridge Client

**Files:**
- Create: `core/logo_prompt_runtime.py`
- Create: `core/logo_prompt_bridge_client.py`
- Create: `tests/test_logo_prompt_runtime.py`
- Create: `tests/test_logo_prompt_bridge_client.py`
- Modify: `config.py`
- Modify: `.env.example`

**Interfaces:**
- Consumes: sibling `logo_prompt_bridge.py`, StoreImagesGenerator-controlled job directory, JSON/JSONL protocol from Tasks 8-10.
- Produces: `validate_runtime(write_required: bool = False) -> None`; `job_dir(operation_id: str, create: bool = True) -> Path`; `build_bridge_command(request_path: Path, events_path: Path, result_path: Path) -> list[str]`; `LogoPromptBridgeClient.call(action: str, payload: Mapping[str, Any], timeout: float | None = None) -> dict[str, Any]`; `ingest_asset(source_path: Path, media_type: str) -> dict[str, Any]`; `run(action: str, payload: Mapping[str, Any], operation_id: str, on_event: EventSink, should_cancel: Callable[[], bool]) -> dict[str, Any]`.

- [ ] **Step 1: Write failing runtime and client contract tests**

```python
def test_prompt_runtime_uses_dedicated_script_and_controlled_paths(monkeypatch, tmp_path):
    configure_prompt_runtime(monkeypatch, tmp_path)
    command = logo_prompt_runtime.build_bridge_command(
        tmp_path / "request.json", tmp_path / "events.jsonl", tmp_path / "result.json")
    assert command[1].endswith("logo_prompt_bridge.py")
    assert all(Path(command[index + 1]).is_absolute()
               for index, value in enumerate(command) if value in {"--request", "--events", "--result"})
    with pytest.raises(LogoPromptRuntimeError):
        logo_prompt_runtime.job_dir("../escape")

def test_bridge_client_maps_structured_error_and_never_parses_stdout(fake_bridge_runtime):
    client = LogoPromptBridgeClient()
    with pytest.raises(LogoPromptBridgeError) as error:
        client.call("publish_draft", {"draft_id": "d1"})
    assert error.value.code == "change_note_required"
    assert error.value.retryable is False
    assert "traceback" not in error.value.details

def test_bridge_client_preserves_incremental_events(fake_long_bridge_runtime):
    events = []
    result = LogoPromptBridgeClient().run("compare", comparison_payload(), "cmpjob1", events.append,
                                          should_cancel=lambda: False)
    assert [event["type"] for event in events] == [
        "comparison_started", "side_started", "side_compiled", "image_generated",
        "side_started", "side_compiled", "image_generated", "comparison_completed"]
    assert result["comparison_id"] == "cmp-1"

def test_ingest_asset_copies_upload_into_one_controlled_operation_dir(fake_bridge_runtime, tmp_path):
    source = tmp_path / "designer-upload.png"
    source.write_bytes(make_png_bytes())
    result = LogoPromptBridgeClient().ingest_asset(source, "image/png")
    assert result["asset_id"].startswith("sha256:")
    assert fake_bridge_runtime.last_payload == {
        "upload_name": "input.png", "media_type": "image/png"}
    assert "path" not in result
```

- [ ] **Step 2: Run focused tests and confirm runtime/client modules are missing**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_runtime.py tests/test_logo_prompt_bridge_client.py -v`

Expected: FAIL during collection because the two `core` modules do not exist.

- [ ] **Step 3: Implement dedicated configuration and safe subprocess protocol**

```python
class LogoPromptBridgeError(RuntimeError):
    def __init__(self, code: str, message: str, retryable: bool,
                 details: Mapping[str, Any] | None = None) -> None: ...

class LogoPromptBridgeClient:
    def call(self, action: str, payload: Mapping[str, Any],
             timeout: float | None = None) -> dict[str, Any]: ...
    def run(self, action: str, payload: Mapping[str, Any], operation_id: str,
            on_event: Callable[[dict[str, Any]], None],
            should_cancel: Callable[[], bool]) -> dict[str, Any]: ...
    def ingest_asset(self, source_path: Path, media_type: str) -> dict[str, Any]: ...
```

Add `LOGO_PROMPT_STUDIO_JOB_DIR` (default `logo_prompt_jobs`), `LOGO_PROMPT_STUDIO_TIMEOUT_SECONDS` (default 1800), and read/write flags defaulting false. Reuse `LOGO_WORKFLOW_ROOT` and `LOGO_WORKFLOW_PYTHON`, but validate the distinct script. Requests always use schema `1.0`, action, and payload. The client writes only its own job files, starts with `cwd=LOGO_WORKFLOW_ROOT`, uses an argument list and `shell=False`, strips inherited image Provider variables exactly as current Logo jobs do, consumes structured events, and treats missing/invalid result or nonzero unexpected exit as structured local errors. `ingest_asset` creates a fresh controlled operation directory, copies the already HTTP-validated bytes to the fixed name `input.<verified-ext>`, sends only `upload_name` and media type, and removes that operation copy after the bridge has content-addressed it.

- [ ] **Step 4: Run runtime/client plus existing Logo runtime regression tests**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_runtime.py tests/test_logo_prompt_bridge_client.py tests/test_logo_runtime.py tests/test_logo_jobs.py -v`

Expected: PASS.

- [ ] **Step 5: Commit StoreImagesGenerator bridge boundary**

```bash
git add core/logo_prompt_runtime.py core/logo_prompt_bridge_client.py tests/test_logo_prompt_runtime.py tests/test_logo_prompt_bridge_client.py config.py .env.example
git commit -m "feat: add logo prompt studio bridge client"
```

### Task 12: Add Prompt Studio Background Jobs and Partial Retry

**Files:**
- Create: `core/logo_prompt_jobs.py`
- Create: `tests/test_logo_prompt_jobs.py`

**Interfaces:**
- Consumes: `LogoPromptBridgeClient.run`, thread-safe job map callbacks supplied by the Blueprint.
- Produces: `LogoPromptJobStore`; `start_analysis(payload: Mapping[str, Any]) -> JobRecord`; `start_comparison(payload: Mapping[str, Any]) -> JobRecord`; `retry_failed(job_id: str, step: Literal["analysis", "left", "right"]) -> JobRecord`; `get_job(job_id: str) -> JobRecord`; `cancel(job_id: str) -> JobRecord`.

- [ ] **Step 1: Write failing progress and retry tests**

```python
def test_analysis_job_exposes_dimension_progress_and_partial_result(fake_client):
    store = LogoPromptJobStore(fake_client)
    job = store.start_analysis({"theme": "word", "asset_id": "asset-1"})
    wait_until_terminal(store, job.job_id)
    record = store.get_job(job.job_id)
    assert record.status == "completed"
    assert record.progress == {"completed": 8, "total": 8, "stage": "analysis_completed"}
    assert len(record.partial_result["dimensions"]) == 8

def test_comparison_job_keeps_success_side_and_retries_only_failure(fake_partial_client):
    store = LogoPromptJobStore(fake_partial_client)
    first = wait_until_terminal(store, store.start_comparison(comparison_payload()).job_id)
    assert first.status == "partial"
    left_assets = first.partial_result["left"]["output_asset_ids"]
    retried = wait_until_terminal(store, store.retry_failed(first.job_id, "right").job_id)
    assert retried.partial_result["left"]["output_asset_ids"] == left_assets
    assert fake_partial_client.actions[-1] == ("compare", "right")
```

- [ ] **Step 2: Run focused tests and confirm jobs module is missing**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_jobs.py -v`

Expected: FAIL during collection because `core.logo_prompt_jobs` does not exist.

- [ ] **Step 3: Implement in-memory orchestration backed by bridge files**

```python
class LogoPromptJobStore:
    def __init__(self, client: LogoPromptBridgeClient,
                 executor: Executor | None = None) -> None: ...
    def start_analysis(self, payload: Mapping[str, Any]) -> JobRecord: ...
    def start_comparison(self, payload: Mapping[str, Any]) -> JobRecord: ...
    def retry_failed(self, job_id: str, step: Literal["analysis", "left", "right"]) -> JobRecord: ...
    def get_job(self, job_id: str) -> JobRecord: ...
    def cancel(self, job_id: str) -> JobRecord: ...
```

Use UUID-like whitelist-safe IDs, a lock around the in-memory map, and one background future per operation. Persist request/events/result through the client so completed/partial evidence survives process-level inspection. Map analyzer and comparison events to stable Chinese-friendly stages without copying raw stdout. Retry copies the original immutable payload and adds only `comparison_id/retry_side` or analysis retry marker; it never discards successful partial data. Cancellation sets a flag consumed by the bridge client and keeps completed outputs.

- [ ] **Step 4: Run job and bridge-client tests**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_jobs.py tests/test_logo_prompt_bridge_client.py -v`

Expected: PASS.

- [ ] **Step 5: Commit background jobs**

```bash
git add core/logo_prompt_jobs.py tests/test_logo_prompt_jobs.py
git commit -m "feat: orchestrate logo prompt studio jobs"
```

### Task 13: Add the Flask Blueprint, Explicit APIs, Upload Safety, and Navigation Entry

**Files:**
- Create: `web/logo_prompt_studio.py`
- Create: `tests/test_logo_prompt_studio_api.py`
- Modify: `app.py`
- Modify: `templates/index.html`

**Interfaces:**
- Consumes: `LogoPromptBridgeClient.call`, `LogoPromptJobStore`, `_list_projects()`, runtime read/write flags.
- Produces: page `GET /logo-prompt-studio`; read APIs `GET /api/logo-prompt/catalog`, `GET /api/logo-prompt/themes/<theme>`, `GET /api/logo-prompt/revisions`, `GET /api/logo-prompt/revisions/<revision_id>`, `POST /api/logo-prompt/diff`, `POST /api/logo-prompt/compile`, `GET /api/logo-prompt/assets/<asset_id>`; write APIs `POST /api/logo-prompt/drafts`, `PATCH /api/logo-prompt/drafts/<draft_id>/modules`, `DELETE /api/logo-prompt/drafts/<draft_id>`, `POST /api/logo-prompt/assets`, `POST /api/logo-prompt/prompt-fragment`, `POST /api/logo-prompt/analyze`, `POST /api/logo-prompt/compare`, `POST /api/logo-prompt/comparisons/<comparison_id>/evaluation`, `POST /api/logo-prompt/jobs/<job_id>/retry`, `POST /api/logo-prompt/drafts/<draft_id>/validate`, `POST /api/logo-prompt/drafts/<draft_id>/publish`, `POST /api/logo-prompt/restore`; job APIs `GET /api/logo-prompt/jobs/<job_id>`, `POST /api/logo-prompt/jobs/<job_id>/cancel`.

- [ ] **Step 1: Write failing Blueprint, permission, upload, and project-input tests**

```python
def test_page_and_catalog_work_in_read_mode(client, fake_bridge, monkeypatch):
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_READ_ENABLED", True)
    response = client.get("/logo-prompt-studio")
    assert response.status_code == 200
    catalog = client.get("/api/logo-prompt/catalog").get_json()
    assert catalog["themes"][0]["id"] == "cartoon"

def test_write_endpoint_is_blocked_when_write_mode_disabled(client, monkeypatch):
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_WRITE_ENABLED", False)
    response = client.post("/api/logo-prompt/drafts", json={"theme": "word"})
    assert response.status_code == 403
    assert response.get_json()["error"]["code"] == "write_disabled"

def test_upload_rejects_oversize_bad_decode_and_filename_traversal(client):
    assert upload(client, b"x" * (10 * 1024 * 1024 + 1), "big.png").status_code == 413
    assert upload(client, b"not-image", "fake.png").status_code == 400
    response = upload(client, make_png_bytes(), "../../escape.png")
    assert response.status_code == 201
    assert response.get_json()["asset_id"].startswith("sha256:")
    assert "upload_path" not in response.get_json()
    assert "path" not in response.get_json()

def test_analysis_can_reuse_existing_project_inputs(client, monkeypatch):
    monkeypatch.setattr(logo_prompt_studio, "_list_projects", lambda: [{
        "id": "p1", "name": "Momo", "description": "社交工具", "logo_requirement": "友好"}])
    response = client.post("/api/logo-prompt/analyze", json={
        "theme": "word", "asset_id": "asset-1", "project_id": "p1"})
    assert response.status_code == 202
    assert fake_jobs.last_payload["app_name"] == "Momo"
```

- [ ] **Step 2: Run focused API tests and confirm Blueprint is missing**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_studio_api.py -v`

Expected: FAIL during collection because `web.logo_prompt_studio` does not exist.

- [ ] **Step 3: Implement Blueprint with per-route payload allowlists**

```python
bp = Blueprint("logo_prompt_studio", __name__)

def require_read_enabled(view): ...
def require_write_enabled(view): ...
def parse_json_fields(required: Mapping[str, type], optional: Mapping[str, type]) -> dict[str, Any]: ...

@bp.get("/logo-prompt-studio")
@require_read_enabled
def logo_prompt_studio_page(): ...
```

Keep the API layer thin: validate HTTP types/ranges, translate bridge errors to stable HTTP status, and forward structured payloads. Upload to a random filename inside `LOGO_PROMPT_STUDIO_JOB_DIR/uploads`, enforce 10 MiB before decode, verify Pillow format, then call `LogoPromptBridgeClient.ingest_asset`; delete only that temporary file after successful or failed ingestion, and return asset ID/media type/size without any path. Asset GET calls `resolve_asset` through the bridge and serves only the returned safe file with `send_file`, no user path. Module PATCH requires `expected_version`. Publish requires `publisher_name`, `change_note`, and a prior validation token. Restore requires source revision and explicit module keys or `restore_all=true`.

- [ ] **Step 4: Register Blueprint and add the current Logo workbench entry**

```python
from web.logo_prompt_studio import bp as logo_prompt_studio_bp
app.register_blueprint(logo_prompt_studio_bp)
```

Add one “Logo 主题调试” link next to the existing Logo workbench controls, using the existing navigation styling and `url_for('logo_prompt_studio.logo_prompt_studio_page')`.

- [ ] **Step 5: Run API and direct upstream Logo API tests**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_studio_api.py tests/test_logo_prompt_jobs.py tests/test_logo_prompt_bridge_client.py tests/test_logo_api.py -v`

Expected: PASS.

- [ ] **Step 6: Commit the API surface**

```bash
git add web/logo_prompt_studio.py tests/test_logo_prompt_studio_api.py app.py templates/index.html
git commit -m "feat: add logo prompt studio api"
```

### Task 14: Build the Schema-Driven Designer Workspace and Dynamic Option Editor

**Files:**
- Create: `templates/logo_prompt_studio.html`
- Create: `static/logo_prompt_studio_contract.js`
- Create: `static/logo_prompt_studio.js`
- Create: `static/logo_prompt_studio.css`
- Create: `tests/test_logo_prompt_frontend_contract.py`
- Modify: `web/logo_prompt_studio.py`

**Interfaces:**
- Consumes: page bootstrap `{read_enabled, write_enabled, asset_limit_bytes}`, catalog/theme/draft/asset/compile APIs from Task 13.
- Produces: CommonJS/browser contract functions `visibleModules(theme)`, `frequencyLabel(weight)`, `frequencyWeight(label)`, `createOptionDraft(dimension, form)`, `copyOption(dimension, optionId, newId)`, `updateReferenceUsage(option, assetId, usage)`, `buildModulePatch(draftId, moduleKey, expectedVersion, module)`; dynamic renderers for every first-release module type.

- [ ] **Step 1: Write failing state-contract tests for designer operations**

```python
def test_contract_creates_copies_disables_options_and_hides_numeric_weight():
    result = run_contract("""(() => {
      const dimension = fixtures.wordLetterStyle();
      const created = studio.createOptionDraft(dimension, {
        id: 'soft-ribbon', label: '软丝带字', description_zh: '像柔软丝带弯曲',
        prompt_fragment: 'soft folded ribbon lettering', frequency: 'often'
      });
      const copied = studio.copyOption(created, 'soft-ribbon', 'soft-ribbon-copy');
      const disabled = studio.setOptionEnabled(copied, 'soft-ribbon-copy', false);
      return {created: created.options.at(-1), copied: disabled.options.at(-1),
              label: studio.frequencyLabel(created.options.at(-1).weight)};
    })()""")
    assert result["created"]["weight"] == 2.0
    assert result["copied"]["enabled"] is False
    assert result["label"] == "经常"

def test_contract_sets_reference_usage_per_image_with_analysis_only_default():
    result = run_contract("""(() => {
      let option = studio.addReference({references: []}, {asset_id: 'a1', media_type: 'image/png'});
      option = studio.addReference(option, {asset_id: 'a2', media_type: 'image/png'});
      option = studio.updateReferenceUsage(option, 'a2', 'generation_input');
      return option.references;
    })()""")
    assert result == [
        {"asset_id": "a1", "media_type": "image/png", "usage": "analysis_only"},
        {"asset_id": "a2", "media_type": "image/png", "usage": "generation_input"},
    ]

def test_contract_renders_unknown_module_as_publish_blocker_not_silent_skip():
    result = run_contract("studio.editorDescriptor({module_type: 'new_magic', schema_version: '1.0'})")
    assert result == {"supported": False, "blockingCode": "unknown_module_type"}
```

- [ ] **Step 2: Run contract tests and confirm assets are missing**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_frontend_contract.py -v`

Expected: FAIL because `static/logo_prompt_studio_contract.js` does not exist.

- [ ] **Step 3: Implement the pure contract before DOM code**

```javascript
const FREQUENCIES = Object.freeze({occasionally: 0.5, balanced: 1.0, often: 2.0});

function frequencyLabel(weight) {
  if (weight <= 0.5) return '偶尔';
  if (weight >= 2) return '经常';
  return '适中';
}

function editorDescriptor(module) {
  const supported = new Set([
    'identity', 'categories', 'dimension', 'styles', 'references',
    'rules', 'recipes', 'direct_template', 'llm_template'
  ]);
  return supported.has(module.module_type)
    ? {supported: true, renderer: module.module_type}
    : {supported: false, blockingCode: 'unknown_module_type'};
}
```

Implement immutable object transformations for create/edit/copy/enable/reference usage and PATCH payload generation. IDs are generated from a sanitized label plus random suffix in the UI and remain editable only until first save. Contract functions reject empty Chinese name/description, invalid prompt fragment, duplicate option ID, unsupported usage, and missing expected version before network calls.

- [ ] **Step 4: Build the compact designer-first HTML/CSS shell**

The first viewport contains a narrow top bar with theme selector, production/draft status, save state, history, compare, and publish command; a left dimension list; a central option list/editor; and a right preview/reference panel on wide screens. On mobile, dimension list becomes a horizontal selector and the editor/preview stack vertically. Use existing CSS variables, 8px-or-less radii, Lucide icons already available to the app for icon buttons, tooltips for unfamiliar icons, stable toolbar/button dimensions, no nested cards, no developer guidance text in the working surface, and no raw IDs/JSON unless “高级详情” is open.

- [ ] **Step 5: Implement catalog, draft, autosave, and option editing DOM flow**

```javascript
const studioState = {
  catalog: null, theme: null, draft: null, selectedModuleKey: null,
  saveStatus: 'idle', validation: null, advancedOpen: false
};

async function saveSelectedModule() {
  const patch = LogoPromptStudioContract.buildModulePatch(
    studioState.draft.draft_id, studioState.selectedModuleKey,
    studioState.draft.version, currentEditedModule());
  const updated = await api.patchModule(patch);
  studioState.draft = updated;
  renderSaveStatus('saved');
}
```

Load catalog, active theme, or current draft; create a draft only on the first write. Debounce autosave, but flush before theme navigation, validation, test, or publish. On `draft_version_conflict`, keep local edits visible and offer reload/merge rather than resubmitting silently. New option flow asks only Chinese name, visual description, optional references, and frequency; “生成英文描述” calls the analyzer fragment endpoint, and raw English becomes editable under advanced details. Fixed-option compile test shows the actual image prompt and selected direction summary without exposing model/provider controls.

- [ ] **Step 6: Run JS syntax and contract checks**

Run: `node --check static/logo_prompt_studio_contract.js && node --check static/logo_prompt_studio.js`

Expected: both exit 0.

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_frontend_contract.py tests/test_logo_prompt_studio_api.py -v`

Expected: PASS.

- [ ] **Step 7: Perform browser behavior checks at desktop and mobile sizes**

Start the existing Flask development server on an unused local port, open `/logo-prompt-studio`, and verify with the in-app browser at 1440x900 and 390x844: theme switching changes dimensions; a new option can be created/copied/disabled; reference usage changes independently; autosave status does not shift the toolbar; advanced details stay closed by default; the longest Chinese labels wrap without overlap. Capture one screenshot per viewport for review, and check browser console for zero uncaught errors.

- [ ] **Step 8: Commit the base designer workspace**

```bash
git add templates/logo_prompt_studio.html static/logo_prompt_studio_contract.js static/logo_prompt_studio.js static/logo_prompt_studio.css tests/test_logo_prompt_frontend_contract.py web/logo_prompt_studio.py
git commit -m "feat: add schema driven logo option editor"
```

### Task 15: Add Multidimensional Analysis, Recipes, History, Restore, and A/B UI

**Files:**
- Modify: `templates/logo_prompt_studio.html`
- Modify: `static/logo_prompt_studio_contract.js`
- Modify: `static/logo_prompt_studio.js`
- Modify: `static/logo_prompt_studio.css`
- Modify: `tests/test_logo_prompt_frontend_contract.py`
- Modify: `tests/test_logo_prompt_studio_api.py`

**Interfaces:**
- Consumes: analyzer/comparison/job/history/diff/restore/publish APIs from Task 13.
- Produces: `analysisDecisionPayload(result, decisions)`, `recipeModuleFromAnalysis(result, bindings, metadata)`, `comparisonPayload(left, right, inputs, policy)`, `restorePayload(theme, sourceRevisionId, moduleKeys)`, `publishPayload(draft, validationToken, publisherName, changeNote, evidenceIds)`; tabs/views for 分析 Logo、版本与对比。

- [ ] **Step 1: Add failing contract tests for analysis decisions and partial restore**

```python
def test_analysis_decisions_can_mix_existing_new_ignore_and_recipe_bindings():
    result = run_contract("""studio.analysisDecisionPayload(fixtures.analysis(), {
      letter_style: {action: 'use_existing', option_id: 'bubble', binding: 'hard'},
      outline_system: {action: 'create_new', option_id: 'double-white', binding: 'preferred'},
      decoration: {action: 'ignore', binding: 'free'}
    })""")
    assert result["module_updates"][0]["module_key"] == "dimension/outline_system"
    assert result["recipe"]["bindings"] == {
        "letter_style": {"option_id": "bubble", "mode": "hard"},
        "outline_system": {"option_id": "double-white", "mode": "preferred"},
    }
    assert "decoration" not in result["recipe"]["bindings"]

def test_restore_payload_distinguishes_whole_theme_module_and_dimension():
    result = run_contract("""({
      all: studio.restorePayload('word', 'word-r1', null),
      rules: studio.restorePayload('word', 'word-r1', ['rules']),
      dimension: studio.restorePayload('word', 'word-r1', ['dimension/letter_style'])
    })""")
    assert result["all"]["restore_all"] is True
    assert result["rules"]["module_keys"] == ["rules"]
    assert result["dimension"]["module_keys"] == ["dimension/letter_style"]

def test_comparison_requires_explicit_policy_when_fixed_option_is_incompatible():
    result = run_contract("studio.comparisonCompatibility(fixtures.leftRevision(), fixtures.rightRevision(), {letter_style: 'new-only'})")
    assert result == {"compatible": False, "missing": {"right": ["letter_style:new-only"]},
                      "requiresPolicyChoice": True}
```

- [ ] **Step 2: Run focused contract tests and confirm advanced functions are missing**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_frontend_contract.py -k "analysis or restore or comparison" -v`

Expected: FAIL because the advanced contract functions are not exported.

- [ ] **Step 3: Implement the analysis review flow**

Upload one Logo, show the suggested theme for explicit confirmation, then poll the analysis job. Render one compact row per applicable dimension: Chinese observation, existing-option match and similarity, confidence, visible evidence, and one choice among “沿用已有 / 新建设计方向 / 忽略”. Low confidence or suspected duplicate rows start unresolved and block apply. A recipe drawer lets the designer name the combination and choose hard/preferred/free per dimension. Applying results sends dimension module patches first with current optimistic versions, then one recipes module patch; a partial server failure leaves unapplied decisions selected for retry.

- [ ] **Step 4: Implement history, diff, restore, comparison, and publish flow**

History is a scannable revision list showing publisher, note, validation, evidence, parent, and changed module labels. Selecting two entries shows module-level diff; dimension option additions/edits/disables use design labels, with raw values only under advanced details. “恢复整个主题”, “恢复此模块”, and dimension restore all show a confirmation summary and create a new draft; no button mutates active history. Comparison uses common app inputs and seed, allows 1..4 outputs per side, requires fixed-common versus per-version-default policy, polls side progress independently, keeps successful images on partial failure, and exposes retry only for the failed side. After viewing outputs, the designer can choose left/right/tie and add a short evaluation note; save through `record_comparison_evaluation` without regenerating either side. Publishing first flushes autosave, validates, displays blocking issues at their module/option, then requires publisher name and change note; include selected comparison/fixed-test evidence IDs.

- [ ] **Step 5: Add API tests for action ordering and conflict presentation data**

```python
def test_publish_endpoint_requires_current_validation_token(client, fake_bridge):
    response = client.post("/api/logo-prompt/drafts/d1/publish", json={
        "publisher_name": "小林", "change_note": "新增果冻字", "validation_token": "stale"})
    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "validation_stale"

def test_restore_dimension_forwards_exact_module_key(client, fake_bridge):
    response = client.post("/api/logo-prompt/restore", json={
        "theme": "word", "source_revision_id": "word-r000001-aaaa",
        "module_keys": ["dimension/letter_style"]})
    assert response.status_code == 201
    assert fake_bridge.last_payload["module_keys"] == ["dimension/letter_style"]
```

- [ ] **Step 6: Run frontend/API checks**

Run: `node --check static/logo_prompt_studio_contract.js && node --check static/logo_prompt_studio.js`

Expected: both exit 0.

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_frontend_contract.py tests/test_logo_prompt_studio_api.py tests/test_logo_prompt_jobs.py -v`

Expected: PASS.

- [ ] **Step 7: Perform end-to-end browser acceptance against a fake bridge**

At 1440x900 and 390x844 verify: one Logo produces rows for all selected-theme dimensions; existing/new/ignore decisions can coexist; recipe hard/preferred/free choices persist; a historical dimension restore creates a draft; production-versus-draft comparison keeps a successful side when the other fails and retries only the failure; publish conflict stays understandable and preserves edits. Confirm reference thumbnails reflect “仅分析” versus “参与生图”, all dialogs trap/focus correctly, text does not overlap, and no raw filesystem path or provider selector is visible. Save reviewed screenshots outside the repository test fixtures unless the project explicitly adopts visual snapshots.

- [ ] **Step 8: Commit complete designer workflow**

```bash
git add templates/logo_prompt_studio.html static/logo_prompt_studio_contract.js static/logo_prompt_studio.js static/logo_prompt_studio.css tests/test_logo_prompt_frontend_contract.py tests/test_logo_prompt_studio_api.py
git commit -m "feat: add logo analysis history and comparison ui"
```

### Task 16: Migrate Data, Cut Over Production Behind Flags, and Verify End to End

**Files:**
- Modify: `../chatgpt-image/logo_prompt_studio/repository.py`
- Modify: `../chatgpt-image/logo_bridge.py`
- Modify: `../chatgpt-image/tests/test_logo_prompt_repository.py`
- Modify: `../chatgpt-image/tests/test_logo_bridge.py`
- Modify: `../chatgpt-image/docs/architecture.md`
- Modify: `../chatgpt-image/docs/code-map.md`
- Modify: `../chatgpt-image/docs/logo-workflow-guide.md`
- Modify: `../chatgpt-image/docs/theme-setup-guide.md`
- Modify: `core/logo_jobs.py`
- Modify: `tests/test_logo_jobs.py`
- Modify: `docs/程序执行流程.md`

**Interfaces:**
- Consumes: explicit r1 export, `LOGO_UNIFIED_COMPILER_SHADOW`, `LOGO_UNIFIED_COMPILER_ENABLED`, active revisions, production bridge metadata.
- Produces: `ActiveSnapshotCache.resolve(theme: str) -> ResolvedSnapshot`; shadow diff records; production archive metadata containing revision/seed/trace/references/provider; documented enable/disable and recovery procedure.

- [ ] **Step 1: Write failing active-read and production metadata tests**

```python
def test_existing_process_uses_last_verified_snapshot_when_active_becomes_unreadable(tmp_path):
    repo = make_repo(tmp_path)
    active = repo.bootstrap("word", make_snapshot())
    cache = ActiveSnapshotCache(repo)
    assert cache.resolve("word").revision_id == active.revision_id
    (tmp_path / "active.json").write_text("broken", encoding="utf-8")
    assert cache.resolve("word").revision_id == active.revision_id
    assert cache.alerts[-1].code == "active_snapshot_unreadable"

def test_new_process_without_safe_snapshot_fails_instead_of_using_python_rules(tmp_path):
    repo = make_repo(tmp_path)
    (tmp_path / "active.json").write_text("broken", encoding="utf-8")
    with pytest.raises(StudioError) as error:
        ActiveSnapshotCache(repo).resolve("word")
    assert error.value.code == "active_snapshot_unavailable"

def test_store_archive_keeps_compiler_provenance(logo_env):
    summary = logo_jobs.run_job("jobtrace", [item_with_revision_metadata()])
    meta = json.loads((config.OUTPUT_DIR / "p1/logo/v1/meta.json").read_text(encoding="utf-8"))
    assert meta["revision_id"] == "word-r000002-abcd1234"
    assert meta["compiler_seed"] == 42
    assert meta["selection_trace"]["option_ids"]["letter_style"] == "bubble"
    assert meta["production_reference_asset_ids"] == ["asset-1"]
```

- [ ] **Step 2: Run focused tests and confirm cache/archive gaps**

Run: `cd ../chatgpt-image && .venv/bin/python -m pytest tests/test_logo_prompt_repository.py tests/test_logo_bridge.py -k "active or metadata" -v`

Expected: FAIL because `ActiveSnapshotCache` and the complete bridge provenance behavior are not implemented.

Run: `.venv/bin/python -m pytest tests/test_logo_jobs.py -k "compiler_provenance" -v`

Expected: FAIL because the archive does not yet assert/copy all compiler provenance fields.

- [ ] **Step 3: Implement verified in-memory snapshot caching and archive pass-through**

```python
class ActiveSnapshotCache:
    def __init__(self, repository: ThemeRepository,
                 alert: Callable[[StudioAlert], None] | None = None) -> None: ...
    def resolve(self, theme: str) -> ResolvedSnapshot: ...
```

Cache only snapshots that have passed manifest/blob/hash/Schema/compiler-smoke verification. On later active read failure, return the cached snapshot and issue a high-priority structured alert. A fresh process with no verified snapshot raises explicitly. In StoreImagesGenerator archiving, copy the allowlisted provenance keys from bridge result metadata into `meta.json`; keep existing fields and reject no image solely because an optional new field is absent while the production flag is off.

- [ ] **Step 4: Generate initial revisions in the configured data directory**

Run first in check mode:

`cd ../chatgpt-image && .venv/bin/python scripts/export_logo_prompt_themes.py --data-dir "${LOGO_PROMPT_STUDIO_DATA_DIR:-output/logo_prompt_studio}" --check`

Expected: four valid themes and a source hash report.

After reviewing the report, run:

`cd ../chatgpt-image && .venv/bin/python scripts/export_logo_prompt_themes.py --data-dir "${LOGO_PROMPT_STUDIO_DATA_DIR:-output/logo_prompt_studio}" --write`

Expected: four immutable r1 revisions and `active.json` entries for `cartoon`, `beauty`, `fruit`, and `word`; no `flat_social` active entry; a second `--write` is idempotent.

- [ ] **Step 5: Run shadow comparison before enabling production compilation**

Set `LOGO_UNIFIED_COMPILER_SHADOW=true` and `LOGO_UNIFIED_COMPILER_ENABLED=false` in the deployment environment. Run representative fixed inputs for every theme in direct and llm modes with explicit seeds, then inspect shadow records for category, branch, selected options, hard constraints, app-name/description switches, prompt delta, and production references. Record the reviewed comparison IDs in the rollout note; do not require pixel equality.

- [ ] **Step 6: Run all focused automated verification in each repository**

Run in `chatgpt-image`:

```bash
.venv/bin/python -m pytest \
  tests/test_logo_prompt_schema.py \
  tests/test_logo_prompt_storage.py \
  tests/test_logo_prompt_repository.py \
  tests/test_logo_prompt_legacy_export.py \
  tests/test_logo_prompt_selector.py \
  tests/test_logo_prompt_compiler.py \
  tests/test_logo_compiler_integration.py \
  tests/test_logo_prompt_analyzer.py \
  tests/test_logo_prompt_providers.py \
  tests/test_gemini_vision.py \
  tests/test_logo_prompt_comparison.py \
  tests/test_logo_prompt_bridge.py \
  tests/test_logo_bridge.py \
  tests/test_cartoon_prompt_constraints.py \
  tests/test_base_prompt.py -v
```

Expected: PASS. This is a focused Logo suite, not the repository-wide suite.

Run in StoreImagesGenerator:

```bash
.venv/bin/python -m pytest \
  tests/test_logo_prompt_runtime.py \
  tests/test_logo_prompt_bridge_client.py \
  tests/test_logo_prompt_jobs.py \
  tests/test_logo_prompt_studio_api.py \
  tests/test_logo_prompt_frontend_contract.py \
  tests/test_logo_runtime.py \
  tests/test_logo_jobs.py \
  tests/test_logo_api.py -v
node --check static/logo_prompt_studio_contract.js
node --check static/logo_prompt_studio.js
```

Expected: PASS and both Node checks exit 0.

- [ ] **Step 7: Run controlled real-image smoke tests and enable production flag**

With deployment credentials available, generate one controlled Logo per production theme using the active revision and record revision ID, seed, trace, Provider, Prompt, reference usages, and output. For a draft containing one `generation_input` reference, verify the configured image-input Provider receives it; in an environment without such a Provider, verify validation blocks publish. After design review accepts representative shadow comparisons, set `LOGO_UNIFIED_COMPILER_ENABLED=true`. Keep the emergency flag available to stop using the new Compiler, but never auto-fallback to hidden Python rules after an active-read or compile error.

- [ ] **Step 8: Update operational docs and code map**

Document: data layout and backup scope; explicit r1 export; read/write/Compiler flags; publisher and evidence requirements; active pointer conflict recovery; last-verified in-memory behavior; whole/dimension restore creating a new revision; reference Provider requirements; bridge actions/events/errors; production metadata; controlled smoke procedure. Refresh all changed line references in `docs/code-map.md` and StoreImagesGenerator's `docs/程序执行流程.md`.

- [ ] **Step 9: Commit each repository separately**

```bash
cd ../chatgpt-image
git add logo_prompt_studio/repository.py logo_bridge.py tests/test_logo_prompt_repository.py tests/test_logo_bridge.py docs/architecture.md docs/code-map.md docs/logo-workflow-guide.md docs/theme-setup-guide.md
git diff --cached --check
git commit -m "feat: complete logo prompt studio rollout"
```

```bash
cd ../StoreImagesGenerator
git add core/logo_jobs.py tests/test_logo_jobs.py docs/程序执行流程.md
git diff --cached --check
git commit -m "feat: archive logo compiler provenance"
```

## Final Acceptance Matrix

| Spec requirement | Implemented and proved by |
|---|---|
| 设计人员新增/编辑/复制/停用维度候选 | Tasks 1, 13, 14 contract/API/browser checks |
| 中文描述与参考图生成英文片段 | Tasks 9, 13, 14 analyzer and UI checks |
| 单 Logo 多维分析及已有项匹配 | Tasks 9, 12, 15 analyzer/job/browser checks |
| 分拆加入维度池或保存 hard/preferred/free recipe | Tasks 5, 9, 15 selector/contract checks |
| 每张参考图独立 analysis_only/generation_input | Tasks 2, 6, 9, 14 storage/compiler/UI checks |
| production reference 不被静默丢弃 | Tasks 7, 9, 16 Provider validation and real smoke |
| 不可变历史、整体回滚、模块/维度恢复 | Tasks 3, 8, 13, 15 repository/API/UI checks |
| revision/draft A/B、固定 seed、部分失败重试 | Tasks 10, 12, 15 comparison/job/UI checks |
| 发布校验、并发冲突、publisher/note/evidence | Tasks 3, 8, 13, 15 repository/bridge/API checks |
| CLI、programmatic、调试页共享 Compiler | Tasks 6, 7 integration fixtures and parity test |
| 运行中任务固定 revision 并可追溯 | Tasks 7, 16 bridge/archive metadata checks |
| Schema-driven 扩展与未知模块阻断 | Tasks 1, 4, 14 Schema/export/frontend contracts |
| Active 不可读时的明确安全行为 | Task 16 cache tests |
| 首期权限和 actor 扩展入口 | Tasks 8, 11, 13 bridge/runtime/API checks |
