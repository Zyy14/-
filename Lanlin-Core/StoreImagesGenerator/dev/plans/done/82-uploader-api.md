---
id: 82-uploader-api
title: 后端上包 API（按日期列包 / 检索 / 批量下载并压缩<1M）
depends_on: [80-selection-store]
max_retries: 3
---

## 背景 / 目标
给上包 Tab（提包团队）提供接口：列出已选定的包（按提审日期分组）、按 App 名/全局路径检索、批量下载。下载时把每张压到 <1M，原图在 `outputs/` 无损保留。

复用：plan 80 的 `list_selections`；`app.py` 现有 `_list_outputs`、`_safe_output_path`、以及项目名解析（`core/project_store._load_project` 拿 App 名）。zip 打包可参考现有 `tests/test_download_zip_variant.py` 对应的下载实现。

一套五图 = 同 `product_id` 且 selection 里 `batch+variant` 命中的那组图，按 `page_index` 升序即页序。

## 具体改动点
- [1] 在 `app.py` 新增 `GET /api/uploader/list`：调用 `list_selections`，对每条补上 App 名（`_load_project(product_id).name`，缺省用 product_id）与该套图的张数，按 `submit_date` 分组返回 `{ok:true, groups:[{date, apps:[{product_id, name, batch, variant, count}]}]}`。
- [2] 在 `app.py` 新增 `GET /api/uploader/search?q=`：在已选定包里按 App 名模糊匹配；同时支持全局搜索——匹配到时结果附上该套图的文件相对路径列表 `paths`。返回 `{ok:true, results:[{product_id, name, submit_date, paths:[...]}]}`。
- [3] 新增图片压缩辅助：在 `core/` 下新增 `image_export.py`（或就近放 `core/image_utils.py`），函数 `compress_under(img_bytes|path, max_bytes=1024*1024) -> bytes`：按需缩放/降 PNG 或转 JPEG 质量，循环逼近直到 <1M；已 <1M 则原样返回。（验收：`.venv/bin/python -m pytest tests/test_image_export.py`）
- [4] 在 `app.py` 新增 `POST /api/uploader/download`：接收 `{product_ids:[...]}`，对每个 App 取其 selection 命中的那套图，按 `page_index` 升序，用 `compress_under` 压缩后写入内存 zip；每个 App 一个文件夹（名=App 名，`secure_filename` 兜底重名），文件夹内按顺序命名 `1.png/2.png/...`（扩展名随压缩后格式）。用 `send_file` 返回 zip。
- [5] 新增 `tests/test_uploader_api.py`：造几个带 selection 的假 App，覆盖 list 按日期分组、search 命中并带 paths、download 返回合法 zip 且内部结构为 `<App名>/1.*,2.*...`、每个成员 <1M（验收：`.venv/bin/python -m pytest tests/test_uploader_api.py`）。
- [6] 新增 `tests/test_image_export.py`：造一张 >1M 的大图，断言 `compress_under` 输出 <1M 且可被 PIL 正常打开；造一张已 <1M 的图断言原样返回（验收：`.venv/bin/python -m pytest tests/test_image_export.py`）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_uploader_api.py tests/test_image_export.py` 全绿
- `/api/uploader/list` 按 submit_date 分组，每个 App 带 name 与张数
- `/api/uploader/search` 能按 App 名命中并返回文件路径
- `/api/uploader/download` 返回的 zip：每 App 一文件夹（名=App名），内部按页序 1/2/3… 命名，每个成员 <1M
- `outputs/` 下原图不被压缩改动

## 执行摘要
All plan change points implemented and verified.

## 执行摘要

按 plan 82 全部落地，为上包 Tab 提供 list/search/download 三个只读接口 + 图片压缩辅助。

**改了哪些文件**
- 新增 `core/image_export.py`：`compress_under()` 已 <1M 原样返回、超限逐级降 JPEG 质量 + 等比缩尺寸多轮逼近，非法字节兜底不抛。
- 改 `app.py`：import 补 `list_selections`，新增 `_selection_output_items`/`_app_name_of` 两个 helper 与 `/api/uploader/list`、`/api/uploader/search`、`/api/uploader/download` 三个端点。
- 新增 `tests/test_uploader_api.py`（7 用例）、`tests/test_image_export.py`（4 用例）。

**关键取舍**：plan 让用 `secure_filename` 兜底文件夹名，但它会把中文 App 名清空成空串（`secure_filename('美妆相机')==''`），对本中文项目不可用。改用只清路径危险字符、保留中文的 `_safe_folder`，zip 内文件夹正确保留中文名。

**验收**：`tests/test_uploader_api.py tests/test_image_export.py` → 11 passed；无回归 `import app` OK、选套/项目/下载相关套件合并 36 passed；outputs 原图下载后逐字节不变。
