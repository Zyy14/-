# 设计：`/batch` 多主题 LOGO 批量生成

> 日期：2026-06-25
> 状态：待评审

## 1. 背景与目标

当前飞书 bot 的 LOGO 生成流程，一次 `generate` 只能跑**一个主题**：主题通过命令行单值参数
`--theme cartoon|beauty|fruit|word` 传入。`--with-names` 模式会从旧飞书表 B 列读取所有待处理
`app_name` 逐个生成，但它们**共用同一个 theme**。要为多个主题生成，必须手动改 `--theme`
反复跑多次，流程繁琐。

**目标**：新增一套 `/batch` 命令，对接新飞书表「设计批量生产记录表2.0」。该表每行包含
`app_name`（B 列）与**主题**（C 列）。一条命令即可读取整表、按主题分组、跨主题批量生成
LOGO，并把结果回填到对应行。旧 `/logo` 系列命令与旧表保持不变。

### 非目标

- 不涉及启动图（splash）流程。新表只承载 LOGO 生成 + 审核闭环。
- 不改动任何图片生成逻辑、词库、变体矩阵、供应商体系。
- 不下架或修改旧 `/logo`、`/splash` 命令与旧表。

## 2. 新表结构（已实测）

- 来源：wiki 节点 `SqBmwsFkxiSbyjkIEqPcow7EnDg` → 解析为电子表格。
- 标题：`设计批量生产记录表2.0`
- `spreadsheet_token`：`I56ks25ylhdd0gtB8akcuXhQnHk`
- `sheet_id`：`421551`

实测表头（第 1 行）：

| 列 | 表头 | 角色 |
|----|------|------|
| A | logo说明 | 系统回填 |
| B | APPName | 人工填写 |
| C | **主题** | 人工填写（新增列） |
| D | logo(图片) | 系统回填 |
| E | logo状态(待审核/已通过/已拒绝) | 人工审核 |

新表只显式定义了 A–E 五列表头。LOGO 流程还需要 `备注 / mode / session` 三列支撑
approve/sync-good 闭环（按 session 关联），这三列在 F/G/H 写入数据（表头可不显式标注，
不影响读写）。

完整列映射（0-based 索引）：

| 列 | 索引 | 含义 |
|----|------|------|
| A | 0 | logo说明（系统回填：风格 \| logo_id \| app_name） |
| B | 1 | app_name（人工填） |
| C | 2 | **主题**（人工填：cartoon/beauty/fruit/word） |
| D | 3 | logo 图片（系统回填，图片写入此单元格） |
| E | 4 | logo 状态（人工审：待审核/已通过/已拒绝） |
| F | 5 | logo 备注 |
| G | 6 | logo mode |
| H | 7 | logo session |

合法主题：`cartoon` / `beauty` / `fruit` / `word`（与 `_get_theme_config` 白名单一致）。

## 3. 架构总览

核心约束（来自评审）：**独立模块只在「飞书读写层（DAO）」分叉，生成逻辑保持唯一一套。**
batch 流程不复制任何生成代码，只在运行时把 DAO 引用切到新表。

```
                  ┌─────────────────────────────┐
  /logo 系列  ──▶ │  cmd_generate / cmd_approve  │
  /batch 系列 ──▶ │  cmd_sync_good （唯一一套）   │
                  └──────────────┬──────────────┘
                                 │ 运行时绑定 _feishu
                  ┌──────────────┴──────────────┐
                  ▼                             ▼
          feishu_sync.py(旧表)        feishu_sync2.py(新表，新增)
          A:logo说明 B:app C:图...     A:logo说明 B:app C:主题 D:图 E:状态 F:备注 G:mode H:session
```

两个 DAO 模块**接口签名完全一致**（鸭子类型）：`read_all_rows` / `get_pending_app_rows` /
`get_approved_logos` / `append_logo_row` / `fill_logo_row` / `find_row_by_logo_id` /
`write_image_to_cell` 及 `STATUS_*` 常量。生成与回填代码通过同一个 `_feishu` 名字调用，
不感知背后是哪张表。

