# Plan Runner Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a standalone Python orchestrator (`scripts/plan_runner.py`) that runs a queue of human-authored plan files through Claude Code headless, one after another, with Feishu notifications and automatic recovery (retry, resume, context carry-over).

**Architecture:** A single, well-sectioned module `scripts/plan_runner.py` exposing pure functions (parse / lint / judge / state / notify) plus a `main()` CLI with `run` / `lint` / `status` subcommands. Plans live as `plans/NN-slug.md` (frontmatter + 3 body sections); state lives in `plans/.state.json`. Each plan body is piped to `claude -p` via stdin (headless, `--permission-mode bypassPermissions`), stdout is logged and scanned for a `===PLAN_DONE===` marker. The orchestration layer has zero coupling to the project's image-generation code.

**Tech Stack:** Python 3 (project `.venv`), stdlib (`subprocess`, `json`, `urllib`/`requests`, `argparse`, `dataclasses`, `re`), `pytest` for tests. Depends on the local `claude` CLI.

## Global Constraints

- Reuse the project `.venv`; run everything as `.venv/bin/python -m pytest ...` from the repo root (per project memory `pytest-invocation`).
- No new runtime dependencies. Feishu push uses stdlib `urllib.request` (NOT `requests`) to keep the orchestrator dependency-free.
- Done/Fail markers are exact literals: `===PLAN_DONE===` and `===PLAN_FAILED===` (own line).
- Success = claude exit code `0` AND stdout contains `===PLAN_DONE===`. Anything else = failure.
- Plan filenames: `plans/NN-slug.md`, `NN` is a two-digit zero-padded sequence. Files whose name starts with `_` (e.g. `_TEMPLATE.md`, `_RULES.md`) are NOT plans.
- Frontmatter required fields: `id`, `title`, `depends_on` (list, may be `[]`). Optional: `max_retries` (int).
- Body required section headings (exact): `## 背景 / 目标`, `## 具体改动点`, `## 验收标准`, `## 执行摘要`.
- Default `max_retries = 3`; retry backoff sequence (seconds): `5, 30, 120` (clamp to last value if attempts exceed).
- On retry exhaustion: mark plan `failed`, STOP the whole pipeline, send Feishu alert. Do not skip to later plans.
- State is written to disk after every transition (crash-safe resume). On startup, any `running` plan is reset to `pending`.
- Feishu send failure is non-fatal: log and continue.
- `FEISHU_WEBHOOK_URL` is read from environment (loaded from `.env`); never hard-coded, never committed.
- `plans/.state.json` and `plans/logs/` are git-ignored.

---

### Task 1: Scaffold package + plan parsing

**Files:**
- Create: `scripts/__init__.py` (empty — makes `scripts` importable in tests)
- Create: `scripts/plan_runner.py`
- Test: `tests/test_plan_runner.py`

**Interfaces:**
- Consumes: nothing (first task).
- Produces:
  - Constants: `DONE_MARKER="===PLAN_DONE==="`, `FAIL_MARKER="===PLAN_FAILED==="`, `DEFAULT_MAX_RETRIES=3`, `BACKOFF_SECONDS=[5,30,120]`, `REQUIRED_SECTIONS=["## 背景 / 目标","## 具体改动点","## 验收标准","## 执行摘要"]`
  - `@dataclass Plan` with fields: `seq:str, slug:str, path:str, plan_id:str, title:str, depends_on:list[str], max_retries:int, body:str`
  - `parse_plan(path:str) -> Plan`
  - `discover_plans(plans_dir:str) -> list[Plan]` (sorted by `seq`, excludes files starting with `_`)

- [ ] **Step 1: Write the failing test**

```python
# tests/test_plan_runner.py
import textwrap
from scripts.plan_runner import parse_plan, discover_plans, Plan

PLAN_TEXT = textwrap.dedent("""\
    ---
    id: 01-scaffold
    title: 搭建骨架
    depends_on: []
    max_retries: 2
    ---

    ## 背景 / 目标
    建立基础。

    ## 具体改动点
    - 新增 a.py

    ## 验收标准
    - pytest 全绿

    ## 执行摘要
    """)

def test_parse_plan_reads_frontmatter_and_body(tmp_path):
    f = tmp_path / "01-scaffold.md"
    f.write_text(PLAN_TEXT, encoding="utf-8")
    p = parse_plan(str(f))
    assert p.seq == "01"
    assert p.slug == "scaffold"
    assert p.plan_id == "01-scaffold"
    assert p.title == "搭建骨架"
    assert p.depends_on == []
    assert p.max_retries == 2
    assert "## 验收标准" in p.body

def test_discover_plans_sorts_and_skips_underscore(tmp_path):
    (tmp_path / "02-b.md").write_text(PLAN_TEXT.replace("01-scaffold", "02-b"), encoding="utf-8")
    (tmp_path / "01-a.md").write_text(PLAN_TEXT.replace("01-scaffold", "01-a"), encoding="utf-8")
    (tmp_path / "_TEMPLATE.md").write_text("ignore me", encoding="utf-8")
    plans = discover_plans(str(tmp_path))
    assert [p.seq for p in plans] == ["01", "02"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'scripts'` or `ImportError`.

- [ ] **Step 3: Write minimal implementation**

Create empty `scripts/__init__.py`. Then `scripts/plan_runner.py`:

```python
"""Plan Runner: orchestrate human-authored plans through Claude Code headless."""
import os
import re
from dataclasses import dataclass

DONE_MARKER = "===PLAN_DONE==="
FAIL_MARKER = "===PLAN_FAILED==="
DEFAULT_MAX_RETRIES = 3
BACKOFF_SECONDS = [5, 30, 120]
REQUIRED_SECTIONS = ["## 背景 / 目标", "## 具体改动点", "## 验收标准", "## 执行摘要"]
_FNAME_RE = re.compile(r"^(\d{2})-(.+)\.md$")


@dataclass
class Plan:
    seq: str
    slug: str
    path: str
    plan_id: str
    title: str
    depends_on: list
    max_retries: int
    body: str
```

- [ ] **Step 4: Add the parsing functions to `scripts/plan_runner.py`**

