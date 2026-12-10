from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

from .models import GeocodeResult


GEOCODE_URL = "https://maps.googleapis.com/maps/api/geocode/json"

_GOOGLE_LEVELS = (
    "street_number",
    "premise",
    "subpremise",
    "route",
    "neighborhood",
    "sublocality",
    "administrative_area_level_3",
    "administrative_area_level_2",
    "locality",
    "administrative_area_level_1",
    "country",
)


class GoogleGeocoder:
    def __init__(
        self,
        api_key: str,
        *,
        language: str = "zh-CN",
        region: str = "cn",
        qps: float = 5.0,
        timeout: float = 15.0,
        max_retries: int = 3,
        opener: Callable[..., Any] | None = None,
    ):
        self.api_key = api_key
        self.language = language
        self.region = region
        self.minimum_interval = 1.0 / qps if qps > 0 else 0.0
        self.timeout = timeout
        self.max_retries = max_retries
        self._opener = opener or urllib.request.urlopen
        self._last_request_at = 0.0

    def geocode(self, query: str) -> GeocodeResult:
        params = urllib.parse.urlencode(
            {
                "address": query,
                "key": self.api_key,
                "language": self.language,
                "region": self.region,
            }
        )
        url = f"{GEOCODE_URL}?{params}"

        for attempt in range(self.max_retries + 1):
            self._throttle()
            try:
                request = urllib.request.Request(
                    url,
                    headers={"User-Agent": "google-address-cleaner/0.1"},
                )
                with self._opener(request, timeout=self.timeout) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                status = payload.get("status", "UNKNOWN_ERROR")
                if status in {"UNKNOWN_ERROR", "OVER_QUERY_LIMIT"} and attempt < self.max_retries:
                    time.sleep(2**attempt)
                    continue
                return _parse_response(query, payload)
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                if attempt < self.max_retries:
                    time.sleep(2**attempt)
                    continue
                return GeocodeResult(query=query, status="NETWORK_ERROR", error_message=str(exc))

        return GeocodeResult(query=query, status="UNKNOWN_ERROR")

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request_at
        if elapsed < self.minimum_interval:
            time.sleep(self.minimum_interval - elapsed)
        self._last_request_at = time.monotonic()


def _parse_response(query: str, payload: dict[str, Any]) -> GeocodeResult:
    status = str(payload.get("status", "UNKNOWN_ERROR"))
    results = payload.get("results") or []
    error_message = str(payload.get("error_message", ""))
    if status != "OK" or not results:
        return GeocodeResult(query=query, status=status, error_message=error_message)

    first = results[0]
    location = first.get("geometry", {}).get("location", {})
    return GeocodeResult(
        query=query,
        status=status,
        has_result=True,
        formatted_address=str(first.get("formatted_address", "")),
        google_level=_infer_google_level(first),
        latitude=location.get("lat"),
        longitude=location.get("lng"),
        place_id=str(first.get("place_id", "")),
        partial_match=bool(first.get("partial_match", False)),
        error_message=error_message,
    )


def _infer_google_level(result: dict[str, Any]) -> str:
    types: set[str] = set(result.get("types") or [])
    for component in result.get("address_components") or []:
        types.update(component.get("types") or [])
    for level in _GOOGLE_LEVELS:
        if level in types:
            return level
    return next(iter(result.get("types") or []), "")

