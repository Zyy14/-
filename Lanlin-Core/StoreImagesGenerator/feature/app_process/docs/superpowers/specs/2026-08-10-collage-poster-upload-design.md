# collage_poster 新建项目上传入口设计

日期：2026-08-10
范围：`demo/collage_poster/`

## 背景与目标

collage_poster demo 的项目库（`projects/*.json`）目前只能手写 JSON。本设计新增一个
**Web 上传入口**，让用户在画廊页面通过弹窗填写「飞书文档链接 + 项目名 + 截图」，后端
一步到位地解析文档拿描述、保存截图、生成 slogan、落盘建项目。参考已验证的
`scripts/feishu_import.py` 同步链路（同样调用 `slogan.generate`）。

**入口终点**：只建项目 JSON，不自动触发生图。用户随后在原有 UI 里选模板、选套数生成。

## 关键决策（已与用户确认）

- **文档链接**：只支持飞书 wiki/docx 链接，复用 `core.feishu_import.client.read_docx` +
  `doc_parser.extract` 抽取 app 描述（需 `.env` 配飞书凭证）。
- **截图来源**：浏览器 `<input type=file>` 多选上传，后端存进 `screenshots/`。
- **slogan**：提交时后端自动调 `slogan.generate(app_desc, images, N=截图张数)`，每张配一句。
- **执行模式**：方案 A —— 同步阻塞。一次 POST，后端一气呵成，任一步失败立即返回原因。
- **前端形态**：弹窗（modal）。
- **依赖约束**：collage_poster 单向依赖 core，只 import 不改。

## 架构：新增端点

### `POST /api/projects/create`

- 接收 `multipart/form-data`
- 字段：
  - `docx_url`（string，必填）：飞书 wiki/docx 链接
  - `project_name`（string，必填）：项目名称
  - `files`（File[]，必填）：截图文件数组（PNG/JPG）
- 返回：
  - 成功：`{ok: true, project_id: "xxx", message: "项目创建成功"}`
  - 失败：`{ok: false, error: "具体原因"}`，HTTP 400/500

### 同步处理流程

```
1. 解析飞书文档 → app_desc
2. 保存截图到 screenshots/ → [相对路径]
3. 调用 slogan.generate → slogans[]
4. 写入 projects/{project_id}.json
5. 返回成功响应
```

任一步失败立即返回错误；已保存的文件不主动清理（留作排查）。

## 后端实现

### 依赖导入（server.py 顶部，兼容两种启动方式的 try/except 块内外一致）

```python
from core.feishu_import import client as feishu_client
from core.feishu_import import doc_parser, slogan
```

### 辅助函数

**`_parse_docx_desc(docx_url: str) -> str`**
- `parse_wiki_url` 或 `parse_docx_url` 规范化 → token；解析不到返回 `""`
- 若为 wiki 节点，`resolve_wiki_node` → 校验 obj_type == "docx" → 拿真实 docx token
- `read_docx(...)` → `doc_parser.extract(blocks)` → `info["description"]`
- 全流程 try/except，任何飞书 API / 凭证异常返回 `""`（由端点判空报错）

**`_save_uploaded_screenshots(files) -> list[str]`**
- `request.files.getlist("files")`
- 校验：content-type 仅 png/jpeg；单文件 ≤ 10MB；数量 1–20 张；`PIL.Image.open` 可打开
- 文件名：`<时间戳>_<uuid4前4位>_<sanitized原名>.png`
- 保存到 `_HERE / "screenshots" / filename`，返回 `["screenshots/xxx.png", ...]`
- 校验不过抛 `ValueError`

**`_generate_project_id(project_name: str) -> str`**
- kebab-case slug + `%Y%m%d-%H%M%S` 时间戳；如 `glow-board-20260810-143052`
- 冲突时追加毫秒段防撞：`...-143052-123`

### 端点骨架

