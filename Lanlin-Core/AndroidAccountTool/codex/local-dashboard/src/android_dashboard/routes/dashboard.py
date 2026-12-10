from __future__ import annotations

from collections import defaultdict
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from ..projection import build_projection
from ..query import (
    account_overview,
    attention_overview,
    filter_accounts,
    filter_cards,
    filter_emails,
    filter_ips,
    filter_phones,
    lifecycle_overview,
)
from ..status import summarize
from .auth import current_user


router = APIRouter()


def _guard(request: Request):
    if current_user(request) is None:
        return RedirectResponse("/login", status_code=303)
    return None


def _current(request: Request):
    snapshots = request.app.state.snapshots
    snapshot_id = snapshots.current_id()
    with request.app.state.projection_cache_lock:
        if request.app.state.projection_cache_id == snapshot_id:
            return request.app.state.projection_cache_value
        snapshot = snapshots.get(snapshot_id) if snapshot_id is not None else None
        payload = snapshot.payload if snapshot else {}
        value = (snapshot, build_projection(payload))
        request.app.state.projection_cache_id = snapshot_id
        request.app.state.projection_cache_value = value
        return value


def _page_url(
    request: Request, page: int | None, *, parameter: str = "page"
) -> str | None:
    if page is None:
        return None
    params = dict(request.query_params)
    params[parameter] = str(page)
    return f"{request.url.path}?{urlencode(params)}"


def _pagination(
    request: Request, result: dict, *, parameter: str = "page"
) -> dict[str, str | None]:
    page = int(result["page"])
    pages = int(result["pages"])
    return {
        "previous": _page_url(
            request, page - 1 if page > 1 else None, parameter=parameter
        ),
        "next": _page_url(
            request, page + 1 if page < pages else None, parameter=parameter
        ),
    }


def _account_names(data: dict) -> dict[str, str]:
    return {
        str(account["record_id"]): str(account["account"])
        for account in data["accounts"]
    }


def _resource_links(
    data: dict, resource: str, id_field: str = "record_id"
) -> dict[str, list[str]]:
    links: dict[str, list[str]] = defaultdict(list)
    for account in data["accounts"]:
        resource_id = str(account.get("relations", {}).get(resource, ""))
        if resource_id:
            links[resource_id].append(str(account["account"]))
    for row in data.get(resource, []):
        links.setdefault(str(row.get(id_field, "")), [])
    return dict(links)


@router.get("/", response_class=HTMLResponse)
def overview(request: Request):
    guarded = _guard(request)
    if guarded:
        return guarded
    snapshot, data = _current(request)
    months = account_overview(data["accounts"])
    lifecycles = lifecycle_overview(data["accounts"])
    metrics = [
        {
            "label": "可用邮箱",
            "value": data["shortage"]["available"],
            "href": "/emails?state=可用",
        },
        {
            "label": "邮箱缺口",
            "value": data["shortage"]["gap"],
            "href": "/accounts?blocked=yes",
        },
        {
            "label": "准备阻塞",
            "value": sum(bool(item["blockers"]) for item in data["accounts"]),
            "href": "/accounts?blocked=yes",
        },
        {
            "label": "注册待处理",
            "value": sum(
                item["registration"] not in ("已完成", "注册失败")
                for item in data["accounts"]
            ),
            "href": "/accounts",
        },
        {
            "label": "白包审核中",
            "value": sum(
                item["lifecycle"] == "白包审核中"
                for item in data["accounts"]
            ),
            "href": "/accounts?lifecycle=白包审核中",
        },
        {
            "label": "协议缺失",
            "value": sum(
                bool(item["protocol_missing"]) for item in data["accounts"]
            ),
            "href": "/accounts",
        },
        {
            "label": "可用IP",
            "value": sum(
                item["state"]
                in ("可分配第1个邮箱", "可分配第2个邮箱")
                for item in data["ips"]
            ),
            "href": "/ips",
        },
        {
            "label": "可用信用卡",
            "value": data["card_counts"].get("待使用", 0),
            "href": "/resources?card_state=待使用",
        },
        {
            "label": "可用手机卡",
            "value": data["phone_counts"].get("可分配", 0),
            "href": "/resources?phone_state=可分配",
        },
    ]
    return request.app.state.templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "snapshot": snapshot,
            "summary": summarize(snapshot.payload) if snapshot else summarize({}),
            "data": data,
            "metrics": metrics,
            "months": months,
            "month_max": max(months.values(), default=1),
            "lifecycles": lifecycles,
            "attention": attention_overview(data),
        },
    )


