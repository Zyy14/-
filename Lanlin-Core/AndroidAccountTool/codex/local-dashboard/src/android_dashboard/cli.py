from __future__ import annotations

import argparse
import getpass
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

import uvicorn

from .app import create_app
from .auth import Role
from .config import DashboardSettings
from .db import Database, utc_now
from .migration_preview import (
    MigrationPreview,
    build_migration_preview,
    write_confirmation_csv,
    write_preview_html,
)
from .migrations import apply_migrations
from .repositories import AuditRepository, SnapshotRepository, UserRepository


DEFAULT_DB = Path("local_data/dashboard.sqlite3")


def _add_db_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB,
        help=f"SQLite 数据库路径（默认：{DEFAULT_DB}）",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="android-account-dashboard",
        description="管理本地只读 Android 账号生产看板",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help="启动 Web 看板（默认允许局域网访问）")
    _add_db_argument(serve)
    serve.add_argument(
        "--host",
        default="0.0.0.0",
        help="监听地址（默认 0.0.0.0，允许局域网访问；仅本机可用时传 127.0.0.1）",
    )
    serve.add_argument("--port", type=int, default=8765, help="监听端口")
    serve.add_argument(
        "--snapshot",
        type=Path,
        help="启动前导入脱敏的本地快照 JSON",
    )

    init_admin = commands.add_parser(
        "init-admin", help="通过安全提示创建本地管理员"
    )
    _add_db_argument(init_admin)
    init_admin.add_argument("--username", required=True, help="管理员用户名")

    reset_password = commands.add_parser(
        "reset-password", help="通过安全提示重置已有本地用户密码"
    )
    _add_db_argument(reset_password)
    reset_password.add_argument("--username", required=True, help="用户名")

    import_snapshot = commands.add_parser(
        "import-snapshot", help="导入脱敏的本地快照 JSON"
    )
    _add_db_argument(import_snapshot)
    import_snapshot.add_argument("path", type=Path, help="快照 JSON 路径")

    preview = commands.add_parser(
        "migration-preview", help="基于当前快照生成迁移预览产物"
    )
    _add_db_argument(preview)
    preview.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="HTML 和确认 CSV 输出目录",
    )
    return parser


def _read_snapshot(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("tables"), list):
        raise ValueError("快照必须是包含 tables 数组的 JSON 对象")
    return payload


def _database(path: Path) -> Database:
    database = Database(path)
    apply_migrations(database)
    return database


def _record_preview(
    database: Database,
    snapshot_id: int,
    output_directory: Path,
    preview: MigrationPreview,
) -> int:
    with database.transaction(immediate=True) as connection:
        cursor = connection.execute(
            "INSERT INTO migration_runs("
            "snapshot_version_id,actor_id,status,output_directory,created_at"
            ") VALUES (?,NULL,'previewed',?,?)",
            (snapshot_id, str(output_directory), utc_now()),
        )
        run_id = int(cursor.lastrowid)
        connection.executemany(
            "INSERT INTO migration_items("
            "migration_run_id,table_name,record_id,locator,category,"
            "current_value,target_value,recommended_action,reason"
            ") VALUES (?,?,?,?,?,?,?,?,?)",
            [
                (
                    run_id,
                    item.table,
                    item.record_id,
                    item.locator,
                    item.category,
                    item.current_value,
                    item.target_value,
                    item.recommended_action,
                    item.reason,
                )
                for item in preview.items
            ],
        )
    return run_id


def _serve(args: argparse.Namespace) -> int:
    payload = _read_snapshot(args.snapshot) if args.snapshot else None
    settings = DashboardSettings.from_env(args.db)
    uvicorn.run(
        create_app(settings, payload),
        host=args.host,
        port=args.port,
    )
    return 0


def _init_admin(args: argparse.Namespace) -> int:
    password = getpass.getpass("管理员密码：")
    confirmation = getpass.getpass("再次输入管理员密码：")
    if password != confirmation:
        raise ValueError("两次输入的密码不一致")
    database = _database(args.db)
    user = UserRepository(database).create_user(
        args.username, password, Role.ADMIN
    )
    print(f"已创建管理员：{user.username}")
    return 0


def _reset_password(args: argparse.Namespace) -> int:
    password = getpass.getpass("新密码：")
    confirmation = getpass.getpass("再次输入新密码：")
    if password != confirmation:
        raise ValueError("两次输入的密码不一致")
    database = _database(args.db)
    users = UserRepository(database)
    user = users.get_by_username(args.username)
    if user is None:
        raise ValueError(f"用户不存在：{args.username.strip()}")
    users.reset_password(user.id, password)
    AuditRepository(database).record(
        actor_id=None,
        action="user.password.reset.local",
        target=user.username,
        details={},
        result="succeeded",
    )
    print(f"已重置用户密码：{user.username}；该用户现有登录会话已失效")
    return 0


def _import_snapshot(args: argparse.Namespace) -> int:
    payload = _read_snapshot(args.path)
    database = _database(args.db)
    version_id = SnapshotRepository(database).import_local(
        payload, actor_id=None, partial=True
    )
    snapshot = SnapshotRepository(database).get(version_id)
    print(
        f"已导入快照 {version_id}：{snapshot.table_count} 张表，"
        f"{snapshot.record_count} 条记录"
    )
    return 0


def _migration_preview(args: argparse.Namespace) -> int:
    database = _database(args.db)
    snapshot = SnapshotRepository(database).current()
    if snapshot is None:
        raise ValueError("当前数据库没有可用快照，请先执行 import-snapshot")
    preview = build_migration_preview(snapshot.payload)
    html_path = write_preview_html(preview, args.output_dir / "preview.html")
    csv_path = write_confirmation_csv(
        preview, args.output_dir / "confirmation.csv"
    )
    run_id = _record_preview(
        database, snapshot.id, args.output_dir.resolve(), preview
    )
    print(f"迁移预览 {run_id} 已生成：{html_path}；{csv_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    if argv is None:
        argv = sys.argv[1:]
    if not argv:
        argv = ["serve"]
    args = parser.parse_args(argv)
    handlers = {
        "serve": _serve,
        "init-admin": _init_admin,
        "reset-password": _reset_password,
        "import-snapshot": _import_snapshot,
        "migration-preview": _migration_preview,
    }
    try:
        return handlers[args.command](args)
    except (
        FileNotFoundError,
        json.JSONDecodeError,
        sqlite3.IntegrityError,
        ValueError,
    ) as exc:
        parser.error(str(exc))
        return 2
