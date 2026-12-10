# Local Android Account Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the complete local, read-only Android account production dashboard before changing or migrating any Feishu table.

**Architecture:** Upgrade the existing FastAPI/Jinja2 prototype into a modular single-host application. Feishu remains read-only in this plan; a versioned SQLite snapshot is published atomically, and a compatibility projection layer turns both current and target field shapes into stable dashboard views.

**Tech Stack:** Python 3.9+, FastAPI, Jinja2, HTMX-style partial responses, SQLite, Argon2id (`argon2-cffi`), pytest, FastAPI TestClient.

**Spec:** `docs/superpowers/specs/2026-09-01-android-account-dashboard-design.md`

## Global Constraints

- Preserve all existing uncommitted dashboard files and evolve them; do not revert unrelated workspace changes.
- This plan performs no Feishu create, update, delete, field-change, or migration apply operation.
- All Feishu tests use fake clients/openers and never access real services.
- Feishu is the business source of truth; SQLite is a local read model plus authentication, synchronization, migration-preview, and audit state.
- Synchronization is manual only, available to every logged-in user, and limited to one running full sync.
- A failed sync must preserve the previous current snapshot.
- Local accounts only: no self-registration and no Feishu login.
- Roles are exactly `admin` and `operator`; only administrators manage users and export audit or migration CSV files.
- Passwords, 2FA values, backup codes, card details, keys, tokens, and webhooks must not be fetched into or stored by the dashboard.
- Account aggregation uses `谷歌开发者账号池子.创建月份`; resource inventory does not default to month aggregation.
- Keep the “任务与系统” navigation entry, but expose no script scheduling or execution controls.
- Python command changes must update CLI `--help`, `docs/commands.md`, and affected tests in the same task.

## File Map

### Application Core

- `src/android_dashboard/config.py`: immutable environment and runtime settings.
- `src/android_dashboard/db.py`: SQLite connection and transaction factory.
- `src/android_dashboard/migrations.py`: ordered SQL migration loader and executor.
- `src/android_dashboard/migrations/0001_core.sql`: users, sessions, audit, sync, snapshots, and migration-preview tables.
- `src/android_dashboard/auth.py`: Argon2id password handling, sessions, CSRF, and role checks.
- `src/android_dashboard/repositories.py`: persistence interfaces for users, sessions, audit, sync runs, and snapshots.

### Feishu Read Model

- `src/android_dashboard/field_policy.py`: per-table field allowlist and sensitive-field rejection.
- `src/android_dashboard/sync.py`: read-only Feishu fetch and persisted single-run synchronization service.
- `src/android_dashboard/index.py`: normalized option, relation, field, and table access over a snapshot.
- `src/android_dashboard/projections/common.py`: projection row types and quality issue type.
- `src/android_dashboard/projections/email.py`: email acceptance, inventory, and shortage inputs.
- `src/android_dashboard/projections/ip.py`: IP attempt ordering and computed allocation state.
- `src/android_dashboard/projections/account.py`: account joins, readiness, lifecycle, registration, white-package, and protocol state.
- `src/android_dashboard/projections/resource.py`: credit-card and phone-card state.
- `src/android_dashboard/projection.py`: public composition API preserving `build_projection()`.
- `src/android_dashboard/query.py`: filtering, pagination, and overview aggregations.

### Web and CLI

- `src/android_dashboard/app.py`: application factory, middleware, exception handling, and router registration only.
- `src/android_dashboard/routes/auth.py`: login/logout and CSRF-protected user administration.
- `src/android_dashboard/routes/dashboard.py`: overview, accounts, account detail, and resources.
- `src/android_dashboard/routes/sync.py`: manual sync start/status/history.
- `src/android_dashboard/routes/system.py`: quality, preview export, audit, source definitions, and task placeholder.
- `src/android_dashboard/migration_preview.py`: migration classification and safe HTML/CSV generation.
- `src/android_dashboard/cli.py`: `serve`, `init-admin`, `import-snapshot`, and `migration-preview` commands.
- `src/android_dashboard/templates/base.html`: common document structure and navigation.
- `src/android_dashboard/templates/*.html`: focused operational pages and partials.
- `src/android_dashboard/templates/static/style.css`: responsive management-console styling.
- `src/android_dashboard/templates/static/dashboard.js`: sync polling and small progressive enhancements.

### Tests and Documentation

- `tests/dashboard/conftest.py`: database, user, client, and sanitized snapshot fixtures.
- `tests/dashboard/factories.py`: deterministic current-shape and target-shape Feishu payload builders.
- `tests/dashboard/test_db.py`: migrations and atomic snapshots.
- `tests/dashboard/test_auth.py`: password, session, CSRF, and role behavior.
- `tests/dashboard/test_sync.py`: allowlist, mutex, progress, failure, and publication.
- `tests/dashboard/test_projection_email_ip.py`: email/IP business rules.
- `tests/dashboard/test_projection_accounts.py`: account preparation and lifecycle rules.
- `tests/dashboard/test_web.py`: protected pages, account detail, filters, and system pages.
- `tests/dashboard/test_migration_preview.py`: preview categories and CSV safety.
- `tests/test_android_dashboard.py`: retain only public compatibility smoke tests or split its cases into the files above.
- `docs/dashboard.md`: local dashboard operations, security, backup, and limitations.
- `docs/commands.md`: exact CLI syntax and read/write behavior.
- `docs/project_structure.md`: dashboard package and local data responsibilities.
- `examples/data/dashboard_snapshot.example.json`: fictional, non-sensitive compatibility fixture.

---

### Task 1: Versioned SQLite Foundation

**Files:**
- Create: `src/android_dashboard/config.py`
- Modify: `src/android_dashboard/db.py`
- Create: `src/android_dashboard/migrations.py`
- Create: `src/android_dashboard/migrations/0001_core.sql`
- Modify: `pyproject.toml`
- Create: `tests/dashboard/test_db.py`

**Interfaces:**
- Produces: `DashboardSettings.from_env(db_path: str | Path | None = None) -> DashboardSettings`
- Produces: `Database.connect() -> sqlite3.Connection`
- Produces: `Database.transaction(immediate: bool = False) -> ContextManager[sqlite3.Connection]`
- Produces: `apply_migrations(database: Database) -> list[str]`
- Later tasks rely on `Database` and the tables created here.

- [ ] **Step 1: Add failing migration and transaction tests**

```python
def test_migrations_are_idempotent(tmp_path):
    database = Database(tmp_path / "dashboard.sqlite3")
    assert apply_migrations(database) == ["0001_core.sql"]
    assert apply_migrations(database) == []
    with database.connect() as connection:
        names = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
    assert {"users", "sessions", "audit_logs", "sync_runs",
            "snapshot_versions", "snapshot_tables", "dashboard_state",
            "migration_runs", "migration_items"} <= names


def test_transaction_rolls_back_on_error(tmp_path):
    database = Database(tmp_path / "dashboard.sqlite3")
    apply_migrations(database)
    with pytest.raises(RuntimeError):
        with database.transaction(immediate=True) as connection:
            connection.execute(
                "INSERT INTO users(username,password_hash,role,active,session_epoch,created_at,updated_at) "
                "VALUES ('broken','x','operator',1,0,'now','now')"
            )
            raise RuntimeError("stop")
    with database.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
```