```python
def _split_frontmatter(text):
    """Return (frontmatter_str, body_str). Frontmatter is between leading '---' lines."""
    if not text.startswith("---"):
        return "", text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return "", text
    return parts[1], parts[2].lstrip("\n")


def _parse_frontmatter(fm):
    """Minimal YAML-subset parser: 'key: value' and 'key: [a, b]'."""
    data = {}
    for line in fm.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, _, val = line.partition(":")
        key, val = key.strip(), val.strip()
        if val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            data[key] = [x.strip() for x in inner.split(",") if x.strip()] if inner else []
        else:
            data[key] = val
    return data


def parse_plan(path):
    text = open(path, encoding="utf-8").read()
    fm_str, body = _split_frontmatter(text)
    fm = _parse_frontmatter(fm_str)
    fname = os.path.basename(path)
    m = _FNAME_RE.match(fname)
    seq, slug = (m.group(1), m.group(2)) if m else ("", fname)
    return Plan(
        seq=seq,
        slug=slug,
        path=path,
        plan_id=fm.get("id", ""),
        title=fm.get("title", ""),
        depends_on=fm.get("depends_on", []),
        max_retries=int(fm["max_retries"]) if "max_retries" in fm else DEFAULT_MAX_RETRIES,
        body=body,
    )


def discover_plans(plans_dir):
    out = []
    for name in os.listdir(plans_dir):
        if name.startswith("_") or not name.endswith(".md"):
            continue
        out.append(parse_plan(os.path.join(plans_dir, name)))
    return sorted(out, key=lambda p: p.seq)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -v`
Expected: PASS (2 passed).

- [ ] **Step 6: Commit**

```bash
git add scripts/__init__.py scripts/plan_runner.py tests/test_plan_runner.py
git commit -m "feat(plan-runner): plan file parsing + discovery"
```

### Task 2: Lint validation

**Files:**
- Modify: `scripts/plan_runner.py`
- Test: `tests/test_plan_runner.py`

**Interfaces:**
- Consumes: `Plan`, `discover_plans`, `REQUIRED_SECTIONS` from Task 1.
- Produces:
  - `lint_plans(plans:list[Plan]) -> list[str]` — returns a list of human-readable error strings (empty list = all valid). Checks: `id`/`title` non-empty; `depends_on` is a list; all 4 `REQUIRED_SECTIONS` headings present in body; every `depends_on` entry matches some plan's `plan_id`.

- [ ] **Step 1: Write the failing test**

```python
from scripts.plan_runner import lint_plans, Plan

def _mk(plan_id="01-a", title="t", depends_on=None, body=None, seq="01"):
    body = body if body is not None else "\n".join(
        ["## 背景 / 目标", "x", "## 具体改动点", "x", "## 验收标准", "x", "## 执行摘要"])
    return Plan(seq=seq, slug="a", path=f"/tmp/{plan_id}.md", plan_id=plan_id,
                title=title, depends_on=depends_on or [], max_retries=3, body=body)

def test_lint_passes_for_valid_plans():
    assert lint_plans([_mk()]) == []

def test_lint_flags_missing_section():
    bad = _mk(body="## 背景 / 目标\nx\n## 具体改动点\nx\n## 执行摘要")  # 缺验收标准
    errs = lint_plans([bad])
    assert any("验收标准" in e for e in errs)

def test_lint_flags_missing_title():
    errs = lint_plans([_mk(title="")])
    assert any("title" in e for e in errs)

def test_lint_flags_unknown_dependency():
    errs = lint_plans([_mk(plan_id="02-b", seq="02", depends_on=["99-nope"])])
    assert any("99-nope" in e for e in errs)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -k lint -v`
Expected: FAIL — `ImportError: cannot import name 'lint_plans'`.

- [ ] **Step 3: Write minimal implementation**

Add to `scripts/plan_runner.py`:

```python
def lint_plans(plans):
    errors = []
    known_ids = {p.plan_id for p in plans}
    for p in plans:
        where = os.path.basename(p.path)
        if not p.plan_id:
            errors.append(f"{where}: frontmatter 缺少 id")
        if not p.title:
            errors.append(f"{where}: frontmatter 缺少 title")
        if not isinstance(p.depends_on, list):
            errors.append(f"{where}: depends_on 必须是列表")
        for section in REQUIRED_SECTIONS:
            if section not in p.body:
                errors.append(f"{where}: 正文缺少必需段落 '{section}'")
        for dep in (p.depends_on if isinstance(p.depends_on, list) else []):
            if dep not in known_ids:
                errors.append(f"{where}: depends_on 指向不存在的 plan '{dep}'")
    return errors
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -k lint -v`
Expected: PASS (4 passed).

- [ ] **Step 5: Commit**

```bash
git add scripts/plan_runner.py tests/test_plan_runner.py
git commit -m "feat(plan-runner): structural lint validation"
```

### Task 3: Success/failure judging

**Files:**
- Modify: `scripts/plan_runner.py`
- Test: `tests/test_plan_runner.py`

**Interfaces:**
- Consumes: `DONE_MARKER`, `FAIL_MARKER` from Task 1.
- Produces:
  - `judge_result(exit_code:int, stdout:str) -> tuple[bool, str]` — returns `(success, reason)`. Success iff `exit_code == 0` AND `DONE_MARKER` present in stdout. Reason is a short human string for logging/notifications.
  - `extract_summary(stdout:str) -> str` — returns the text of the claude output to write back into the plan's 执行摘要 (everything up to and including the line before the marker; if no marker, returns the whole stdout trimmed).

- [ ] **Step 1: Write the failing test**

```python
from scripts.plan_runner import judge_result, extract_summary, DONE_MARKER, FAIL_MARKER

def test_judge_success_requires_exit0_and_marker():
    ok, _ = judge_result(0, f"did the work\n{DONE_MARKER}\n")
    assert ok is True

def test_judge_fail_on_nonzero_exit_even_with_marker():
    ok, reason = judge_result(1, f"{DONE_MARKER}")
    assert ok is False and "退出码" in reason

def test_judge_fail_when_marker_missing():
    ok, reason = judge_result(0, "did some work but forgot the marker")
    assert ok is False and "完成标记" in reason

def test_judge_fail_when_fail_marker_present():
    ok, reason = judge_result(0, f"could not finish\n{FAIL_MARKER}\n")
    assert ok is False

def test_extract_summary_strips_marker_line():
    s = extract_summary(f"line a\nline b\n{DONE_MARKER}\n")
    assert "line a" in s and DONE_MARKER not in s
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -k "judge or summary" -v`
Expected: FAIL — `ImportError: cannot import name 'judge_result'`.

