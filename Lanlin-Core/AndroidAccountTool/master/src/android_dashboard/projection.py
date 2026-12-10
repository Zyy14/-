from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from typing import Any

from .index import SnapshotIndex
from .projections.account import project_accounts
from .projections.email import project_emails
from .projections.ip import project_ips
from .projections.resource import project_resources


def build_projection(payload: dict[str, Any]) -> dict[str, Any]:
    index = SnapshotIndex(payload)
    email_rows, email_issues = project_emails(index)
    ip_rows, ip_issues = project_ips(index, email_rows)
    card_rows, phone_rows, resource_issues = project_resources(index)
    account_rows, account_issues = project_accounts(index, email_rows, ip_rows)

    accounts = [asdict(item) for item in account_rows]
    emails = [asdict(item) for item in email_rows]
    ips = [asdict(item) for item in ip_rows]
    cards = [asdict(item) for item in card_rows]
    phones = [asdict(item) for item in phone_rows]
    assigned_email_ids = {
        item.relations["email"]
        for item in account_rows
        if item.relations.get("email")
    }
    pending_email = sum(
        not item.relations.get("email") for item in account_rows
    )
    available_email = sum(
        item.state == "可用" and item.record_id not in assigned_email_ids
        for item in email_rows
    )

    return {
        "accounts": accounts,
        "emails": emails,
        "ips": ips,
        "cards": cards,
        "phones": phones,
        "email_counts": dict(Counter(item.state for item in email_rows)),
        "ip_counts": dict(Counter(item.state for item in ip_rows)),
        "card_counts": dict(Counter(item.state for item in card_rows)),
        "phone_counts": dict(Counter(item.state for item in phone_rows)),
        "shortage": {
            "pending": pending_email,
            "available": available_email,
            "gap": max(pending_email - available_email, 0),
        },
        "quality": [
            asdict(issue)
            for issue in (
                *email_issues,
                *ip_issues,
                *account_issues,
                *resource_issues,
            )
        ],
    }
