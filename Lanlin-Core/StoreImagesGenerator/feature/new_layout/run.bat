@echo off
chcp 65001 >nul
rem 启动八级商店图生成 Web 应用（Windows）
cd /d "%~dp0"

if not exist ".venv" (
    echo 创建虚拟环境...
    python -m venv .venv
    if errorlevel 1 (
        echo [错误] 创建虚拟环境失败，请确认已安装 Python 3 并加入 PATH。
        pause
        exit /b 1
    )
    .venv\Scripts\python -m pip install --upgrade pip
    .venv\Scripts\pip install -r requirements.txt
    if errorlevel 1 (
        echo [错误] 依赖安装失败，请检查网络或 requirements.txt。
        pause
        exit /b 1
    )
)

echo 启动服务: http://127.0.0.1:5002
.venv\Scripts\python -u app.py