- [ ] **Step 3: Write minimal implementation**

Add to `scripts/plan_runner.py`:

```python
def judge_result(exit_code, stdout):
    if exit_code != 0:
        return False, f"claude 退出码非 0（{exit_code}）"
    if DONE_MARKER not in stdout:
        return False, "未检测到完成标记 ===PLAN_DONE==="
    return True, "成功"


def extract_summary(stdout):
    lines = stdout.splitlines()
    kept = []
    for line in lines:
        if line.strip() in (DONE_MARKER, FAIL_MARKER):
            break
        kept.append(line)
    return "\n".join(kept).strip()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -k "judge or summary" -v`
Expected: PASS (5 passed).

- [ ] **Step 5: Commit**

```bash
git add scripts/plan_runner.py tests/test_plan_runner.py
git commit -m "feat(plan-runner): dual-criteria success/failure judging"
```

### Task 4: State machine (load / save / resume / select)

**Files:**
- Modify: `scripts/plan_runner.py`
- Test: `tests/test_plan_runner.py`

**Interfaces:**
- Consumes: `Plan` from Task 1.
- Produces:
  - `load_state(state_path:str) -> dict` — returns `{}` if file missing; else parsed JSON.
  - `save_state(state_path:str, state:dict) -> None` — writes JSON (utf-8, `ensure_ascii=False`, indented).
  - `init_state(plans:list[Plan], state:dict) -> dict` — ensures every plan id has an entry `{"status":"pending","attempts":0,"started_at":None,"finished_at":None,"last_log":None,"last_error":None}`; resets any `running` entry to `pending` (crash recovery); leaves `done`/`failed`/`pending` as-is.
  - `select_next(plans:list[Plan], state:dict) -> Plan|None` — first plan (by seq order) whose status is `pending` or `failed` AND all `depends_on` are `done`. Returns `None` if nothing runnable.

- [ ] **Step 1: Write the failing test**

```python
import json
from scripts.plan_runner import load_state, save_state, init_state, select_next, Plan

def _p(plan_id, seq, deps=None):
    return Plan(seq=seq, slug="s", path=f"/tmp/{plan_id}.md", plan_id=plan_id,
                title="t", depends_on=deps or [], max_retries=3, body="")

def test_save_then_load_roundtrip(tmp_path):
    sp = str(tmp_path / ".state.json")
    save_state(sp, {"01-a": {"status": "done"}})
    assert load_state(sp)["01-a"]["status"] == "done"

def test_load_missing_returns_empty(tmp_path):
    assert load_state(str(tmp_path / "nope.json")) == {}

def test_init_resets_running_to_pending():
    state = {"01-a": {"status": "running", "attempts": 1}}
    out = init_state([_p("01-a", "01")], state)
    assert out["01-a"]["status"] == "pending"

def test_init_adds_missing_entries():
    out = init_state([_p("01-a", "01")], {})
    assert out["01-a"]["status"] == "pending" and out["01-a"]["attempts"] == 0

def test_select_next_respects_dependencies():
    plans = [_p("01-a", "01"), _p("02-b", "02", deps=["01-a"])]
    state = init_state(plans, {})
    # 01 done -> next is 02
    state["01-a"]["status"] = "done"
    assert select_next(plans, state).plan_id == "02-b"

def test_select_next_blocks_on_unmet_dependency():
    plans = [_p("01-a", "01"), _p("02-b", "02", deps=["01-a"])]
    state = init_state(plans, {})
    state["01-a"]["status"] = "failed"  # not done -> 02 blocked; 01 itself retryable
    assert select_next(plans, state).plan_id == "01-a"

def test_select_next_none_when_all_done():
    plans = [_p("01-a", "01")]
    state = init_state(plans, {})
    state["01-a"]["status"] = "done"
    assert select_next(plans, state) is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -k "state or select or init or roundtrip" -v`
Expected: FAIL — `ImportError: cannot import name 'load_state'`.

- [ ] **Step 3: Write minimal implementation**

Add to `scripts/plan_runner.py` (add `import json` near the top imports):

```python
def load_state(state_path):
    if not os.path.exists(state_path):
        return {}
    with open(state_path, encoding="utf-8") as fh:
        return json.load(fh)


def save_state(state_path, state):
    os.makedirs(os.path.dirname(state_path) or ".", exist_ok=True)
    with open(state_path, "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=2)


def _blank_entry():
    return {"status": "pending", "attempts": 0, "started_at": None,
            "finished_at": None, "last_log": None, "last_error": None}


def init_state(plans, state):
    state = dict(state)
    for p in plans:
        if p.plan_id not in state:
            state[p.plan_id] = _blank_entry()
        elif state[p.plan_id].get("status") == "running":
            state[p.plan_id]["status"] = "pending"
    return state


def select_next(plans, state):
    for p in sorted(plans, key=lambda x: x.seq):
        st = state.get(p.plan_id, {}).get("status", "pending")
        if st not in ("pending", "failed"):
            continue
        deps_done = all(state.get(d, {}).get("status") == "done" for d in p.depends_on)
        if deps_done:
            return p
    return None
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -k "state or select or init or roundtrip" -v`
Expected: PASS (7 passed).

- [ ] **Step 5: Commit**

```bash
git add scripts/plan_runner.py tests/test_plan_runner.py
git commit -m "feat(plan-runner): state machine with crash-safe resume + dependency-aware selection"
```

### Task 5: Feishu notifier

**Files:**
- Modify: `scripts/plan_runner.py`
- Test: `tests/test_plan_runner.py`

**Interfaces:**
- Consumes: nothing from earlier tasks.
- Produces:
  - `feishu_send(text:str, webhook_url:str|None) -> bool` — POSTs `{"msg_type":"text","content":{"text":text}}` to the webhook using stdlib `urllib.request`. Returns `True` on success, `False` on any failure (never raises). If `webhook_url` is falsy, logs and returns `False`.