- [ ] **Step 2: Run the tests and verify the expected import failure**

Run: `.venv/bin/pytest tests/dashboard/test_db.py -v`

Expected: FAIL because `DashboardSettings`, `Database`, and `apply_migrations` do not exist.

- [ ] **Step 3: Implement settings and the connection factory**

```python
@dataclass(frozen=True)
class DashboardSettings:
    db_path: Path = Path("local_data/dashboard.sqlite3")
    feishu_source: str = DEFAULT_SOURCE_URL
    session_hours: int = 12
    cookie_secure: bool = False

    @classmethod
    def from_env(cls, db_path: str | Path | None = None) -> "DashboardSettings":
        return cls(
            db_path=Path(db_path or os.getenv("DASHBOARD_DB", cls.db_path)),
            feishu_source=os.getenv("DASHBOARD_FEISHU_SOURCE", DEFAULT_SOURCE_URL),
            session_hours=int(os.getenv("DASHBOARD_SESSION_HOURS", "12")),
            cookie_secure=os.getenv("DASHBOARD_COOKIE_SECURE", "0") == "1",
        )
```

```python
@dataclass(frozen=True)
class Database:
    path: Path

    def connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        return connection

    @contextmanager
    def transaction(self, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        connection = self.connect()
        try:
            connection.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
```

- [ ] **Step 4: Add the first versioned SQL migration and runner**

Create `0001_core.sql` with the exact persistence boundary used by later tasks:

```sql
CREATE TABLE users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL COLLATE NOCASE UNIQUE,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('admin', 'operator')),
  active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
  session_epoch INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE sessions (
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  csrf_hash TEXT NOT NULL,
  session_epoch INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  last_seen_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
CREATE TABLE audit_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  actor_id INTEGER REFERENCES users(id),
  action TEXT NOT NULL,
  target TEXT NOT NULL,
  details_json TEXT NOT NULL,
  result TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE sync_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  actor_id INTEGER REFERENCES users(id),
  status TEXT NOT NULL CHECK (status IN ('running','completed','failed','interrupted')),
  stage TEXT NOT NULL,
  table_index INTEGER NOT NULL DEFAULT 0,
  table_count INTEGER NOT NULL DEFAULT 0,
  record_count INTEGER NOT NULL DEFAULT 0,
  source TEXT NOT NULL,
  snapshot_version_id INTEGER,
  error_summary TEXT,
  started_at TEXT NOT NULL,
  finished_at TEXT
);
CREATE UNIQUE INDEX one_running_sync ON sync_runs(status) WHERE status='running';
CREATE TABLE snapshot_versions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT NOT NULL,
  sync_run_id INTEGER REFERENCES sync_runs(id),
  status TEXT NOT NULL CHECK (status IN ('staging','current','superseded','failed')),
  source_json TEXT NOT NULL,
  table_count INTEGER NOT NULL DEFAULT 0,
  record_count INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  published_at TEXT
);
CREATE TABLE snapshot_tables (
  version_id INTEGER NOT NULL REFERENCES snapshot_versions(id) ON DELETE CASCADE,
  table_id TEXT NOT NULL,
  table_name TEXT NOT NULL,
  fields_json TEXT NOT NULL,
  records_json TEXT NOT NULL,
  PRIMARY KEY (version_id, table_name)
);
CREATE TABLE dashboard_state (
  id INTEGER PRIMARY KEY CHECK (id=1),
  current_snapshot_id INTEGER REFERENCES snapshot_versions(id)
);
INSERT INTO dashboard_state(id,current_snapshot_id) VALUES (1,NULL);
CREATE TABLE migration_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  snapshot_version_id INTEGER NOT NULL REFERENCES snapshot_versions(id),
  actor_id INTEGER REFERENCES users(id),
  status TEXT NOT NULL CHECK (status IN ('previewed','exported')),
  output_directory TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE migration_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  migration_run_id INTEGER NOT NULL REFERENCES migration_runs(id) ON DELETE CASCADE,
  table_name TEXT NOT NULL,
  record_id TEXT NOT NULL,
  locator TEXT NOT NULL,
  category TEXT NOT NULL,
  current_value TEXT NOT NULL,
  target_value TEXT NOT NULL,
  recommended_action TEXT NOT NULL,
  reason TEXT NOT NULL
);
```

The runner creates `schema_migrations` first, then applies each resource inside its own transaction and records the filename only after the SQL succeeds.

```python
def apply_migrations(database: Database) -> list[str]:
    applied: list[str] = []
    with database.connect() as connection:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(name TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
        )
        connection.commit()
        known = {row[0] for row in connection.execute("SELECT name FROM schema_migrations")}
        root = resources.files("android_dashboard").joinpath("migrations")
        for entry in sorted(root.iterdir(), key=lambda item: item.name):
            if entry.name.endswith(".sql") and entry.name not in known:
                name = entry.name.replace("'", "''")
                applied_at = utc_now().replace("'", "''")
                connection.executescript(
                    "BEGIN IMMEDIATE;\n"
                    + entry.read_text(encoding="utf-8")
                    + f"\nINSERT INTO schema_migrations(name,applied_at) VALUES ('{name}','{applied_at}');\n"
                    + "COMMIT;"
                )
                applied.append(entry.name)
    return applied
```

- [ ] **Step 5: Include SQL and template assets in the package**

Add to `pyproject.toml`:

```toml
[tool.setuptools.package-data]
android_dashboard = ["migrations/*.sql", "templates/*.html", "templates/partials/*.html", "templates/static/*"]
```

- [ ] **Step 6: Run database tests**

Run: `.venv/bin/pytest tests/dashboard/test_db.py -v`

Expected: all tests PASS.

- [ ] **Step 7: Commit the database foundation**

```bash
git add pyproject.toml src/android_dashboard/config.py src/android_dashboard/db.py src/android_dashboard/migrations.py src/android_dashboard/migrations/0001_core.sql tests/dashboard/test_db.py
git commit -m "feat: add versioned dashboard database"
```

---

### Task 2: Local Users, Sessions, and Audit Services

**Files:**
- Create: `src/android_dashboard/auth.py`
- Create: `src/android_dashboard/repositories.py`
- Create: `tests/dashboard/conftest.py`
- Create: `tests/dashboard/test_auth.py`
- Modify: `pyproject.toml`

**Interfaces:**
- Consumes: `Database` and core schema from Task 1.
- Produces: `UserRepository.create_user(username: str, password: str, role: Role) -> User`
- Produces: `UserRepository.authenticate(username: str, password: str) -> User | None`
- Produces: `UserRepository.set_active(user_id: int, active: bool) -> None`
- Produces: `UserRepository.reset_password(user_id: int, password: str) -> None`
- Produces: `SessionRepository.create(user: User, hours: int) -> SessionGrant`
- Produces: `SessionRepository.resolve(raw_token: str) -> User | None`
- Produces: `SessionRepository.verify_csrf(raw_token: str, csrf_token: str) -> bool`
- Produces: `AuditRepository.record(actor_id, action, target, details, result) -> int`

- [ ] **Step 1: Add Argon2 dependency and failing service tests**

Add `"argon2-cffi>=23.1,<26"` to project dependencies. Test exact role and session behavior:

```python
def test_passwords_are_argon2_hashed(database):
    users = UserRepository(database)
    user = users.create_user("admin", "correct horse battery staple", Role.ADMIN)
    assert user.password_hash.startswith("$argon2id$")
    assert users.authenticate("admin", "wrong") is None
    assert users.authenticate("admin", "correct horse battery staple").id == user.id


def test_disabling_user_invalidates_existing_session(database):
    users = UserRepository(database)
    sessions = SessionRepository(database)
    user = users.create_user("ops", "a sufficiently long password", Role.OPERATOR)
    grant = sessions.create(user, hours=12)
    assert sessions.resolve(grant.token).id == user.id
    users.set_active(user.id, False)
    assert sessions.resolve(grant.token) is None


def test_password_reset_invalidates_existing_session(database):
    users = UserRepository(database)
    sessions = SessionRepository(database)
    user = users.create_user("ops", "first sufficiently long password", Role.OPERATOR)
    grant = sessions.create(user, hours=12)
    users.reset_password(user.id, "second sufficiently long password")
    assert sessions.resolve(grant.token) is None
```

- [ ] **Step 2: Run tests to confirm missing services**

Run: `.venv/bin/pytest tests/dashboard/test_auth.py -v`

Expected: FAIL because repositories and role types are not implemented.

- [ ] **Step 3: Implement role, user, and secure password behavior**

```python
class Role(str, Enum):
    ADMIN = "admin"
    OPERATOR = "operator"


class PasswordService:
    def __init__(self) -> None:
        self._hasher = PasswordHasher()

    def hash(self, password: str) -> str:
        if len(password) < 12:
            raise ValueError("密码至少需要 12 个字符")
        return self._hasher.hash(password)

    def verify(self, encoded: str, password: str) -> bool:
        try:
            return self._hasher.verify(encoded, password)
        except VerifyMismatchError:
            return False
```

User disable and password reset must increment `session_epoch`; `SessionRepository.resolve()` must join `users` and reject inactive, expired, or epoch-mismatched sessions.

- [ ] **Step 4: Implement random server-side sessions and CSRF**

```python
@dataclass(frozen=True)
class SessionGrant:
    token: str
    csrf_token: str
    expires_at: str


def token_digest(value: str) -> str:
    return hashlib.sha256(value.encode("ascii")).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)
```

Store only digests in SQLite. Use a fixed 12-hour expiry from settings; do not silently extend sessions on reads.

- [ ] **Step 5: Implement structured audit writes**

`details` must be JSON generated by `json.dumps(..., ensure_ascii=False, sort_keys=True)` and reject keys matching `password`, `secret`, `2fa`, `backup`, `token`, or `webhook` case-insensitively.

Add shared fixtures with explicit credentials and no production data:

```python
@pytest.fixture
def database(tmp_path):
    value = Database(tmp_path / "dashboard.sqlite3")
    apply_migrations(value)
    return value


@pytest.fixture
def admin_user(database):
    return UserRepository(database).create_user("admin", "admin password 123", Role.ADMIN)


@pytest.fixture
def operator_user(database):
    return UserRepository(database).create_user("operator", "operator password 123", Role.OPERATOR)


@pytest.fixture
def csrf_form():
    return lambda client: {"csrf_token": client.cookies["dashboard_csrf"]}
```

- [ ] **Step 6: Run auth tests**

Run: `.venv/bin/pytest tests/dashboard/test_auth.py -v`

Expected: all tests PASS.

- [ ] **Step 7: Commit auth services**

```bash
git add pyproject.toml src/android_dashboard/auth.py src/android_dashboard/repositories.py tests/dashboard/conftest.py tests/dashboard/test_auth.py
git commit -m "feat: add local dashboard authentication"
```

---

### Task 3: Protected Web Application and User Administration

**Files:**
- Modify: `src/android_dashboard/app.py`
- Create: `src/android_dashboard/routes/__init__.py`
- Create: `src/android_dashboard/routes/auth.py`
- Create: `src/android_dashboard/templates/base.html`
- Modify: `src/android_dashboard/templates/login.html`
- Create: `src/android_dashboard/templates/users.html`
- Create: `tests/dashboard/test_web_auth.py`

**Interfaces:**
- Consumes: `DashboardSettings`, `Database`, user/session/audit repositories.
- Produces: `create_app(settings: DashboardSettings, *, client_factory: Callable[[], FeishuClient] = FeishuClient) -> FastAPI`
- Produces: `require_user(request: Request) -> User`
- Produces: `require_admin(request: Request) -> User`
- Produces: `validate_csrf(request: Request, submitted: str) -> None`

- [ ] **Step 1: Write failing route and authorization tests**

```python
def test_all_business_pages_require_login(client):
    for path in ("/", "/accounts", "/emails", "/ips", "/resources", "/system"):
        assert client.get(path, follow_redirects=False).status_code == 303


def test_login_sets_opaque_session_not_username(client, admin_user):
    response = client.post(
        "/login", data={"username": "admin", "password": "admin password 123"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    cookie = response.cookies["dashboard_session"]
    assert "admin" not in cookie
    assert len(cookie) >= 32


def test_operator_cannot_manage_users(operator_client):
    assert operator_client.get("/system/users").status_code == 403
```

- [ ] **Step 2: Run tests and confirm the old cookie authentication fails them**

Run: `.venv/bin/pytest tests/dashboard/test_web_auth.py -v`

Expected: FAIL because current login uses environment credentials and a username cookie.

- [ ] **Step 3: Replace the application-global SQLite connection with request-scoped repositories**

```python
def create_app(settings: DashboardSettings, *, client_factory=FeishuClient) -> FastAPI:
    database = Database(settings.db_path)
    apply_migrations(database)
    app = FastAPI(title="Android 账号生产看板")
    app.state.settings = settings
    app.state.database = database
    app.state.client_factory = client_factory
    app.include_router(auth_router)
    return app
```

The app factory must not create a default user or accept `admin/change-me`.

- [ ] **Step 4: Implement login, logout, auth dependencies, and CSRF checks**

Successful login sets `dashboard_session` as `HttpOnly` and `dashboard_csrf` as a non-HttpOnly same-site cookie. Every POST except `/login` must compare form/header CSRF with the cookie and stored digest.

```python
def require_admin(request: Request) -> User:
    user = require_user(request)
    if user.role is not Role.ADMIN:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user
```

Record successful and failed login attempts and logout events in `audit_logs`; failed-login details contain only the submitted username and request result.

- [ ] **Step 5: Implement complete local user administration**

The admin page must create users, switch active status, and reset passwords. Each action validates CSRF, forbids disabling the last active administrator, invalidates affected sessions, and writes an audit entry without password values.

- [ ] **Step 6: Run web-auth tests**

Run: `.venv/bin/pytest tests/dashboard/test_web_auth.py -v`

Expected: all tests PASS.

- [ ] **Step 7: Commit protected web authentication**

```bash
git add src/android_dashboard/app.py src/android_dashboard/routes src/android_dashboard/templates/base.html src/android_dashboard/templates/login.html src/android_dashboard/templates/users.html tests/dashboard/test_web_auth.py
git commit -m "feat: protect dashboard with local roles"
```

---

### Task 4: Sensitive-Field Policy and Atomic Snapshot Repository

