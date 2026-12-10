from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, Callable

from feishu import FeishuApiError, FeishuClient

from android_account.metadata import DEFAULT_SOURCE_URL, extract_wiki_token

from .db import Database, utc_now
from .field_policy import allowed_fields
from .repositories import AuditRepository, SnapshotRepository


ProgressCallback = Callable[[str, int, int], None]


def fetch_feishu_snapshot(
    client: FeishuClient,
    source: str = DEFAULT_SOURCE_URL,
    progress: ProgressCallback | None = None,
) -> dict[str, Any]:
    """Read only the explicitly allowed dashboard fields from Feishu."""
    wiki_token = extract_wiki_token(source)
    node = client.get_wiki_node(wiki_token)
    if node.get("obj_type") != "bitable":
        raise ValueError(
            "Wiki 节点不是多维表格，实际类型为 "
            f"{node.get('obj_type', 'unknown')}"
        )
    app_token = str(node.get("obj_token", ""))
    if not app_token:
        raise ValueError("Wiki 节点缺少多维表格 obj_token")

    source_tables = [
        table
        for table in client.list_bitable_tables(app_token)
        if allowed_fields(str(table.get("name", "")))
    ]
    if progress:
        progress(f"已发现 {len(source_tables)} 张所需表", 0, 0)

    tables: list[dict[str, Any]] = []
    record_count = 0
    for index, table in enumerate(source_tables, 1):
        table_id = str(table["table_id"])
        table_name = str(table["name"])
        if progress:
            progress(f"读取 {table_name} 表结构", index, record_count)
        fields = client.list_bitable_fields(app_token, table_id)
        actual_names = {
            str(field.get("field_name", "")) for field in fields
        }
        requested = [
            name for name in allowed_fields(table_name) if name in actual_names
        ]
        records = list(
            client.get_bitable_records(
                app_token,
                table_id,
                text_field_as_array=True,
                field_names=requested,
            )
        )
        clean_records = []
        for record in records:
            values = record.get("fields", {})
            clean_records.append(
                {
                    "record_id": str(record.get("record_id", "")),
                    "fields": {
                        key: value
                        for key, value in values.items()
                        if key in requested
                    },
                }
            )
        record_count += len(clean_records)
        tables.append(
            {
                "table_id": table_id,
                "name": table_name,
                "fields": [
                    field
                    for field in fields
                    if field.get("field_name") in requested
                ],
                "records": clean_records,
            }
        )
        if progress:
            progress(f"完成 {table_name}", index, record_count)

    return {
        "schema_version": 1,
        "source": {
            "title": node.get("title"),
            "obj_type": node.get("obj_type"),
        },
        "tables": tables,
    }


@dataclass(frozen=True)
class SyncStartResult:
    run_id: int
    status: str


