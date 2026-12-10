#!/usr/bin/env bash
# 启动八级商店图生成 Web 应用
set -e
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "创建虚拟环境..."
  python3 -m venv --system-site-packages .venv
  .venv/bin/pip install -r requirements.txt
fi

echo "启动服务: http://127.0.0.1:5001"
.venv/bin/python -u app.py
