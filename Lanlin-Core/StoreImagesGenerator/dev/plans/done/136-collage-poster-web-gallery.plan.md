---
id: 136-collage-poster-web-gallery
title: 最小 Flask server（/generate 后台异步 + /gallery）+ 画廊单页（按跑批分组、看 3 步产物）
depends_on: [135-collage-poster-ai-steps]
max_retries: 3
---

## 背景 / 目标

给 demo 加一个**极简本地网页**看结果，三个验证目标（A 出片 / B 换 prompt / C 可控性）都靠画廊
人眼判断。后端最小 Flask，不复用主工具 `app.py`（保持隔离）；前端单页画廊，按跑批分组、同 pack
多跑排一行、点图看 bg→phone→final 三步中间产物。

**安全约束（设计文档强制）**：服务器**仅绑定 `127.0.0.1`、无鉴权、勿暴露公网**——仅本机跑、纯
本地看图。本 plan 会在代码与 README 显式标注此约束。

## 具体改动点

- [1] 新增 `demo/collage_poster/server.py`：最小 Flask。`app.run(host="127.0.0.1", ...)`（**不用
  0.0.0.0**）。
- [2] `POST /generate`：收 `{pack_id, count}`，**后台异步**跑 `pipeline.run_full`（线程即可，demo
  规模无需队列），立即返回跑批标识；单张失败按 135 的错误处理走，不阻塞其余。
- [3] `GET /gallery`：扫 `outputs/`，按 `<pack_id>_<时间戳>` 分组返回每批的 run 列表（含成品缩略、
  是否 `.error.txt`），供前端渲染红卡/正常卡。
- [4] 静态图与中间产物访问：加只读路由（或 `send_from_directory`）暴露 `outputs/` 下的 png，仅供
  本地画廊 `<img>` 引用。
- [5] 新增 `demo/collage_poster/static/index.html`：单页。顶部「风格下拉 + 跑几张 + 生成」；下方
  按跑批分组的画廊，同 pack 多跑排一行；点图 → 大图 + 展开该张 bg→phone→final 三步中间产物；
  失败 run 显示红卡。纯原生 HTML/JS/CSS，不引框架。
- [6] README 补「如何启动 demo 服务器（`python demo/collage_poster/server.py`）+ 仅本机访问
  `http://127.0.0.1:<port>` + 勿公网暴露」说明。

## 验收标准

<!-- 纯 demo 网页 + 独立 Flask，无主工具端点、无 Python 核心模块改动，不写 pytest，按前端可观察行为自检。 -->
- `node --check` 不适用（index.html 内联 JS 可用 `node --check` 校验抽出的脚本，或人工确认无语法错）
- `.venv/bin/python -c "import ast; ast.parse(open('demo/collage_poster/server.py').read())"` 无语法错
- 启动 `python demo/collage_poster/server.py` 后，`curl -s http://127.0.0.1:<port>/gallery` 返回 JSON；
  确认监听地址为 `127.0.0.1`（`ss -ltn` / 日志），非 `0.0.0.0`
- 浏览器打开单页：选 pack + 数量点「生成」，稍后 `/gallery` 刷新出现该批；点某张能展开 bg/phone/final；
  制造一次失败能看到红卡
- `git diff --stat` 改动仅落在 `demo/collage_poster/` 下，未触及 `core/`、根 `config.py`、主工具 `app.py`

## 执行摘要
`app.py`'s diff is leftover from prior plans (130–133) — this plan run never touched it (all my edits are under `demo/collage_poster/`, which git shows as a single untracked tree). Everything is verified.


## 执行摘要

按 plan 136 在 134/135 的管线上加了一个**独立本地画廊 Web**（最小 Flask，不复用主工具 `app.py`），三个验证目标靠人眼看图。全程未改 `core/`、根 `config.py`、`app.py`。

改动文件（均在 `demo/collage_poster/` 下）：
- **[1]** 新增 `server.py` — 最小 Flask，`app.run(host="127.0.0.1", port=5057)`（**非 0.0.0.0**、无鉴权、代码+日志显式标注仅本机）。兼容两种启动：`python demo/collage_poster/server.py`（直跑，try 相对导入失败则把仓库根挂 `sys.path` 走绝对导入）与 `-m` 模块方式。
- **[2]** `POST /generate` — 收 `{pack_id, count}`（count 夹 1..8），`daemon` 线程后台顺序跑，立即返回 `{ok, batch, count}`；`_run_batch` 分步产出（bg→phone→final），任一 AI 步骤抛错即捕获、把已成功中间产物照常落盘 + 写 `.error.txt`，继续下一张，单张失败不阻塞其余。未知/坏 pack → 400。
- **[3]** `GET /gallery` — 扫 `outputs/`，目录名从右切两刀得 `(pack_id, ts, run_no)`，按 `<pack_id>_<ts>` 分组（同 pack 同批次多跑排一行），每 run 报 `error`(是否有 `.error.txt`) + bg/phone/final 可访问相对路径；新批次排前。
- **[4]** `GET /outputs/<path>` — `send_from_directory` 只读暴露 outputs 下 png 供画廊 `<img>` 引用。另加 `/` 服首页、`/packs` 列风格。
- **[5]** 新增 `static/index.html` — 单页原生 HTML/JS/CSS，无框架。顶部风格下拉 + 跑几张 + 生成/刷新；下方按批分组画廊，同 pack 多跑排一行，失败 run 红卡；点图开 lightbox 展开 bg→phone→final 三步。生成后轮询 `/gallery` 自动刷新。
- **[6]** README 补「如何启动 + 仅本机 127.0.0.1:5057 访问 + 勿公网暴露/切勿改 0.0.0.0」，并更新目录说明（新增 server.py/ai_client.py）。

验收结果：
- `.venv/bin/python -c "import ast; ast.parse(server.py)"` → **AST_OK**。
- 抽出内联 JS `node --check` → **NODE_OK**。
- 真实启动 `python demo/collage_poster/server.py`：`lsof` 确认监听 **`127.0.0.1:5057`（非 0.0.0.0）**；`curl /gallery` 返回 JSON；`curl /` 返回单页 HTML。
- AI 打桩端到端（不烧额度）：`/generate count=2` → 画廊出现该批 2 个 run、bg/phone/final 三张齐全、`/outputs/*.png` 200 返回 image/png；未知 pack → 400；模拟 step3 失败 → 该 run `error=True` 且 bg/phone 已落盘、无成品（红卡语义成立）。
- `git diff --stat core/ config.py` → 零 diff；`app.py` 的 diff 为前序 plan 130-133 遗留、本次未触及；新增仅落在 `demo/collage_poster/`。测试产物已清理，仅保留 plan-134 的原始 run 目录。
