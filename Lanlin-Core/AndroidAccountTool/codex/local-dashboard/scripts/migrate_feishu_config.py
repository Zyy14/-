#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path


FEISHU_ENV_KEYS = (
    "FEISHU_APP_ID",
    "FEISHU_APP_SECRET",
    "FEISHU_WEBHOOK",
    "FEISHU_SECRET",
    "FEISHU_WEBHOOK_URL",
)


def parse_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def merge_env(source: Path, target: Path) -> list[str]:
    source_values = parse_env(source)
    current = target.read_text(encoding="utf-8") if target.exists() else ""
    lines = current.splitlines()
    positions: dict[str, int] = {}
    for index, raw in enumerate(lines):
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            positions[line.split("=", 1)[0].strip()] = index

    migrated: list[str] = []
    additions: list[str] = []
    for key in FEISHU_ENV_KEYS:
        if key not in source_values:
            continue
        rendered = f"{key}={source_values[key]}"
        if key in positions:
            lines[positions[key]] = rendered
        else:
            additions.append(rendered)
        migrated.append(key)
    if additions:
        if lines and lines[-1].strip():
            lines.append("")
        lines.append("# Migrated Feishu configuration")
        lines.extend(additions)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return migrated


def migrate_bot_channels(database: Path, target: Path) -> int:
    if not database.exists():
        return 0
    connection = sqlite3.connect(database)
    try:
        exists = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='feishu_channels'"
        ).fetchone()
        if not exists:
            return 0
        rows = connection.execute(
            "SELECT name, webhook, secret, is_active FROM feishu_channels ORDER BY id"
        ).fetchall()
    finally:
        connection.close()
    channels = [
        {
            "name": name,
            "webhook": webhook,
            "secret": secret or "",
            "is_active": bool(is_active),
        }
        for name, webhook, secret, is_active in rows
        if webhook
    ]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps({"channels": channels}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return len(channels)


def main() -> int:
    parser = argparse.ArgumentParser(description="迁移 Blue Unicorn Eye 飞书配置")
    parser.add_argument("source_root", type=Path, help="Blue Unicorn Eye 项目目录")
    parser.add_argument("--target-root", type=Path, default=Path.cwd())
    args = parser.parse_args()

    source_root = args.source_root.resolve()
    target_root = args.target_root.resolve()
    migrated = merge_env(source_root / ".env", target_root / ".env")
    channel_count = migrate_bot_channels(
        source_root / "data" / "blue_unicorn_eye.db",
        target_root / "config" / "feishu_bots.local.json",
    )
    print("已迁移环境变量：" + (", ".join(migrated) if migrated else "无"))
    print(f"已迁移机器人渠道：{channel_count} 个")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
