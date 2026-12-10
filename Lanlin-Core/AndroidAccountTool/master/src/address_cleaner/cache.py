from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from .models import GeocodeResult


class GeocodeCache:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path)
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS geocode_cache (
                cache_key TEXT PRIMARY KEY,
                query TEXT NOT NULL,
                response_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        self.connection.commit()

    @staticmethod
    def key(query: str, language: str, region: str) -> str:
        raw = json.dumps([query, language, region], ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get(self, query: str, language: str, region: str) -> GeocodeResult | None:
        row = self.connection.execute(
            "SELECT response_json FROM geocode_cache WHERE cache_key = ?",
            (self.key(query, language, region),),
        ).fetchone()
        if row is None:
            return None
        return GeocodeResult.from_dict(json.loads(row[0]))

    def put(self, result: GeocodeResult, language: str, region: str) -> None:
        self.connection.execute(
            """
            INSERT OR REPLACE INTO geocode_cache(cache_key, query, response_json)
            VALUES (?, ?, ?)
            """,
            (
                self.key(result.query, language, region),
                result.query,
                json.dumps(result.to_dict(), ensure_ascii=False, separators=(",", ":")),
            ),
        )
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "GeocodeCache":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