**Files:**
- Create: `src/android_dashboard/field_policy.py`
- Modify: `src/android_dashboard/repositories.py`
- Modify: `src/android_dashboard/sync.py`
- Create: `tests/dashboard/test_snapshot.py`

**Interfaces:**
- Produces: `allowed_fields(table_name: str) -> tuple[str, ...]`
- Produces: `sanitize_snapshot(payload: dict[str, Any]) -> dict[str, Any]`
- Produces: `SnapshotRepository.publish(payload: dict[str, Any], source: str, sync_run_id: int | None) -> int`
- Produces: `SnapshotRepository.current() -> Snapshot | None`
- Produces: `SnapshotRepository.get(version_id: int) -> Snapshot`
- Produces: `SnapshotRepository.import_local(payload: dict[str, Any], actor_id: int | None, *, partial: bool = False) -> int`

- [ ] **Step 1: Write failing allowlist and publication tests**

```python
def test_snapshot_drops_sensitive_fields():
    payload = {"tables": [{"name": "Gmail池子", "records": [{"record_id": "r1", "fields": {
        "邮箱": "demo@example.invalid", "密码": "never-store", "2fa": "never-store"
    }}]}]}
    clean = sanitize_snapshot(payload)
    fields = clean["tables"][0]["records"][0]["fields"]
    assert fields == {"邮箱": "demo@example.invalid"}


def test_publish_switches_current_snapshot_atomically(snapshot_repository):
    first = snapshot_repository.publish({"tables": []}, "fixture", None)
    second = snapshot_repository.publish({"tables": [{"name": "Gmail池子", "records": []}]}, "fixture", None)
    assert snapshot_repository.current().id == second
    assert snapshot_repository.get(first).status == "superseded"
```

- [ ] **Step 2: Run tests to confirm missing policy and repository methods**

Run: `.venv/bin/pytest tests/dashboard/test_snapshot.py -v`

Expected: FAIL because the allowlist and atomic publisher do not exist.

- [ ] **Step 3: Define the explicit table allowlist**

The constant must cover these tables and only the fields required by the spec:

```python
ALLOWED_FIELDS = {
    "谷歌开发者账号池子": ("谷歌账号系列", "账号状态", "账号类型", "账号来源", "开发者邮箱", "账号国家", "账号序列号", "创建月份", "账号是否可用", "异常备注"),
    "安卓账号囤积进度表": ("账号", "账号关联", "账号阶段", "当前账号进度", "创建月份", "囤积月份目标", "料子进展", "Gmail准备", "住宅IP", "信用卡申请", "养号进度", "账号注册进度", "白包状态", "缺失步骤"),
    "新安卓料子池": ("公司名称", "映射谷歌账号", "邓白氏编码", "域名", "官网", "人员信息", "公司英文名称", "公司英文地址", "城市", "省份", "邮政编码", "是否有效", "风控状态", "备注"),
    "Gmail池子": ("邮箱", "关联Google账号", "提前登录谷歌账号", "Gmail来源", "国家", "邮箱渠道", "是否可用", "原始是否可用", "验收状态（系统）", "绑定日期", "囤积月份", "ip", "邮箱检查记录", "备注"),
    "邮箱检查表": ("编号", "映射谷歌账号", "关联 Gmail", "邮箱", "邮箱账号", "提前登录邮箱", "ip", "住宅IP管理池", "开始时间", "第一天结果", "第二天结果", "验收状态（系统）", "整体状态", "原始整体状态", "第一天进度", "原始第一天进度", "风控状态", "地区", "邮箱来源", "ip渠道", "待补关联", "备注"),
    "邮箱进度表": ("编号", "邮箱账号", "映射谷歌账号", "ip", "整体状态", "养号状态", "养号开始时间", "养号结束时间", "第一天进度", "第二天改绑操作", "第三天改密码", "邮箱废弃", "提前登录邮箱", "人工标记", "备注"),
    "住宅IP管理池": ("住宅IP信息", "ip", "IP国家", "是否可用", "绑定的谷歌账号", "账号序列号", "账号情况", "来源", "提前登录的谷歌账号", "邮箱占用状态（系统）", "备注"),
    "注册进度": ("账号", "关联", "当前进度", "前期准备", "官网", "官网域名", "公司名称", "公司英文地址", "邓白氏", "Google邮箱", "审核月份", "安全等级", "备注"),
    "白包开发进度": ("账号", "关联账号", "包类型", "产品原始文档", "Logo和五图", "协议压缩包", "儿童协议", "删除协议", "安卓产品文档", "隐私\\用户协议\\儿童", "域名", "包名", "仓库地址", "当前进度", "提审月份"),
    "信用卡": ("绑定的谷歌账号", "信用卡状态", "账号状态", "发卡地区", "发卡渠道"),
    "手机卡管理": ("账号关联", "盒子编号", "安卓账号", "盒子位置", "渠道来源", "激活时间", "最近一次续期时间", "新英国卡下次续期时间", "续费状态", "异常备注", "账号是否可用"),
}
```

Reject unknown tables from the read model and strip unlisted fields from field definitions and records.

- [ ] **Step 4: Implement version publication in one immediate transaction**

```python
def publish(self, payload: dict[str, Any], source: str, sync_run_id: int | None) -> int:
    clean = sanitize_snapshot(payload)
    with self.database.transaction(immediate=True) as connection:
        version_id = self._insert_version(connection, source, sync_run_id, status="staging")
        self._insert_tables(connection, version_id, clean["tables"])
        self._validate_required_tables(connection, version_id)
        previous = self._current_id(connection)
        connection.execute("UPDATE snapshot_versions SET status='superseded' WHERE id=?", (previous,))
        connection.execute("UPDATE snapshot_versions SET status='current' WHERE id=?", (version_id,))
        connection.execute("UPDATE dashboard_state SET current_snapshot_id=? WHERE id=1", (version_id,))
    return version_id
```

Handle `previous is None` without issuing a meaningless update. Validation must require all tables named in `ALLOWED_FIELDS` for Feishu syncs; local fixture import may opt into a declared partial fixture mode.

- [ ] **Step 5: Run snapshot tests**

Run: `.venv/bin/pytest tests/dashboard/test_snapshot.py -v`

Expected: all tests PASS.

- [ ] **Step 6: Commit the snapshot boundary**

```bash
git add src/android_dashboard/field_policy.py src/android_dashboard/repositories.py src/android_dashboard/sync.py tests/dashboard/test_snapshot.py
git commit -m "feat: publish sanitized dashboard snapshots"
```

---

### Task 5: Persisted Manual Feishu Synchronization

**Files:**
- Modify: `src/android_dashboard/sync.py`
- Create: `src/android_dashboard/routes/sync.py`
- Modify: `src/android_dashboard/app.py`
- Create: `tests/dashboard/test_sync.py`

**Interfaces:**
- Consumes: `FeishuClient`, `SnapshotRepository`, `AuditRepository`, and field allowlist.
- Produces: `fetch_feishu_snapshot(client, source, progress=None) -> dict[str, Any]`
- Produces: `SyncService.start(actor_id: int, *, run_async: bool = True) -> SyncStartResult`
- Produces: `SyncService.run(sync_run_id: int) -> None`
- Produces: `SyncService.get(sync_run_id: int) -> SyncRun`
- Produces routes: `POST /sync/start`, `GET /sync/{run_id}`, `GET /system/syncs`.

