# 准备阶段控制台 MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在本机用 Vue3 + FastAPI 搭好准备阶段控制台 MVP：侧边栏、四段进度条、按批次折叠卡、弹窗新建批次、本机跑 OCR/压缩并 SSE 看进度、下载证件/待查表、全局日志（按批次）、SOS 占位。

**Architecture:** FastAPI 包一层现有 `main.py`（subprocess + 日志文件 + SSE），SQLite 存批次元数据；Vue3 控制台只调 API。不改 OCR/企查查/邓白氏业务逻辑。

**Tech Stack:** Vue 3 + Vite + TypeScript + Vue Router + Pinia + Element Plus；FastAPI + uvicorn + SQLite；SSE。

**Spec:** `docs/superpowers/specs/2026-09-03-prep-stage-console-design.md`

## Global Constraints

- 现有 `main.py` / `import_external_result.py` / `prepare_duns_apply.py` **只调用、不重写**
- 任务在本机跑；默认同时只跑一个 OCR 重任务
- MVP **不做**：企查查上传回填、邓白氏真跑、飞书双向、页内表格预览（UI 可灰显/占位）
- 仓库若尚无 git：跳过各任务末尾 commit；有 git 再按步骤提交
- Python 用项目 `venv/`；前端 Node 18+

## File Structure

```
料子处理/
  app/
    __init__.py
    main.py                 # FastAPI 入口、CORS、挂载路由
    db.py                   # SQLite 连接与建表
    models.py               # Pydantic 模型
    batch_store.py          # 批次 CRUD
    jobs.py                 # 子进程跑 OCR、写日志、进度
    routers/
      batches.py
      logs.py
      sos.py
    requirements-web.txt    # fastapi uvicorn ...
  web/
    package.json
    vite.config.ts
    index.html
    src/
      main.ts
      App.vue
      router/index.ts
      stores/batches.ts
      api/client.ts
      layouts/AppLayout.vue
      views/PrepHome.vue
      views/LogsView.vue
      components/StageProgress.vue
      components/BatchCard.vue
      components/NewBatchDialog.vue
      components/SosDrawer.vue
  data/                     # batches.db、logs/（运行时生成，gitignore）
  scripts/dev.sh            # 一键起前后端（可选）
```

---

### Task 1: FastAPI 骨架 + 健康检查

**Files:**
- Create: `app/__init__.py`
- Create: `app/main.py`
- Create: `app/requirements-web.txt`
- Modify: `requirements.txt`（或仅维护 `app/requirements-web.txt`，在文件头注明 `pip install -r app/requirements-web.txt`）
- Test: `app/tests/test_health.py`

**Interfaces:**
- Produces: `create_app() -> FastAPI`；`GET /api/health` → `{"ok": true}`

- [ ] **Step 1: 写失败测试**

```python
# app/tests/test_health.py
from fastapi.testclient import TestClient
from app.main import create_app

def test_health():
    client = TestClient(create_app())
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True}
```

- [ ] **Step 2: 跑测试确认失败**

Run: `cd /Users/yangyuxin/Desktop/料子处理 && ./venv/bin/pip install fastapi uvicorn httpx -q && ./venv/bin/pytest app/tests/test_health.py -v`  
Expected: FAIL（模块不存在）

- [ ] **Step 3: 最小实现**

```python
# app/requirements-web.txt
fastapi>=0.115.0
uvicorn[standard]>=0.30.0
httpx>=0.27.0
pytest>=8.0.0

# app/__init__.py
# empty

# app/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

def create_app() -> FastAPI:
    app = FastAPI(title="料子准备阶段控制台")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health():
        return {"ok": True}

    return app

app = create_app()
```

- [ ] **Step 4: 跑测试确认通过**

Run: `./venv/bin/pip install -r app/requirements-web.txt -q && ./venv/bin/pytest app/tests/test_health.py -v`  
Expected: PASS

- [ ] **Step 5: Commit（若有 git）**

```bash
git add app/requirements-web.txt app/__init__.py app/main.py app/tests/test_health.py
git commit -m "feat(app): FastAPI health endpoint skeleton"
```

---

### Task 2: SQLite 批次存储

**Files:**
- Create: `app/db.py`
- Create: `app/batch_store.py`
- Create: `app/models.py`
- Test: `app/tests/test_batch_store.py`
- Create: `data/.gitkeep`

