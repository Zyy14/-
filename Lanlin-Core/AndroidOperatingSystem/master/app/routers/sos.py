from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import feishu_sos

router = APIRouter()


class SosMessage(BaseModel):
    id: str
    text: str
    source: str
    created_at: str


class CreateSosMessageBody(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


def _store_path() -> Path:
    env = os.environ.get("SOS_STORE_PATH")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "data" / "sos_messages.json"


def _load() -> list[SosMessage]:
    path = _store_path()
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(raw, list):
        return []
    out: list[SosMessage] = []
    for item in raw:
        try:
            out.append(SosMessage.model_validate(item))
        except Exception:
            continue
    return out


def _save(messages: list[SosMessage]) -> None:
    path = _store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [m.model_dump() for m in messages]
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def clear_messages() -> None:
    """Reset store (for tests)."""
    path = _store_path()
    if path.is_file():
        path.unlink()
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("[]", encoding="utf-8")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.get("/sos/status")
def sos_status() -> dict:
    configured = bool(feishu_sos.webhook_url())
    return {
        "feishu_webhook": configured,
        "mode": "webhook_one_way" if configured else "local_only",
        "hint": "控制台 → 飞书群（单向）。群里回复暂不会回写控制台。",
    }


@router.get("/sos/messages", response_model=list[SosMessage])
def list_messages() -> list[SosMessage]:
    return _load()


@router.post("/sos/messages", response_model=SosMessage)
def create_message(body: CreateSosMessageBody) -> SosMessage:
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="消息不能为空")
    messages = _load()
    message = SosMessage(
        id=str(uuid.uuid4()),
        text=text,
        source="ui",
        created_at=_now(),
    )
    messages.append(message)

    push = feishu_sos.push_text(text, title="SOS · 料子准备台")
    if push.get("ok"):
        ack_text = "已推送到飞书群。群里回复暂不会自动回写这里（单向）。"
    elif feishu_sos.webhook_url():
        ack_text = f"本地已记录，但飞书推送失败：{push.get('detail') or '未知错误'}"
    else:
        ack_text = "本地已记录。尚未配置飞书 Webhook。"

    ack = SosMessage(
        id=str(uuid.uuid4()),
        text=ack_text,
        source="ops",
        created_at=_now(),
    )
    messages.append(ack)
    _save(messages)
    return message
