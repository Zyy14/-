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
    forwarding_sender_config: Path = Path("local_data/forwarding_senders.json")
    microsoft_oauth: dict[str, str] | None = None
    llm_provider_name: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_base_url: str = ""
    llm_temperature: float = 0.8
    llm_max_tokens: int = 500

    def create_llm_provider(self):
        """Create an LLM provider from settings, or None if not configured."""
        if not self.llm_api_key:
            return None
        from .llm_provider import create_llm_provider
        return create_llm_provider(
            self.llm_provider_name or "deepseek",
            self.llm_api_key,
            model=self.llm_model or None,
            base_url=self.llm_base_url or None,
        )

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
            forwarding_sender_config=Path(os.getenv("FORWARDING_SENDER_CONFIG", "local_data/forwarding_senders.json")),
            microsoft_oauth={"client_id": os.getenv("MICROSOFT_CLIENT_ID", "").strip(), "token_path": os.getenv("MICROSOFT_TOKEN_PATH", "local_data/microsoft_tokens.json")},
            llm_provider_name=os.getenv("LLM_PROVIDER", ""),
            llm_api_key=os.getenv("LLM_API_KEY", ""),
            llm_model=os.getenv("LLM_MODEL", ""),
            llm_base_url=os.getenv("LLM_BASE_URL", ""),
            llm_temperature=float(os.getenv("LLM_TEMPERATURE", "0.8")),
            llm_max_tokens=int(os.getenv("LLM_MAX_TOKENS", "500")),
        )