**Interfaces:**
- Consumes: 项目根目录下 `data/batches.db`
- Produces:
  - `init_db(path: Path) -> None`
  - `create_batch(name, tag, material_dir, zip_start, skip_compress) -> Batch`
  - `list_batches() -> list[Batch]`
  - `get_batch(id: str) -> Batch | None`
  - `update_batch_fields(id: str, **fields) -> Batch`
  - Pydantic `Batch`：`id, name, tag, material_dir, zip_start, skip_compress, stage, prep_status(dict), artifact_paths(dict), created_at, updated_at`

- [ ] **Step 1: 写失败测试**

```python
# app/tests/test_batch_store.py
from pathlib import Path
from app.db import init_db
from app import batch_store

def test_create_and_list(tmp_path: Path, monkeypatch):
    db = tmp_path / "t.db"
    monkeypatch.setenv("BATCHES_DB", str(db))
    init_db(db)
    b = batch_store.create_batch(
        name="9月第一批次",
        tag="9月第一批",
        material_dir="料子资源/9月第一批次料子",
        zip_start="t760",
        skip_compress=False,
    )
    assert b.name == "9月第一批次"
    assert b.stage == "prep"
    assert b.prep_status["ocr"] == "idle"
    rows = batch_store.list_batches()
    assert len(rows) == 1
    assert rows[0].id == b.id
```

- [ ] **Step 2: 跑测试确认失败**

Run: `./venv/bin/pytest app/tests/test_batch_store.py -v`  
Expected: FAIL

- [ ] **Step 3: 实现 db + models + batch_store**

`Batch.prep_status` 默认：

```python
{
  "ocr": "idle",          # idle|running|done|failed
  "query_list": "idle",
  "qcc_import": "idle",
  "duns": "idle",
  "aftersales": "idle",
  "ocr_progress": 0,
  "duns_progress": 0,
}
```

`stage` 默认 `"prep"`。用 `sqlite3` 标准库即可；JSON 字段用 `json.dumps` 存 `prep_status` / `artifact_paths`。

`BATCHES_DB` 环境变量可覆盖路径，默认 `Path(__file__).resolve().parents[1] / "data" / "batches.db"`。

- [ ] **Step 4: 跑测试确认通过**

Run: `./venv/bin/pytest app/tests/test_batch_store.py -v`  
Expected: PASS

- [ ] **Step 5: Commit（若有 git）**

```bash
git add app/db.py app/models.py app/batch_store.py app/tests/test_batch_store.py data/.gitkeep
git commit -m "feat(app): SQLite batch store"
```

---

### Task 3: 批次 REST API

**Files:**
- Create: `app/routers/batches.py`
- Modify: `app/main.py`（`include_router`，启动时 `init_db`）
- Test: `app/tests/test_batches_api.py`

**Interfaces:**
- Consumes: `batch_store.create_batch`, `list_batches`, `get_batch`
- Produces:
  - `GET /api/batches` → `list[Batch]`
  - `POST /api/batches` body `{name, tag, material_dir, zip_start, skip_compress?}` → `Batch`
  - `GET /api/batches/{id}` → `Batch`

- [ ] **Step 1: 写失败测试**

```python
def test_create_batch_api(tmp_path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    from app.main import create_app
    from app.db import init_db
    init_db(tmp_path / "t.db")
    client = TestClient(create_app())
    r = client.post("/api/batches", json={
        "name": "测试批",
        "tag": "测试批",
        "material_dir": "料子资源/x",
        "zip_start": "t760",
        "skip_compress": True,
    })
    assert r.status_code == 200
    assert r.json()["name"] == "测试批"
    r2 = client.get("/api/batches")
    assert len(r2.json()) == 1
```

- [ ] **Step 2: 跑测试确认失败 → 实现 router → 再跑通过**

Router 挂载：`app.include_router(batches.router, prefix="/api")`。

- [ ] **Step 3: Commit（若有 git）**

```bash
git add app/routers/batches.py app/main.py app/tests/test_batches_api.py
git commit -m "feat(app): batch list/create API"
```

---

### Task 4: OCR 任务子进程 + 日志文件 + SSE

**Files:**
- Create: `app/jobs.py`
- Modify: `app/routers/batches.py`（`POST .../jobs`, `GET .../events`）
- Modify: `app/batch_store.py`（更新 prep_status、artifact_paths）
- Test: `app/tests/test_jobs.py`（用假脚本代替真 OCR）

**Interfaces:**
- Consumes: 项目根、`venv/bin/python`、`main.py`
- Produces:
  - `start_ocr_job(batch_id: str) -> None`（后台线程）
  - 命令：  
    `python main.py --dir {material_dir} --tag {tag} --start {zip_start} --yes`  
    若 `skip_compress`：加 `--skip-compress`，且不要传 `--start`（或按 main.py 实际参数：skip 时不加 start）
  - 日志写到 `data/logs/{batch_id}/{job_id}.log`
  - `GET /api/batches/{id}/events`：SSE，事件类型 `log` | `progress` | `status` | `done` | `error`
  - 完成后扫描 `output/证件信息_{tag}_*.xlsx`、`待查询企业_{tag}_*.xlsx` 写入 `artifact_paths`

