from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from feishu import FeishuClient


DEFAULT_SOURCE_URL = (
    "https://uag96dwdynp.feishu.cn/wiki/"
    "EYSKw86JyiixZ4kOk0gctLHNnLd?from=from_copylink"
)
DEFAULT_OUTPUT_PATH = Path("local_data/android_account/metadata.json")


def extract_wiki_token(source: str) -> str:
    value = source.strip()
    if not value:
        raise ValueError("飞书 Wiki 链接或 token 不能为空")
    if "://" not in value:
        return value
    path_parts = [part for part in urlparse(value).path.split("/") if part]
    try:
        wiki_index = path_parts.index("wiki")
        return path_parts[wiki_index + 1]
    except (ValueError, IndexError) as exc:
        raise ValueError("无法从链接中解析飞书 Wiki token") from exc


def collect_metadata(
    client: FeishuClient,
    source: str = DEFAULT_SOURCE_URL,
) -> dict[str, Any]:
    wiki_token = extract_wiki_token(source)
    node = client.get_wiki_node(wiki_token)
    if node.get("obj_type") != "bitable":
        raise ValueError(
            f"Wiki 节点不是多维表格，实际类型为 {node.get('obj_type', 'unknown')}"
        )

    app_token = str(node.get("obj_token", ""))
    if not app_token:
        raise ValueError("Wiki 节点缺少多维表格 obj_token")

    tables: list[dict[str, Any]] = []
    total_fields = 0
    total_views = 0
    for table in client.list_bitable_tables(app_token):
        table_id = str(table["table_id"])
        fields = client.list_bitable_fields(app_token, table_id)
        views = client.list_bitable_views(app_token, table_id)
        total_fields += len(fields)
        total_views += len(views)
        tables.append({**table, "fields": fields, "views": views})

    return {
        "schema_version": 1,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "source": {
            "url": source,
            "wiki_token": wiki_token,
            "space_id": node.get("space_id"),
            "node_token": node.get("node_token"),
            "app_token": app_token,
            "title": node.get("title"),
            "obj_type": node.get("obj_type"),
        },
        "statistics": {
            "table_count": len(tables),
            "field_count": total_fields,
            "view_count": total_views,
        },
        "tables": tables,
    }


def refresh_metadata(
    client: FeishuClient | None = None,
    source: str = DEFAULT_SOURCE_URL,
    output_path: str | Path = DEFAULT_OUTPUT_PATH,
) -> dict[str, Any]:
    metadata = collect_metadata(client or FeishuClient(), source)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(f"{destination.suffix}.tmp")
    temporary.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(destination)
    return metadata


def load_metadata(
    path: str | Path = DEFAULT_OUTPUT_PATH,
) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))
