# 料子处理

准备阶段控制台与脚本：OCR/企查查/排错/售后导出，以及 Web 看板。不含料子与产出数据。

## 安装

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pip install -r app/requirements-web.txt

cd web && npm install && cd ..
cp .env.example .env   # 填入百度 OCR / DeepSeek 等密钥
```

## 运行

```bash
# 一键（后端 :8000 + 前端 :5173）
./scripts/dev.sh

# 或分别启动
./scripts/serve_backend.sh
./scripts/serve_frontend.sh
```

浏览器打开 http://127.0.0.1:5173/

## 说明

- **邓白氏查询**在兄弟目录（与本仓同级的邓白氏项目路径），本仓只负责准备与桥接脚本。
- 本地配置请从 `.env.example` 复制为 `.env`，勿提交密钥。
