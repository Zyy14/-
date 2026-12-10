---
id: 01-project-archive
title: 老项目自动归档——删中间图层 + 成品转 WebP，按时间后台触发
depends_on: []
max_retries: 3
---

## 背景 / 目标
`outputs/` 已 829M、`uploads/` 269M，单项目约 86M。构成实测（以 357ed3c867 为例）：
成品图（顶层 `*.png`）29M / 34%，`_layers/`（重合成中间图层）54M / **63%**，
`_bg_cache/` 3M。`_layers/` 唯一用途是 `orchestrator.recompose_single`（结果页
「即时调整」纯 PIL 重放，`has_layers()` 缺失时返回 `NO_LAYERS`，前端提示用「重试」
重新生成）。全局 `outputs/_bg_previews/` 25M 是纯共享缓存，可随时清。

目标：加一套「老项目归档」逻辑降低磁盘占用——
1. **删中间图层**：归档时删项目内 `_layers/` + `_bg_cache/`（省单项目 ~63%）；
   代价是该项目失去「即时调整」，仍可「重试」重新生成（已与用户确认接受）。
2. **成品转 WebP**：把顶层成品 `*.png` 转 WebP（照片类通常压到 1/3~1/5），
   删原 PNG。单项目成品从 29M 降到约 6~10M。
3. **按时间后台自动触发**：项目「最后活跃」= `max(uploads/<pid>/meta.json mtime,
   outputs/<pid>/ 顶层成品图最新 mtime)`，超过 `ARCHIVE_AGE_DAYS`（默认 5）未活跃 →
   归档。**只取 meta mtime 会误判**——实测最大项目 5171519b85 的 meta 停在 07-15
   但 07-17 还在出图（生成/recompose 不回写 meta.json），故必须并入成品 mtime。

关键约束：成品转 WebP 后后缀变了，代码里所有硬编码 `.png` 的成品触点都会断，
必须同批改（见改动点 2）。归档是**破坏性 + 不可逆**操作（删原 PNG/图层），
故：① 幂等、可重入；② 单项目内先转好 WebP 校验成功再删 PNG（先备后删）；
③ 提供手动 dry-run 预览；④ 后台线程复用既有 `WERKZEUG_RUN_MAIN=="true"` 守卫，
不引新依赖。归档不动 `uploads/`（原图保留，重新生成要用）。

## 具体改动点
- [1] 新建 `core/archiver.py`（纯逻辑 + IO，不 import app）：
  - `last_active_ts(pid) -> float`：`max(uploads/<pid>/meta.json mtime,
    outputs/<pid>/*.png 顶层成品最新 mtime)`；两者都缺 → 返回 0。
  - `list_archivable(age_days) -> list[dict]`：遍历 `config.OUTPUT_DIR` 下非 `_` 前缀
    子目录，算 `now - last_active_ts > age_days*86400` 的项目，返回
    `[{pid, last_active, output_bytes, layers_bytes, product_pngs}]`（供 dry-run）。
  - `archive_project(pid, *, transcode=True, drop_layers=True, quality=82) -> dict`：
    单项目归档，**幂等**：
    a. `drop_layers`：删 `outputs/<pid>/_layers/` + `_bg_cache/`（`shutil.rmtree
       ignore_errors=True`）。
    b. `transcode`：对顶层每个 `*.png` 成品，用 PIL 存同名 `.webp`（RGB 直存，
       RGBA 先合到白底再存，`method=6, quality=82`）；**存成功且新文件存在**再
       `unlink()` 原 PNG。任一步异常 → 跳过该文件不删 PNG（先备后删，不丢数据）。
       已是 `.webp`（重入）→ 跳过。
    c. 写 `outputs/<pid>/.archived.json`（`{ts, age_days, freed_bytes, transcoded,
       layers_dropped}`）作归档标记，便于审计 + 避免重复处理。
    d. 返回 `{pid, freed_bytes, transcoded_count, layers_dropped, skipped}`。
  - `run_archive_sweep(age_days, dry_run) -> dict`：dry_run 只回 `list_archivable`；
    否则逐个 `archive_project`，汇总 `{scanned, archived, total_freed_bytes, items}`。
  - `purge_bg_previews() -> int`：删全局 `outputs/_bg_previews/` 下 `*.png`（纯缓存），
    返回删除字节数。归档 sweep 末尾顺带调一次。
  （验收：`.venv/bin/python -m pytest tests/test_archiver.py`）

