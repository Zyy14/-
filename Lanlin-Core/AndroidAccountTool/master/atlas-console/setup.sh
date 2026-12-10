#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

PYTHON_BIN="${PYTHON_BIN:-python3}"

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "未找到 Python 3，请先安装 Python 3.9 或更高版本。" >&2
  exit 1
fi

if [ ! -d .venv ]; then
  echo "→ 创建 Python 虚拟环境"
  "$PYTHON_BIN" -m venv .venv
fi

echo "→ 安装后端依赖"
./.venv/bin/pip install --quiet --upgrade pip
./.venv/bin/pip install --quiet -r requirements-dev.txt

if ! command -v pnpm >/dev/null 2>&1; then
  echo "未找到 pnpm。请先安装 pnpm（例如：corepack enable && corepack prepare pnpm@latest --activate）。" >&2
  exit 1
fi

echo "→ 安装并构建前端"
(
  cd frontend
  pnpm install --frozen-lockfile
  pnpm build
)

if [ ! -f .env ]; then
  cp .env.example .env
  echo "→ 已生成 .env（如需修改飞书 CLI 配置可编辑该文件）"
fi

echo
echo "安装完成。运行 ./start.sh 启动：http://127.0.0.1:8000"
echo "开发模式运行 ./dev.sh（前端 5173，后端 8000）。"