- [ ] **Step 1: Write failing sync behavior tests**

```python
def test_only_one_sync_can_start(sync_service):
    first = sync_service.start(actor_id=1, run_async=False)
    second = sync_service.start(actor_id=1, run_async=False)
    assert first.status == "running"
    assert second.status == "already_running"
    assert second.run_id == first.run_id


def test_failed_sync_preserves_current_snapshot(sync_service, snapshot_repository, failing_client):
    original = snapshot_repository.import_local({"tables": []}, actor_id=1, partial=True)
    sync_service.client_factory = lambda: failing_client
    started = sync_service.start(actor_id=1, run_async=False)
    sync_service.run(started.run_id)
    assert snapshot_repository.current().id == original
    assert sync_service.get(started.run_id).status == "failed"


def test_fetch_requests_only_allowed_fields(fake_feishu_client):
    fetch_feishu_snapshot(fake_feishu_client, "wiki-token")
    assert "密码" not in fake_feishu_client.requested_fields["Gmail池子"]
    assert "2fa" not in fake_feishu_client.requested_fields["邮箱进度表"]


@pytest.mark.parametrize("client_fixture", ["admin_client", "operator_client"])
def test_admin_and_operator_can_both_start_sync(request, client_fixture, csrf_form):
    client = request.getfixturevalue(client_fixture)
    assert client.post("/sync/start", data=csrf_form(client)).status_code == 202


def test_missing_required_table_fails_without_publication(sync_service, incomplete_client):
    started = sync_service.start(actor_id=1, run_async=False)
    sync_service.run(started.run_id)
    assert sync_service.get(started.run_id).status == "failed"
    assert "缺少必需表" in sync_service.get(started.run_id).error_summary
```

- [ ] **Step 2: Run sync tests and verify failure**

Run: `.venv/bin/pytest tests/dashboard/test_sync.py -v`

Expected: FAIL because synchronization is still process-local and reads all record fields.

- [ ] **Step 3: Make Feishu reads use the allowlist**

For each source table, intersect configured allowed names with the actual field definitions, pass the result as `field_names` to `get_bitable_records()`, and include only those field definitions in the snapshot.

```python
requested = [name for name in allowed_fields(table_name) if name in actual_names]
records = list(client.get_bitable_records(
    app_token, table_id, text_field_as_array=True, field_names=requested
))
```

- [ ] **Step 4: Persist sync acquisition, progress, completion, and interruption**

Acquire the single-running constraint inside `BEGIN IMMEDIATE`. Persist stage, table index, table count, record count, actor, timestamps, and a sanitized error summary. On application startup, change leftover `running` rows to `interrupted`.

- [ ] **Step 5: Add authenticated sync routes**

Every logged-in role can start and view syncs. Starting uses the submitted CSRF token. Return `202` for a new run and `200` with the existing run ID if one is already running; unauthorized API calls return `401`, not a JSON body with HTTP 200.

- [ ] **Step 6: Run sync tests**

Run: `.venv/bin/pytest tests/dashboard/test_sync.py -v`

Expected: all tests PASS.

- [ ] **Step 7: Commit manual synchronization**

```bash
git add src/android_dashboard/sync.py src/android_dashboard/routes/sync.py src/android_dashboard/app.py tests/dashboard/test_sync.py
git commit -m "feat: add atomic manual dashboard sync"
```

---

### Task 6: Snapshot Index and Email/IP Projection

**Files:**
- Create: `src/android_dashboard/index.py`
- Create: `src/android_dashboard/projections/__init__.py`
- Create: `src/android_dashboard/projections/common.py`
- Create: `src/android_dashboard/projections/email.py`
- Create: `src/android_dashboard/projections/ip.py`
- Modify: `src/android_dashboard/projection.py`
- Create: `tests/dashboard/test_projection_email_ip.py`
- Create: `tests/dashboard/factories.py`

**Interfaces:**
- Produces: `SnapshotIndex(payload)` with `records(table)`, `field(table, record, name)`, `display(table, field, value)`, and `linked_ids(value)`.
- Produces: `project_emails(index: SnapshotIndex) -> tuple[list[EmailRow], list[QualityIssue]]`
- Produces: `project_ips(index: SnapshotIndex, emails: list[EmailRow]) -> tuple[list[IpRow], list[QualityIssue]]`
- Preserves: `build_projection(payload: dict[str, Any]) -> dict[str, Any]` as the public composition function.
- Test factories produce `old_shape_payload()`, `new_shape_payload()`, and `project_ip_fixture()` with fictional record IDs and addresses.

- [ ] **Step 1: Add failing compatibility and business-rule tests**

Add deterministic builders in `tests/dashboard/factories.py`; all addresses use reserved example ranges/domains:

```python
def old_shape_payload(gmail_status: str, checks: list[dict[str, str]]) -> dict[str, Any]:
    return {"tables": [
        {"name": "Gmail池子", "records": [{"record_id": "gmail-1", "fields": {"邮箱": "a@example.invalid", "是否可用": gmail_status}}]},
        {"name": "邮箱检查表", "records": [{"record_id": f"check-{i}", "fields": {"提前登录邮箱": "a@example.invalid", **fields}} for i, fields in enumerate(checks, 1)]},
        {"name": "住宅IP管理池", "records": []},
    ]}


def new_shape_payload(day1: str, day2: str) -> dict[str, Any]:
    return {"tables": [
        {"name": "Gmail池子", "records": [{"record_id": "gmail-1", "fields": {"邮箱": "a@example.invalid"}}]},
        {"name": "邮箱检查表", "records": [{"record_id": "check-1", "fields": {
            "关联 Gmail": [{"record_id": "gmail-1"}], "第一天结果": day1, "第二天结果": day2,
            "ip": "192.0.2.1", "开始时间": 1788192000000,
        }}]},
        {"name": "住宅IP管理池", "records": [{"record_id": "ip-1", "fields": {"ip": "192.0.2.1", "是否可用": "可用"}}]},
    ]}
```

`project_ip_fixture(attempts, bound)` builds the same three tables, creates one check record per supplied state with increasing `开始时间`, sets the IP account relation when `bound=True`, calls `build_projection()`, and returns `SimpleNamespace(**result["ips"][0])`.

```python
def test_old_available_without_two_day_evidence_is_historical():
    result = build_projection(old_shape_payload(gmail_status="可用", checks=[]))
    assert result["emails"][0]["state"] == "历史可用"


def test_new_two_day_results_make_email_formally_available():
    result = build_projection(new_shape_payload(day1="通过", day2="通过"))
    assert result["emails"][0]["state"] == "可用"


@pytest.mark.parametrize(("attempts", "bound", "expected"), [
    (["不可用"], False, "可分配第2个邮箱"),
    (["可用"], False, "已占用待绑定"),
    (["不可用", "不可用"], False, "不可用"),
    (["不可用", "检查中"], False, "检查中（第2个）"),
    (["不可用", "不可用", "不可用"], False, "超限异常"),
    ([], True, "已绑定账号"),
])
def test_ip_state_machine(attempts, bound, expected):
    assert project_ip_fixture(attempts=attempts, bound=bound).state == expected
```