- [ ] **Step 1: 写失败测试（假脚本）**

用 `tmp_path` 造一个打印几行再退出 0 的 `fake_main.py`，monkeypatch `jobs.MAIN_PY` 指向它；断言：

1. `POST /api/batches/{id}/jobs` body `{"type":"ocr"}` → 200  
2. 等短时间后 `get_batch` 的 `prep_status["ocr"] == "done"`  
3. 日志文件非空  

- [ ] **Step 2: 实现 `jobs.py`**

要点：

- 全局 `threading.Lock`：已有 `running` 则 409
- 线程内 `subprocess.Popen`，逐行读 stdout/stderr 追加日志并广播给 SSE 订阅者
- 进度：无精确百分比时，`ocr=running` + 用日志行数估一个 0–95，结束置 100；`prep_status.query_list` 在产物出现后标 `done`
- `main.py` 的 cwd 必须是项目根

- [ ] **Step 3: 实现 SSE**

```python
# 伪代码
async def events(batch_id: str):
    queue = asyncio.Queue()
    subscribe(batch_id, queue)
    try:
        yield {"event": "status", "data": json.dumps(batch)}
        while True:
            msg = await queue.get()
            yield msg
    finally:
        unsubscribe(batch_id, queue)
```

- [ ] **Step 4: 测试通过后 Commit**

```bash
git commit -m "feat(app): OCR job runner with SSE"
```

---

### Task 5: 产物下载 API

**Files:**
- Modify: `app/routers/batches.py`
- Test: `app/tests/test_artifacts.py`

**Interfaces:**
- Produces: `GET /api/batches/{id}/artifacts/{name}`  
  `name` ∈ `id_info` | `query_list`（映射 `artifact_paths` 键）  
  返回 `FileResponse`；无文件 404

- [ ] **Step 1: 测试造临时 xlsx 路径写入 batch → GET 返回 200 且 content-type 合理**
- [ ] **Step 2: 实现并 Commit**

```bash
git commit -m "feat(app): download batch artifacts"
```

---

### Task 6: 全局日志 API

**Files:**
- Create: `app/routers/logs.py`
- Modify: `app/main.py`
- Test: `app/tests/test_logs_api.py`

**Interfaces:**
- Produces: `GET /api/logs?batch_id=` →  
  `[{batch_id, batch_name, job_id, path, mtime, preview_tail}]`  
  扫描 `data/logs/**/*.log`；`preview_tail` 最后 20 行

- [ ] **Step 1: 测试写两份假日志 → 列表按批次过滤**
- [ ] **Step 2: 实现并 Commit**

```bash
git commit -m "feat(app): global logs API by batch"
```

---

### Task 7: SOS 占位 API

**Files:**
- Create: `app/routers/sos.py`
- Modify: `app/main.py`
- Test: `app/tests/test_sos.py`

**Interfaces:**
- Produces:
  - `GET /api/sos/messages` → 内存列表（进程内）
  - `POST /api/sos/messages` body `{text}` → 追加 `{id, text, source:"ui", created_at}`
- MVP 不接飞书；注释标明第二期

- [ ] **Step 1–3: 测试 + 实现 + Commit**

```bash
git commit -m "feat(app): SOS placeholder messages API"
```

---

### Task 8: Vue3 项目骨架 + 布局

**Files:**
- Create: `web/`（`npm create vite@latest web -- --template vue-ts`）
- Add deps: `vue-router@4 pinia element-plus @element-plus/icons-vue axios`
- Create: `web/src/router/index.ts`, `layouts/AppLayout.vue`, `api/client.ts`, `main.ts` 接入 Element Plus

**Interfaces:**
- Produces: 路由 `/` → PrepHome（先空页）, `/logs` → LogsView（先空页）
- Axios `baseURL: 'http://127.0.0.1:8000'`

- [ ] **Step 1: 脚手架**

```bash
cd /Users/yangyuxin/Desktop/料子处理
npm create vite@latest web -- --template vue-ts
cd web && npm i && npm i vue-router@4 pinia element-plus @element-plus/icons-vue axios
```

- [ ] **Step 2: `AppLayout.vue`**

