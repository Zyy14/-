# 场景化 LLM 邮件模板系统 — 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将转发检测的静态模板系统改造为场景化、LLM 驱动、自然语句匹配的邮件生成系统。

**Architecture:** 新增场景/阶段数据模型和 LLM Provider 抽象层。发送时根据账号进度自动选择场景+阶段，用匹配句模板生成唯一自然句子，LLM 生成完整邮件。IMAP 检测改为在正文中搜索匹配句。全部在现有 SQLite + daemon thread 架构内运作。

**Tech Stack:** Python 3.9+, SQLite, httpx (同步), Jinja-style prompt 组装

**Spec:** `docs/superpowers/specs/2026-09-10-scenario-llm-templates-design.md`

## Global Constraints

- Python 3.9+ 兼容（`from __future__ import annotations` 已在各文件使用）
- 所有新代码保持中文业务字段名和现有代码风格
- **邮件内容和匹配句用英语**，Dashboard UI 和场景名称保持中文
- LLM 调用在测试中使用 stub/fake provider，不调用真实 API
- 不删除 `forward_mail_templates` 表或旧 check items 的历史数据
- 敏感数据（API key、密码等）只能出现在 `.env`，不能出现在源码或测试中
- 完成每个 Task 后运行受影响测试

---

### Task 1: 数据库 Migration

**Files:**
- Create: `src/android_dashboard/migrations/0011_scenario_templates.sql`
- Test: `tests/dashboard/test_db.py` (验证 migration 能成功 apply)

**Interfaces:**
- Produces: 4 张新表 (`forward_scenarios`, `forward_scenario_stages`, `forward_account_progress`, `forward_match_phrases`) + `forward_check_items` 新列

- [ ] **Step 1: 编写 migration SQL**

```sql
-- 0011_scenario_templates.sql

-- 场景表
CREATE TABLE IF NOT EXISTS forward_scenarios (
    slug        TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    category    TEXT NOT NULL DEFAULT '交友',
    description TEXT NOT NULL DEFAULT '',
    enabled     INTEGER NOT NULL DEFAULT 1,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 阶段表
CREATE TABLE IF NOT EXISTS forward_scenario_stages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_slug   TEXT NOT NULL REFERENCES forward_scenarios(slug),
    stage           INTEGER NOT NULL,
    stage_name      TEXT NOT NULL,
    system_prompt   TEXT NOT NULL,
    user_prompt     TEXT NOT NULL,
    constraints_json TEXT NOT NULL DEFAULT '{}',
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(scenario_slug, stage)
);

-- 账号进度表
CREATE TABLE IF NOT EXISTS forward_account_progress (
    target_email    TEXT NOT NULL,
    scenario_slug   TEXT NOT NULL REFERENCES forward_scenarios(slug),
    current_stage   INTEGER NOT NULL DEFAULT 1,
    completed       INTEGER NOT NULL DEFAULT 0,
    last_sent_at    TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (target_email, scenario_slug)
);

-- 匹配句模板表
CREATE TABLE IF NOT EXISTS forward_match_phrases (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    category        TEXT NOT NULL,
    phrase_template TEXT NOT NULL,
    variables_json  TEXT NOT NULL DEFAULT '{}',
    enabled         INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- forward_check_items 新增列
ALTER TABLE forward_check_items ADD COLUMN scenario_slug TEXT;
ALTER TABLE forward_check_items ADD COLUMN scenario_stage INTEGER;
ALTER TABLE forward_check_items ADD COLUMN match_phrase TEXT;
ALTER TABLE forward_check_items ADD COLUMN llm_provider TEXT;
ALTER TABLE forward_check_items ADD COLUMN llm_model TEXT;
ALTER TABLE forward_check_items ADD COLUMN generation_prompt TEXT;

-- 种子数据：初始场景
INSERT OR IGNORE INTO forward_scenarios (slug, name, category, description, sort_order) VALUES
    ('老朋友', '老朋友', '交友', '多年不联系的老朋友重新打招呼', 1),
    ('网友',   '网友',   '交友', '网上认识的朋友',             2),
    ('同事',   '前同事', '交友', '前同事联络',                 3),
    ('同学',   '老同学', '交友', '老同学联系',                 4),
    ('旅行分享', '旅行分享', '生活', '分享旅行见闻',           5),
    ('兴趣交流', '兴趣交流', '生活', '共同爱好交流',           6);

-- 种子数据：初始匹配句模板（英语）
INSERT OR IGNORE INTO forward_match_phrases (category, phrase_template, variables_json) VALUES
    ('交友', 'Last time we {activity} together was {time_expr}',
     '{"activity":["had hotpot","went hiking","grabbed dinner","watched a movie","played basketball","went shopping","had coffee","went to karaoke","had a picnic","went jogging"],"time_expr":["last summer","two winters ago","last month","early this year","about half a year ago","back in March","during the holidays","before New Year","the year we graduated","before I moved"]}'),
    ('交友', 'I remember you said you liked {interest}, are you still {verb}',
     '{"interest":["photography","running","cooking","playing guitar","painting","fishing","reading","gardening","hiking","swimming"],"verb":["taking photos","running","trying new recipes","practicing","painting","going out to fish","reading","tending your plants","going on hikes","swimming"]}'),
    ('交友', 'Do you still remember that day at {location}',
     '{"location":["the park","the old town","near the school","the subway station","the mall","the food street","the library","the gym","by the river","on the rooftop"]}'),
    ('交友', 'We were talking about {topic} back {time_expr}',
     '{"time_expr":["last summer","two winters ago","last month","early this year","about half a year ago","in March","during the holidays","before New Year","the year we graduated","before I moved"],"topic":["work stuff","travel plans","getting a new phone","working out","getting a cat","moving apartments","learning to drive","learning to cook","switching jobs","that movie"]}'),
    ('生活', 'This {day_expr} I suddenly thought of something',
     '{"day_expr":["weekend","afternoon","morning","evening","night","late morning","during lunch break","while waiting for the bus","during my walk","while cooking"]}'),
    ('生活', 'Now that {season}, it reminds me of when we {activity} together',
     '{"season":["spring is here","summer has arrived","autumn is coming","the new year is approaching","school is starting","the holidays are here","it is getting warm","the weather is cooling down","the rainy season started","the weekend is here"],"activity":["went hiking","strolled in the park","had barbecue","visited that exhibition","went cycling","hit the beach","went to the hot springs","went skiing","flew kites","went camping"]}'),
    ('生活', 'Do you remember that {place_type} near {location}',
     '{"location":["the school","the old town","our office","the subway","the walking street","the river","our neighborhood","across from the park","next to the cinema","near the market"],"place_type":["noodle shop","coffee place","bookstore","restaurant","bubble tea shop","BBQ stand","snack bar","dessert shop","hotpot place","fast food joint"]}');
```

- [ ] **Step 2: 运行 migration 验证**

Run: `cd /Users/hql/Personal_project/Lanlin_Project/AndroidAccountTool && source .venv/bin/activate && python -c "from android_dashboard.db import Database; from android_dashboard.migrations import apply_migrations; db = Database(':memory:'); applied = apply_migrations(db); print('Applied:', applied)"`
Expected: 包含 `0011_scenario_templates.sql`，无错误

- [ ] **Step 3: 编写 migration 测试**

在 `tests/dashboard/test_db.py` 中新增测试，验证新表和新列存在：

```python
def test_scenario_tables_exist_after_migration(db):
    with db.connect() as conn:
        tables = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        assert "forward_scenarios" in tables
        assert "forward_scenario_stages" in tables
        assert "forward_account_progress" in tables
        assert "forward_match_phrases" in tables

        columns = {row[1] for row in conn.execute("PRAGMA table_info(forward_check_items)")}
        assert "scenario_slug" in columns
        assert "match_phrase" in columns
        assert "llm_provider" in columns

        scenarios = conn.execute("SELECT slug FROM forward_scenarios ORDER BY sort_order").fetchall()
        assert len(scenarios) >= 6
        assert scenarios[0][0] == "老朋友"

        phrases = conn.execute("SELECT COUNT(*) FROM forward_match_phrases").fetchone()
        assert phrases[0] >= 7
```