- [ ] **Step 1: Write the failing test**

```python
from unittest import mock
from scripts import plan_runner

def test_feishu_send_posts_text():
    captured = {}
    class FakeResp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"code":0}'
    def fake_urlopen(req, timeout=0):
        captured["url"] = req.full_url
        captured["body"] = req.data
        return FakeResp()
    with mock.patch.object(plan_runner.urllib.request, "urlopen", fake_urlopen):
        ok = plan_runner.feishu_send("hello", "https://open.feishu.cn/hook/x")
    assert ok is True
    assert b"hello" in captured["body"]
    assert captured["url"] == "https://open.feishu.cn/hook/x"

def test_feishu_send_no_url_returns_false():
    assert plan_runner.feishu_send("hi", None) is False

def test_feishu_send_swallows_errors():
    def boom(req, timeout=0):
        raise OSError("network down")
    with mock.patch.object(plan_runner.urllib.request, "urlopen", boom):
        assert plan_runner.feishu_send("hi", "https://x") is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -k feishu -v`
Expected: FAIL — `AttributeError: module 'scripts.plan_runner' has no attribute 'urllib'` or `feishu_send`.

- [ ] **Step 3: Write minimal implementation**

Add to imports at top of `scripts/plan_runner.py`:

```python
import json
import urllib.request
```

Add the function:

```python
def feishu_send(text, webhook_url):
    if not webhook_url:
        print("[feishu] 未配置 FEISHU_WEBHOOK_URL，跳过通知")
        return False
    payload = json.dumps({"msg_type": "text", "content": {"text": text}}).encode("utf-8")
    req = urllib.request.Request(
        webhook_url, data=payload, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            resp.read()
        return True
    except Exception as exc:  # 通知是旁路，任何失败都不应中断主流程
        print(f"[feishu] 通知发送失败（已忽略）：{exc}")
        return False
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -k feishu -v`
Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add scripts/plan_runner.py tests/test_plan_runner.py
git commit -m "feat(plan-runner): Feishu webhook notifier (stdlib, fail-safe)"
```

### Task 6: Prompt construction + summary write-back

**Files:**
- Modify: `scripts/plan_runner.py`
- Test: `tests/test_plan_runner.py`

**Interfaces:**
- Consumes: `Plan` (Task 1), `DONE_MARKER`/`FAIL_MARKER` (Task 1).
- Produces:
  - `build_prompt(plan:Plan, done_summaries:list[tuple[str,str]]) -> str` — assembles: optional context block (titles + summaries of already-done plans), the plan body, and the marker contract instruction. `done_summaries` is a list of `(plan_id, summary_text)`.
  - `write_back_summary(plan_path:str, summary:str) -> None` — replaces the content under the `## 执行摘要` heading in the plan file with `summary`.

- [ ] **Step 1: Write the failing test**

```python
from scripts.plan_runner import build_prompt, write_back_summary, parse_plan, Plan, DONE_MARKER

def _plan(body="## 背景 / 目标\nG\n## 具体改动点\nC\n## 验收标准\nA\n## 执行摘要\n"):
    return Plan(seq="02", slug="b", path="/tmp/02-b.md", plan_id="02-b",
                title="第二步", depends_on=["01-a"], max_retries=3, body=body)

def test_build_prompt_includes_body_context_and_contract():
    prompt = build_prompt(_plan(), [("01-a", "已经搭好骨架")])
    assert "第二步" in prompt or "具体改动点" in prompt   # plan body present
    assert "已经搭好骨架" in prompt                        # prior context present
    assert DONE_MARKER in prompt                            # marker contract present

def test_build_prompt_without_context_still_has_contract():
    prompt = build_prompt(_plan(), [])
    assert DONE_MARKER in prompt

def test_write_back_summary_replaces_section(tmp_path):
    f = tmp_path / "02-b.md"
    f.write_text("---\nid: 02-b\ntitle: t\ndepends_on: []\n---\n\n"
                 "## 背景 / 目标\nG\n\n## 执行摘要\n（待回写）\n", encoding="utf-8")
    write_back_summary(str(f), "做完了：新增了 X")
    text = f.read_text(encoding="utf-8")
    assert "做完了：新增了 X" in text
    assert "（待回写）" not in text
    # earlier sections untouched
    assert "## 背景 / 目标" in text
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -k "prompt or write_back" -v`
Expected: FAIL — `ImportError: cannot import name 'build_prompt'`.

- [ ] **Step 3: Write minimal implementation**

Add to `scripts/plan_runner.py`:

```python
_CONTRACT = (
    "\n\n---\n"
    "你正在以无人值守方式执行上面这个 plan。请完整实现 plan 的「具体改动点」，"
    "并严格按「验收标准」自检（运行其中列出的测试 / 命令）。\n"
    "完成后，把你做了什么、改了哪些文件、验收结果，简要写进一段「执行摘要」。\n"
    f"若全部完成且验收通过，在输出的最后单独占一行打印：{DONE_MARKER}\n"
    f"若未能完成或验收不通过，单独占一行打印：{FAIL_MARKER}，并说明原因。\n"
)


def build_prompt(plan, done_summaries):
    parts = []
    if done_summaries:
        parts.append("## 已完成 plan 的执行摘要（上下文）")
        for pid, summary in done_summaries:
            parts.append(f"### {pid}\n{summary}")
        parts.append("---")
    parts.append(plan.body)
    parts.append(_CONTRACT)
    return "\n".join(parts)


def write_back_summary(plan_path, summary):
    text = open(plan_path, encoding="utf-8").read()
    heading = "## 执行摘要"
    idx = text.find(heading)
    if idx == -1:
        text = text.rstrip() + f"\n\n{heading}\n{summary}\n"
    else:
        text = text[: idx + len(heading)] + "\n" + summary + "\n"
    with open(plan_path, "w", encoding="utf-8") as fh:
        fh.write(text)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -k "prompt or write_back" -v`
Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add scripts/plan_runner.py tests/test_plan_runner.py
git commit -m "feat(plan-runner): prompt assembly with context + marker contract, summary write-back"
```

### Task 7: Claude headless invocation + logging

**Files:**
- Modify: `scripts/plan_runner.py`
- Test: `tests/test_plan_runner.py`

**Interfaces:**
- Consumes: nothing from earlier tasks (pure subprocess wrapper).
- Produces:
  - `run_claude(prompt:str, log_path:str, claude_bin:str="claude") -> tuple[int,str]` — runs `claude -p --permission-mode bypassPermissions` with `prompt` fed via stdin, captures combined stdout, writes it to `log_path`, returns `(exit_code, stdout)`. Uses `subprocess.run` with `input=prompt`.

- [ ] **Step 1: Write the failing test**

```python
from unittest import mock
from scripts import plan_runner

