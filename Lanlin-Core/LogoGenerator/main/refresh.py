"""
自动打开网页并完成两重登录。

用法：
  python refresh.py
  python refresh.py --nginx-username blue_eye --nginx-password xxx --username admin --password xxx
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()

from config.settings import settings
from core.auto_refresh import AutoRefresh
from utils.logger import setup_logger


def main() -> None:
    setup_logger()

    parser = argparse.ArgumentParser(description="自动打开网页并完成两重登录")
    parser.add_argument("--url", default=None, help="目标 URL（默认从 .env 读取 REFRESH_URL）")
    parser.add_argument("--nginx-username", default=None, help="Nginx 认证用户名（第一重）")
    parser.add_argument("--nginx-password", default=None, help="Nginx 认证密码（第一重）")
    parser.add_argument("--username", default=None, help="登录用户名（第二重）")
    parser.add_argument("--password", default=None, help="登录密码（第二重）")
    parser.add_argument("--headless", action="store_true", help="无头模式（不显示浏览器窗口）")
    parser.add_argument("--timeout", type=int, default=10, help="元素查找超时时间（秒，默认10）")
    args = parser.parse_args()

    url = args.url or settings.REFRESH_URL
    nginx_username = args.nginx_username or settings.REFRESH_NGINX_USERNAME
    nginx_password = args.nginx_password or settings.REFRESH_NGINX_PASSWORD
    username = args.username or settings.REFRESH_USERNAME
    password = args.password or settings.REFRESH_PASSWORD

    if not url:
        print("❌ 未提供 URL，请通过 --url 或 .env 中的 REFRESH_URL 配置")
        sys.exit(1)

    if not username or not password:
        print("❌ 未提供登录凭证，请通过参数或 .env 中的 REFRESH_USERNAME / REFRESH_PASSWORD 配置")
        sys.exit(1)

    print(f"🌐 目标网页: {url}")
    if nginx_username:
        print(f"🔐 Nginx 认证: {nginx_username}")
    print(f"👤 登录用户: {username}")

    refresh = AutoRefresh(
        url=url,
        username=username,
        password=password,
        nginx_username=nginx_username,
        nginx_password=nginx_password,
        headless=args.headless,
        timeout=args.timeout,
    )

    success = refresh.open_and_login()
    if not success:
        print("❌ 登录失败")
        sys.exit(1)


if __name__ == "__main__":
    main()