- 左侧 `el-menu`：准备阶段、注册阶段（disabled 或占位）、全局日志
- 可折叠（`el-aside` + 折叠按钮）
- 右侧主区 `<router-view />`
- 右下角粉色圆形 SOS 按钮（先 `el-drawer` 空壳）

- [ ] **Step 3: 本地验证**

Run: 终端 A `./venv/bin/uvicorn app.main:app --reload --port 8000`  
终端 B `cd web && npm run dev`  
浏览器打开 Vite 地址，应看到侧栏与 SOS 球

- [ ] **Step 4: Commit**

```bash
git add web/
git commit -m "feat(web): Vue3 layout with sidebar and SOS stub"
```

---

### Task 9: 进度条 + 批次卡 + 新建弹窗 + 跑 OCR

**Files:**
- Create: `web/src/stores/batches.ts`
- Create: `web/src/components/StageProgress.vue`
- Create: `web/src/components/BatchCard.vue`
- Create: `web/src/components/NewBatchDialog.vue`
- Create: `web/src/views/PrepHome.vue`
- Modify: `web/src/components/SosDrawer.vue`（接占位 API 发消息）

**Interfaces:**
- Consumes: `/api/batches`, `POST /jobs`, `EventSource /events`, artifacts 下载链接
- `StageProgress`：四段（准备/养号占位/注册/商店占位）；把 `stage==='prep'` 的批次名渲染为气泡
- `BatchCard`：`el-collapse-item`；五行按钮：查看/下载走 `window.open` 到 artifacts URL；上传/邓白氏/售后 MVP `disabled` 或提示「第二期」
- `NewBatchDialog`：字段 name/tag/material_dir/zip_start/skip_compress → POST → 可选立刻 `POST .../jobs {type:ocr}`
- SSE：更新 store 中该批次 `prep_status`

- [ ] **Step 1: 实现 store + 三个组件 + PrepHome**
- [ ] **Step 2: 手工验收**

1. 新建批次（可用 `--skip-compress` 小目录或已有小样本）  
2. 卡上显示 running  
3. 完成后可下载 `id_info` / `query_list`  
4. 进度条准备段出现批次名  

- [ ] **Step 3: Commit**

```bash
git commit -m "feat(web): prep home with batch cards and OCR run"
```

---

### Task 10: 全局日志页 + 开发启动说明

**Files:**
- Create: `web/src/views/LogsView.vue`
- Create: `scripts/dev.sh`
- Create: `docs/superpowers/plans/README-dev.md`（或在 `web/README.md` 写启动方式）
- Modify: 根目录 `.gitignore` 增加 `data/batches.db`, `data/logs/`, `web/node_modules/`, `web/dist/`

**Interfaces:**
- `LogsView`：`el-table` 按 `batch_name` 分组或筛选；点行展开 `preview_tail`；可链到完整下载 `GET` 原始 log（可选加 `GET /api/logs/raw?path=`，MVP 用 preview 即可）

- [ ] **Step 1: 实现 LogsView，侧栏可进入**
- [ ] **Step 2: `scripts/dev.sh`**

```bash
#!/usr/bin/env bash
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
./venv/bin/uvicorn app.main:app --reload --port 8000 &
BPID=$!
cd web && npm run dev &
FPID=$!
trap "kill $BPID $FPID 2>/dev/null" EXIT
wait
```

- [ ] **Step 3: 端到端按 Spec §10 验收打勾**
- [ ] **Step 4: Commit**

```bash
git commit -m "feat(web): logs page and dev script"
```

---

## Spec Coverage（自检）

| Spec 要求 | Task |
|---|---|
| Vue3 + FastAPI + Element Plus | 1, 8 |
| 侧边栏四阶段可折叠 | 8 |
| 四段进度条 + 批次气泡 | 9 |
| 新建批次弹窗 | 9 |
| 本机 OCR/压缩 + 进度 | 4, 9 |
| 查看/下载证件与待查表 | 5, 9 |
| 按批次折叠卡 | 9 |
| 全局日志按批次 | 6, 10 |
| SOS 占位 | 7, 8–9 |
| 企查查上传 / 邓白氏 / 飞书 | MVP 明确不做（卡上禁用） |
| 注册阶段 | 侧栏占位（Task 8） |

## Placeholder 扫描

无 TBD；第二期能力在 UI 上 disabled 并文案标明。

---

Plan complete and saved to `docs/superpowers/plans/2026-09-03-prep-stage-console-mvp.md`.

**执行方式二选一：**

1. **Subagent-Driven（推荐）** — 每个 Task 开一个新子代理，我在中间验收  
2. **Inline Execution** — 本会话按 executing-plans 连续做，设检查点  

你要哪种？