def test_run_claude_pipes_prompt_and_logs(tmp_path):
    log = tmp_path / "x.log"
    fake = mock.Mock(returncode=0, stdout="all good\n===PLAN_DONE===\n")
    with mock.patch.object(plan_runner.subprocess, "run", return_value=fake) as m:
        code, out = plan_runner.run_claude("do it", str(log), claude_bin="claude")
    assert code == 0
    assert "all good" in out
    # prompt was passed via stdin (input=), not argv
    _, kwargs = m.call_args
    assert kwargs.get("input") == "do it"
    # argv requested headless + bypass permissions
    argv = m.call_args[0][0]
    assert "-p" in argv and "bypassPermissions" in argv
    # log file written
    assert "all good" in log.read_text(encoding="utf-8")

def test_run_claude_returns_nonzero(tmp_path):
    fake = mock.Mock(returncode=2, stdout="boom")
    with mock.patch.object(plan_runner.subprocess, "run", return_value=fake):
        code, out = plan_runner.run_claude("x", str(tmp_path / "l.log"))
    assert code == 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -k run_claude -v`
Expected: FAIL — `AttributeError`/`ImportError` for `run_claude` / `subprocess`.

- [ ] **Step 3: Write minimal implementation**

Add `import subprocess` to the top imports, then add:

```python
def run_claude(prompt, log_path, claude_bin="claude"):
    os.makedirs(os.path.dirname(log_path) or ".", exist_ok=True)
    argv = [claude_bin, "-p", "--permission-mode", "bypassPermissions"]
    proc = subprocess.run(
        argv,
        input=prompt,
        capture_output=True,
        text=True,
    )
    stdout = (proc.stdout or "") + (("\n[stderr]\n" + proc.stderr) if proc.stderr else "")
    with open(log_path, "w", encoding="utf-8") as fh:
        fh.write(stdout)
    return proc.returncode, stdout
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -k run_claude -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add scripts/plan_runner.py tests/test_plan_runner.py
git commit -m "feat(plan-runner): headless claude invocation via stdin + full logging"
```

### Task 8: Orchestration run loop (retry / backoff / notify / resume)

**Files:**
- Modify: `scripts/plan_runner.py`
- Test: `tests/test_plan_runner.py`

**Interfaces:**
- Consumes: everything above — `discover_plans`, `lint_plans`, `load_state`/`save_state`/`init_state`/`select_next`, `build_prompt`, `run_claude`, `judge_result`, `extract_summary`, `write_back_summary`, `feishu_send`, `BACKOFF_SECONDS`.
- Produces:
  - `backoff_delay(attempt:int) -> int` — `BACKOFF_SECONDS[min(attempt, len-1)]`.
  - `run_pipeline(plans_dir, *, webhook_url=None, claude_bin="claude", runner=run_claude, sleeper=time.sleep, notifier=feishu_send) -> int` — the full loop. Returns `0` if all done, `1` if a plan exhausted retries (pipeline stopped). Dependency-injected `runner`/`sleeper`/`notifier` make it unit-testable without real claude or real sleeps.

  Loop behavior (per Global Constraints):
  1. discover + lint; lint errors → print + return `2`.
  2. load + init state (resets `running`→`pending`), save.
  3. loop: `select_next`; if `None` → all done, notify 🎉, return `0`.
  4. mark `running`, set `started_at`, save. Notify ▶️ with `[Plan seq/total]`.
  5. build prompt from plan + done-summaries; `runner(prompt, log_path)`.
  6. `judge_result`; on success: write_back_summary, mark `done`, set `finished_at`, save, notify ✅, continue loop.
  7. on failure: increment `attempts`, record `last_error`/`last_log`, save. If `attempts <= max_retries`: notify (retrying), `sleeper(backoff_delay(attempts-1))`, continue (same plan re-selected). Else: mark `failed`, save, notify ❌ (pipeline paused), return `1`.

- [ ] **Step 1: Write the failing test**

```python
import time as _time
from scripts import plan_runner
from scripts.plan_runner import backoff_delay

def test_backoff_delay_clamps():
    assert backoff_delay(0) == 5
    assert backoff_delay(1) == 30
    assert backoff_delay(2) == 120
    assert backoff_delay(9) == 120

def _write_plan(d, seq, pid, deps="[]"):
    body = ("## 背景 / 目标\nG\n\n## 具体改动点\nC\n\n"
            "## 验收标准\nA\n\n## 执行摘要\n")
    (d / f"{seq}-{pid}.md").write_text(
        f"---\nid: {seq}-{pid}\ntitle: T{seq}\ndepends_on: {deps}\n---\n\n{body}",
        encoding="utf-8")

def test_pipeline_runs_all_plans_in_order(tmp_path):
    _write_plan(tmp_path, "01", "a")
    _write_plan(tmp_path, "02", "b", deps='["01-a"]')
    calls = []
    def fake_runner(prompt, log_path, claude_bin="claude"):
        calls.append(log_path)
        return 0, "did it\n===PLAN_DONE===\n"
    notes = []
    rc = plan_runner.run_pipeline(
        str(tmp_path), runner=fake_runner, sleeper=lambda s: None,
        notifier=lambda text, url: notes.append(text))
    assert rc == 0
    assert len(calls) == 2                       # both plans ran
    assert any("🎉" in n for n in notes)         # completion notice sent
    state = plan_runner.load_state(str(tmp_path / ".state.json"))
    assert state["01-a"]["status"] == "done"
    assert state["02-b"]["status"] == "done"

