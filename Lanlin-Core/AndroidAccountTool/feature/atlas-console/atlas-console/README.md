# Atlas · 飞书运营数据台

面向开发者账号运营的轻量数据控制台。以 React + TypeScript + FastAPI + SQLite 构建，包含「注册状态」「研发原料状态」两个飞书数据模块，以及「官网 · 白包」「料子查询」两个内嵌门户模块。





## 项目文档

- [系统逻辑说明（Markdown）](docs/系统逻辑说明.md)
- [系统架构图](docs/assets/architecture.png)

文档涵盖系统架构、飞书同步、筛选与统计口径、注册分类、API、SQLite 数据模型、前端交互、部署与数据核对记录。

## 功能模块

### 01 · 注册状态

- 同步飞书视图「原始表」的 718 条注册记录，覆盖全部审核月份。
- 固定筛选行：`审核月份`、`当前进度`；支持继续添加任意字段作为筛选行，并可移除附加字段。
- 每个筛选字段支持多值选择，大字段（如账号）支持搜索、全选当前结果和已选数量摘要。
- 支持按模块全局保存筛选方案、临时重置（不覆盖保存）、恢复已保存方案。
- 支持批量账号查询：粘贴多个账号后按账号精确查找，查询时忽略上方筛选条件。
- 支持按账号、公司、邮箱、官网等关键词搜索。
- 固定展示三张可点击状态卡：`注册成功`、`注册失败`、`可用账号`，点击任一卡片即可直接筛选列表，再次点击取消。
- 注册成功口径默认为：完成企业验证、完成官网验证、完成手机号验证、完成开发者验证四项合计；`完成注册` 单独展示且不计入成功。
- 可用账号口径：前期准备为「已准备好可以注册」且当前进度为「未开始」；卡片同时提示其中未配置官网的数量。
- 支持表头排序、分页、每页条数切换、显示字段配置。
- 点击任意行查看完整记录详情，详情中按字段分组展示全部 40 个字段。

### 02 · 研发原料状态

- 同步飞书视图「表格」的 362 条原料记录。
- 默认只纳入 **应用名称与关联开发者账号均已填写** 的 208 条有效原料。
- 固定筛选行：`提审月份`、`审核状态`，支持多选；可直接组合筛选 `26年8月 + 26年9月`。
- 同样支持添加/移除筛选字段、全局保存筛选、临时重置、恢复已保存和批量账号查询。
- 固定展示四项审核状态统计：`已提审`、`过审`、`下架`、`被拒`。
- 统计卡片可点击，直接查看对应审核状态的数据；也可通过固定筛选器多选审核状态。
- 其余字段可作为筛选行添加，并支持搜索、排序、列配置与完整详情查看。
- 页面显式提示缺失应用名称的数据口径，避免统计误读。
- 支持一键同步最新飞书数据。

> 统计仅基于「应用名称 + 关联开发者账号」均已填写的有效数据。当前快照有 208 条有效原料；另有 30 条已关联账号的原料缺少应用名称，未计入统计。飞书侧补齐应用名称后，重新同步即可自动纳入。

### 03 · 官网 · 白包

- 通过 iframe 内嵌官网验证与白包系统，默认地址为 `http://192.168.11.15:8001`。
- 页面按可用视口铺满 iframe，无整页纵向滚动；提供浏览器全屏访问按钮。
- 顶部服务地址输入框支持 IP:端口或完整 URL，保存后写入 SQLite，重启和刷新页面后仍然生效。
- 支持刷新 iframe、在新窗口打开当前服务地址。
- 上方仅保留精简标题、服务地址和操作按钮，最大化 iframe 展示面积。

### 04 · 料子查询

- 通过 iframe 内嵌料子查询系统，默认地址为 `http://192.168.11.87:8765`。
- 与官网白包使用同一套内嵌门户组件，支持全屏、刷新和新窗口打开。
- 独立的服务地址配置，支持 IP:端口或完整 URL，并持久化到 SQLite。
- iframe 铺满当前视口剩余区域；目标服务不可达时显示重新加载提示和地址信息。
- 进入「料子查询」时自动切换到参考图中的暗色背景风格，离开时恢复进入前的主题；手动切换主题优先。

## 技术栈

