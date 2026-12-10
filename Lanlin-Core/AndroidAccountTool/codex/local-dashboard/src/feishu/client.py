from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from typing import Any, Callable

from .config import FeishuConfig


FEISHU_BASE = "https://open.feishu.cn/open-apis"


class FeishuApiError(RuntimeError):
    """A Feishu Open Platform request failed."""


class FeishuClient:
    def __init__(
        self,
        app_id: str | None = None,
        app_secret: str | None = None,
        *,
        timeout: float = 30.0,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        if app_id is None or app_secret is None:
            config = FeishuConfig.from_env()
            app_id = app_id if app_id is not None else config.app_id
            app_secret = app_secret if app_secret is not None else config.app_secret
        if not app_id or not app_secret:
            raise FeishuApiError("飞书未配置：请设置 FEISHU_APP_ID 和 FEISHU_APP_SECRET")
        self._app_id = app_id
        self._app_secret = app_secret
        self.timeout = timeout
        self._opener = opener or urllib.request.urlopen
        self._token = ""
        self._token_expires_at = 0.0

    def check_auth(self) -> bool:
        return bool(self._ensure_token())

    def get_wiki_node(self, token: str) -> dict[str, Any]:
        payload = self._request(
            "GET", "/wiki/v2/spaces/get_node", params={"token": token}
        )
        return payload.get("data", {}).get("node", {})

    def _ensure_token(self) -> str:
        if self._token and time.monotonic() < self._token_expires_at:
            return self._token
        payload = self._request(
            "POST",
            "/auth/v3/tenant_access_token/internal",
            body={"app_id": self._app_id, "app_secret": self._app_secret},
            authenticated=False,
        )
        self._token = str(payload.get("tenant_access_token", ""))
        if not self._token:
            raise FeishuApiError("飞书鉴权响应缺少 tenant_access_token")
        expire = max(int(payload.get("expire", 7200)) - 60, 60)
        self._token_expires_at = time.monotonic() + expire
        return self._token

    def list_bitable_tables(self, app_token: str) -> list[dict[str, Any]]:
        return self._list_bitable_items(
            f"/bitable/v1/apps/{app_token}/tables"
        )

    def list_bitable_fields(self, app_token: str, table_id: str) -> list[dict[str, Any]]:
        return self._list_bitable_items(
            f"/bitable/v1/apps/{app_token}/tables/{table_id}/fields"
        )

    def list_bitable_views(self, app_token: str, table_id: str) -> list[dict[str, Any]]:
        return self._list_bitable_items(
            f"/bitable/v1/apps/{app_token}/tables/{table_id}/views"
        )

    def _list_bitable_items(self, path: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        page_token: str | None = None
        while True:
            params: dict[str, Any] = {"page_size": 100}
            if page_token:
                params["page_token"] = page_token
            payload = self._request("GET", path, params=params)
            data = payload.get("data", {})
            items.extend(data.get("items", []))
            if not data.get("has_more"):
                return items
            page_token = data.get("page_token")

    def get_bitable_records(
        self,
        app_token: str,
        table_id: str,
        *,
        page_size: int = 500,
        text_field_as_array: bool = False,
        field_names: list[str] | None = None,
    ) -> Iterator[dict[str, Any]]:
        if not 1 <= page_size <= 500:
            raise ValueError("page_size 必须在 1 到 500 之间")
        page_token: str | None = None
        while True:
            params: dict[str, Any] = {
                "page_size": page_size,
                "text_field_as_array": str(text_field_as_array).lower(),
            }
            if field_names:
                params["field_names"] = json.dumps(field_names, ensure_ascii=False)
            if page_token:
                params["page_token"] = page_token
            payload = self._request(
                "GET",
                f"/bitable/v1/apps/{app_token}/tables/{table_id}/records",
                params=params,
            )
            data = payload.get("data", {})
            yield from data.get("items", [])
            if not data.get("has_more"):
                return
            page_token = data.get("page_token")

    def batch_get_bitable_records(
        self,
        app_token: str,
        table_id: str,
        record_ids: list[str],
        *,
        text_field_as_array: bool = False,
    ) -> list[dict[str, Any]]:
        if len(record_ids) > 500:
            raise ValueError("record_ids 每次最多 500 条")
        payload = self._request(
            "POST",
            f"/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_get",
            body={
                "record_ids": record_ids,
                "text_field_as_array": text_field_as_array,
            },
        )
        return payload.get("data", {}).get("records", [])

    def create_bitable_records(
        self,
        app_token: str,
        table_id: str,
        records: list[dict[str, Any]],
        *,
        batch_size: int = 500,
    ) -> list[dict[str, Any]]:
        return self._batch_records(
            app_token,
            table_id,
            "batch_create",
            [{"fields": fields} for fields in records],
            batch_size,
        )

    def update_bitable_records(
        self,
        app_token: str,
        table_id: str,
        records: list[dict[str, Any]],
        *,
        batch_size: int = 500,
    ) -> list[dict[str, Any]]:
        normalized = [
            {"record_id": item["record_id"], "fields": item["fields"]}
            for item in records
        ]
        return self._batch_records(
            app_token, table_id, "batch_update", normalized, batch_size
        )

    def delete_bitable_records(
        self,
        app_token: str,
        table_id: str,
        record_ids: list[str],
        *,
        batch_size: int = 500,
    ) -> int:
        self._validate_batch_size(batch_size)
        deleted = 0
        for start in range(0, len(record_ids), batch_size):
            payload = self._request(
                "POST",
                f"/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_delete",
                body={"records": record_ids[start : start + batch_size]},
            )
            deleted += sum(
                bool(item.get("deleted"))
                for item in payload.get("data", {}).get("records", [])
            )
        return deleted

    def list_sheets(self, spreadsheet_token: str) -> list[dict[str, Any]]:
        payload = self._request(
            "GET",
            f"/sheets/v3/spreadsheets/{spreadsheet_token}/sheets/query",
            params={"page_size": 200},
        )
        return payload.get("data", {}).get("sheets", [])

    def get_sheet_values(
        self, spreadsheet_token: str, ranges: list[str]
    ) -> dict[str, Any]:
        payload = self._request(
            "GET",
            f"/sheets/v2/spreadsheets/{spreadsheet_token}/values_batch_get",
            params={
                "ranges": ",".join(ranges),
                "valueRenderOption": "ToString",
                "dateTimeRenderOption": "FormattedString",
            },
        )
        return payload.get("data", {})

    def update_sheet_values(
        self,
        spreadsheet_token: str,
        cell_range: str,
        values: list[list[Any]],
    ) -> dict[str, Any]:
        payload = self._request(
            "PUT",
            f"/sheets/v2/spreadsheets/{spreadsheet_token}/values",
            body={"valueRange": {"range": cell_range, "values": values}},
        )
        return payload.get("data", {})

    def batch_update_sheet_values(
        self,
        spreadsheet_token: str,
        value_ranges: list[dict[str, Any]],
    ) -> dict[str, Any]:
        payload = self._request(
            "POST",
            f"/sheets/v2/spreadsheets/{spreadsheet_token}/values_batch_update",
            body={"valueRanges": value_ranges},
        )
        return payload.get("data", {})

    def append_sheet_values(
        self,
        spreadsheet_token: str,
        cell_range: str,
        values: list[list[Any]],
    ) -> dict[str, Any]:
        payload = self._request(
            "POST",
            f"/sheets/v2/spreadsheets/{spreadsheet_token}/values_append",
            body={"valueRange": {"range": cell_range, "values": values}},
        )
        return payload.get("data", {})

    def _batch_records(
        self,
        app_token: str,
        table_id: str,
        action: str,
        records: list[dict[str, Any]],
        batch_size: int,
    ) -> list[dict[str, Any]]:
        self._validate_batch_size(batch_size)
        output: list[dict[str, Any]] = []
        for start in range(0, len(records), batch_size):
            payload = self._request(
                "POST",
                f"/bitable/v1/apps/{app_token}/tables/{table_id}/records/{action}",
                body={"records": records[start : start + batch_size]},
            )
            output.extend(payload.get("data", {}).get("records", []))
        return output

    @staticmethod
    def _validate_batch_size(batch_size: int) -> None:
        if not 1 <= batch_size <= 500:
            raise ValueError("batch_size 必须在 1 到 500 之间")

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        authenticated: bool = True,
    ) -> dict[str, Any]:
        url = f"{FEISHU_BASE}{path}"
        if params:
            query = urllib.parse.urlencode(params)
            url = f"{url}?{query}"
        headers = {"Accept": "application/json"}
        if authenticated:
            headers["Authorization"] = f"Bearer {self._ensure_token()}"
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        request = urllib.request.Request(url, method=method, headers=headers, data=data)
        try:
            with self._opener(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            raise FeishuApiError(f"飞书 HTTP {exc.code}: {raw[:500]}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise FeishuApiError(f"飞书请求失败: {exc}") from exc
        if payload.get("code") != 0:
            raise FeishuApiError(
                f"飞书 API 错误 code={payload.get('code')}: {payload.get('msg', payload)}"
            )
        return payload
