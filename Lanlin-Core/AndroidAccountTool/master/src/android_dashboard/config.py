from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from android_account.metadata import DEFAULT_SOURCE_URL


@dataclass(frozen=True)
class DashboardSettings:
    db_path: Path = Path("local_data/dashboard.sqlite3")
    feishu_source: str = DEFAULT_SOURCE_URL
    session_hours: int = 12
    cookie_secure: bool = False

    @classmethod
    def from_env(
        cls, db_path: str | Path | None = None
    ) -> "DashboardSettings":
        configured_path = db_path or os.getenv(
            "DASHBOARD_DB", "local_data/dashboard.sqlite3"
        )
        return cls(
            db_path=Path(configured_path),
            feishu_source=os.getenv(
                "DASHBOARD_FEISHU_SOURCE", DEFAULT_SOURCE_URL
            ),
            session_hours=int(os.getenv("DASHBOARD_SESSION_HOURS", "12")),
            cookie_secure=os.getenv("DASHBOARD_COOKIE_SECURE", "0") == "1",
        )