### 关键设计：一主题一 session

`cmd_approve` 与 `cmd_sync_good` 都从 **session.json 的 `theme` 字段**取单一主题
（`logo_workflow.py:2461`、`:2951`），sync-good 按 session 分组且假设每个 session 单一主题。

因此 `/batch generate` 按主题分组后，**每个主题各自生成一个独立 session**（而非把多主题
混进一个 session）。这样 approve/sync-good 的主题处理逻辑**完全不用改**，只需让它们能读新表。

## 4. 详细设计

### 4.1 新增 `feishu_sync2.py`（新表 DAO）

复制 `feishu_sync.py` 结构，按新列映射改写。**不改旧模块**。

配置（走 env，带实测默认值）：

```
FEISHU_SHEET2_TOKEN  默认 I56ks25ylhdd0gtB8akcuXhQnHk
FEISHU_SHEET2_ID     默认 421551
```

`FEISHU_APP_ID` / `FEISHU_APP_SECRET` 与旧模块共用（同一应用）。

列常量：

```python
COL_LOGO_DESC, COL_APP_NAME, COL_THEME, COL_LOGO_IMG, COL_LOGO_STATUS, \
COL_LOGO_NOTE, COL_LOGO_MODE, COL_LOGO_SESSION = 0, 1, 2, 3, 4, 5, 6, 7
_TOTAL_COLS = 8
```

函数（签名与旧模块对齐）：

- `read_all_rows()`：读 A1:H1000，每行返回结构含 `theme`（C 列），不返回 splash 字段。
- `get_pending_app_rows()`（新名，替代旧 `get_pending_app_names`）：
  - 有效行条件：B 列有名字 + A 列为空 + E 列为空（未生成过）。
  - 返回 `{"valid": [{row_num, app_name, theme}, ...], "skipped": [{row_num, app_name, reason}, ...]}`。
  - 主题列为空 → skipped，reason="主题为空"。
  - 主题非法（不在 4 个白名单）→ skipped，reason="非法主题: xxx"。
  - 调用方负责打印 skipped 提示。
- `get_approved_logos(session_id)`：状态=已通过 且 session 匹配。逻辑同旧表，列映射调整。
- `append_logo_row` / `fill_logo_row`：图片写入 **D 列**（旧表写 C 列），文字回填到
  A/E/F/G/H（不写 B 列 app_name、不写 C 列主题，二者人工已填）。
- `find_row_by_logo_id` / `write_image_to_cell` / `_write_range` / `_append_row`：按新列调整。
- **不实现** splash 相关函数（`get_approved_splashes` / `update_splash_in_row`）。

### 4.2 logo_workflow.py：新增 `cmd_batch` + DAO 切换

**DAO 切换机制**：新增模块级可切换引用。

```python
import feishu_sync as _feishu_sheet1
try:
    import feishu_sync2 as _feishu_sheet2
except Exception:
    _feishu_sheet2 = None

_feishu = _feishu_sheet1          # 默认旧表
def _use_sheet2():                # batch 命令开头调用，把 _feishu 切到新表
    global _feishu
    _feishu = _feishu_sheet2
```

`cmd_generate` / `_on_session_created` / `cmd_approve` / `cmd_sync_good` 内部继续用 `_feishu`，
不感知切换。

**`cmd_batch`（新命令处理）**：

1. `_use_sheet2()` 切到新表。
2. `result = _feishu.get_pending_app_rows()`；打印 `result["skipped"]`（行号 + 原因）。
3. 按 `theme` 对 `result["valid"]` 分组。
4. 对每个主题组，调用现有 `cmd_generate` 的核心（通过构造等价 args：`theme=该主题`、
   `with_names=True`、`provider`、`mode`），**复用同一套生成逻辑**——加载该主题词库/styles/
   变体矩阵、批级 base_prompt 去重、并发生图、`_on_session_created` 回填。每组产出一个独立 session。
   - 实现上：把 `cmd_generate` 中「读飞书 app_name 行」的来源参数化，使其能接收一个
     预先筛好的 `name_rows` 子集（该主题的行），而非每次自己读全表。这样 batch 把分组后的
     子集喂给同一函数，零代码复制。