| 层 | 技术 |
| --- | --- |
| 前端 | React 19、TypeScript、Vite、React Router、Lucide Icons、Sonner |
| 样式 | 原生 CSS Design Tokens、响应式布局、无障碍焦点态与 reduced-motion |
| 后端 | FastAPI、Pydantic、Uvicorn |
| 数据 | SQLite（WAL 模式），原始飞书记录以 JSON 存储，服务端完成筛选、排序与分页 |
| 内嵌门户 | iframe + 模块级可持久化服务地址（`app_settings`） |
| 飞书同步 | 本机 `lark-cli`（user 身份）读取飞书 Base 视图 |

## 主题系统

- 暗色设计令牌定义在 `:root`，亮色令牌定义在 `[data-theme=light]`。
- React 通过 `useTheme` hook 维护主题值，写入 `document.documentElement.dataset.theme`。
- 主题持久化键：`localStorage.logogen-theme`，值为 `dark` 或 `light`。
- 切换主题时派发同窗口自定义事件 `logogen-theme-change`；同窗口其他 hook 监听后同步，`storage` 事件则负责跨标签页同步。
- 桌面侧边栏和移动端顶栏均提供主题切换入口。
- 「料子查询」页在进入时强制使用暗色画布，从亮色主题进入也不会破坏参考图风格；离开后恢复原主题。

## 模块导航

- 桌面端侧边栏支持折叠为 `76px` 图标栏，再次点击可完整展开。
- 折叠后模块图标、当前激活态和原生 tooltip 仍然可用；文字、计数和底部摘要收起。
- 折叠状态保存在 `localStorage.atlas-sidebar-collapsed`，刷新后保持。
- 移动端继续使用可打开/关闭的完整抽屉导航。

## 快速启动

前置条件：

- Python 3.9+
- Node.js 20+
- pnpm
- `lark-cli`（仅在点击「同步飞书」时需要；没有它仍可使用内置数据快照）

```bash
cd <项目根目录>

# 安装前后端依赖、构建前端、生成 .env
./setup.sh

# 生产模式启动：后端同时托管构建后的 React 页面
./start.sh
# → http://127.0.0.1:8000
```

开发模式：

```bash
./dev.sh
# 前端：http://127.0.0.1:5173
# 后端：http://127.0.0.1:8000
# Vite 已将 /api 代理到后端
```

也可以手动启动：

```bash
./.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
cd frontend && pnpm install && pnpm dev
```

## 飞书同步配置

同步接口通过本机 `lark-cli` 以 user 身份读取飞书 Base。首次使用前请确认：

```bash
lark-cli auth status
# 如未登录：
lark-cli auth login
```

`.env` 可选配置（默认值即可用）：

```dotenv
LARK_CLI_BIN=lark-cli
LARK_IDENTITY=user
SYNC_TIMEOUT_SECONDS=150
# ATLAS_DB_PATH=/absolute/path/to/atlas.db
```

同步过程：

1. `+field-list` 读取字段 schema；
2. `+view-get-visible-fields` 保持飞书视图的字段顺序；
3. `+record-list --view-id ...` 按视图范围拉取记录（自动处理分页）；
4. 在一个 SQLite 事务中替换该模块本地数据；
5. 界面刷新元数据、统计和列表，并记录同步日志。

数据源配置位于 `backend/app/config.py`：

- Base token：`IfpebbbH1aBXWLslcJNc2jM2nHb`
- 注册状态表：`tbloyJojkpSyZhUS` / 视图 `vewR1okVI0`（原始表）
- 研发原料表：`tblFHsqanOV6jUpI` / 视图 `vewNheMZaU`

同步不会写入飞书，只会读取。

## 筛选与统计口径

- 固定筛选行：注册状态为 `审核月份`、`当前进度`；研发原料为 `提审月份`、`审核状态`。
- 任意其他字段可通过「添加筛选」加入筛选区；每个字段可选择多个值，字段之间按 AND 组合。
- 已选值超过 2 项时显示「已选 N 项」；大字段选项从服务端按需加载，支持弹层内搜索和全选当前结果。
- 「筛选」应用当前草稿；「保存筛选」按模块保存一份全局方案；「临时重置」清空当前值但不覆盖保存；「恢复已保存」从服务器重新载入。
- 批量账号查询会忽略当前筛选条件，按账号精确匹配，并返回未找到账号列表。
- 搜索、排序和分页均由 FastAPI 在服务端执行。
- 研发原料的全局统计固定基于有效数据（应用名称 + 关联开发者账号），不受表格的搜索和状态筛选影响，确保四项关键指标始终稳定可见。
- 注册概览严格跟随当前筛选、搜索条件实时聚合，但状态卡自身的分类筛选不会让三张卡的数字归零，便于连续切换查看。
- 「注册成功」默认按当前进度为「完成企业验证」「完成官网验证」「完成手机号验证」「完成开发者验证」四项合计，且 `完成注册` 单独统计、不计入注册成功。
- 「注册失败」为「身份验证失败」与「注册失败」之和，并分别展示数量。
- 「可用账号」为前期准备「已准备好可以注册」且当前进度为「未开始」的账号；未配置官网数量单独提示，不计入注册成功或失败。