- [ ] **Step 4: 运行测试**

Run: `pytest tests/dashboard/test_db.py -v -k scenario`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/android_dashboard/migrations/0011_scenario_templates.sql tests/dashboard/test_db.py
git commit -m "feat(forward): add scenario tables and match phrase seeds (migration 0011)"
```

---

### Task 2: 领域模型 — 场景、匹配句

**Files:**
- Modify: `src/android_dashboard/forwarding.py`
- Test: `tests/dashboard/test_forwarding.py`

**Interfaces:**
- Produces:
  - `Scenario(slug, name, category, description, enabled, sort_order, stages)` dataclass
  - `ScenarioStage(scenario_slug, stage, stage_name, system_prompt, user_prompt, constraints)` dataclass
  - `AccountProgress(target_email, scenario_slug, current_stage, completed, last_sent_at)` dataclass
  - `MatchPhraseTemplate(id, category, phrase_template, variables, enabled)` dataclass
  - `generate_match_phrase(category, templates, existing_phrases) -> str`
  - `parse_llm_output(raw, match_phrase) -> RenderedMessage`

- [ ] **Step 1: 编写匹配句生成测试**

在 `tests/dashboard/test_forwarding.py` 新增：

```python
from android_dashboard.forwarding import (
    MatchPhraseTemplate,
    generate_match_phrase,
    parse_llm_output,
    Scenario,
    ScenarioStage,
    AccountProgress,
)


def test_generate_match_phrase_fills_template_variables():
    templates = [
        MatchPhraseTemplate(
            id=1,
            category="交友",
            phrase_template="Last time we {activity} together was {time_expr}",
            variables={
                "activity": ["had hotpot", "went hiking"],
                "time_expr": ["last summer", "two winters ago"],
            },
            enabled=True,
        ),
    ]
    phrase = generate_match_phrase("交友", templates, existing_phrases=set())
    assert "Last time we" in phrase
    assert "together was" in phrase
    assert "{activity}" not in phrase
    assert "{time_expr}" not in phrase


def test_generate_match_phrase_avoids_duplicates():
    templates = [
        MatchPhraseTemplate(
            id=1,
            category="交友",
            phrase_template="Fixed sentence {x}",
            variables={"x": ["alpha", "beta"]},
            enabled=True,
        ),
    ]
    existing = {"Fixed sentence alpha"}
    phrase = generate_match_phrase("交友", templates, existing_phrases=existing)
    assert phrase == "Fixed sentence beta"


def test_parse_llm_output_extracts_subject_and_body():
    raw = "Subject: Long time no see\nBody: Hey there, last time we had hotpot together was last summer, how have you been?"
    result = parse_llm_output(raw, match_phrase="last time we had hotpot together was last summer")
    assert result.subject == "Long time no see"
    assert "last time we had hotpot together was last summer" in result.body


def test_parse_llm_output_appends_phrase_if_missing():
    raw = "Subject: Hello\nBody: The weather has been nice lately."
    result = parse_llm_output(raw, match_phrase="last time we went hiking together was two winters ago")
    assert "last time we went hiking together was two winters ago" in result.body


def test_parse_llm_output_handles_bad_format():
    raw = "Just a plain email, last time we had hotpot together was last summer and it was great"
    result = parse_llm_output(raw, match_phrase="last time we had hotpot together was last summer")
    assert result.subject  # 有一个兜底主题
    assert "last time we had hotpot together was last summer" in result.body
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest tests/dashboard/test_forwarding.py -v -k "match_phrase or parse_llm or Scenario"`
Expected: FAIL（函数未定义）

- [ ] **Step 3: 实现领域模型**

在 `src/android_dashboard/forwarding.py` 末尾添加新的 dataclass 和函数。不修改现有代码，只追加：

```python
import random as _random


@dataclass(frozen=True)
class Scenario:
    slug: str
    name: str
    category: str
    description: str
    enabled: bool = True
    sort_order: int = 0
    stages: tuple[ScenarioStage, ...] = ()


@dataclass(frozen=True)
class ScenarioStage:
    scenario_slug: str
    stage: int
    stage_name: str
    system_prompt: str
    user_prompt: str
    constraints: dict = field(default_factory=dict)


@dataclass(frozen=True)
class AccountProgress:
    target_email: str
    scenario_slug: str
    current_stage: int = 1
    completed: bool = False
    last_sent_at: str | None = None


@dataclass(frozen=True)
class MatchPhraseTemplate:
    id: int
    category: str
    phrase_template: str
    variables: dict[str, list[str]] = field(default_factory=dict)
    enabled: bool = True


def _fill_phrase_template(template: str, variables: dict[str, list[str]]) -> str:
    result = template
    for key, choices in variables.items():
        if not choices:
            continue
        result = result.replace("{" + key + "}", _random.choice(choices))
    return result


def generate_match_phrase(
    category: str,
    templates: list[MatchPhraseTemplate],
    existing_phrases: set[str],
) -> str:
    candidates = [t for t in templates if t.enabled and t.category == category]
    if not candidates:
        candidates = [t for t in templates if t.enabled]
    if not candidates:
        raise ValueError("没有可用的匹配句模板")
    for _ in range(200):
        template = _random.choice(candidates)
        phrase = _fill_phrase_template(template.phrase_template, template.variables)
        if phrase not in existing_phrases:
            return phrase
    raise RuntimeError("无法生成唯一匹配句，请增加匹配句模板或变量池")


_LLM_OUTPUT_RE = re.compile(
    r"(?:Subject|主题)[:：]\s*(.+?)(?:\n|$).*?(?:Body|正文)[:：]\s*(.+)",
    re.DOTALL,
)


def parse_llm_output(raw: str, match_phrase: str) -> RenderedMessage:
    match = _LLM_OUTPUT_RE.search(raw.strip())
    if match:
        subject = match.group(1).strip()
        body = match.group(2).strip()
    else:
        lines = raw.strip().splitlines()
        subject = lines[0][:50] if lines else "邮件"
        body = raw.strip()

    if match_phrase and match_phrase not in body:
        body = body.rstrip() + "\n\n" + match_phrase

    import hashlib
    phrase_hash = hashlib.md5(match_phrase.encode()).hexdigest()[:12] if match_phrase else ""

    return RenderedMessage(
        subject=subject,
        body=body,
        token=match_phrase,
        headers={
            "X-Forward-Check-Hash": phrase_hash,
        },
    )
```

**注意**：`ScenarioStage` 必须定义在 `Scenario` 之前（前向引用）。`Scenario.stages` 用 `tuple[ScenarioStage, ...]` 替代 `list`（frozen dataclass）。

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest tests/dashboard/test_forwarding.py -v -k "match_phrase or parse_llm"`
Expected: PASS

- [ ] **Step 5: 运行全部已有 forwarding 测试确保无回归**

Run: `pytest tests/dashboard/test_forwarding.py -v`
Expected: 全部 PASS

- [ ] **Step 6: Commit**

```bash
git add src/android_dashboard/forwarding.py tests/dashboard/test_forwarding.py
git commit -m "feat(forward): add Scenario, MatchPhrase domain models and match phrase generation"
```

---

### Task 3: LLM Provider 抽象层

**Files:**
- Create: `src/android_dashboard/llm_provider.py`
- Test: `tests/dashboard/test_llm_provider.py`

**Interfaces:**
- Produces:
  - `LLMProvider` Protocol: `def generate(self, system_prompt: str, user_prompt: str, *, temperature: float, max_tokens: int) -> str`
  - `DeepSeekProvider(api_key, model, base_url, timeout)` class
  - `OpenAIProvider(api_key, model, base_url, timeout)` class
  - `AnthropicProvider(api_key, model, timeout)` class
  - `create_llm_provider(provider: str, api_key: str, **kwargs) -> LLMProvider` factory
  - `FakeLLMProvider(response: str)` for testing

- [ ] **Step 1: 编写 LLM Provider 测试**

Create `tests/dashboard/test_llm_provider.py`:

```python
import pytest

from android_dashboard.llm_provider import (
    FakeLLMProvider,
    DeepSeekProvider,
    OpenAIProvider,
    AnthropicProvider,
    create_llm_provider,
)


def test_fake_provider_returns_fixed_response():
    provider = FakeLLMProvider("主题: 你好\n正文: 测试内容")
    result = provider.generate("system", "user")
    assert result == "主题: 你好\n正文: 测试内容"


def test_fake_provider_tracks_calls():
    provider = FakeLLMProvider("ok")
    provider.generate("sys1", "usr1", temperature=0.5)
    provider.generate("sys2", "usr2")
    assert len(provider.calls) == 2
    assert provider.calls[0] == {
        "system_prompt": "sys1",
        "user_prompt": "usr1",
        "temperature": 0.5,
        "max_tokens": 500,
    }


def test_create_llm_provider_deepseek():
    provider = create_llm_provider("deepseek", "sk-test")
    assert isinstance(provider, DeepSeekProvider)


def test_create_llm_provider_openai():
    provider = create_llm_provider("openai", "sk-test")
    assert isinstance(provider, OpenAIProvider)


def test_create_llm_provider_anthropic():
    provider = create_llm_provider("anthropic", "sk-test")
    assert isinstance(provider, AnthropicProvider)


def test_create_llm_provider_unknown_raises():
    with pytest.raises(ValueError, match="不支持的 LLM provider"):
        create_llm_provider("unknown", "sk-test")


def test_create_llm_provider_empty_key_raises():
    with pytest.raises(ValueError, match="API key"):
        create_llm_provider("deepseek", "")
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest tests/dashboard/test_llm_provider.py -v`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 LLM Provider**

Create `src/android_dashboard/llm_provider.py`:

```python
"""LLM provider abstraction for scenario-based email generation.

All providers use synchronous HTTP calls (httpx.Client) and run inside
the existing daemon-thread architecture of ForwardTaskService.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Protocol


class LLMProvider(Protocol):
    """Synchronous LLM text generation interface."""

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.8,
        max_tokens: int = 500,
    ) -> str: ...


@dataclass
class FakeLLMProvider:
    """Testing stub that returns a fixed response and records calls."""

    response: str
    calls: list[dict[str, Any]] = field(default_factory=list)

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.8,
        max_tokens: int = 500,
    ) -> str:
        self.calls.append({
            "system_prompt": system_prompt,
            "user_prompt": user_prompt,
            "temperature": temperature,
            "max_tokens": max_tokens,
        })
        return self.response


def _openai_compatible_generate(
    *,
    base_url: str,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int,
    timeout: float,
) -> str:
    import httpx

    response = httpx.post(
        f"{base_url.rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        },
        timeout=timeout,
    )
    response.raise_for_status()
    data = response.json()
    return str(data["choices"][0]["message"]["content"]).strip()


@dataclass
class DeepSeekProvider:
    api_key: str
    model: str = "deepseek-chat"
    base_url: str = "https://api.deepseek.com/v1"
    timeout: float = 60.0

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.8,
        max_tokens: int = 500,
    ) -> str:
        return _openai_compatible_generate(
            base_url=self.base_url,
            api_key=self.api_key,
            model=self.model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=self.timeout,
        )


@dataclass
class OpenAIProvider:
    api_key: str
    model: str = "gpt-4o-mini"
    base_url: str = "https://api.openai.com/v1"
    timeout: float = 60.0

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.8,
        max_tokens: int = 500,
    ) -> str:
        return _openai_compatible_generate(
            base_url=self.base_url,
            api_key=self.api_key,
            model=self.model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=self.timeout,
        )


@dataclass
class AnthropicProvider:
    api_key: str
    model: str = "claude-sonnet-4-20250514"
    timeout: float = 60.0

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.8,
        max_tokens: int = 500,
    ) -> str:
        import httpx

        response = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
                "temperature": temperature,
                "max_tokens": max_tokens,
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        data = response.json()
        return str(data["content"][0]["text"]).strip()


_PROVIDERS = {
    "deepseek": DeepSeekProvider,
    "openai": OpenAIProvider,
    "anthropic": AnthropicProvider,
}


def create_llm_provider(
    provider: str,
    api_key: str,
    *,
    model: str | None = None,
    base_url: str | None = None,
    timeout: float = 60.0,
) -> LLMProvider:
    if not api_key or not api_key.strip():
        raise ValueError("LLM API key 不能为空")
    provider_lower = provider.strip().lower()
    cls = _PROVIDERS.get(provider_lower)
    if cls is None:
        raise ValueError(f"不支持的 LLM provider: {provider}")
    kwargs: dict[str, Any] = {"api_key": api_key.strip(), "timeout": timeout}
    if model:
        kwargs["model"] = model
    if base_url and hasattr(cls, "base_url"):
        kwargs["base_url"] = base_url
    return cls(**kwargs)
```

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest tests/dashboard/test_llm_provider.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/android_dashboard/llm_provider.py tests/dashboard/test_llm_provider.py
git commit -m "feat(forward): add LLM provider abstraction with DeepSeek/OpenAI/Anthropic"
```

---

### Task 4: 配置层 — LLM 配置

**Files:**
- Modify: `src/android_dashboard/config.py`
- Modify: `examples/config/.env.example`
- Test: `tests/test_android_dashboard.py` (现有 config 测试)

**Interfaces:**
- Consumes: `create_llm_provider()` from Task 3
- Produces: `DashboardSettings.llm_provider`, `.llm_api_key`, `.llm_model`, `.llm_base_url`, `.llm_temperature`, `.llm_max_tokens` 属性; `DashboardSettings.create_llm_provider() -> LLMProvider | None`

- [ ] **Step 1: 编写 config 测试**

在 `tests/test_android_dashboard.py` 中新增（如果该文件有 config 测试段落；否则在 `tests/dashboard/test_forwarding.py`）：

```python
def test_dashboard_settings_includes_llm_config():
    import os
    os.environ["LLM_PROVIDER"] = "deepseek"
    os.environ["LLM_API_KEY"] = "sk-test-key"
    os.environ["LLM_MODEL"] = "deepseek-chat"
    try:
        from android_dashboard.config import DashboardSettings
        settings = DashboardSettings.from_env()
        assert settings.llm_provider_name == "deepseek"
        assert settings.llm_api_key == "sk-test-key"
        assert settings.llm_model == "deepseek-chat"
    finally:
        for key in ("LLM_PROVIDER", "LLM_API_KEY", "LLM_MODEL"):
            os.environ.pop(key, None)


def test_dashboard_settings_llm_provider_none_without_key():
    import os
    for key in ("LLM_PROVIDER", "LLM_API_KEY", "LLM_MODEL"):
        os.environ.pop(key, None)
    from android_dashboard.config import DashboardSettings
    settings = DashboardSettings.from_env()
    assert settings.create_llm_provider() is None
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest tests/test_android_dashboard.py -v -k llm`
Expected: FAIL

- [ ] **Step 3: 实现 config 变更**

修改 `src/android_dashboard/config.py`：

```python
@dataclass(frozen=True)
class DashboardSettings:
    db_path: Path = Path("local_data/dashboard.sqlite3")
    feishu_source: str = DEFAULT_SOURCE_URL
    session_hours: int = 12
    cookie_secure: bool = False
    forwarding_sender_config: Path = Path("local_data/forwarding_senders.json")
    microsoft_oauth: dict[str, str] | None = None
    llm_provider_name: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_base_url: str = ""
    llm_temperature: float = 0.8
    llm_max_tokens: int = 500

    def create_llm_provider(self):
        if not self.llm_api_key:
            return None
        from .llm_provider import create_llm_provider
        return create_llm_provider(
            self.llm_provider_name or "deepseek",
            self.llm_api_key,
            model=self.llm_model or None,
            base_url=self.llm_base_url or None,
        )

    @classmethod
    def from_env(cls, db_path=None):
        # ... existing code ...
        # Add LLM fields to the constructor call