def test_pipeline_retries_then_fails_and_stops(tmp_path):
    _write_plan(tmp_path, "01", "a")
    _write_plan(tmp_path, "02", "b", deps='["01-a"]')
    def always_fail(prompt, log_path, claude_bin="claude"):
        return 1, "nope"
    notes = []
    rc = plan_runner.run_pipeline(
        str(tmp_path), runner=always_fail, sleeper=lambda s: None,
        notifier=lambda text, url: notes.append(text))
    assert rc == 1                               # pipeline stopped on failure
    state = plan_runner.load_state(str(tmp_path / ".state.json"))
    assert state["01-a"]["status"] == "failed"   # 01 failed
    assert state["01-a"]["attempts"] == 4        # 1 initial + 3 retries (max_retries=3)
    assert state["02-b"]["status"] == "pending"  # 02 never ran (pipeline halted)
    assert any("❌" in n for n in notes)

def test_pipeline_resumes_skipping_done(tmp_path):
    _write_plan(tmp_path, "01", "a")
    # pre-seed state: 01 already done
    plan_runner.save_state(str(tmp_path / ".state.json"),
                           {"01-a": {"status": "done", "attempts": 1,
                                     "started_at": None, "finished_at": None,
                                     "last_log": None, "last_error": None}})
    ran = []
    rc = plan_runner.run_pipeline(
        str(tmp_path), runner=lambda *a, **k: ran.append(1) or (0, "===PLAN_DONE==="),
        sleeper=lambda s: None, notifier=lambda text, url: None)
    assert rc == 0
    assert ran == []                             # done plan was skipped, nothing ran
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -k "pipeline or backoff" -v`
Expected: FAIL — `ImportError: cannot import name 'backoff_delay'` / `run_pipeline`.

- [ ] **Step 3: Write minimal implementation — helpers**

Add `import time` and `import datetime` to the top imports. Add:

```python
def backoff_delay(attempt):
    return BACKOFF_SECONDS[min(attempt, len(BACKOFF_SECONDS) - 1)]


def _now_iso():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _done_summaries(plans, state):
    """(plan_id, summary) for plans already done, in seq order. Summary read from file."""
    out = []
    for p in sorted(plans, key=lambda x: x.seq):
        if state.get(p.plan_id, {}).get("status") == "done":
            parsed = parse_plan(p.path)
            idx = parsed.body.find("## 执行摘要")
            summary = parsed.body[idx + len("## 执行摘要"):].strip() if idx != -1 else ""
            out.append((p.plan_id, summary))
    return out
```

- [ ] **Step 4: Write minimal implementation — the loop**

Add to `scripts/plan_runner.py`:

```python
def run_pipeline(plans_dir, *, webhook_url=None, claude_bin="claude",
                 runner=None, sleeper=None, notifier=None):
    runner = runner or run_claude
    sleeper = sleeper or time.sleep
    notifier = notifier or feishu_send
    state_path = os.path.join(plans_dir, ".state.json")
    logs_dir = os.path.join(plans_dir, "logs")

    plans = discover_plans(plans_dir)
    errs = lint_plans(plans)
    if errs:
        print("Plan lint 失败：")
        for e in errs:
            print("  -", e)
        return 2

    total = len(plans)
    state = init_state(plans, load_state(state_path))
    save_state(state_path, state)

    while True:
        plan = select_next(plans, state)
        if plan is None:
            done = sum(1 for p in plans if state[p.plan_id]["status"] == "done")
            if done == total:
                notifier(f"🎉 全部 {total} 个 plan 已完成", webhook_url)
                return 0
            return 0  # nothing runnable but not all done (shouldn't happen w/o failed)

        entry = state[plan.plan_id]
        pos = f"{int(plan.seq)}/{total}"
        entry["status"] = "running"
        entry["started_at"] = _now_iso()
        save_state(state_path, state)
        notifier(f"▶️ [Plan {pos}] {plan.title} 开始执行", webhook_url)
        start_ts = time.time()

        prompt = build_prompt(plan, _done_summaries(plans, state))
        log_path = os.path.join(logs_dir, f"{plan.seq}-{plan.slug}.{int(start_ts)}.log")
        exit_code, stdout = runner(prompt, log_path, claude_bin=claude_bin)
        ok, reason = judge_result(exit_code, stdout)

        if ok:
            write_back_summary(plan.path, extract_summary(stdout))
            entry["status"] = "done"
            entry["finished_at"] = _now_iso()
            entry["last_log"] = log_path
            save_state(state_path, state)
            elapsed = int(time.time() - start_ts)
            notifier(f"✅ [Plan {pos}] {plan.title} 完成，用时 {elapsed}s", webhook_url)
            continue

        entry["attempts"] += 1
        entry["last_log"] = log_path
        entry["last_error"] = reason + "\n" + "\n".join(stdout.splitlines()[-8:])
        save_state(state_path, state)

        if entry["attempts"] <= plan.max_retries:
            delay = backoff_delay(entry["attempts"] - 1)
            notifier(f"⚠️ [Plan {pos}] {plan.title} 第 {entry['attempts']} 次失败："
                     f"{reason}，{delay}s 后重试", webhook_url)
            entry["status"] = "pending"
            save_state(state_path, state)
            sleeper(delay)
            continue

        entry["status"] = "failed"
        save_state(state_path, state)
        notifier(f"❌ [Plan {pos}] {plan.title} 第 {entry['attempts']} 次重试仍失败，"
                 f"流水线已暂停。错误：{reason}　日志：{log_path}", webhook_url)
        return 1
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -k "pipeline or backoff" -v`
Expected: PASS (4 passed).

- [ ] **Step 6: Run the FULL test file to check for regressions**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -v`
Expected: PASS (all tasks 1-8 green).

- [ ] **Step 7: Commit**

```bash
git add scripts/plan_runner.py tests/test_plan_runner.py
git commit -m "feat(plan-runner): orchestration loop with retry/backoff, notify, crash-safe resume"
```

### Task 9: CLI entrypoint (run / lint / status) + .env loading

**Files:**
- Modify: `scripts/plan_runner.py`
- Test: `tests/test_plan_runner.py`