## 项目结构

```text
.
├── backend/
│   ├── app/
│   │   ├── config.py        # 模块、字段、视图与运行配置
│   │   ├── db.py            # SQLite、种子数据、筛选方案、同步日志与应用设置
│   │   ├── main.py          # FastAPI 路由、多门户配置与静态前端托管
│   │   ├── metadata.py      # 字段选项、筛选能力和分组元数据
│   │   ├── query.py
│   │   ├── sync.py          # lark-cli 同步适配器
│   │   └── values.py        # 飞书字段值归一化
│   ├── data/seed/           # 首次启动的数据快照
│   └── tests/
├── frontend/
│   └── src/
│       ├── components/      # 数据表、筛选器、抽屉、统计卡等模块
│       ├── hooks/           # 数据请求、同步、总览、防抖与主题
│       ├── lib/             # API 客户端与展示格式化
│       ├── pages/           # 注册、研发原料、官网白包、料子查询
│       └── styles.css       # Design tokens 与响应式样式
├── docs/
│   ├── 系统逻辑说明.md
│   ├── 系统逻辑说明.docx
│   └── assets/architecture.png
├── tools/
│   └── build_logic_docx.py  # 逻辑文档生成脚本
├── setup.sh
├── start.sh
└── dev.sh
```

## API 摘要

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 健康检查 |
| GET | `/api/overview` | 模块数量、最近同步状态 |
| GET | `/api/portals/{portal_id}/settings` | 读取指定内嵌门户的服务地址 |
| PUT | `/api/portals/{portal_id}/settings` | 保存并规范化指定门户的服务地址 |
| GET | `/api/modules/{module}/meta` | 字段、固定筛选器、统计配置 |
| GET | `/api/modules/{module}/filters` | 读取该模块全局筛选方案 |
| POST | `/api/modules/{module}/filters` | 保存该模块全局筛选方案 |
| GET | `/api/modules/{module}/field-options` | 按字段读取筛选值选项 |
| POST | `/api/modules/{module}/query` | 字段筛选、批量账号查询、排序与分页 |
| GET | `/api/modules/{module}/records/{record_id}` | 单条记录 |
| POST | `/api/modules/{module}/sync` | 从飞书同步最新数据 |
| GET | `/api/sync-logs` | 最近同步记录 |

`module` 取值：`registration` 或 `materials`。交互式 API 文档：`http://127.0.0.1:8000/docs`。

门户 `portal_id` 取值：`website`、`materials-query`。

门户配置请求：

```json
{ "base_url": "192.168.11.15:8001" }
```

服务端会规范化为 `http://192.168.11.15:8001` 并保存到 SQLite；只允许 http/https 地址。

查询请求示例：

```json
{
  "months": ["26年8月"],
  "progress": ["完成开发者验证"],
  "q": "",
  "filters": [
    {
      "field": "安全等级",
      "operator": "is_any",
      "values": ["高安全"]
    }
  ],
  "logic": "and",
  "registration_category": null,
  "field_filters": [
    { "field": "审核月份", "values": ["26年8月", "26年9月"] }
  ],
  "batch_accounts": [],
  "page": 1,
  "page_size": 20,
  "sort_field": "账号",
  "sort_direction": "asc"
}
```

## 测试

```bash
./.venv/bin/pytest -q
cd frontend && pnpm typecheck && pnpm build
```

已覆盖：健康检查、字段元数据、字段筛选、筛选方案读写、字段选项、批量账号查询、材料有效数据口径、注册分类筛选（成功 / 失败 / 可用账号）、筛选统计联动、分页与搜索、官网白包地址读写与校验。

## 说明

- 初始数据快照位于 `backend/data/seed/`，首次启动时写入 `backend/data/atlas.db`；点击「同步飞书」会用最新数据整体替换对应模块。
- 本工具面向内部运营场景，默认无登录鉴权，请仅在受信任的内网或本机环境部署。
- 飞书原始数据可能含个人信息，请勿公开部署或提交到公开仓库。