- [ ] **Step 2: Run projection tests and verify old fuzzy behavior fails**

Run: `.venv/bin/pytest tests/dashboard/test_projection_email_ip.py -v`

Expected: FAIL on formal two-day evidence, direct-link preference, or IP state labels.

- [ ] **Step 3: Implement normalized snapshot access**

`SnapshotIndex` must resolve option IDs from field metadata, preserve record IDs, normalize text/list/dict forms, and expose direct link record IDs without flattening them into display text.

```python
def linked_ids(value: Any) -> tuple[str, ...]:
    values = value if isinstance(value, list) else [value]
    return tuple(
        str(item.get("record_id") or item.get("id"))
        for item in values if isinstance(item, dict) and (item.get("record_id") or item.get("id"))
    )
```

- [ ] **Step 4: Implement evidence-based email states with target-first fallback**

Use `关联 Gmail` and `第一天结果`/`第二天结果` first. Use current text/lookup fields only to locate historical candidates. Never turn `邮箱状态正常` or old `可用` into formal inventory without two explicit passes. Emit `QualityIssue(code="ambiguous_email_match", ...)` for zero/multiple fallback matches.

- [ ] **Step 5: Implement deterministic IP attempt ordering**

Order direct check relations by `开始时间`, then `record_id`. If two historical checks lack enough information to determine order, return `待确认` and emit `ambiguous_ip_attempt_order`; more than two checks always returns `超限异常`.

- [ ] **Step 6: Run email/IP projection tests**

Run: `.venv/bin/pytest tests/dashboard/test_projection_email_ip.py -v`

Expected: all tests PASS.

- [ ] **Step 7: Commit email and IP projections**

```bash
git add src/android_dashboard/index.py src/android_dashboard/projections src/android_dashboard/projection.py tests/dashboard/test_projection_email_ip.py
git commit -m "feat: compute email and IP dashboard states"
```

---

### Task 7: Account Readiness, Lifecycle, and Resource Projection

**Files:**
- Create: `src/android_dashboard/projections/account.py`
- Create: `src/android_dashboard/projections/resource.py`
- Modify: `src/android_dashboard/projection.py`
- Modify: `src/android_dashboard/query.py`
- Create: `tests/dashboard/test_projection_accounts.py`
- Modify: `tests/dashboard/factories.py`

**Interfaces:**
- Consumes: `SnapshotIndex`, projected emails/IPs, and `QualityIssue`.
- Produces: `project_accounts(index, emails, ips) -> tuple[list[AccountRow], list[QualityIssue]]`
- Produces: `project_resources(index) -> tuple[list[CardRow], list[PhoneRow], list[QualityIssue]]`
- Produces each `AccountRow` with `record_id`, `account`, `month`, `lifecycle`, `preparation`, `registration`, `white_package`, `protocol`, `next_action`, and `blockers`.
- Test factories produce `complete_account_payload`, `account_payload`, `set_material_domain()`, `set_pool_month()`, `set_target_month()`, `remove_white_package_and_protocol()`, `project_card_fixture()`, and `project_phone_fixture()`.

- [ ] **Step 1: Add failing readiness and lifecycle tests**

Extend `tests/dashboard/factories.py` with a relation-first account fixture. It uses these fixed records and relations:

```python
ACCOUNT_IDS = {
    "pool": "pool-1", "progress": "progress-1", "material": "material-1",
    "gmail": "gmail-1", "email_progress": "email-progress-1", "ip": "ip-1",
    "card": "card-1", "registration": "registration-1", "white": "white-1",
}


def set_field(payload: dict[str, Any], table: str, record_id: str, field: str, value: Any) -> None:
    source = next(item for item in payload["tables"] if item["name"] == table)
    record = next(item for item in source["records"] if item["record_id"] == record_id)
    record["fields"][field] = value


def set_material_domain(payload: dict[str, Any], value: str) -> None:
    set_field(payload, "新安卓料子池", ACCOUNT_IDS["material"], "域名", value)


def set_pool_month(payload: dict[str, Any], value: str) -> None:
    set_field(payload, "谷歌开发者账号池子", ACCOUNT_IDS["pool"], "创建月份", value)


def set_target_month(payload: dict[str, Any], value: str) -> None:
    set_field(payload, "安卓账号囤积进度表", ACCOUNT_IDS["progress"], "囤积月份目标", value)
```

`complete_account_payload` links every child to `pool-1`, supplies all current material required fields, two passed email checks, completed email progress, a valid bound IP, a bound card, completed registration, and all white-package agreement/release fields. `remove_white_package_and_protocol()` replaces the white table records with an empty list. Resource fixture helpers create only the developer-pool/card or developer-pool/phone tables and return the first projected row as `SimpleNamespace`.

```python
def test_registration_ready_requires_exactly_five_items(complete_account_payload):
    account = build_projection(complete_account_payload)["accounts"][0]
    assert account["registration_ready"] is True
    assert account["blockers"] == []


def test_white_package_and_protocol_do_not_block_registration(complete_account_payload):
    remove_white_package_and_protocol(complete_account_payload)
    account = build_projection(complete_account_payload)["accounts"][0]
    assert account["registration_ready"] is True


def test_domain_is_host_purchase_requirement(complete_account_payload):
    set_material_domain(complete_account_payload, "")
    account = build_projection(complete_account_payload)["accounts"][0]
    assert account["registration_ready"] is False
    assert "Host未购买" in account["blockers"]


def test_month_comes_only_from_developer_pool(account_payload):
    set_pool_month(account_payload, "2026-08")
    set_target_month(account_payload, "2026-09")
    assert build_projection(account_payload)["accounts"][0]["month"] == "2026-08"
```

- [ ] **Step 2: Add failing resource-state tests**

```python
@pytest.mark.parametrize(("bound", "account_state", "expected"), [
    (False, "", "待使用"),
    (True, "待处理", "已预占"),
    (True, "准备状态", "已使用"),
    (True, "封号", "已使用"),
])
def test_credit_card_state(bound, account_state, expected):
    assert project_card_fixture(bound, account_state).state == expected


def test_phone_card_stays_bound_until_manual_release():
    assert project_phone_fixture(account_state="封号", linked=True).state == "已绑定"
```

- [ ] **Step 3: Run tests and confirm incomplete current projection**

Run: `.venv/bin/pytest tests/dashboard/test_projection_accounts.py -v`

Expected: FAIL because the current projection does not join all five prerequisites.

- [ ] **Step 4: Implement relation-first account joins and readiness**

```python
required = {
    "material": material.valid and material.required_fields_complete,
    "email": email.acceptance == "可用" and email.progress_state == "彻底完成" and email.nurture_state == "完成养号",
    "ip": ip.base_state == "可用" and ip.bound_account_id == account.record_id,
    "card": card.bound_account_id == account.record_id and not card.duplicate and not card.abnormal,
    "host": bool(material.domain.strip()),
}
registration_ready = all(required.values())
```

Fallback account-name joins are permitted only when unique and must emit a quality issue. Lifecycle `注册官网阶段` and `养号阶段-【Gmail】` display as migration candidates for `准备状态`; plain `待处理` remains `待处理` unless reliable preparation activity exists.

- [ ] **Step 5: Implement registration, white-package, and protocol state**

