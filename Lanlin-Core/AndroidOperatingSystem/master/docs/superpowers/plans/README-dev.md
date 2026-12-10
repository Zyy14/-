# 开发启动说明

## 前置条件

- Python 3 + 项目根目录 `venv`（已安装依赖：`uvicorn`、`fastapi` 等）
- Node.js + 已在 `web/` 执行过 `npm install`

## 一键启动（推荐）

在项目根目录执行：

```bash
./scripts/dev.sh
```

会同时启动：

- 后端：`uvicorn app.main:app --port 8000`（`http://127.0.0.1:8000`）
- 前端：`web` 下 `npm run dev`（固定监听 `127.0.0.1:5173`，不要只开 `localhost` 的 IPv6）

若 8000 / 5173 已有进程，脚本会复用、不重复启动。Ctrl+C 只会停掉**本次新拉起**的进程。

> 注意：`dev.sh` **不**使用 `--reload`。长 OCR 期间热重载会杀掉 FastAPI 父进程、孤儿化子进程并释放锁。若仅改 API、且无进行中 OCR，可选用：`./venv/bin/uvicorn app.main:app --reload --port 8000`。

## 分开启动

```bash
# 后端（项目根；与 dev.sh 一致，无 --reload）
./venv/bin/uvicorn app.main:app --port 8000

# 前端（另开终端；端口 5173，被占用则退出）
cd web && npm run dev
```

前端 Axios 基址为 `http://127.0.0.1:8000`（见 `web/src/api/client.ts`）。CORS 仅允许 `5173`。

## 常用页面

| 路径 | 说明 |
|------|------|
| `/` | 准备阶段（批次列表） |
| `/logs` | 全局日志（按批次筛选，展开行查看 `preview_tail`） |

## 构建

```bash
cd web && npm run build
```