```python
@app.post("/api/projects/create")
def create_project():
    docx_url = request.form.get("docx_url", "").strip()
    project_name = request.form.get("project_name", "").strip()
    files = request.files.getlist("files")

    if not docx_url or not project_name or not files:
        return jsonify({"ok": False, "error": "缺少必填字段"}), 400

    app_desc = _parse_docx_desc(docx_url)
    if not app_desc:
        return jsonify({"ok": False, "error": "文档解析失败或为空"}), 400

    try:
        screenshots = _save_uploaded_screenshots(files)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400

    images = [Image.open(_HERE / s) for s in screenshots]
    slogans_list = slogan.generate(app_desc, images, len(screenshots))

    project_id = _generate_project_id(project_name)
    project_data = {
        "id": project_id,
        "label": project_name,
        "project_name": project_name,
        "app_desc": app_desc,
        "slogan": slogans_list[0] if slogans_list else "",
        "slogans": slogans_list,
        "screenshots": screenshots,
        "canvas": {"w": 1290, "h": 2796},
    }
    with _project_path(project_id).open("w", encoding="utf-8") as f:
        json.dump(project_data, f, ensure_ascii=False, indent=2)

    return jsonify({"ok": True, "project_id": project_id, "message": "项目创建成功"})
```

## 前端实现（弹窗）

在 `static/index.html` 增加：

- **触发按钮**：顶部项目选择区前放「+ 新建项目」。
- **弹窗 HTML**：三输入（飞书文档链接、项目名、多选文件）+ 提交/取消；含 loading 区（旋转
  spinner + "正在解析文档与生成文案，请稍候（约 10–30 秒）..."）与错误区。
- **CSS**：`.modal` 全屏半透明遮罩 + 居中卡片；`.spinner` keyframes 旋转；`.hidden` 工具类。
- **JS 交互**：
  - 打开弹窗时 reset 表单、隐藏 loading/error。
  - 关闭：右上 ×、取消按钮、点击遮罩背景。
  - 提交：`FormData` 追加 `docx_url` / `project_name` / 多个 `files` → `fetch POST`；
    提交期间隐藏表单显 loading、禁止重复提交。
  - 成功：`loadProjects()` 刷新列表 → `$("#project").value = data.project_id` 选中新项目 →
    `resetShots()` → 关闭弹窗 → 成功提示。
  - 失败：显示 `data.error`；`finally` 恢复表单、隐藏 loading。

## 错误处理与边界

| 错误类型 | 状态 | 处理 |
|---|---|---|
| 必填字段缺失 | 400 | `{ok:false, error:"缺少必填字段"}` |
| 文档链接无效 / 飞书 API 失败 / 凭证缺失 | 400 | `_parse_docx_desc` 返回空 → `"文档解析失败或为空"` |
| 截图格式错误 / 过大 / 数量越界 | 400 | `_save_uploaded_screenshots` 抛 ValueError |
| slogan 生成失败 | 不报错 | `slogan.generate` 内置 `MAX_RETRIES=3` + 降级；空则 `slogan` 回落空串 |
| 项目 ID 冲突 | — | 追加毫秒段重试 |
| 磁盘写入失败 | 500 | `{ok:false, error:"项目保存失败"}` |

前端边界：未选截图 → HTML5 `required` + JS 二次校验；重复提交 → loading 期禁用；
slogan 为空 → 项目照常创建，生成期由模板自行处理空文案。

## 安全

沿用 demo 现有约束即可：仅绑定 127.0.0.1、无鉴权。飞书凭证在 `.env`，不经前端传递。
截图存 `screenshots/`，经现有 `/assets/<path>` 只读访问（已带路径穿越保护）。不新增认证。

## 改动清单

1. `demo/collage_poster/server.py`：导入 feishu_import 模块 + 3 个辅助函数 + 1 个新端点（约 +150 行）。
2. `demo/collage_poster/static/index.html`：弹窗 HTML + CSS + JS（约 +200 行）。
3. 新增文件：无。

## 依赖检查

- `core.feishu_import.{client, doc_parser, slogan}` 已存在。
- `.env` 需配 `FEISHU_APP_ID` / `FEISHU_APP_SECRET`（与 `scripts/feishu_import.py` 共享）。

## 测试策略

- 后端函数（`_generate_project_id`、`_save_uploaded_screenshots` 校验、`_parse_docx_desc`
  的规范化与容错分支）加单测到 `demo/collage_poster/tests/test_server*.py`；飞书 API 与
  `slogan.generate` 用 mock，不打真网络。
- 按 CLAUDE.md 测试范围：只改 `demo/collage_poster/`，跑 `demo/collage_poster/tests/`
  中触及 server 的用例，不跑全量。
- 手动验收：启动 `server.py` → 新建项目弹窗填表提交 → 验证 `projects/` 新增 JSON +
  `screenshots/` 新增文件 + 列表出现并选中新项目。