```

在 `from_env` 的 `return cls(...)` 调用中追加：

```python
            llm_provider_name=os.getenv("LLM_PROVIDER", ""),
            llm_api_key=os.getenv("LLM_API_KEY", ""),
            llm_model=os.getenv("LLM_MODEL", ""),
            llm_base_url=os.getenv("LLM_BASE_URL", ""),
            llm_temperature=float(os.getenv("LLM_TEMPERATURE", "0.8")),
            llm_max_tokens=int(os.getenv("LLM_MAX_TOKENS", "500")),
```

- [ ] **Step 4: 更新 .env.example**

在 `examples/config/.env.example` 末尾追加：

```ini

# LLM 配置（场景化邮件生成）
LLM_PROVIDER=deepseek
LLM_API_KEY=
LLM_MODEL=deepseek-chat
LLM_BASE_URL=
LLM_TEMPERATURE=0.8
LLM_MAX_TOKENS=500
```

- [ ] **Step 5: 运行测试确认通过**

Run: `pytest tests/test_android_dashboard.py -v -k llm`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/android_dashboard/config.py examples/config/.env.example tests/test_android_dashboard.py
git commit -m "feat(forward): add LLM configuration to DashboardSettings"
```

---

### Task 5: Repository 层 — 场景、进度、匹配句

**Files:**
- Modify: `src/android_dashboard/forward_repository.py`
- Test: `tests/dashboard/test_forward_repository.py`

**Interfaces:**
- Consumes: 数据库表 from Task 1; `Scenario`, `ScenarioStage`, `AccountProgress`, `MatchPhraseTemplate` from Task 2
- Produces:
  - `ScenarioRepository`: `list()`, `get(slug)`, `create(...)`, `update(slug, ...)`, `delete(slug)`, `set_enabled(slug, bool)`, `list_stages(slug)`, `create_stage(...)`, `update_stage(stage_id, ...)`, `delete_stage(stage_id)`
  - `AccountProgressRepository`: `get(email, slug)`, `get_current(email)`, `advance(email, slug, stage, max_stage)`, `reset(email, slug)`
  - `MatchPhraseRepository`: `list(category)`, `active_phrases(run_id)` (returns existing match_phrases for a pending run to guarantee uniqueness)
  - `ForwardCheckRepository.update_item(...)` 新增允许字段: `scenario_slug`, `scenario_stage`, `match_phrase`, `llm_provider`, `llm_model`, `generation_prompt`

- [ ] **Step 1: 编写 ScenarioRepository 测试**

在 `tests/dashboard/test_forward_repository.py` 新增：

```python
from android_dashboard.forward_repository import ScenarioRepository, AccountProgressRepository, MatchPhraseRepository


def test_scenario_repository_list_returns_seed_data(db):
    repo = ScenarioRepository(db)
    scenarios = repo.list()
    assert len(scenarios) >= 6
    assert scenarios[0].slug == "老朋友"
    assert scenarios[0].category == "交友"


def test_scenario_repository_get_with_stages(db):
    repo = ScenarioRepository(db)
    # First create stages for the seeded scenario
    repo.create_stage("老朋友", 1, "打招呼", system_prompt="你是一位...", user_prompt="写一封...")
    repo.create_stage("老朋友", 2, "聊近况", system_prompt="你是一位...", user_prompt="写一封...")

    scenario = repo.get("老朋友")
    assert scenario is not None
    assert scenario.slug == "老朋友"
    assert len(scenario.stages) == 2
    assert scenario.stages[0].stage == 1
    assert scenario.stages[1].stage == 2


def test_scenario_repository_create_and_delete(db):
    repo = ScenarioRepository(db)
    repo.create("测试场景", name="测试", category="测试分类", description="desc")
    result = repo.get("测试场景")
    assert result is not None
    assert result.name == "测试"
    repo.delete("测试场景")
    assert repo.get("测试场景") is None


def test_account_progress_advance_and_complete(db):
    repo = AccountProgressRepository(db)
    ScenarioRepository(db).create_stage("老朋友", 1, "打招呼", system_prompt="s", user_prompt="u")
    ScenarioRepository(db).create_stage("老朋友", 2, "聊近况", system_prompt="s", user_prompt="u")

    progress = repo.get("test@example.com", "老朋友")
    assert progress is None

    repo.advance("test@example.com", "老朋友", current_stage=1, max_stage=2)
    progress = repo.get("test@example.com", "老朋友")
    assert progress is not None
    assert progress.current_stage == 2
    assert not progress.completed

    repo.advance("test@example.com", "老朋友", current_stage=2, max_stage=2)
    progress = repo.get("test@example.com", "老朋友")
    assert progress.completed


def test_match_phrase_repository_list_by_category(db):
    repo = MatchPhraseRepository(db)
    phrases = repo.list("交友")
    assert len(phrases) >= 4
    assert all(p.category == "交友" for p in phrases)
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest tests/dashboard/test_forward_repository.py -v -k "scenario or progress or match_phrase"`
Expected: FAIL

- [ ] **Step 3: 实现 ScenarioRepository**

在 `src/android_dashboard/forward_repository.py` 中新增 `ScenarioRepository` 类：

```python
from .forwarding import Scenario, ScenarioStage, AccountProgress, MatchPhraseTemplate


class ScenarioRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def list(self, *, enabled_only: bool = False) -> list[Scenario]:
        clause = " WHERE enabled=1" if enabled_only else ""
        with self.database.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM forward_scenarios" + clause + " ORDER BY sort_order, slug"
            ).fetchall()
        return [self._load_scenario(row) for row in rows]

    def get(self, slug: str) -> Scenario | None:
        with self.database.connect() as conn:
            row = conn.execute(
                "SELECT * FROM forward_scenarios WHERE slug=?", (slug,)
            ).fetchone()
            if row is None:
                return None
            stages = conn.execute(
                "SELECT * FROM forward_scenario_stages WHERE scenario_slug=? ORDER BY stage",
                (slug,),
            ).fetchall()
        return self._load_scenario(row, stages)

    def create(self, slug: str, *, name: str, category: str, description: str = "", sort_order: int = 0) -> Scenario:
        now = utc_now()
        with self.database.transaction(immediate=True) as conn:
            conn.execute(
                "INSERT INTO forward_scenarios(slug,name,category,description,sort_order,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
                (slug, name, category, description, sort_order, now, now),
            )
        result = self.get(slug)
        if result is None:
            raise RuntimeError("场景创建后无法读取")
        return result

    def update(self, slug: str, **fields: Any) -> None:
        allowed = {"name", "category", "description", "enabled", "sort_order"}
        if set(fields) - allowed:
            raise ValueError("不支持的场景字段")
        if not fields:
            return
        values = list(fields.values()) + [utc_now(), slug]
        with self.database.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE forward_scenarios SET "
                + ",".join(f"{k}=?" for k in fields)
                + ",updated_at=? WHERE slug=?",
                values,
            )

    def delete(self, slug: str) -> None:
        with self.database.transaction(immediate=True) as conn:
            conn.execute("DELETE FROM forward_scenario_stages WHERE scenario_slug=?", (slug,))
            conn.execute("DELETE FROM forward_account_progress WHERE scenario_slug=?", (slug,))
            conn.execute("DELETE FROM forward_scenarios WHERE slug=?", (slug,))

    def set_enabled(self, slug: str, enabled: bool) -> None:
        self.update(slug, enabled=int(enabled))

    def create_stage(
        self, scenario_slug: str, stage: int, stage_name: str, *,
        system_prompt: str, user_prompt: str, constraints: dict[str, Any] | None = None,
    ) -> int:
        now = utc_now()
        with self.database.transaction(immediate=True) as conn:
            cur = conn.execute(
                "INSERT INTO forward_scenario_stages(scenario_slug,stage,stage_name,system_prompt,user_prompt,constraints_json,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)",
                (scenario_slug, stage, stage_name, system_prompt, user_prompt, _encode(constraints or {}), now, now),
            )
            return int(cur.lastrowid)

    def update_stage(self, stage_id: int, **fields: Any) -> None:
        allowed = {"stage_name", "system_prompt", "user_prompt", "constraints_json"}
        if set(fields) - allowed:
            raise ValueError("不支持的阶段字段")
        if not fields:
            return
        values = list(fields.values()) + [utc_now(), stage_id]
        with self.database.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE forward_scenario_stages SET "
                + ",".join(f"{k}=?" for k in fields)
                + ",updated_at=? WHERE id=?",
                values,
            )

    def delete_stage(self, stage_id: int) -> None:
        with self.database.transaction(immediate=True) as conn:
            conn.execute("DELETE FROM forward_scenario_stages WHERE id=?", (stage_id,))

    @staticmethod
    def _load_scenario(row: Any, stage_rows: list[Any] | None = None) -> Scenario:
        stages = tuple(
            ScenarioStage(
                scenario_slug=str(s["scenario_slug"]),
                stage=int(s["stage"]),
                stage_name=str(s["stage_name"]),
                system_prompt=str(s["system_prompt"]),
                user_prompt=str(s["user_prompt"]),
                constraints=_decode(s["constraints_json"], {}),
            )
            for s in (stage_rows or [])
        )
        return Scenario(
            slug=str(row["slug"]),
            name=str(row["name"]),
            category=str(row["category"]),
            description=str(row["description"]),
            enabled=bool(row["enabled"]),
            sort_order=int(row["sort_order"]),
            stages=stages,
        )
```