- [2] 改 `app.py` 全部成品「假设 .png」的触点，兼容 WebP（成品从 png→webp 后
  画廊/预览/删除/下载不断）。逐处：
  - `_FNAME_RE`（app.py:73）：把结尾 `\.png$` 改 `\.(?:png|webp|jpe?g)$`。
  - `_list_outputs`（app.py:98）：`pdir.glob("*.png")` 改为遍历
    `("*.png","*.webp","*.jpg","*.jpeg")` 或用 `iterdir()` + 后缀白名单
    `{.png,.webp,.jpg,.jpeg}`（与既有 `ALLOWED_EXT` app.py:68 对齐）。
  - `serve_output`（app.py:3878）：`suffix != ".png"` 改为 `suffix not in
    {".png",".webp",".jpg",".jpeg"}`。
  - `api_delete`（app.py:3827）：同上放宽后缀判断。
  - 下载 zip（app.py:3798-3805）：arcname 的 `en{page}.png` 改为按真实后缀
    `en{page}{Path(it["filename"]).suffix}`（webp 内容不再套错 .png 名）。
  （验收：`.venv/bin/python -m pytest tests/test_gallery_api.py tests/test_download_api.py`
  ——拿不准的测试名先用 `grep -rln "_list_outputs\|serve_output\|api_delete\|/api/gallery\|/api/download" tests/` 反查纳入。）

- [3] 改 `app.py` 加归档端点（放在 `api_project_delete` 附近，复用 APIError 风格）：
  - `POST /api/archive/preview`：body `{age_days?}`（缺省读 env）→ 调
    `run_archive_sweep(age_days, dry_run=True)`，返回可归档清单 + 预计释放字节。
  - `POST /api/archive/run`：body `{age_days?, pids?}`。给 `pids` 则只归档指定项目
    （手动挑），否则按 age 全扫。调 `run_archive_sweep(..., dry_run=False)`。
    这是破坏性操作，返回归档结果汇总。
  （验收：`.venv/bin/python -m pytest tests/test_archive_api.py`）

- [4] 新建 `core/archive_scheduler.py`，对齐 `core/review_scheduler.py` /
  `core/feishu_import_scheduler.py` 的守护线程写法（后台 daemon thread + 每日定点
  或每 N 小时跑一次 `run_archive_sweep(dry_run=False)`）：
  - `start_scheduler()`：读 env `ARCHIVE_ENABLED`（默认关，首次上线保守——**默认
    dry-run 只记日志不删**，验证几天再开）、`ARCHIVE_AGE_DAYS`（默认 5）、
    `ARCHIVE_RUN_TIME`（默认 04:10，避 :00/:30，与其它定时任务错峰）。
  - 到点调 sweep，结果写 `logs/`（结构对齐现有定时任务日志）。
  在 `app.py` `__main__` 的 `WERKZEUG_RUN_MAIN=="true"` 守卫块（app.py:4127）内
  加一行 `start_scheduler()`（**唯一启动点**，遵 docs/定时任务规范.md）。
  （验收：`.venv/bin/python -c "import core.archive_scheduler"` 能导入不炸；
  `grep -rln "archive_scheduler" tests/` 若有测试则纳入。）

- [5] 更新文档：`docs/` 下新增或就近补一节「项目归档」说明触发条件（age + 活跃
  定义）、env 开关（ARCHIVE_ENABLED/ARCHIVE_AGE_DAYS/ARCHIVE_RUN_TIME）、
  归档代价（失去即时调整、成品转 WebP 不可逆）、手动 preview/run 端点用法；
  在「定时任务规范.md」补 archive_scheduler 一行。`.env.example` 加三个 env 注释。

- [6] 新建 `tests/test_archiver.py`：用 `tmp_path` monkeypatch `config.OUTPUT_DIR`/
  `UPLOAD_DIR`，造假项目（顶层 png + `_layers/` + meta.json）覆盖：
  ① `last_active_ts` 取 meta 与成品 mtime 的 max；② `archive_project` 删图层、
  png→webp、原 png 消失、webp 可被 PIL 打开、写 `.archived.json`；③ 幂等——
  再跑一次不炸、不重复转（已 webp 跳过）；④ transcode 中途失败（造只读/坏图）
  时**不删原 png**（先备后删保证）；⑤ RGBA png 合白底后转 webp 不透明穿帮；
  ⑥ `list_archivable` 只挑超龄项目、跳过 `_` 前缀目录。

## 验收标准
<!-- 改动触及 新建 core/archiver.py + core/archive_scheduler.py + app.py 的成品后缀触点/归档端点。直接上游测试见下。 -->
- `.venv/bin/python -m pytest tests/test_archiver.py` 全绿（含幂等 + 先备后删 + RGBA 用例）
- 无回归：`.venv/bin/python -m pytest tests/test_archiver.py tests/test_archive_api.py`
  再加 `grep -rln "_list_outputs\|serve_output\|/api/gallery\|/api/download\|/api/delete" tests/`
  命中的画廊/下载/删除相关测试，全绿（证明成品后缀放宽后既有功能零回归）
- dry-run：`POST /api/archive/preview` 返回的可归档清单里，07-15 那批但 07-17 仍出图的
  项目**不在**清单中（活跃定义 max(meta, 成品 mtime) 生效，不误判）
- 手动 `POST /api/archive/run {pids:[某老项目]}` 后：该项目 `_layers/` 消失、顶层成品
  变 `.webp`、画廊仍能列出并预览该项目的图、下载 zip 内是可打开的 webp
- 默认 env 下（ARCHIVE_ENABLED 未开）后台线程**不执行破坏性删除**，只记 dry-run 日志

## 执行摘要
