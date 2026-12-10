# 生成期跳过空标题/缺图项目 + 飞书通知

## 需求
批量生成时，若某项目**任一页**的标题为空或截图缺失，则**跳过整个项目**（不生成任何图），
并在整批跑完后发**一条汇总飞书**列出被跳过的项目及原因。

判空规则（已确认）：任一页 `title` 去空白后为空串，或该页 `screenshot` 缺失（文件不在盘上），
即判该项目「不完整」→ 跳过。

## 现状（已核实）
- 主循环 `_run_batch_job`（`app.py:1136`）逐 `pid` 处理：`_load_project`→`_project_to_product`（1145）
  得到 `product["pages"]`，每页含 `title`（`pg.get("title","")`）与 `screenshot`
  （绝对路径；`_project_to_product` 里 `str(shot) if shot.exists() else None`，缺图为 `None`）。
- 进度：`grand_total`（1116-1127）= Σ 可加载项目 pages×variants；`total/done` 为图片张数。
- 子项状态仅 `queued/running/done/error`；前端 `static/app.js:4461` 按 `error` 红字显示 `it.error`。
- `core.feishu_notify.send(text)` 已存在、绝不外抛；**app.py 尚未 import**。
- 端点 `api_batch_generate`（3330）预铺 `targets`（batch_stamp=None）供前端占位，线程内回填。

## 方案
### 1. 新增判空 helper（app.py，放在 `_run_batch_job` 之前）
```python
def _incomplete_pages(product: dict) -> list[str]:
    """返回项目里「标题为空或截图缺失」的页描述（用于跳过判定 + 飞书文案）。
    空判定：title 去空白为空串，或 screenshot 为 None（文件不在盘上）。"""
    bad = []
    for p in product.get("pages") or []:
        idx = p.get("index")
        no_title = not str(p.get("title") or "").strip()
        no_shot = not p.get("screenshot")
        if no_title or no_shot:
            reasons = []
            if no_title: reasons.append("标题为空")
            if no_shot: reasons.append("截图缺失")
            bad.append(f"第{idx}页{('、'.join(reasons))}")
    return bad
```

### 2. 主循环内跳过（`_run_batch_job`，在 1145 `_project_to_product` 之后、1155 生成前）
- 计算 `bad = _incomplete_pages(product)`；非空则：
  - `_job_set_item_status(batch_id, pid, "error", error="已跳过（不完整）：" + "；".join(bad))`
  - 收集到 `skipped_hits.append(f"pid={pid} 名「{name}」：{'；'.join(bad)}")`
  - 从 job 的 `total` 里扣掉该项目图片数（`len(pages)*variants`），并清掉该 pid 名下的 `targets`
    （否则前端占位集 `computeBusySlots` 会一直预铺该项目的在途空行，且进度条到不了满）。
    持 `JOBS_LOCK` 改 `JOBS[batch_id]["total"]` 与过滤 `targets`。
  - `continue` 跳到下一个项目。
- `skipped_hits` 在函数开头初始化为 `[]`。

### 3. 整批跑完发汇总飞书（`_run_batch_job` 末尾，`_job_finish` 之后）
```python
if skipped_hits:
    lines = "\n".join(f"- {h}" for h in skipped_hits)
    feishu_notify.send(
        f"⚠️ 批量生成：{len(skipped_hits)} 个项目因标题/图片为空被跳过，请人工检查补录\n{lines}"
    )
```
- 复用导入侧同款文案风格（`feishu_import.py:363`）。send 绝不外抛，放 try 外无风险。

### 4. app.py 顶部 import
`from core import feishu_notify`（加到第 31-35 的 `from core import ...` 群）。

## 边界与不做
- **不改端点 `api_batch_generate` 的预铺**：`total`/`targets` 仍按全部可加载项目铺（提交瞬间还没转
  product，判空成本高且判空点在线程内更集中）。跳过在线程内扣减，前端轮询自然收敛。
- **retry_failed 兼容**：被跳过项目是 `error` 状态但 `results` 里没有它的 ok=False 项 → 不会被
  `api_task_retry_failed`（2367 遍历 results）当失败图位重试，天然不冲突。无需改。
- **单产品 `/api/generate` 路径**：本次只做批量导入→批量生成路径（用户语境）；单产品手动生成不加拦截
  （用户手动点，能自己看到空标题）。如需要另说。
- 不改前端（复用 error 红字）。

## 测试范围（遵守 CLAUDE.md：只测改动模块 + 直接上游）
改动集中在 `app.py` 的 `_run_batch_job` / 新 helper → 对应 `tests/test_batch_generate.py`。
新增用例（沿用该文件 `_make_product` + `_stub_success` + monkeypatch `_load_project` 套路）：
1. `test_batch_generate_skips_project_with_empty_title`：某项目一页 title="" →
   该 pid item 终态 `error` 且 error 含「已跳过」；`generate_single` 未对该 pid 调用；
   其余项目正常 done。monkeypatch `app_module.feishu_notify.send` 断言被调用且文案含 pid。
2. `test_batch_generate_skips_project_with_missing_screenshot`：构造一页 screenshot 缺失
   （`_project_to_product` 依赖文件存在；用 monkeypatch 直接让 product 某页 screenshot=None，
   即 stub `_project_to_product` 或构造 meta 使 file 不存在）→ 同样跳过。
3. `test_batch_generate_no_skip_when_all_complete`：全页齐全 → 不发飞书、全部生成。
4. `test_batch_generate_skip_adjusts_total`：跳过后 job.total 扣减、done 能到满（进度不卡）。
运行：`pytest tests/test_batch_generate.py -q`。飞书 helper 单测 `tests/test_feishu_notify.py`
不受影响（未改 helper 本身），不纳入。

## 验收
- `pytest tests/test_batch_generate.py -q` 全绿。
- `python -c "import app"` 无 import error（确认 feishu_notify 导入正确）。