- [ ] **Step 4: 实现 AccountProgressRepository**

```python
class AccountProgressRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def get(self, email: str, scenario_slug: str) -> AccountProgress | None:
        with self.database.connect() as conn:
            row = conn.execute(
                "SELECT * FROM forward_account_progress WHERE target_email=? AND scenario_slug=?",
                (email, scenario_slug),
            ).fetchone()
        if row is None:
            return None
        return AccountProgress(
            target_email=str(row["target_email"]),
            scenario_slug=str(row["scenario_slug"]),
            current_stage=int(row["current_stage"]),
            completed=bool(row["completed"]),
            last_sent_at=row["last_sent_at"],
        )

    def get_current(self, email: str) -> list[AccountProgress]:
        with self.database.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM forward_account_progress WHERE target_email=? ORDER BY updated_at",
                (email,),
            ).fetchall()
        return [
            AccountProgress(
                target_email=str(r["target_email"]),
                scenario_slug=str(r["scenario_slug"]),
                current_stage=int(r["current_stage"]),
                completed=bool(r["completed"]),
                last_sent_at=r["last_sent_at"],
            )
            for r in rows
        ]

    def advance(self, email: str, scenario_slug: str, *, current_stage: int, max_stage: int) -> None:
        now = utc_now()
        completed = current_stage >= max_stage
        next_stage = current_stage + 1 if not completed else current_stage
        with self.database.transaction(immediate=True) as conn:
            existing = conn.execute(
                "SELECT 1 FROM forward_account_progress WHERE target_email=? AND scenario_slug=?",
                (email, scenario_slug),
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE forward_account_progress SET current_stage=?, completed=?, last_sent_at=?, updated_at=? WHERE target_email=? AND scenario_slug=?",
                    (next_stage, int(completed), now, now, email, scenario_slug),
                )
            else:
                conn.execute(
                    "INSERT INTO forward_account_progress(target_email,scenario_slug,current_stage,completed,last_sent_at,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
                    (email, scenario_slug, next_stage, int(completed), now, now, now),
                )

    def reset(self, email: str, scenario_slug: str) -> None:
        now = utc_now()
        with self.database.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE forward_account_progress SET current_stage=1, completed=0, updated_at=? WHERE target_email=? AND scenario_slug=?",
                (now, email, scenario_slug),
            )
```

- [ ] **Step 5: 实现 MatchPhraseRepository**

```python
class MatchPhraseRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def list(self, category: str | None = None) -> list[MatchPhraseTemplate]:
        if category:
            with self.database.connect() as conn:
                rows = conn.execute(
                    "SELECT * FROM forward_match_phrases WHERE category=? AND enabled=1 ORDER BY id",
                    (category,),
                ).fetchall()
        else:
            with self.database.connect() as conn:
                rows = conn.execute(
                    "SELECT * FROM forward_match_phrases WHERE enabled=1 ORDER BY id"
                ).fetchall()
        return [
            MatchPhraseTemplate(
                id=int(r["id"]),
                category=str(r["category"]),
                phrase_template=str(r["phrase_template"]),
                variables=_decode(r["variables_json"], {}),
                enabled=bool(r["enabled"]),
            )
            for r in rows
        ]

    def active_phrases(self, run_id: int | None = None) -> set[str]:
        with self.database.connect() as conn:
            rows = conn.execute(
                "SELECT match_phrase FROM forward_check_items WHERE match_phrase IS NOT NULL AND forward_status IN ('waiting','pending')"
            ).fetchall()
        return {str(r[0]) for r in rows if r[0]}
```

- [ ] **Step 6: 更新 ForwardCheckRepository.update_item 允许新字段**

在 `ForwardCheckRepository.update_item` 的 `allowed` 集合中添加：

```python
allowed = {
    "sender_id", "template_id", "template_name", "template_category",
    "template_version", "message_subject", "message_body", "send_status",
    "forward_status", "sent_at", "received_at", "latency_seconds",
    "send_error", "failure_reason",
    # 新增
    "scenario_slug", "scenario_stage", "match_phrase",
    "llm_provider", "llm_model", "generation_prompt",
}
```

- [ ] **Step 7: 运行测试确认通过**

Run: `pytest tests/dashboard/test_forward_repository.py -v -k "scenario or progress or match_phrase"`
Expected: PASS

- [ ] **Step 8: 运行全部 repository 测试确保无回归**

Run: `pytest tests/dashboard/test_forward_repository.py -v`
Expected: 全部 PASS

- [ ] **Step 9: Commit**

```bash
git add src/android_dashboard/forward_repository.py tests/dashboard/test_forward_repository.py
git commit -m "feat(forward): add ScenarioRepository, AccountProgressRepository, MatchPhraseRepository"
```

---

### Task 6: 邮件生成管线 — 场景选择 + LLM 生成 + 匹配句

**Files:**
- Create: `src/android_dashboard/scenario_engine.py`
- Test: `tests/dashboard/test_scenario_engine.py`

**Interfaces:**
- Consumes: `ScenarioRepository`, `AccountProgressRepository`, `MatchPhraseRepository` from Task 5; `LLMProvider` from Task 3; `generate_match_phrase`, `parse_llm_output` from Task 2
- Produces:
  - `ScenarioEngine(scenario_repo, progress_repo, phrase_repo, llm_provider)`
  - `ScenarioEngine.select_scenario_stage(email) -> tuple[Scenario, ScenarioStage]`
  - `ScenarioEngine.generate_email(email, scenario_slug=None, stage=None) -> GeneratedEmail`
  - `GeneratedEmail(scenario_slug, stage, match_phrase, subject, body, llm_provider, llm_model, prompt_used)`
  - `ScenarioEngine.advance_after_send(email, scenario_slug, stage)`

- [ ] **Step 1: 编写场景选择测试**

Create `tests/dashboard/test_scenario_engine.py`:

```python
import pytest
from android_dashboard.scenario_engine import ScenarioEngine, GeneratedEmail
from android_dashboard.llm_provider import FakeLLMProvider
from android_dashboard.forward_repository import (
    ScenarioRepository, AccountProgressRepository, MatchPhraseRepository,
)


@pytest.fixture
def engine(db):
    """Set up engine with seed data and fake LLM."""
    scenario_repo = ScenarioRepository(db)
    progress_repo = AccountProgressRepository(db)
    phrase_repo = MatchPhraseRepository(db)

    # Add stages to seeded scenarios
    scenario_repo.create_stage("老朋友", 1, "打招呼", system_prompt="你是一位正在联系老朋友的人。", user_prompt="写一封打招呼邮件。")
    scenario_repo.create_stage("老朋友", 2, "聊近况", system_prompt="你是一位正在联系老朋友的人。", user_prompt="写一封聊近况邮件。")
    scenario_repo.create_stage("网友", 1, "初次聊天", system_prompt="你是一位网友。", user_prompt="写一封初次聊天邮件。")

    llm = FakeLLMProvider("Subject: Long time no see\nBody: Hey there, last time we had hotpot together was last summer, how have you been?")
    return ScenarioEngine(scenario_repo, progress_repo, phrase_repo, llm)


def test_select_first_scenario_for_new_account(engine):
    scenario, stage = engine.select_scenario_stage("new@example.com")
    assert scenario.slug == "老朋友"
    assert stage.stage == 1


def test_select_advances_to_next_stage(engine):
    engine.advance_after_send("test@example.com", "老朋友", stage=1)
    scenario, stage = engine.select_scenario_stage("test@example.com")
    assert scenario.slug == "老朋友"
    assert stage.stage == 2


def test_select_switches_scenario_after_completion(engine):
    engine.advance_after_send("test@example.com", "老朋友", stage=1)
    engine.advance_after_send("test@example.com", "老朋友", stage=2)
    scenario, stage = engine.select_scenario_stage("test@example.com")
    assert scenario.slug == "网友"
    assert stage.stage == 1


def test_generate_email_returns_complete_result(engine):
    result = engine.generate_email("test@example.com")
    assert isinstance(result, GeneratedEmail)
    assert result.scenario_slug == "老朋友"
    assert result.stage == 1
    assert result.subject
    assert result.body
    assert result.match_phrase
    assert result.match_phrase in result.body


def test_generate_email_with_fixed_scenario(engine):
    result = engine.generate_email("test@example.com", scenario_slug="网友")
    assert result.scenario_slug == "网友"
    assert result.stage == 1
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest tests/dashboard/test_scenario_engine.py -v`
Expected: FAIL

- [ ] **Step 3: 实现 ScenarioEngine**

Create `src/android_dashboard/scenario_engine.py`:

```python
"""Scenario selection, LLM email generation, and progression tracking.

This module bridges the scenario/stage data model with the LLM provider
to produce complete email content for forwarding checks.  It runs
synchronously inside the daemon thread used by ForwardTaskService.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .forwarding import (
    Scenario,
    ScenarioStage,
    generate_match_phrase,
    parse_llm_output,
)
from .forward_repository import (
    AccountProgressRepository,
    MatchPhraseRepository,
    ScenarioRepository,
)
from .llm_provider import LLMProvider


_MATCH_PHRASE_INSTRUCTION = """
---
IMPORTANT: You MUST include the following sentence verbatim in the email body:
"{match_phrase}"
Weave it naturally into the text — do not make it look forced or out of place.

Output format (follow this exactly):
Subject: <email subject>
Body: <email body>
""".strip()


@dataclass
class GeneratedEmail:
    scenario_slug: str
    stage: int
    match_phrase: str
    subject: str
    body: str
    llm_provider: str
    llm_model: str
    prompt_used: str


class ScenarioEngine:
    def __init__(
        self,
        scenario_repo: ScenarioRepository,
        progress_repo: AccountProgressRepository,
        phrase_repo: MatchPhraseRepository,
        llm_provider: LLMProvider,
    ) -> None:
        self.scenario_repo = scenario_repo
        self.progress_repo = progress_repo
        self.phrase_repo = phrase_repo
        self.llm = llm_provider

    def select_scenario_stage(
        self, email: str, *, scenario_slug: str | None = None, stage: int | None = None,
    ) -> tuple[Scenario, ScenarioStage]:
        if scenario_slug and stage is not None:
            scenario = self.scenario_repo.get(scenario_slug)
            if scenario is None:
                raise ValueError(f"场景不存在: {scenario_slug}")
            matched = [s for s in scenario.stages if s.stage == stage]
            if not matched:
                raise ValueError(f"场景 {scenario_slug} 不存在阶段 {stage}")
            return scenario, matched[0]

        if scenario_slug:
            scenario = self.scenario_repo.get(scenario_slug)
            if scenario is None:
                raise ValueError(f"场景不存在: {scenario_slug}")
            progress = self.progress_repo.get(email, scenario_slug)
            current = progress.current_stage if progress and not progress.completed else 1
            matched = [s for s in scenario.stages if s.stage == current]
            if not matched and scenario.stages:
                matched = [scenario.stages[0]]
            if not matched:
                raise ValueError(f"场景 {scenario_slug} 没有可用阶段")
            return scenario, matched[0]

        return self._auto_select(email)

    def _auto_select(self, email: str) -> tuple[Scenario, ScenarioStage]:
        all_progress = self.progress_repo.get_current(email)
        scenarios = self.scenario_repo.list(enabled_only=True)
        scenarios_with_stages = [s for s in scenarios if s.stages]

        if not scenarios_with_stages:
            raise ValueError("没有可用的场景（需要至少一个启用的场景且有阶段）")

        progress_map = {p.scenario_slug: p for p in all_progress}

        for scenario in scenarios_with_stages:
            progress = progress_map.get(scenario.slug)
            if progress is None:
                return scenario, scenario.stages[0]
            if not progress.completed:
                matched = [s for s in scenario.stages if s.stage == progress.current_stage]
                if matched:
                    return scenario, matched[0]

        oldest = min(
            (p for p in all_progress if p.completed),
            key=lambda p: p.last_sent_at or "",
            default=None,
        )
        if oldest:
            self.progress_repo.reset(email, oldest.scenario_slug)
            scenario = next((s for s in scenarios_with_stages if s.slug == oldest.scenario_slug), None)
            if scenario and scenario.stages:
                return scenario, scenario.stages[0]

        first = scenarios_with_stages[0]
        return first, first.stages[0]

    def generate_email(
        self,
        email: str,
        *,
        scenario_slug: str | None = None,
        stage: int | None = None,
    ) -> GeneratedEmail:
        scenario, scenario_stage = self.select_scenario_stage(
            email, scenario_slug=scenario_slug, stage=stage,
        )

        existing = self.phrase_repo.active_phrases()
        phrase_templates = self.phrase_repo.list(scenario.category)
        if not phrase_templates:
            phrase_templates = self.phrase_repo.list()
        match_phrase = generate_match_phrase(scenario.category, phrase_templates, existing)

        user_prompt_full = (
            scenario_stage.user_prompt
            + "\n\n"
            + _MATCH_PHRASE_INSTRUCTION.replace("{match_phrase}", match_phrase)
        )

        raw = self.llm.generate(
            scenario_stage.system_prompt,
            user_prompt_full,
            temperature=float(scenario_stage.constraints.get("temperature", 0.8)),
            max_tokens=int(scenario_stage.constraints.get("max_tokens", 500)),
        )

        rendered = parse_llm_output(raw, match_phrase)

        provider_name = getattr(self.llm, "model", type(self.llm).__name__)
        model_name = getattr(self.llm, "model", "")

        return GeneratedEmail(
            scenario_slug=scenario.slug,
            stage=scenario_stage.stage,
            match_phrase=match_phrase,
            subject=rendered.subject,
            body=rendered.body,
            llm_provider=type(self.llm).__name__,
            llm_model=str(model_name),
            prompt_used=user_prompt_full[:2000],
        )

    def advance_after_send(self, email: str, scenario_slug: str, *, stage: int) -> None:
        scenario = self.scenario_repo.get(scenario_slug)
        max_stage = max(s.stage for s in scenario.stages) if scenario and scenario.stages else stage
        self.progress_repo.advance(email, scenario_slug, current_stage=stage, max_stage=max_stage)
```

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest tests/dashboard/test_scenario_engine.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/android_dashboard/scenario_engine.py tests/dashboard/test_scenario_engine.py
git commit -m "feat(forward): add ScenarioEngine for scenario selection and LLM email generation"
```

---

### Task 7: 服务层集成 — ForwardTaskService 改造

**Files:**
- Modify: `src/android_dashboard/forward_service.py`
- Test: `tests/dashboard/test_forward_service.py`

**Interfaces:**
- Consumes: `ScenarioEngine` from Task 6; `DashboardSettings.create_llm_provider()` from Task 4
- Produces: 改造后的 `ForwardTaskService.run()` 使用场景系统; `poll_once()` 支持 match_phrase 匹配

- [ ] **Step 1: 编写新匹配逻辑测试**

在 `tests/dashboard/test_forward_service.py` 中新增：

```python
def test_poll_once_matches_by_match_phrase(db, service_with_fake_smtp):
    """When an item has a match_phrase, the forwarder matches by phrase in body, not by token."""
    service = service_with_fake_smtp
    repo = service.repo
    # Create a run with an item that has match_phrase set
    run_id = repo.create_run([{
        "target_email": "target@example.com",
        "token": "XXXXXX",
        "sender_id": 1,
    }])
    repo.update_item(1,
        send_status="sent",
        forward_status="waiting",
        sent_at="2026-09-10T10:00:00+00:00",
        match_phrase="Last time we had hotpot together was last summer",
    )
    repo.update_run(run_id, status="waiting")

    # Simulate receiving a forwarded email containing the match phrase
    service.poll = lambda uid=0: [{
        "uid": 100,
        "message_id": "<test@example.com>",
        "sender": "target@example.com",
        "subject": "Fwd: Long time no see",
        "body": "Hey there, last time we had hotpot together was last summer, how have you been?",
        "headers": {},
    }]

    matched = service.poll_once(run_id)
    assert matched == 1
    item = repo.get_item_by_id(1)
    assert item["forward_status"] in ("success", "delayed")
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest tests/dashboard/test_forward_service.py -v -k match_phrase`
Expected: FAIL

- [ ] **Step 3: 修改 poll_once 支持 match_phrase 匹配**

在 `forward_service.py` 的 `poll_once` 方法中，在 token 匹配之前，添加 match_phrase 匹配路径：

```python
# 在 _message_token 调用之前，尝试 match_phrase 匹配
item = self._match_by_phrase(message)
if item is None:
    token = _message_token(message)
    if token:
        item = self.repo.get_item_by_token(token)
        # ... existing token matching logic ...