Keep raw `注册进度.当前进度` options. Preserve `白包开发进度.当前进度` without inventing a separate review field. Compute `white_submission_ready` only when registration is complete, white package is ready, and all required agreement/release material fields are present.

- [ ] **Step 6: Implement card and phone state without automatic release**

Cards bound to any non-`待处理` account are `已使用`; account failure does not make them available. Phone cards remain `已绑定` while a relation exists, regardless of account state.

- [ ] **Step 7: Run account projection tests**

Run: `.venv/bin/pytest tests/dashboard/test_projection_accounts.py -v`

Expected: all tests PASS.

- [ ] **Step 8: Commit account and resource projections**

```bash
git add src/android_dashboard/projections/account.py src/android_dashboard/projections/resource.py src/android_dashboard/projection.py src/android_dashboard/query.py tests/dashboard/test_projection_accounts.py
git commit -m "feat: project account readiness and resources"
```

---

### Task 8: Operational Dashboard Pages and Account Detail

**Files:**
- Create: `src/android_dashboard/routes/dashboard.py`
- Modify: `src/android_dashboard/app.py`
- Modify: `src/android_dashboard/templates/_nav.html`
- Modify: `src/android_dashboard/templates/dashboard.html`
- Modify: `src/android_dashboard/templates/accounts.html`
- Create: `src/android_dashboard/templates/account_detail.html`
- Modify: `src/android_dashboard/templates/emails.html`
- Modify: `src/android_dashboard/templates/ips.html`
- Modify: `src/android_dashboard/templates/resources.html`
- Modify: `src/android_dashboard/templates/static/style.css`
- Create: `tests/dashboard/test_web.py`

**Interfaces:**
- Consumes: current snapshot repository and `build_projection()`.
- Produces routes: `/`, `/accounts`, `/accounts/{record_id}`, `/emails`, `/ips`, `/resources`.
- Produces all page filters through validated query parameters with a maximum page size of 200.

- [ ] **Step 1: Write failing page-content and detail tests**

```python
def test_overview_shows_confirmed_metrics(logged_in_client):
    response = logged_in_client.get("/")
    assert response.status_code == 200
    for label in ("可用邮箱", "邮箱缺口", "准备阻塞", "注册待处理", "白包审核中", "协议缺失", "可用IP", "可用信用卡", "可用手机卡"):
        assert label in response.text


def test_account_detail_shows_parallel_preparation(logged_in_client, account_record_id):
    response = logged_in_client.get(f"/accounts/{account_record_id}")
    assert response.status_code == 200
    for label in ("料子", "邮箱/养号", "IP", "Host/官网", "信用卡", "白包", "协议"):
        assert label in response.text


def test_missing_account_is_404(logged_in_client):
    assert logged_in_client.get("/accounts/missing").status_code == 404
```

- [ ] **Step 2: Run web tests and confirm missing detail/metrics**

Run: `.venv/bin/pytest tests/dashboard/test_web.py -v`

Expected: FAIL because the prototype lacks account detail and complete metrics.

- [ ] **Step 3: Move business routes out of `app.py`**

`app.py` must only construct services, configure templates/static files, register routers, and install error handling. Route functions obtain the current successful snapshot and never call Feishu directly.

- [ ] **Step 4: Build the overview and account pages**

Overview metrics must match section 11.1 of the spec. Account list columns are lifecycle, creation month, five registration prerequisites, registration, white package, protocol, next action, and blockers. Account detail uses unframed full-width sections; no nested cards and no sensitive fields.

- [ ] **Step 5: Build resource pages with stable filters**

Email rows show two-day acceptance, linked account, check progress, and historical/quality flags. IP rows show base state, computed allocation state, attempt count, linked account, country, and source. Card/phone rows use record-safe labels, not full card or phone numbers.

- [ ] **Step 6: Make templates responsive and accessible**

Use semantic headings, form labels, visible keyboard focus, adequate contrast, responsive table overflow, fixed-size status badges, and no viewport-scaled font sizes. Keep cards at 8px radius or less and do not nest cards.

- [ ] **Step 7: Run dashboard page tests**

Run: `.venv/bin/pytest tests/dashboard/test_web.py -v`

Expected: all tests PASS.

- [ ] **Step 8: Commit operational pages**

```bash
git add src/android_dashboard/app.py src/android_dashboard/routes/dashboard.py src/android_dashboard/templates src/android_dashboard/query.py tests/dashboard/test_web.py
git commit -m "feat: complete local dashboard views"
```

---

### Task 9: Data Quality and Migration Preview Artifacts

**Files:**
- Create: `src/android_dashboard/migration_preview.py`
- Modify: `src/android_dashboard/status.py`
- Create: `src/android_dashboard/routes/system.py`
- Modify: `src/android_dashboard/templates/quality.html`
- Create: `src/android_dashboard/templates/migration_preview.html`
- Create: `src/android_dashboard/templates/audit.html`
- Create: `src/android_dashboard/templates/system.html`
- Create: `src/android_dashboard/templates/tasks.html`
- Create: `tests/dashboard/test_migration_preview.py`

**Interfaces:**
- Produces: `build_migration_preview(payload: dict[str, Any]) -> MigrationPreview`
- Produces: `write_preview_html(preview, destination: Path) -> Path`
- Produces: `write_confirmation_csv(preview, destination: Path) -> Path`
- Produces routes: `/quality`, `/quality/preview`, `/quality/preview.csv`, `/system`, `/system/audit`, `/tasks`.
- Produces routes: `/sources` and `/system/audit.csv`.

- [ ] **Step 1: Write failing classification and safe-export tests**

```python
def test_preview_uses_confirmed_categories(snapshot_payload):
    preview = build_migration_preview(snapshot_payload)
    assert set(preview.counts) == {
        "可自动映射", "无法匹配", "重复关联", "IP超限", "状态冲突"
    }


def test_confirmation_csv_has_fixed_action_column(tmp_path, preview):
    path = write_confirmation_csv(preview, tmp_path / "confirmation.csv")
    rows = list(csv.DictReader(path.open(encoding="utf-8-sig")))
    assert rows[0].keys() >= {"table", "record_id", "category", "current_value", "target_value", "recommended_action", "confirmed_action", "reason"}
    assert rows[0]["confirmed_action"] == ""


def test_csv_escapes_spreadsheet_formulas(tmp_path):
    preview = preview_with_identity("=HYPERLINK(\"bad\")")
    path = write_confirmation_csv(preview, tmp_path / "confirmation.csv")
    assert "'=HYPERLINK" in path.read_text(encoding="utf-8-sig")
```

Define the security fixture using the same production dataclasses:

```python
def preview_with_identity(identity: str) -> MigrationPreview:
    item = MigrationItem(
        table="Gmail池子", record_id="gmail-1", locator=identity,
        category="状态冲突", current_value="历史可用", target_value="待确认",
        recommended_action="人工确认", reason="缺少两天检查证据",
    )
    return MigrationPreview(counts={"状态冲突": 1}, items=[item])
```

- [ ] **Step 2: Run preview tests and verify current JSON-only implementation fails**

Run: `.venv/bin/pytest tests/dashboard/test_migration_preview.py -v`

Expected: FAIL because current preview lacks row categories and HTML/CSV artifacts.

- [ ] **Step 3: Implement deterministic migration item classification**