**Interfaces:**
- Consumes: `discover_plans`, `lint_plans`, `load_state`, `run_pipeline` (Tasks 1-8).
- Produces:
  - `cmd_status(plans_dir:str) -> int` — prints each plan's seq/id/status/attempts; returns `0`.
  - `cmd_lint(plans_dir:str) -> int` — runs lint, prints result; returns `0` if clean else `2`.
  - `main(argv:list[str]|None=None) -> int` — argparse with subcommands `run` / `lint` / `status`, each taking `--plans-dir` (default `plans`). `run` loads `.env` for `FEISHU_WEBHOOK_URL` and calls `run_pipeline`. `python scripts/plan_runner.py` dispatches via `if __name__ == "__main__": sys.exit(main())`.

- [ ] **Step 1: Write the failing test**

```python
from scripts import plan_runner

def _seed(tmp_path):
    body = "## 背景 / 目标\nG\n\n## 具体改动点\nC\n\n## 验收标准\nA\n\n## 执行摘要\n"
    (tmp_path / "01-a.md").write_text(
        f"---\nid: 01-a\ntitle: T\ndepends_on: []\n---\n\n{body}", encoding="utf-8")

def test_main_lint_clean_returns_0(tmp_path, capsys):
    _seed(tmp_path)
    rc = plan_runner.main(["lint", "--plans-dir", str(tmp_path)])
    assert rc == 0

def test_main_lint_detects_bad(tmp_path):
    (tmp_path / "01-bad.md").write_text(
        "---\nid:\ntitle:\ndepends_on: []\n---\n\n## 背景 / 目标\n", encoding="utf-8")
    rc = plan_runner.main(["lint", "--plans-dir", str(tmp_path)])
    assert rc == 2

def test_main_status_returns_0(tmp_path, capsys):
    _seed(tmp_path)
    rc = plan_runner.main(["status", "--plans-dir", str(tmp_path)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "01-a" in out
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -k "main_lint or main_status" -v`
Expected: FAIL — `AttributeError: module 'scripts.plan_runner' has no attribute 'main'`.

- [ ] **Step 3: Write minimal implementation**

Add `import argparse` and `import sys` to top imports. Add:

```python
def cmd_lint(plans_dir):
    plans = discover_plans(plans_dir)
    errs = lint_plans(plans)
    if not errs:
        print(f"Lint 通过：{len(plans)} 个 plan 全部合规")
        return 0
    print("Lint 失败：")
    for e in errs:
        print("  -", e)
    return 2


def cmd_status(plans_dir):
    plans = discover_plans(plans_dir)
    state = load_state(os.path.join(plans_dir, ".state.json"))
    for p in plans:
        st = state.get(p.plan_id, {})
        print(f"[{p.seq}] {p.plan_id:<28} {st.get('status', 'pending'):<8} "
              f"attempts={st.get('attempts', 0)}")
    return 0


def _load_dotenv_webhook():
    """Read FEISHU_WEBHOOK_URL from environment, falling back to a .env file."""
    url = os.environ.get("FEISHU_WEBHOOK_URL")
    if url:
        return url
    if os.path.exists(".env"):
        for line in open(".env", encoding="utf-8"):
            line = line.strip()
            if line.startswith("FEISHU_WEBHOOK_URL="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(prog="plan_runner")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("run", "lint", "status"):
        sp = sub.add_parser(name)
        sp.add_argument("--plans-dir", default="plans")
    args = parser.parse_args(argv)

    if args.cmd == "lint":
        return cmd_lint(args.plans_dir)
    if args.cmd == "status":
        return cmd_status(args.plans_dir)
    if args.cmd == "run":
        return run_pipeline(args.plans_dir, webhook_url=_load_dotenv_webhook())
    return 1


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -k "main_lint or main_status" -v`
Expected: PASS (3 passed).

- [ ] **Step 5: Run the full test file**

Run: `.venv/bin/python -m pytest tests/test_plan_runner.py -v`
Expected: PASS (all green).

- [ ] **Step 6: Commit**

```bash
git add scripts/plan_runner.py tests/test_plan_runner.py
git commit -m "feat(plan-runner): CLI with run/lint/status subcommands + .env webhook loading"
```

### Task 10: Scaffolding — template, rules, split-plans skill, gitignore, .env

**Files:**
- Create: `plans/_TEMPLATE.md`
- Create: `plans/_RULES.md`
- Create: `.claude/skills/split-plans/SKILL.md`
- Modify: `.gitignore`
- Modify: `.env.example`

This task has no unit test (it produces docs/config consumed by humans and the CLI, which Tasks 1-9 already cover). Verification is the lint command running clean against the template and a manual smoke check.

- [ ] **Step 1: Create `plans/_TEMPLATE.md`**

```markdown
---
id: 01-slug
title: 一句话描述这个 plan 做什么
depends_on: []
max_retries: 3
---

## 背景 / 目标
（为什么做这件事，一两句说清动机和目标）

## 具体改动点
- 改 path/to/file.py：……
- 新增 path/to/new.py：……

## 验收标准
- `.venv/bin/python -m pytest tests/test_xxx.py` 全绿
- 运行 xxx 能看到 ……

## 执行摘要
（由 Claude 在执行完成后回写，初始留空）
```

- [ ] **Step 2: Create `plans/_RULES.md`**

```markdown
# Plan 拆分规则（拆分时逐条自检）

## 粒度规则
- [ ] 可独立执行：除 depends_on 声明的前置外，不依赖其它未完成 plan 的中间状态
- [ ] 单次会话可完成：估算一次 claude 会话能做完，过大则继续拆
- [ ] 顺序依赖用序号 + depends_on 表达，后面的可依赖前面已完成的产物

## 结构规则
- [ ] 文件名 NN-slug.md，NN 为两位零填充序号
- [ ] frontmatter 含 id / title / depends_on（max_retries 可选）
- [ ] 正文含三段：## 背景 / 目标、## 具体改动点、## 验收标准
- [ ] 验收标准可被 claude 自检（有明确测试命令或可观察输出）
- [ ] 末尾保留 ## 执行摘要 空段

## 三步拆分流程
1. 列提纲：先口头列出「拆成哪几个 plan、各自一句话目标、依赖关系」给用户过目
2. 确认：用户确认粒度和顺序
3. 落盘自检：写成 NN-slug.md 后，对照本文件逐条自检，跑 `python scripts/plan_runner.py lint`
```

- [ ] **Step 3: Create `.claude/skills/split-plans/SKILL.md`**