```

新增私有方法：

```python
def _match_by_phrase(self, message: dict[str, Any]) -> dict[str, Any] | None:
    body = str(message.get("body", ""))
    subject = str(message.get("subject", ""))
    search_text = subject + " " + body
    # 检查 header hash 快速匹配
    headers = message.get("headers") or {}
    msg_hash = ""
    if isinstance(headers, dict):
        for key, value in headers.items():
            if str(key).casefold() == "x-forward-check-hash":
                msg_hash = str(value).strip()
                break
    # 获取所有有 match_phrase 且 waiting 的 items
    with self.repo.database.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM forward_check_items WHERE match_phrase IS NOT NULL AND send_status='sent' AND forward_status='waiting'"
        ).fetchall()
    import hashlib, re
    for row in rows:
        phrase = str(row["match_phrase"])
        if msg_hash:
            expected_hash = hashlib.md5(phrase.encode()).hexdigest()[:12]
            if msg_hash == expected_hash:
                return {key: row[key] for key in row.keys()}
        if phrase in search_text:
            return {key: row[key] for key in row.keys()}
        normalized_phrase = re.sub(r'\s+', '', phrase)
        normalized_text = re.sub(r'\s+', '', search_text)
        if normalized_phrase in normalized_text:
            return {key: row[key] for key in row.keys()}
    return None
```

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest tests/dashboard/test_forward_service.py -v -k match_phrase`
Expected: PASS

- [ ] **Step 5: 运行全部 forward_service 测试确保无回归**

Run: `pytest tests/dashboard/test_forward_service.py -v`
Expected: 全部 PASS

- [ ] **Step 6: Commit**

```bash
git add src/android_dashboard/forward_service.py tests/dashboard/test_forward_service.py
git commit -m "feat(forward): integrate match_phrase matching into poll_once"
```

---

### Task 8: 服务层集成 — 发送流水线改造

**Files:**
- Modify: `src/android_dashboard/forward_service.py`
- Modify: `src/android_dashboard/forward_repository.py` (ForwardCheckRepository.create_run)
- Test: `tests/dashboard/test_forward_service.py`

**Interfaces:**
- Consumes: `ScenarioEngine` from Task 6
- Produces: `ForwardTaskService` 构造函数接受可选 `scenario_engine` 参数; `run()` 在 `scenario_engine` 可用时使用 LLM 生成替代旧模板渲染

- [ ] **Step 1: 编写 LLM 生成发送流水线测试**

```python
def test_run_uses_scenario_engine_when_available(db, service_with_fake_smtp):
    """When scenario_engine is set, run() generates emails via LLM instead of templates."""
    from android_dashboard.scenario_engine import ScenarioEngine
    from android_dashboard.llm_provider import FakeLLMProvider
    from android_dashboard.forward_repository import ScenarioRepository, AccountProgressRepository, MatchPhraseRepository

    service = service_with_fake_smtp
    scenario_repo = ScenarioRepository(db)
    scenario_repo.create_stage("老朋友", 1, "打招呼", system_prompt="sys", user_prompt="usr")

    llm = FakeLLMProvider("Subject: Long time no see\nBody: Hey there, last time we had hotpot together was last summer.")
    engine = ScenarioEngine(scenario_repo, AccountProgressRepository(db), MatchPhraseRepository(db), llm)
    service.scenario_engine = engine

    # Create run (with auto template mode)
    run_id = service.repo.create_run([{
        "target_email": "target@example.com",
        "token": "XXXXXX",
        "sender_id": 1,
    }], template_mode="auto")

    service.run(run_id, templates={}, senders=_make_senders(db))

    item = service.repo.list_items(run_id)[0]
    assert item["send_status"] == "sent"
    assert item["scenario_slug"] == "老朋友"
    assert item["scenario_stage"] == 1
    assert item["match_phrase"]
    assert "Long time no see" in (item.get("message_subject") or "")
```

- [ ] **Step 2: 修改 ForwardTaskService 构造函数**

```python
def __init__(self, database, *, sender_provider=None, sender_factory=None, mailbox=None, poll=None, scenario_engine=None):
    # ... existing init ...
    self.scenario_engine = scenario_engine
```

- [ ] **Step 3: 修改 run() 方法的模板选择部分**

在 `run()` 方法中，当 `self.scenario_engine` 存在且 `template_mode == "auto"` 时，使用场景引擎：

```python
# 在 for loop 内部，替换模板选择逻辑
if self.scenario_engine and template_mode == "auto":
    try:
        generated = self.scenario_engine.generate_email(item["target_email"])
        # 用生成结果构建邮件
        rendered = generated  # 已包含 subject, body, match_phrase
        # 保存快照
        self.repo.update_item(item["id"],
            scenario_slug=generated.scenario_slug,
            scenario_stage=generated.stage,
            match_phrase=generated.match_phrase,
            llm_provider=generated.llm_provider,
            llm_model=generated.llm_model,
            generation_prompt=generated.prompt_used,
            template_name=f"{generated.scenario_slug}.{generated.stage}",
            message_subject=generated.subject,
            message_body=generated.body,
        )
        # 构建 EmailMessage
        message = EmailMessage()
        message["From"] = sender.email
        message["To"] = item["target_email"]
        message["Subject"] = generated.subject
        if generated.match_phrase:
            import hashlib
            message["X-Forward-Check-Hash"] = hashlib.md5(generated.match_phrase.encode()).hexdigest()[:12]
        message.set_content(generated.body)
        # 发送
        _send_with_optional_username(provider, sender=sender, recipient=item["target_email"], message=message)
        # 成功后推进进度
        self.scenario_engine.advance_after_send(item["target_email"], generated.scenario_slug, stage=generated.stage)
        self.repo.update_item(item["id"], send_status="sent", forward_status="waiting", sent_at=datetime.now(timezone.utc).isoformat())
        continue
    except Exception as exc:
        # LLM 生成失败，fall through 到旧逻辑或标记失败
        self.repo.update_item(item["id"], send_status="failed", send_error=f"LLM 生成失败: {str(exc)[:400]}")
        continue
else:
    # 旧模板逻辑（template_mode != "auto" 或无 scenario_engine）
    # ... existing template selection code ...
```