Each item includes table, record ID, non-secret locator, category, old value, proposed value, recommendation, and reason. Categories are mutually exclusive with precedence: `IP超限`, `重复关联`, `状态冲突`, `无法匹配`, then `可自动映射`.

- [ ] **Step 4: Implement HTML and UTF-8 BOM CSV outputs**

Write artifacts below `local_data/android_dashboard/migrations/<run-id>/`. Escape HTML, neutralize CSV cells beginning with `=`, `+`, `-`, or `@`, and never include fields rejected by `field_policy.py`.

- [ ] **Step 5: Add quality, audit, and task-placeholder routes**

All logged-in users can view quality summaries. Only administrators can download confirmation CSV and audit CSV. `/tasks` contains status `暂未开放` and no schedule, command, parameter, or run buttons.

`/sources` retains the current source catalog but updates it to the compatibility rules in the approved spec. `/system/audit` paginates audit rows; `/system/audit.csv` exports the same filtered rows and returns 403 to operators.

- [ ] **Step 6: Run preview and web tests**

Run: `.venv/bin/pytest tests/dashboard/test_migration_preview.py tests/dashboard/test_web.py -v`

Expected: all tests PASS.

- [ ] **Step 7: Commit quality and preview pages**

```bash
git add src/android_dashboard/migration_preview.py src/android_dashboard/status.py src/android_dashboard/routes/system.py src/android_dashboard/templates/quality.html src/android_dashboard/templates/migration_preview.html src/android_dashboard/templates/audit.html src/android_dashboard/templates/system.html src/android_dashboard/templates/tasks.html tests/dashboard/test_migration_preview.py
git commit -m "feat: add dashboard migration preview"
```

---

### Task 10: CLI, Documentation, and End-to-End Verification

**Files:**
- Modify: `src/android_dashboard/cli.py`
- Modify: `src/android_dashboard/__main__.py`
- Modify: `docs/dashboard.md`
- Modify: `docs/commands.md`
- Modify: `docs/project_structure.md`
- Modify: `examples/data/dashboard_snapshot.example.json`
- Modify: `examples/config/.env.example`
- Modify: `tests/test_android_dashboard.py`
- Modify: `tests/test_command_documentation.py`

**Interfaces:**
- Produces commands:
  - `android-account-dashboard serve [--db PATH] [--host HOST] [--port PORT] [--snapshot PATH]`
  - `android-account-dashboard init-admin --username USER [--db PATH]`
  - `android-account-dashboard import-snapshot PATH [--db PATH]`
  - `android-account-dashboard migration-preview --output-dir PATH [--db PATH]`
- Preserves `python -m android_dashboard` as the same CLI entry.

- [ ] **Step 1: Write failing CLI contract tests**

```python
@pytest.mark.parametrize("command", ["serve", "init-admin", "import-snapshot", "migration-preview"])
def test_dashboard_subcommand_help(command, capsys):
    with pytest.raises(SystemExit) as exc:
        dashboard_main([command, "--help"])
    assert exc.value.code == 0
    assert "--db" in capsys.readouterr().out


def test_init_admin_prompts_instead_of_accepting_password_argument(monkeypatch, tmp_path):
    answers = iter(["admin password 123", "admin password 123"])
    monkeypatch.setattr("android_dashboard.cli.getpass.getpass", lambda _: next(answers))
    assert dashboard_main(["init-admin", "--username", "admin", "--db", str(tmp_path / "db.sqlite3")]) == 0
```

- [ ] **Step 2: Run CLI tests and verify the old parser fails**

Run: `.venv/bin/pytest tests/test_android_dashboard.py tests/test_command_documentation.py -v`

Expected: FAIL because the current CLI has no subcommands or database-backed admin initialization.

- [ ] **Step 3: Implement CLI subcommands without secret-bearing arguments**

Use `getpass.getpass()` for the initial administrator and confirmation. `serve --snapshot` imports the fixture as a local partial snapshot before starting; it never triggers Feishu writes. `migration-preview` uses the current SQLite snapshot and writes HTML/CSV to the explicit output directory.

- [ ] **Step 4: Update command and dashboard documentation**

Document exact options, role behavior, manual synchronization, sensitive-field policy, SQLite backup/restore, current read-only Feishu behavior, and the task placeholder. Remove `DASHBOARD_USERNAME` and `DASHBOARD_PASSWORD` instructions. All examples use fictional values.

The environment example contains only `DASHBOARD_DB`, `DASHBOARD_FEISHU_SOURCE`, `DASHBOARD_SESSION_HOURS`, and `DASHBOARD_COOKIE_SECURE`; administrator passwords are never configured in environment variables.

- [ ] **Step 5: Replace the example snapshot with complete fictional relationships**

The fixture must include all required source tables, record IDs, direct-link target-shape examples, old-field compatibility examples, no passwords/2FA/backup codes, one ready account, one blocked account, one historical email, one formally available email, all IP state cases, and card/phone resource cases.

- [ ] **Step 6: Run command help and focused dashboard tests**

Run: `.venv/bin/android-account-dashboard --help`

Expected: lists `serve`, `init-admin`, `import-snapshot`, and `migration-preview`.

Run: `.venv/bin/pytest tests/dashboard tests/test_android_dashboard.py tests/test_command_documentation.py -v`

Expected: all tests PASS.

- [ ] **Step 7: Run the full project test suite**

Run: `.venv/bin/pytest`

Expected: all tests PASS without network access.

- [ ] **Step 8: Start the local dashboard with the fixture**

Run: `.venv/bin/android-account-dashboard init-admin --username admin --db local_data/dashboard-qa.sqlite3`

Expected: prompts twice for a password and creates the first administrator without printing it.

Run: `.venv/bin/android-account-dashboard serve --db local_data/dashboard-qa.sqlite3 --snapshot examples/data/dashboard_snapshot.example.json --host 127.0.0.1 --port 8765`

Expected: server listens at `http://127.0.0.1:8765` and remains running for browser verification.

- [ ] **Step 9: Perform browser visual and interaction QA**

Verify at 1440x900 and 390x844: login, overview, account filters, account detail, email/IP/resource tables, quality preview, sync status, user management, audit export authorization, and task placeholder. Confirm no overlapping text, blank tables caused by layout, horizontal viewport overflow outside table containers, sensitive values, or operation controls that write Feishu.

- [ ] **Step 10: Inspect the final diff and commit documentation**

Run: `git diff --check`

Expected: no whitespace errors.

Run: `git status --short`

Expected: only files intentionally changed by this implementation plus pre-existing unrelated user changes.

```bash
git add src/android_dashboard/cli.py src/android_dashboard/__main__.py docs/dashboard.md docs/commands.md docs/project_structure.md examples/config/.env.example examples/data/dashboard_snapshot.example.json tests/test_android_dashboard.py tests/test_command_documentation.py
git commit -m "docs: document local Android dashboard"
```

## Completion Boundary

This plan is complete when the local dashboard is fully usable against the current Feishu structure, all users authenticate locally, manual synchronization is atomic and read-only, all confirmed metrics and detail views work, migration preview artifacts are available, and the task entry is visibly unavailable.

Do not modify Feishu fields or apply historical migration as part of this plan. After this plan passes business review, create a separate implementation plan for Feishu field changes and confirmed historical migration using the preview produced here.
