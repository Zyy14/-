---
id: 62-feishu-client
title: 飞书只读客户端 client.py（鉴权/读bitable/读docx/下载附件）
depends_on: []
max_retries: 3
---

## 背景 / 目标

实现 `core/feishu_import/client.py`，封装飞书只读 I/O：鉴权、读多维表格（bitable）行、读 docx 正文块、下载 bitable 附件字节。只懂飞书协议，不含业务语义。鉴权范式复用参考项目 `/Users/hql/Personal_project/Lanlin_Project/chatgpt-image/feishu_sync.py`（`POST /auth/v3/tenant_access_token/internal`，内存缓存到过期前 60s），但 API 换成 bitable + docx + drive。

## 具体改动点

- [1] 新建 `core/feishu_import/client.py`：
  - **鉴权** `get_token()`：`POST /auth/v3/tenant_access_token/internal`，body `{app_id, app_secret}`，凭证读 `FEISHU_APP_ID` / `FEISHU_APP_SECRET`。内存缓存 token，过期前 60s 复用。
  - **读 bitable** `list_records()`：`GET /bitable/v1/apps/{app_token}/tables/{table_id}/records`，分页处理 `page_token` / `has_more`，聚合全部行。每行解析出 `{record_id, docx_url, attachments:[{file_token, name}...]}`——`docx_url` 取「APP文档」列（链接型字段），`attachments` 取「截图」列（附件数组）。`app_token`/`table_id` 读 `FEISHU_BITABLE_APP_TOKEN` / `FEISHU_BITABLE_TABLE_ID`，并提供从 bitable URL 解析二者的工具函数。
  - **读 docx 正文** `read_docx(docx_url)`：从链接解析 `document_id`，`GET /docx/v1/documents/{document_id}/blocks` 分页，返回块序列 `list[dict]`（交给 doc_parser）。
  - **下载附件** `download_attachment(file_token, *, extra)`：bitable 附件走 `GET /drive/v1/medias/{file_token}/download`，带 `extra`（指明所属 app/table/record），返回 `bytes`。
  - 失败抛带上下文的异常（含 record_id / file_token / 接口名），由编排层按行隔离。
- [2] `.env.example` 补充 `FEISHU_BITABLE_APP_TOKEN` / `FEISHU_BITABLE_TABLE_ID` 两项（`FEISHU_APP_ID`/`SECRET` 已有则不重复）。
- [3] 新建 `tests/test_feishu_client.py`：mock `requests`（monkeypatch 或 `unittest.mock`），覆盖——
  - 鉴权成功并缓存（第二次不再发请求）；
  - `list_records` 分页聚合（两页 `has_more`），字段解析出 docx_url 与 attachments；
  - `read_docx` 从 URL 解析 document_id 并分页聚合 blocks；
  - `download_attachment` 带 extra 发请求、返回字节。
  不打真实网络。
  （验收：`.venv/bin/python -m pytest tests/test_feishu_client.py`）

<!--
- 真实接口字段名/响应壳层以飞书开放平台文档为准；mock 用例锁住「我们的解析逻辑」，真实联调留给 64 的 --dry-run。
- 飞书自建应用需开通权限：bitable 只读、docx 只读、drive 只读（下载附件）——写进 .env.example 注释或 README 提示。
-->

## 验收标准

- `.venv/bin/python -m pytest tests/test_feishu_client.py` 全绿（全程 mock，无真实网络）
- `.env.example` 含 `FEISHU_BITABLE_APP_TOKEN` / `FEISHU_BITABLE_TABLE_ID`
- token 缓存生效（重复调用不重复鉴权）

## 执行摘要
All steps complete and verified.

## 执行摘要

按 plan 62「具体改动点」全部落地，新增飞书只读 I/O 客户端，改动/新增 3 个文件：

**[1] `core/feishu_import/client.py`**（只依赖 requests + stdlib）
- `get_token()`：`POST /auth/v3/tenant_access_token/internal`，内存缓存 token、过期前 60s 复用（复刻参考项目范式）。
- `list_records()`：分页聚合 bitable 全部行，每行解析 `{record_id, docx_url, attachments}`，docx_url 取「APP文档」链接列、attachments 取「截图」附件列，app_token/table_id 缺省回落 env。
- `read_docx()`：从链接解析 `document_id`，分页聚合 docx 正文块序列交给 doc_parser。
- `download_attachment()`：走 drive medias 接口、带 `extra` 上下文，返回 bytes。
- 工具 `parse_bitable_url`/`parse_docx_url`；失败统一抛带上下文的 `FeishuError`，由编排层按行隔离。

**[2] `.env.example`**：新增「飞书多维表格导入」段，补 `FEISHU_BITABLE_APP_TOKEN`/`FEISHU_BITABLE_TABLE_ID`（及可选凭证/列名覆盖），注释写明所需只读权限与定位方式。

**[3] `tests/test_feishu_client.py`**：10 个 mock 用例，覆盖鉴权+缓存、分页聚合、字段解析、document_id 解析、附件下载+extra、URL 工具+env 回落，零真实网络。

**验收结果**
- `pytest tests/test_feishu_client.py` → 10 passed
- 合并 doc_parser → 17 passed，无回归
- `.env.example` 含两个新变量
- token 缓存断言重复调用仅鉴权 1 次