@dataclass(frozen=True)
class SyncRun:
    id: int
    actor_id: int | None
    status: str
    stage: str
    table_index: int
    table_count: int
    record_count: int
    source: str
    snapshot_version_id: int | None
    error_summary: str | None
    started_at: str
    finished_at: str | None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class SyncService:
    def __init__(
        self,
        database: Database,
        *,
        client_factory: Callable[[], FeishuClient],
        source: str = DEFAULT_SOURCE_URL,
    ) -> None:
        self.database = database
        self.client_factory = client_factory
        self.source = source
        self.snapshots = SnapshotRepository(database)
        self.audit = AuditRepository(database)

    def start(
        self, actor_id: int | None, *, run_async: bool = True
    ) -> SyncStartResult:
        with self.database.transaction(immediate=True) as connection:
            running = connection.execute(
                "SELECT id FROM sync_runs WHERE status='running' LIMIT 1"
            ).fetchone()
            if running is not None:
                return SyncStartResult(int(running["id"]), "already_running")
            cursor = connection.execute(
                "INSERT INTO sync_runs("
                "actor_id,status,stage,source,started_at"
                ") VALUES (?, 'running', '准备连接飞书', ?, ?)",
                (actor_id, self.source, utc_now()),
            )
            run_id = int(cursor.lastrowid)
        self.audit.record(
            actor_id=actor_id,
            action="sync.started",
            target=str(run_id),
            details={},
            result="started",
        )
        if run_async:
            threading.Thread(
                target=self.run,
                args=(run_id,),
                daemon=True,
                name=f"dashboard-sync-{run_id}",
            ).start()
        return SyncStartResult(run_id, "running")

    def run(self, sync_run_id: int) -> None:
        run = self.get(sync_run_id)
        if run.status != "running":
            return

        def progress(stage: str, table_index: int, record_count: int) -> None:
            with self.database.transaction() as connection:
                connection.execute(
                    "UPDATE sync_runs SET stage=?, table_index=?, record_count=? "
                    "WHERE id=? AND status='running'",
                    (stage, table_index, record_count, sync_run_id),
                )

        try:
            payload = fetch_feishu_snapshot(
                self.client_factory(), self.source, progress
            )
            table_count = len(payload["tables"])
            record_count = sum(
                len(table["records"]) for table in payload["tables"]
            )
            version_id = self.snapshots.publish(
                payload, "feishu-read-only", sync_run_id
            )
            with self.database.transaction(immediate=True) as connection:
                connection.execute(
                    "UPDATE sync_runs SET status='completed', stage='同步完成', "
                    "table_index=?, table_count=?, record_count=?, "
                    "snapshot_version_id=?, finished_at=? WHERE id=?",
                    (
                        table_count,
                        table_count,
                        record_count,
                        version_id,
                        utc_now(),
                        sync_run_id,
                    ),
                )
            self.audit.record(
                actor_id=run.actor_id,
                action="sync.completed",
                target=str(sync_run_id),
                details={
                    "table_count": table_count,
                    "record_count": record_count,
                    "snapshot_version_id": version_id,
                },
                result="succeeded",
            )
        except Exception as exc:
            summary = self._safe_error_summary(exc)
            with self.database.transaction(immediate=True) as connection:
                connection.execute(
                    "UPDATE sync_runs SET status='failed', stage='同步失败', "
                    "error_summary=?, finished_at=? WHERE id=?",
                    (summary, utc_now(), sync_run_id),
                )
            self.audit.record(
                actor_id=run.actor_id,
                action="sync.failed",
                target=str(sync_run_id),
                details={"error_type": type(exc).__name__},
                result="failed",
            )

    def get(self, sync_run_id: int) -> SyncRun:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM sync_runs WHERE id=?", (sync_run_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"同步记录不存在: {sync_run_id}")
        return self._from_row(row)

    def list_recent(self, limit: int = 20) -> list[SyncRun]:
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM sync_runs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._from_row(row) for row in rows]

    def interrupt_running(self) -> int:
        with self.database.transaction(immediate=True) as connection:
            cursor = connection.execute(
                "UPDATE sync_runs SET status='interrupted', stage='服务重启，任务中断', "
                "finished_at=? WHERE status='running'",
                (utc_now(),),
            )
            return int(cursor.rowcount)

    @staticmethod
    def _safe_error_summary(exc: Exception) -> str:
        if isinstance(exc, ValueError):
            message = str(exc)
            if message.startswith("缺少必需表:"):
                return message[:500]
            return "同步数据校验失败"
        if isinstance(exc, FeishuApiError):
            return "飞书读取失败"
        if isinstance(exc, OSError):
            return "网络读取失败"
        return f"同步执行失败（{type(exc).__name__}）"

    @staticmethod
    def _from_row(row: Any) -> SyncRun:
        return SyncRun(
            id=int(row["id"]),
            actor_id=int(row["actor_id"]) if row["actor_id"] else None,
            status=str(row["status"]),
            stage=str(row["stage"]),
            table_index=int(row["table_index"]),
            table_count=int(row["table_count"]),
            record_count=int(row["record_count"]),
            source=str(row["source"]),
            snapshot_version_id=(
                int(row["snapshot_version_id"])
                if row["snapshot_version_id"]
                else None
            ),
            error_summary=(
                str(row["error_summary"]) if row["error_summary"] else None
            ),
            started_at=str(row["started_at"]),
            finished_at=(
                str(row["finished_at"]) if row["finished_at"] else None
            ),
        )
