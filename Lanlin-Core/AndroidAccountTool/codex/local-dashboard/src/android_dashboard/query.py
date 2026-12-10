from __future__ import annotations

from collections import Counter
from typing import Any, Iterable


class Page(dict[str, Any]):
    @property
    def items(self):
        return self["items"]

    @property
    def total(self):
        return self["total"]

    @property
    def page(self):
        return self["page"]

    @property
    def pages(self):
        return self["pages"]


def _page(items: Iterable[dict[str, Any]], page: int = 1, page_size: int = 50) -> Page:
    values = list(items)
    page = max(page, 1)
    page_size = min(max(page_size, 1), 200)
    start = (page - 1) * page_size
    return Page(items=values[start : start + page_size], total=len(values), page=page, page_size=page_size, pages=(len(values) + page_size - 1) // page_size)


def account_overview(accounts: list[dict[str, Any]]) -> dict[str, int]:
    return dict(Counter(item.get("month") or "未归档月份" for item in accounts))


def lifecycle_overview(accounts: list[dict[str, Any]]) -> dict[str, int]:
    return dict(Counter(item.get("lifecycle") or "待处理" for item in accounts))


def attention_overview(data: dict[str, Any]) -> dict[str, int]:
    return {
        "邮箱缺口": int(data.get("shortage", {}).get("gap", 0)),
        "IP超限异常": sum(item.get("state") == "超限异常" for item in data.get("ips", [])),
        "邮箱待人工确认": sum(item.get("state") in ("异常", "待确认") for item in data.get("emails", [])),
        "账号有阻塞": sum(bool(item.get("blocked")) for item in data.get("accounts", [])),
    }


def filter_accounts(accounts: list[dict[str, Any]], *, month: str = "", lifecycle: str = "", stage: str = "", search: str = "", blocked: str = "", page: int = 1, page_size: int = 50) -> dict[str, Any]:
    search = search.casefold().strip()
    values = []
    for item in accounts:
        if month and item.get("month") != month: continue
        if lifecycle and item.get("lifecycle") != lifecycle: continue
        if stage and item.get("current") != stage: continue
        has_blockers = bool(item.get("blockers") or item.get("blocked"))
        if blocked == "yes" and not has_blockers: continue
        if blocked == "no" and has_blockers: continue
        if search and search not in str(item.get("account", "")).casefold(): continue
        values.append(item)
    return _page(values, page, page_size)


def filter_emails(emails: list[dict[str, Any]], *, state: str = "", country: str = "", source: str = "", search: str = "", page: int = 1, page_size: int = 50) -> dict[str, Any]:
    search = search.casefold().strip(); values = []
    for item in emails:
        if state and item.get("state") != state: continue
        if country and item.get("country") != country: continue
        if source and item.get("source") != source: continue
        haystack = " ".join(str(item.get(key, "")) for key in ("email", "account", "ip")).casefold()
        if search and search not in haystack: continue
        values.append(item)
    return _page(values, page, page_size)


def filter_ips(ips: list[dict[str, Any]], *, state: str = "", base: str = "", country: str = "", source: str = "", search: str = "", page: int = 1, page_size: int = 50) -> dict[str, Any]:
    search = search.casefold().strip(); values = []
    for item in ips:
        if state and item.get("state") != state: continue
        if base and item.get("base") != base: continue
        if country and item.get("country") != country: continue
        if source and item.get("source") != source: continue
        haystack = " ".join(str(item.get(key, "")) for key in ("ip", "account", "country", "source")).casefold()
        if search and search not in haystack: continue
        values.append(item)
    return _page(values, page, page_size)


def resource_overview(data: dict[str, Any]) -> dict[str, dict[str, int]]:
    return {"cards": dict(Counter(item.get("state", "异常") for item in data.get("cards", []))), "phones": dict(Counter(item.get("state", "异常") for item in data.get("phones", [])))}


def filter_cards(cards: list[dict[str, Any]], *, state: str = "", region: str = "", channel: str = "", page: int = 1, page_size: int = 50) -> dict[str, Any]:
    return _page((item for item in cards if (not state or item.get("state") == state) and (not region or item.get("region") == region) and (not channel or item.get("channel") == channel)), page, page_size)


def filter_phones(phones: list[dict[str, Any]], *, state: str = "", channel: str = "", location: str = "", page: int = 1, page_size: int = 50) -> dict[str, Any]:
    return _page((item for item in phones if (not state or item.get("state") == state) and (not channel or item.get("channel") == channel) and (not location or item.get("location") == location)), page, page_size)
