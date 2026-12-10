from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable


DEFAULT_ENDPOINT = "https://openapi-rdc.aliyuncs.com"
VALID_ACCESS_LEVELS = {20, 30, 40}


class CodeupApiError(RuntimeError):
    """A Codeup API request failed."""


class CodeupClient:
    def __init__(
        self,
        organization_id: str,
        access_token: str,
        *,
        endpoint: str = DEFAULT_ENDPOINT,
        timeout: float = 30.0,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        if not organization_id.strip():
            raise ValueError("Codeup 企业 ID 不能为空")
        if not access_token.strip():
            raise ValueError("Codeup 个人访问令牌不能为空")
        self.organization_id = organization_id.strip()
        self._access_token = access_token.strip()
        self.endpoint = endpoint.rstrip("/")
        self.timeout = timeout
        self._opener = opener or urllib.request.urlopen

    def add_repository_member(
        self,
        repository_id: str,
        aliyun_pk: str,
        *,
        access_level: int = 30,
    ) -> dict[str, Any]:
        """Add one Alibaba Cloud account to one Codeup repository."""
        repository_id = repository_id.strip()
        aliyun_pk = aliyun_pk.strip()
        if not repository_id:
            raise ValueError("代码库 ID 不能为空")
        if not aliyun_pk or "," in aliyun_pk:
            raise ValueError("用户 ID 必须是单个阿里云账号 ID")
        if access_level not in VALID_ACCESS_LEVELS:
            raise ValueError("access_level 只能是 20、30 或 40")

        query = urllib.parse.urlencode(
            {"accessLevel": access_level, "userId": aliyun_pk}
        )
        encoded_repository_id = urllib.parse.quote(repository_id, safe="")
        url = (
            f"{self.endpoint}/oapi/v1/codeup/organizations/"
            f"{urllib.parse.quote(self.organization_id, safe='')}/repositories/"
            f"{encoded_repository_id}/members?{query}"
        )
        body = b"{}"
        request = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json; charset=utf-8",
                "x-yunxiao-token": self._access_token,
            },
        )

        try:
            with self._opener(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = self._read_http_error(exc)
            raise CodeupApiError(
                f"代码库 {repository_id} 请求失败（HTTP {exc.code}）{detail}"
            ) from None
        except urllib.error.URLError as exc:
            raise CodeupApiError(
                f"代码库 {repository_id} 请求失败：{exc.reason}"
            ) from None
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CodeupApiError(
                f"代码库 {repository_id} 返回了无法解析的响应：{exc}"
            ) from None

        if isinstance(payload, list):
            return {"success": True, "result": payload}
        if not isinstance(payload, dict):
            raise CodeupApiError(f"代码库 {repository_id} 返回格式不是 JSON 对象或数组")
        if payload.get("success") is False or payload.get("errorCode"):
            code = str(payload.get("errorCode", "unknown"))
            message = str(payload.get("errorMessage", "未知错误"))
            raise CodeupApiError(
                f"代码库 {repository_id} 添加失败：{code} {message}"
            )
        return payload

    def _read_http_error(self, exc: urllib.error.HTTPError) -> str:
        try:
            payload = json.loads(exc.read().decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return ""
        if not isinstance(payload, dict):
            return ""
        message = payload.get("errorMessage") or payload.get("message")
        if not message:
            return ""
        safe_message = str(message).replace(self._access_token, "[REDACTED]")
        return f"：{safe_message}"
