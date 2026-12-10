"""Microsoft OAuth bootstrap for personal Outlook sender accounts.

Uses the official authorization-code flow. The browser performs the login;
the local app receives the callback and caches a refresh-capable token.
"""
from __future__ import annotations

import json
import secrets
import threading
import webbrowser
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen


AUTHORITY = "https://login.microsoftonline.com/consumers"
AUTHORIZE_URL = AUTHORITY + "/oauth2/v2.0/authorize"
TOKEN_URL = AUTHORITY + "/oauth2/v2.0/token"
DEFAULT_SCOPES = ("offline_access", "https://outlook.office.com/SMTP.Send")


@dataclass(frozen=True)
class OAuthConfig:
    client_id: str
    redirect_uri: str = "http://127.0.0.1:8765/oauth/microsoft/callback"
    scopes: tuple[str, ...] = DEFAULT_SCOPES

    @classmethod
    def from_mapping(cls, value: dict[str, Any]) -> "OAuthConfig":
        client_id = str(value.get("client_id", "")).strip()
        if not client_id:
            raise ValueError("缺少 Microsoft OAuth client_id")
        scopes = tuple(str(item) for item in value.get("scopes", DEFAULT_SCOPES))
        return cls(client_id=client_id, redirect_uri=str(value.get("redirect_uri", cls.redirect_uri)), scopes=scopes)


class TokenStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def load(self, email: str) -> dict[str, Any] | None:
        if not self.path.exists():
            return None
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        return payload.get(email.casefold()) if isinstance(payload, dict) else None

    def save(self, email: str, token: dict[str, Any]) -> None:
        payload: dict[str, Any] = {}
        if self.path.exists():
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                payload = raw
        payload[email.casefold()] = token
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def authorization_url(config: OAuthConfig, *, state: str | None = None) -> tuple[str, str]:
    value = state or secrets.token_urlsafe(24)
    query = urlencode({
        "client_id": config.client_id,
        "response_type": "code",
        "redirect_uri": config.redirect_uri,
        "response_mode": "query",
        "scope": " ".join(config.scopes),
        "state": value,
    })
    return AUTHORIZE_URL + "?" + query, value


def exchange_code(config: OAuthConfig, code: str, *, client_secret: str = "") -> dict[str, Any]:
    body = urlencode({
        "client_id": config.client_id,
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": config.redirect_uri,
        "scope": " ".join(config.scopes),
        **({"client_secret": client_secret} if client_secret else {}),
    }).encode()
    request = Request(TOKEN_URL, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urlopen(request, timeout=30) as response:
        result = json.loads(response.read().decode("utf-8"))
    if "access_token" not in result:
        raise RuntimeError(f"Microsoft OAuth token 获取失败: {result.get('error_description', result)}")
    return result


def refresh_access_token(config: OAuthConfig, refresh_token: str, *, client_secret: str = "") -> dict[str, Any]:
    if not refresh_token:
        raise ValueError("refresh_token 不能为空")
    body = urlencode({"client_id": config.client_id, "grant_type": "refresh_token", "refresh_token": refresh_token, "scope": " ".join(config.scopes), **({"client_secret": client_secret} if client_secret else {})}).encode()
    request = Request(TOKEN_URL, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urlopen(request, timeout=30) as response:
        result = json.loads(response.read().decode("utf-8"))
    if "access_token" not in result:
        raise RuntimeError(f"Microsoft OAuth token 刷新失败: {result.get('error_description', result)}")
    return result


class CallbackServer:
    def __init__(self, redirect_uri: str, expected_state: str) -> None:
        parsed = urlparse(redirect_uri)
        self.server = HTTPServer((parsed.hostname or "127.0.0.1", parsed.port or 80), self._handler(expected_state))
        self.code: str | None = None
        self.error: str | None = None

    def _handler(self, expected_state: str):
        owner = self
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                query = parse_qs(urlparse(self.path).query)
                if query.get("state", [""])[0] != expected_state:
                    owner.error = "OAuth state 校验失败"
                else:
                    owner.code = query.get("code", [None])[0]
                    owner.error = query.get("error_description", [None])[0]
                self.send_response(200)
                self.end_headers()
                self.wfile.write("授权完成，可以关闭此页面。".encode("utf-8"))
                threading.Thread(target=owner.server.shutdown, daemon=True).start()
            def log_message(self, *_: Any) -> None:
                return
        return Handler

    def wait(self, timeout: float = 300) -> str:
        self.server.timeout = timeout
        self.server.handle_request()
        self.server.server_close()
        if self.error or not self.code:
            raise RuntimeError(self.error or "OAuth 未返回授权 code")
        return self.code


def authorize_interactive(config: OAuthConfig, *, email: str, token_store: TokenStore, client_secret: str = "") -> dict[str, Any]:
    url, state = authorization_url(config)
    callback = CallbackServer(config.redirect_uri, state)
    webbrowser.open(url)
    token = exchange_code(config, callback.wait(), client_secret=client_secret)
    token_store.save(email, token)
    return token