- [ ] **Step 4: 运行测试**

Run: `pytest tests/dashboard/test_forward_service.py -v`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add src/android_dashboard/forward_service.py src/android_dashboard/forward_repository.py tests/dashboard/test_forward_service.py
git commit -m "feat(forward): integrate ScenarioEngine into ForwardTaskService send pipeline"
```

---

### Task 9: 路由层 — 场景管理 API

**Files:**
- Modify: `src/android_dashboard/routes/system.py`
- Test: `tests/dashboard/test_web.py`

**Interfaces:**
- Consumes: `ScenarioRepository` from Task 5
- Produces: 路由 `GET/POST /forwarding/scenarios`, `GET/POST /forwarding/scenarios/<slug>/edit`, `POST /forwarding/scenarios/<slug>/toggle`, `POST /forwarding/scenarios/<slug>/delete`, `POST /forwarding/scenarios/<slug>/preview`

- [ ] **Step 1: 编写路由测试**

在 `tests/dashboard/test_web.py` 中新增：

```python
def test_forwarding_scenarios_page_loads(client):
    response = client.get("/forwarding/scenarios")
    assert response.status_code == 200
    assert "老朋友" in response.get_data(as_text=True)


def test_forwarding_scenario_edit_page_loads(client):
    response = client.get("/forwarding/scenarios/老朋友/edit")
    assert response.status_code == 200
```

- [ ] **Step 2: 实现路由**

在 `routes/system.py` 中添加场景管理路由。路由函数实现列表展示、新建、编辑、启用/禁用、删除、预览生成等功能。

- [ ] **Step 3: 运行测试**

Run: `pytest tests/dashboard/test_web.py -v -k scenario`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add src/android_dashboard/routes/system.py tests/dashboard/test_web.py
git commit -m "feat(forward): add scenario management routes"
```

---

### Task 10: UI 模板 — 场景管理页面

**Files:**
- Create: `src/android_dashboard/templates/forwarding_scenarios.html`
- Create: `src/android_dashboard/templates/forwarding_scenario_edit.html`
- Modify: `src/android_dashboard/templates/_forwarding_task_dialog.html`
- Modify: `src/android_dashboard/templates/_nav.html`

**Interfaces:**
- Consumes: 路由数据 from Task 9

- [ ] **Step 1: 创建场景管理页**

创建 `forwarding_scenarios.html`，按分类分组显示场景列表，展示阶段信息和统计数据，支持新建/编辑/启用禁用/删除操作。页面结构参照现有的 `forwarding_templates.html`。

- [ ] **Step 2: 创建场景编辑页**

创建 `forwarding_scenario_edit.html`，包含场景元数据编辑（名称、分类、描述）和阶段管理（新增/编辑/删除阶段，每阶段的 system_prompt、user_prompt、constraints 编辑区域），以及预览生成按钮。

- [ ] **Step 3: 修改任务创建对话框**

更新 `_forwarding_task_dialog.html`，将模板选择改为场景模式选择：自动进阶 / 指定场景 / 指定场景+阶段。

- [ ] **Step 4: 修改导航**

更新 `_nav.html`，将"模板管理"改为"场景管理"，链接指向 `/forwarding/scenarios`。

- [ ] **Step 5: 浏览器验证页面加载**

Run: Dashboard 启动后手动访问 `/forwarding/scenarios`，确认页面正常渲染。

- [ ] **Step 6: Commit**

```bash
git add src/android_dashboard/templates/forwarding_scenarios.html src/android_dashboard/templates/forwarding_scenario_edit.html src/android_dashboard/templates/_forwarding_task_dialog.html src/android_dashboard/templates/_nav.html
git commit -m "feat(forward): add scenario management UI pages"
```

---

### Task 11: 初始场景 Prompt 种子数据

**Files:**
- Modify: `src/android_dashboard/migrations/0011_scenario_templates.sql`

**Interfaces:**
- Consumes: 场景表 from Task 1

- [ ] **Step 1: 编写初始场景的阶段 prompt**

为每个种子场景编写 3 个阶段的 system_prompt 和 user_prompt，追加到 migration 文件的 INSERT 语句中。每个 prompt 描述角色定位、语气约束、内容方向。

示例（老朋友场景）：

```sql
INSERT OR IGNORE INTO forward_scenario_stages (scenario_slug, stage, stage_name, system_prompt, user_prompt) VALUES
('老朋友', 1, '打招呼',
 'You are an ordinary person writing an email to an old friend you haven''t been in touch with for years. Tone: warm, casual, slightly nostalgic — like a real person reaching out. No formal language, no marketing, no corporate tone. Keep the body between 50-120 words. Write in English.',
 'Write an email to an old friend. The scenario is you haven''t been in contact for a long time and want to say hi. Keep it casual and natural, like a text message but in email format.'),
('老朋友', 2, '聊近况',
 'You are an ordinary person exchanging emails with an old friend. This is the second email — you''ve already reconnected. Tone: more relaxed and familiar. Keep body between 60-150 words. Write in English.',
 'Write an email to an old friend, continuing from a previous catch-up. Talk about recent life, work, hobbies, or anything casual.'),
('老朋友', 3, '约见面',
 'You are an ordinary person who has been emailing with an old friend for a couple of rounds. The relationship is warmed up again. Tone: enthusiastic and casual. Keep body between 40-100 words. Write in English.',
 'Write an email to an old friend suggesting to meet up sometime. Keep it natural and casual.');
-- ... similarly write 2-3 stages for 网友, 同事, 同学, 旅行分享, 兴趣交流
```

- [ ] **Step 2: 验证 migration**

Run: `python -c "from android_dashboard.db import Database; from android_dashboard.migrations import apply_migrations; db = Database(':memory:'); apply_migrations(db); conn = db._connection; rows = conn.execute('SELECT scenario_slug, stage, stage_name FROM forward_scenario_stages ORDER BY scenario_slug, stage').fetchall(); print([(r[0],r[1],r[2]) for r in rows])"`
Expected: 每个场景有 2-3 个阶段

- [ ] **Step 3: Commit**

```bash
git add src/android_dashboard/migrations/0011_scenario_templates.sql
git commit -m "feat(forward): add initial scenario stage prompts as seed data"
```

---

### Task 12: App 启动集成 + 文档更新

**Files:**
- Modify: `src/android_dashboard/app.py` (初始化 ScenarioEngine 并注入 ForwardTaskService)
- Modify: `src/android_dashboard/operations/__init__.py` (如有命令入口变更)
- Modify: `docs/commands.md`
- Modify: `docs/dashboard_plan.md`

**Interfaces:**
- Consumes: `DashboardSettings.create_llm_provider()` from Task 4; `ScenarioEngine` from Task 6; `ForwardTaskService` from Task 7-8

- [ ] **Step 1: 在 app.py 中初始化 ScenarioEngine**

在 dashboard 启动时，从 settings 创建 LLM provider，构建 ScenarioEngine，注入到 ForwardTaskService：

```python
llm_provider = settings.create_llm_provider()
if llm_provider:
    from .scenario_engine import ScenarioEngine
    from .forward_repository import ScenarioRepository, AccountProgressRepository, MatchPhraseRepository
    scenario_engine = ScenarioEngine(
        ScenarioRepository(database),
        AccountProgressRepository(database),
        MatchPhraseRepository(database),
        llm_provider,
    )
else:
    scenario_engine = None

task_service = ForwardTaskService(database, ..., scenario_engine=scenario_engine)
```

- [ ] **Step 2: 更新 docs/commands.md**

在转发检测相关部分添加场景系统说明和 LLM 配置说明。

- [ ] **Step 3: 运行完整测试**

Run: `pytest -v`
Expected: 全部 PASS

- [ ] **Step 4: Commit**

```bash
git add src/android_dashboard/app.py docs/commands.md docs/dashboard_plan.md
git commit -m "feat(forward): integrate ScenarioEngine into app startup and update docs"
```
