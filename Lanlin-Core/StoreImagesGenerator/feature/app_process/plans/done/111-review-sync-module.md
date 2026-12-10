---
id: 111-review-sync-module
title: 新模块 core/review_sync.py（状态映射 + 读飞书表 + 写回 selection）
depends_on: [109-package-name-plumbing, 110-selection-review-field]
max_retries: 3
---

## 背景 / 目标
新增与 `core/feishu_import` 平级的 `core/review_sync.py`：读飞书「上包任务」多维表，
按包名把「过审状态」映射成本地 status 枚举，写回命中项目的 `selection.review`。纯逻辑 +
薄 IO，映射表做成可维护 dict（新文案加一行不改判定）。飞书读走 `feishu_import/client.py`
现成的 `list_records`（分页 / 认证 / `FEISHU_APP_ID`·`FEISHU_APP_SECRET` 全复用）。
见设计文档「飞书过审同步」节。

依赖 plan 109（`meta.package_name`）作匹配键、plan 110（`set_review`）作写回入口。

## 具体改动点
- [1] 新增 `core/review_sync.py`，先写 status 枚举与映射表常量：
  - 枚举：`pending` / `reviewing` / `approved` / `closed` / `delisted`。
  - `_STATUS_MAP: dict[str, str]`（过审状态原值 → status）：
    - approved：`彻底OK`、`B面代码过审`（**仅此两个**，口径收紧）。
    - closed：`已结束`、`放弃治疗`、`停止提审`、`不重用`。
    - reviewing：`待提审`、`已提审`、`待重用`、`已重用`、`已囤积`、`待对抗`、`已对抗`、
      `延迟审核`、`已迭图`、`A面已过审`、`回滚A面成功`。
  - `_DELISTED_VALUE = "已下架"`。
- [2] 在 `core/review_sync.py` 写纯函数
  `map_status(过审状态原值: str, 下架状态原值: str) -> tuple[str, str]`：
  返回 `(status, raw)`，`raw` = 过审状态原值（溯源用）。优先级：
  (1) 下架状态 strip == `已下架` → `("delisted", 过审原值)`；
  (2) 否则查 `_STATUS_MAP`（对过审原值 strip 后精确匹配）命中即返回；
  (3) 未覆盖的非空新文案 → `("pending", 过审原值)` 且 `logging.warning("出现未知过审文案 %s", raw)`；
  (4) 过审原值为空且未下架 → `("pending", "")`（不刷 WARNING）。
- [3] 在 `core/review_sync.py` 写 env 读取 helper（字段名不写死，缺省有回落）：
  `FEISHU_REVIEW_APP_TOKEN`（缺省回落 `FEISHU_BITABLE_APP_TOKEN`）、
  `FEISHU_REVIEW_TABLE_ID`（缺省 `tblfGrv42F3HkWsb`）、
  `FEISHU_REVIEW_FIELD_PACKAGE`（缺省「包名」）、`FEISHU_REVIEW_FIELD_STATUS`（缺省「过审状态」）、
  `FEISHU_REVIEW_FIELD_DELISTED`（缺省「下架状态」）。
- [4] 在 `core/review_sync.py` 写 `fetch_review_map() -> dict[str, dict]`：
  复用 `feishu_import.client.list_records(app_token, table_id)` 拉全部行；对每行取三个字段
  （字段值可能是多行文本 list / 单选 str，做兼容取纯文本），`map_status` 判定后以
  **归一化包名（strip + lower）为键**、值 `{"status", "raw"}`。飞书字段缺失时容错跳过该行。
  同名包名多行时后者覆盖（或取首个，实现里注明取舍）。
- [5] 在 `core/review_sync.py` 写 `sync_all() -> dict`：遍历本地所有项目
  （复用 `project_store` 列项目的现成入口，如 `list_projects` / 扫 UPLOAD_DIR），对每个有非空
  `meta.package_name` 的项目，用归一化包名去 `fetch_review_map()` 查；命中且该项目
  `load_selection` 非空时，组装 `review = {status, raw, synced_at(now iso), source:"feishu"}`
  调 `project_store.set_review` 写回。返回
  `{"updated": n, "matched": n, "skipped": n, "unknown_raw": [...]}`：
  matched=包名命中飞书行数，updated=真正写回条数（有 selection），skipped=命中但无 selection
  或无包名，unknown_raw=判定落 pending 的未知文案去重列表。