@router.get("/accounts", response_class=HTMLResponse)
def accounts(
    request: Request,
    month: str = "",
    lifecycle: str = "",
    stage: str = "",
    q: str = "",
    blocked: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    guarded = _guard(request)
    if guarded:
        return guarded
    snapshot, data = _current(request)
    result = filter_accounts(
        data["accounts"],
        month=month,
        lifecycle=lifecycle,
        stage=stage,
        search=q,
        blocked=blocked,
        page=page,
        page_size=page_size,
    )
    return request.app.state.templates.TemplateResponse(
        request,
        "accounts.html",
        {
            "snapshot": snapshot,
            "result": result,
            "filters": {
                "month": month,
                "lifecycle": lifecycle,
                "stage": stage,
                "q": q,
                "blocked": blocked,
                "page_size": page_size,
            },
            "months": sorted(account_overview(data["accounts"])),
            "lifecycles": sorted(lifecycle_overview(data["accounts"])),
            "pagination": _pagination(request, result),
        },
    )


@router.get("/accounts/{record_id}", response_class=HTMLResponse)
def account_detail(record_id: str, request: Request):
    guarded = _guard(request)
    if guarded:
        return guarded
    snapshot, data = _current(request)
    account = next(
        (item for item in data["accounts"] if item["record_id"] == record_id),
        None,
    )
    if account is None:
        raise HTTPException(status_code=404, detail="账号不存在")
    preparation_labels = (
        ("material", "料子"),
        ("email", "邮箱/养号"),
        ("ip", "IP"),
        ("host", "Host/官网"),
        ("card", "信用卡"),
    )
    return request.app.state.templates.TemplateResponse(
        request,
        "account_detail.html",
        {
            "snapshot": snapshot,
            "account": account,
            "preparation_labels": preparation_labels,
        },
    )


@router.get("/emails", response_class=HTMLResponse)
def emails(
    request: Request,
    state: str = "",
    country: str = "",
    source: str = "",
    q: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    guarded = _guard(request)
    if guarded:
        return guarded
    snapshot, data = _current(request)
    account_names = _account_names(data)
    reverse_links = _resource_links(data, "email")
    rows = []
    for item in data["emails"]:
        linked = [
            account_names[account_id]
            for account_id in item["account_ids"]
            if account_id in account_names
        ]
        linked.extend(reverse_links.get(item["record_id"], []))
        rows.append({**item, "linked_accounts": sorted(set(linked))})
    result = filter_emails(
        rows,
        state=state,
        country=country,
        source=source,
        search=q,
        page=page,
        page_size=page_size,
    )
    return request.app.state.templates.TemplateResponse(
        request,
        "emails.html",
        {
            "snapshot": snapshot,
            "result": result,
            "filters": {
                "state": state,
                "country": country,
                "source": source,
                "q": q,
                "page_size": page_size,
            },
            "states": sorted(data["email_counts"]),
            "countries": sorted({item["country"] for item in rows if item["country"]}),
            "sources": sorted({item["source"] for item in rows if item["source"]}),
            "pagination": _pagination(request, result),
        },
    )


@router.get("/ips", response_class=HTMLResponse)
def ips(
    request: Request,
    state: str = "",
    base: str = "",
    country: str = "",
    source: str = "",
    q: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    guarded = _guard(request)
    if guarded:
        return guarded
    snapshot, data = _current(request)
    account_names = _account_names(data)
    reverse_links = _resource_links(data, "ip")
    rows = []
    for item in data["ips"]:
        linked = [
            account_names[account_id]
            for account_id in item["bound_account_ids"]
            if account_id in account_names
        ]
        linked.extend(reverse_links.get(item["record_id"], []))
        rows.append({**item, "linked_accounts": sorted(set(linked))})
    result = filter_ips(
        rows,
        state=state,
        base=base,
        country=country,
        source=source,
        search=q,
        page=page,
        page_size=page_size,
    )
    return request.app.state.templates.TemplateResponse(
        request,
        "ips.html",
        {
            "snapshot": snapshot,
            "result": result,
            "filters": {
                "state": state,
                "base": base,
                "country": country,
                "source": source,
                "q": q,
                "page_size": page_size,
            },
            "states": sorted(data["ip_counts"]),
            "bases": sorted({item["base"] for item in rows}),
            "countries": sorted({item["country"] for item in rows if item["country"]}),
            "sources": sorted({item["source"] for item in rows if item["source"]}),
            "pagination": _pagination(request, result),
        },
    )


@router.get("/resources", response_class=HTMLResponse)
def resources(
    request: Request,
    card_state: str = "",
    region: str = "",
    card_channel: str = "",
    card_page: int = Query(1, ge=1),
    card_page_size: int = Query(50, ge=1, le=200),
    phone_state: str = "",
    phone_channel: str = "",
    location: str = "",
    phone_page: int = Query(1, ge=1),
    phone_page_size: int = Query(50, ge=1, le=200),
):
    guarded = _guard(request)
    if guarded:
        return guarded
    snapshot, data = _current(request)
    account_names = _account_names(data)
    card_links = _resource_links(data, "card")
    cards_with_accounts = []
    for item in data["cards"]:
        linked = [
            account_names[account_id]
            for account_id in item["bound_account_ids"]
            if account_id in account_names
        ]
        linked.extend(card_links.get(item["record_id"], []))
        cards_with_accounts.append(
            {**item, "linked_accounts": sorted(set(linked))}
        )
    phones_with_accounts = [
        {
            **item,
            "linked_accounts": sorted(
                {
                    account_names[account_id]
                    for account_id in item["bound_account_ids"]
                    if account_id in account_names
                }
            ),
        }
        for item in data["phones"]
    ]
    cards = filter_cards(
        cards_with_accounts,
        state=card_state,
        region=region,
        channel=card_channel,
        page=card_page,
        page_size=card_page_size,
    )
    phones = filter_phones(
        phones_with_accounts,
        state=phone_state,
        channel=phone_channel,
        location=location,
        page=phone_page,
        page_size=phone_page_size,
    )
    return request.app.state.templates.TemplateResponse(
        request,
        "resources.html",
        {
            "snapshot": snapshot,
            "data": data,
            "cards": cards,
            "phones": phones,
            "filters": {
                "card_state": card_state,
                "region": region,
                "card_channel": card_channel,
                "card_page_size": card_page_size,
                "phone_state": phone_state,
                "phone_channel": phone_channel,
                "location": location,
                "phone_page_size": phone_page_size,
            },
            "card_states": sorted(data["card_counts"]),
            "phone_states": sorted(data["phone_counts"]),
            "regions": sorted({item["region"] for item in data["cards"] if item["region"]}),
            "card_channels": sorted({item["channel"] for item in data["cards"] if item["channel"]}),
            "phone_channels": sorted({item["channel"] for item in data["phones"] if item["channel"]}),
            "locations": sorted({item["location"] for item in data["phones"] if item["location"]}),
            "card_pagination": _pagination(
                request, cards, parameter="card_page"
            ),
            "phone_pagination": _pagination(
                request, phones, parameter="phone_page"
            ),
        },
    )