5. 汇总输出：每个主题的 session_id、成功张数、被跳过的行。

**`cmd_approve` / `cmd_sync_good`**：增加 `--sheet2` 开关，命令开头 `_use_sheet2()`。
逻辑本身一行不动（已通过 session.json 的 theme 字段驱动）。

### 4.3 feishu_bot.py：新增 `/batch` 系列命令

新增 `_parse_batch_command` + `_handle_batch_command`，与 `/logo` 并列分发（旧解析保留）。

- `/batch generate [--provider xxx] [--mode direct|img2img]`
  跑新表多主题生成。**无需 `--theme`**（主题来自表 C 列）。
  调用 `logo_workflow.py batch generate ...`。
- `/batch approve --session SESSION_ID`
  从新表读已通过 → 写 good_prompts。调用 `logo_workflow.py approve --session xx --from-feishu --sheet2`。
- `/batch sync-good [--theme xxx] [--no-distill] [--dry-run]`
  核对新表 → 增量补齐 good_prompts。调用 `logo_workflow.py sync-good --sheet2 ...`。
- `/batch status [--session xxx]`
  复用现有 `_handle_logo_status`（读本地 session.json，与表无关，零改动）。

旧 `/logo`、`/splash` 系列全部保留不动。

### 4.4 命令汇总（新文档配套）

| 命令 | 作用 | 对应 CLI |
|------|------|----------|
| `/batch generate [--provider] [--mode]` | 读新表，按主题分组跨主题批量生成 | `batch generate` |
| `/batch approve --session xx` | 从新表读已通过 logo，写 good_prompts | `approve --from-feishu --sheet2` |
| `/batch sync-good [--theme] [--dry-run]` | 核对新表全表，增量补齐 good_prompts | `sync-good --sheet2` |
| `/batch status [--session]` | 查看 session 进度 | （复用本地 session.json） |

## 5. 错误处理

- 主题列为空 / 非法 → 跳过该行，在生成结果中列出行号与原因（不中止整批）。
- 新表无任何有效行 → 提示「新表中没有有效的 app_name + 合法主题行」并退出。
- `feishu_sync2` 导入失败（缺 env / 网络）→ batch 命令报错提示检查配置。
- 某主题组生成失败 → 该组报错，其余主题组继续（各组独立 session 互不影响）。

## 6. 验证

- **多主题分组**：新表填 3 行不同主题（cartoon/beauty/fruit）+ 1 行空主题 + 1 行非法主题，
  跑 `/batch generate`，确认：空/非法行被跳过并提示；3 个主题各生成一个独立 session；
  图片回填到正确行的 D 列；A/E/G/H 列正确写入。
- **质量闭环**：在新表把几张标「已通过」，跑 `/batch sync-good`，确认对应 good_prompts
  增量补齐、session.json 的 approved 被标记。
- **旧流程回归**：跑一次旧 `/logo generate --theme cartoon --with-names` 与 `/logo sync-good`，
  确认旧表读写、good_prompts 行为不变。

## 7. 文档同步（实现后）

- `docs/architecture.md`：模块职责表新增 `feishu_sync2.py`（新表 DAO）。
- `docs/code-map.md`：新增 `feishu_sync2.py`、`cmd_batch`、`_use_sheet2` 等符号行号。
- `docs/logo-workflow-guide.md`：补充 `/batch` 系列命令与新表说明。
- `.env.example`：新增 `FEISHU_SHEET2_TOKEN` / `FEISHU_SHEET2_ID`。