- [6] 新增 `tests/test_review_sync.py`（**不打真实飞书**，用构造假 records / monkeypatch
  `fetch_review_map` 或 `list_records`）：覆盖 `map_status` 五枚举 + 下架优先 + 未知文案兜 pending +
  空文案不 WARNING；包名归一化匹配（大小写 / 空格）；缺字段行容错；`sync_all` 对无 selection 的
  命中项目计 skipped 不写、有 selection 的计 updated。
  （验收：`.venv/bin/python -m pytest tests/test_review_sync.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_review_sync.py` 全绿
- 无回归（review_sync 直接依赖 project_store 的 set_review / load_selection）：
  `.venv/bin/python -m pytest tests/test_review_sync.py tests/test_selection_store.py` 全绿
- `map_status` 的下架优先级、approved 仅两文案、未知文案落 pending+WARNING 均可由测试断言
- 测试不发起真实飞书网络请求（假 records / monkeypatch）

## 执行摘要
All green. Let me confirm the step markers correspond to the plan's change points. The plan lists steps [1]-[6]. All are in one module plus tests. Let me emit the markers and summary.

All change points are implemented and verified:

- **[1]** status 枚举 + `_STATUS_MAP`（approved 仅 `彻底OK`/`B面代码过审`，closed/reviewing 各文案）+ `_DELISTED_VALUE`
- **[2]** `map_status(review_raw, delisted_raw) -> (status, raw)`，下架优先 → 查表 → 未知 pending+WARNING → 空 pending 不 WARNING
- **[3]** env helper：`_review_app_token`（回落 `FEISHU_BITABLE_APP_TOKEN`）、`_review_table_id`（缺省 `tblfGrv42F3HkWsb`）、三个字段名 helper
- **[4]** `fetch_review_map()`：复用 `client.list_records`，兼容多行文本/单选/字符串取值，归一化包名为键，缺字段容错
- **[5]** `sync_all()`：遍历 `_list_projects`，命中且有 selection 才 `set_review` 写回，返回 `{updated, matched, skipped, unknown_raw}`
- **[6]** `tests/test_review_sync.py`，14 用例，全程 monkeypatch 无真实网络


## 执行摘要

按 plan 111「具体改动点」全部落地，新增与 `core/feishu_import` 平级的 `core/review_sync.py`，把飞书上包任务表的过审状态映射并写回本地项目的 `selection.review`。

**改了哪些文件**

- **新增 `core/review_sync.py`**：
  - status 枚举（pending/reviewing/approved/closed/delisted）+ 可维护映射表 `_STATUS_MAP`（approved 口径收紧仅 `彻底OK`/`B面代码过审`）+ `_DELISTED_VALUE`。
  - `map_status`：下架优先 → 查表 → 未知非空文案落 pending+WARNING → 空文案落 pending 不刷 WARNING，返回 `(status, raw)`。
  - env helper：`FEISHU_REVIEW_APP_TOKEN`（回落 `FEISHU_BITABLE_APP_TOKEN`）/`FEISHU_REVIEW_TABLE_ID`（缺省 `tblfGrv42F3HkWsb`）/三个字段名（缺省「包名」「过审状态」「下架状态」）。
  - `fetch_review_map`：复用 `client.list_records` 拉全部行，`_cell_text` 兼容多行文本 list / 单选 dict / 纯字符串，归一化包名（strip+lower）为键，缺字段容错跳过，同名后者覆盖。
  - `sync_all`：遍历 `project_store._list_projects()`，有非空 `meta.package_name` 且命中飞书行、且 `load_selection` 非空时才 `set_review` 写回 `{status, raw, synced_at, source}`，返回 `{updated, matched, skipped, unknown_raw}`。
- **改 `core/feishu_import/client.py`**：`list_records` 每行结果**追加**原始 `fields` 键（供 review_sync 读包名/过审/下架列），原有 `record_id/docx_url/attachments` 不变，既有测试用键访问不受影响。
- **新增 `tests/test_review_sync.py`**（14 用例）：map_status 五枚举 + 下架优先 + 未知兜 pending+WARNING + 空不 WARNING + strip；fetch_review_map 归一化匹配 + 多行拼接 + 缺包名/缺字段容错；sync_all 有/无 selection 的 updated/skipped 统计 + 无包名 skipped + 本地包名归一化。

**验收结果**
- `tests/test_review_sync.py` → **14 passed**
- 无回归 `tests/test_review_sync.py tests/test_selection_store.py` → **27 passed**
- 旁证 `tests/test_feishu_client.py` → **17 passed**（`list_records` 追加字段不破坏既有断言）
- 全程 monkeypatch `list_records`/`fetch_review_map`，无真实飞书网络请求