```markdown
---
name: split-plans
description: 把一份 design/需求文档按 plan_runner 的格式拆成 plans/NN-slug.md 文件。当用户说「拆成 runner plan」「split plans」或要把需求交给 plan_runner 执行时使用。
---

# Split Plans

把 design 文档拆成 `plan_runner.py` 能执行的 plan 文件。这是 writing-plans 的项目专用变体，产出格式锁定为 runner 要吃的格式。

## 流程（严格三步，不可跳过）

1. **读规则与模板**：先读 `plans/_RULES.md` 和 `plans/_TEMPLATE.md`。
2. **列提纲**：根据 design 文档，口头列出「准备拆成哪几个 plan、各自一句话目标、依赖关系（序号 + depends_on）」，给用户过目，等用户确认粒度和顺序。**不要在确认前落盘。**
3. **落盘 + 自检**：用户确认后，按 `_TEMPLATE.md` 把每个 plan 写成 `plans/NN-slug.md`（NN 两位零填充）。每个文件必须含 frontmatter（id/title/depends_on）+ 三段正文（背景/目标、具体改动点、验收标准）+ 空的执行摘要段。逐条对照 `_RULES.md` 自检。

## 收尾

落盘后运行 `python scripts/plan_runner.py lint` 确认结构合规。若有报错，修正后重跑，直到 lint 通过。然后告诉用户：可以用 `python scripts/plan_runner.py run` 启动执行。
```

- [ ] **Step 4: Append to `.gitignore`**

Add these lines at the end of `.gitignore`:

```
# Plan runner state & logs (generated at runtime)
plans/.state.json
plans/logs/
```

- [ ] **Step 5: Append Feishu webhook to `.env.example`**

Add at the end of `.env.example`:

```bash
# ---------- 可选：Plan Runner 飞书通知 ----------
# 飞书群「自定义机器人」的 webhook 地址；用于 scripts/plan_runner.py run 的开始/完成/异常播报。
# 不配置则脚本照常运行，只是不发通知。
# FEISHU_WEBHOOK_URL=https://open.feishu.cn/open-apis/bot/v2/hook/xxxxxxxx
```

- [ ] **Step 6: Verify lint runs clean and CLI is wired**

The template uses `01-slug` as its id but lives in `_TEMPLATE.md` (underscore prefix → excluded from discovery), so it won't be linted. Create a throwaway real plan from the template to smoke-test, then remove it:

Run:
```bash
mkdir -p plans
sed 's/01-slug/01-smoke/' plans/_TEMPLATE.md > plans/01-smoke.md
python scripts/plan_runner.py lint --plans-dir plans
python scripts/plan_runner.py status --plans-dir plans
rm plans/01-smoke.md
```
Expected: `lint` prints "Lint 通过：1 个 plan 全部合规" (exit 0); `status` prints a line containing `01-smoke`.

- [ ] **Step 7: Commit**

```bash
git add plans/_TEMPLATE.md plans/_RULES.md .claude/skills/split-plans/SKILL.md .gitignore .env.example
git commit -m "feat(plan-runner): template, split rules, /split-plans skill, gitignore + env"
```

## Self-Review

**Spec coverage check:**

| Spec section | Task(s) |
|---|---|
| §3 Plan 文件格式 (frontmatter + 3 sections) | Task 1 (parse), Task 10 (`_TEMPLATE.md`) |
| §3 拆分规则 (hard constraints) | Task 2 (lint), Task 10 (`_RULES.md`) |
| §4 成功/失败判定 (双重判定 + markers) | Task 3 (`judge_result`), Task 6 (contract in prompt) |
| §5.1-2 加载 + lint 校验 | Task 8 (pipeline), Task 9 (`cmd_lint`) |
| §5.3 选取 (依赖感知) | Task 4 (`select_next`) |
| §5.4 构造 prompt (上下文 + 契约) | Task 6 (`build_prompt`) |
| §5.5 执行 + 日志 | Task 7 (`run_claude`) |
| §5.6 判定 + 回写摘要 | Task 3 + Task 6 (`write_back_summary`) + Task 8 |
| §5.7 失败重试 (退避) | Task 8 (`backoff_delay` + loop) |
| §5.8 耗尽 → 停流水线 + 告警 | Task 8 (returns 1, ❌ notify) |
| §5.9 断点续跑 (running→pending, done 跳过) | Task 4 (`init_state`), Task 8 |
| §5.10 全完成 → 汇总 | Task 8 (🎉 notify, return 0) |
| §5 状态字段 | Task 4 (`_blank_entry`) |
| §6 飞书四类消息 + 失败非致命 | Task 5 (`feishu_send`), Task 8 (4 message types) |
| §7 /split-plans skill | Task 10 (`SKILL.md`) |
| §8 目录结构 | Tasks 1, 10 |
| §9 依赖约束 (stdlib urllib, .venv, .gitignore) | Task 5, Task 9, Task 10 |
| §10 测试策略 (lint/判定/状态续跑/通知 全 mock) | Tasks 2,3,4,5,8 |

All spec sections map to at least one task. No gaps.

**Type consistency check:** `run_claude(prompt, log_path, claude_bin=...)` signature is consistent between Task 7 (definition) and Task 8 (injected `runner` calls + fakes use the same 3-arg shape). `feishu_send(text, webhook_url)` consistent between Task 5 and the `notifier` calls in Task 8. State entry shape (`status/attempts/started_at/finished_at/last_log/last_error`) consistent between Task 4 `_blank_entry` and Task 8 mutations. Markers are the exact same literals everywhere.

**Placeholder scan:** No TBD/TODO; every code step shows complete code; every test step shows real assertions.

## Notes for the implementer

- Run all tests from the repo root as `.venv/bin/python -m pytest ...` (project convention — otherwise `No module named 'core'` / `scripts`).
- The orchestrator must stay decoupled from the image-generation code: `scripts/plan_runner.py` imports only stdlib.
- The plan body sections use Chinese headings with exact spacing (`## 背景 / 目标` has spaces around `/`). Copy them verbatim — lint matches on exact substring.
- Real `claude -p` is never invoked in tests; Task 7/8 inject fakes. A real end-to-end smoke (one tiny plan) is optional and best run manually by the user with a webhook configured.











