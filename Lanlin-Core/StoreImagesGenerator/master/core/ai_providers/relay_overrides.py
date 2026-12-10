"""页面上的中转站覆盖层。

启动时把 `.env` 和 `config` 上的凭据、模型名做成快照。之后每次按「快照 + 整份 JSON」
重算，写回 `os.environ` 和同名 `config` 属性。某一组没有页面 Key 时，凭据保持快照。
"""
from __future__ import annotations

import copy
import json
import logging
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import config

logger = logging.getLogger(__name__)

GEMINI_V1_WARNING = (
    "Gemini 的 Base 以 /v1 结尾，调用时会自动去掉，避免请求打到 /v1/v1beta。"
)


class OverridesError(Exception):
    """保存或恢复覆盖层失败。`status` 给 HTTP 层用。"""

    def __init__(self, message: str, *, status: int = 400):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class GroupSpec:
    group_id: str
    label: str
    prefix: str
    max_slots: int
    model_name: str | None = None

    @property
    def gemini(self) -> bool:
        return self.prefix.startswith("GEMINI")


GROUP_SPECS: dict[str, GroupSpec] = {
    spec.group_id: spec
    for spec in (
        GroupSpec("gemini_image", "Gemini 生图", "GEMINI_IMAGE", 3, "GEMINI_IMAGE_MODEL"),
        GroupSpec("openai_image_1k", "OpenAI 生图 1K", "OPENAI_IMAGE_1K", 3),
        GroupSpec("openai_image_hd", "OpenAI 生图 HD", "OPENAI_IMAGE_HD", 3),
        GroupSpec("gemini_text", "Gemini 文本", "GEMINI_TEXT", 2, "GEMINI_TEXT_MODEL"),
        GroupSpec("openai_text", "OpenAI 文本", "OPENAI_TEXT", 2, "OPENAI_TEXT_MODEL"),
    )
}

SHARED_MODEL_ID = "openai_image_model"
SHARED_MODEL_NAME = "OPENAI_IMAGE_MODEL"
SHARED_MODEL_LABEL = "OpenAI 生图模型名"

_thread_lock = threading.Lock()
_snapshot: dict | None = None
_last_applied: dict | None = None


@dataclass
class ReadResult:
    ok: bool
    doc: dict
    warning: str | None = None


def overrides_path() -> Path:
    return config.BASE_DIR / "relay_overrides.json"


def managed_names() -> list[str]:
    names: list[str] = []
    for spec in GROUP_SPECS.values():
        for slot in range(1, spec.max_slots + 1):
            names.extend(_slot_names(spec.prefix, slot))
        if spec.model_name:
            names.append(spec.model_name)
    names.append(SHARED_MODEL_NAME)
    return names


def reset_for_tests() -> None:
    global _snapshot, _last_applied
    _snapshot = None
    _last_applied = None


def has_snapshot() -> bool:
    return _snapshot is not None


def take_snapshot() -> None:
    """记下当前环境变量和 config 属性。必须在第一次打补丁之前调用。"""
    global _snapshot
    env: dict[str, str] = {}
    cfg: dict[str, str] = {}
    for name in managed_names():
        if name in os.environ:
            env[name] = os.environ[name]
        cfg[name] = getattr(config, name, "")
    _snapshot = {"env": env, "config": cfg}


def _slot_names(prefix: str, slot: int) -> tuple[str, str]:
    if slot == 1:
        return f"{prefix}_API_KEY", f"{prefix}_API_BASE"
    return f"{prefix}_API_KEY_{slot}", f"{prefix}_API_BASE_{slot}"


def _assign(name: str, value: str) -> None:
    os.environ[name] = value
    setattr(config, name, value)


def _blank(name: str) -> None:
    os.environ.pop(name, None)
    setattr(config, name, "")


def _restore_snapshot() -> None:
    if _snapshot is None:
        raise OverridesError("中转站覆盖层尚未初始化", status=500)
    for name in managed_names():
        if name in _snapshot["env"]:
            os.environ[name] = _snapshot["env"][name]
        else:
            os.environ.pop(name, None)
        setattr(config, name, _snapshot["config"].get(name, ""))


def _write_credentials(spec: GroupSpec, creds: list[dict]) -> None:
    base1 = (creds[0].get("api_base") or "").strip().rstrip("/")
    for index, cred in enumerate(creds, start=1):
        key_name, base_name = _slot_names(spec.prefix, index)
        base = (cred.get("api_base") or "").strip().rstrip("/") or base1
        _assign(key_name, (cred.get("api_key") or "").strip())
        _assign(base_name, base)
    for index in range(len(creds) + 1, spec.max_slots + 1):
        key_name, base_name = _slot_names(spec.prefix, index)
        _blank(key_name)
        _blank(base_name)


def apply_document(doc: dict) -> None:
    """从快照整份重算。`doc` 里没有的组回到快照。"""
    _restore_snapshot()
    if not isinstance(doc, dict):
        return
    groups = doc.get("groups") or {}
    if isinstance(groups, dict):
        for group_id, spec in GROUP_SPECS.items():
            group = groups.get(group_id) or {}
            if not isinstance(group, dict):
                continue
            creds = group.get("credentials") or []
            if isinstance(creds, list) and creds:
                _write_credentials(spec, creds)
            model = group.get("model") or ""
            if spec.model_name and isinstance(model, str) and model.strip():
                _assign(spec.model_name, model.strip())
    shared = doc.get(SHARED_MODEL_ID) or ""
    if isinstance(shared, str) and shared.strip():
        _assign(SHARED_MODEL_NAME, shared.strip())


def _valid_base(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _merge_rows(spec: GroupSpec, stored: list[dict], rows: list) -> tuple[list[dict], list[str]]:
    if len(rows) > spec.max_slots:
        raise OverridesError(f"{spec.label} 最多 {spec.max_slots} 对凭据")
    kept: list[dict] = []
    warnings: list[str] = []

    def _note_v1(base: str) -> None:
        if spec.gemini and base.lower().endswith("/v1") and GEMINI_V1_WARNING not in warnings:
            warnings.append(GEMINI_V1_WARNING)

    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise OverridesError("凭据行必须是对象")
        if row.get("clear") is True:
            continue
        api_key = str(row.get("api_key") or "").strip()
        api_base = str(row.get("api_base") or "").strip().rstrip("/")
        if api_key:
            if api_base and not _valid_base(api_base):
                raise OverridesError("Base 必须是 http 或 https URL")
            kept.append({"api_key": api_key, "api_base": api_base})
            _note_v1(api_base)
            continue
        if row.get("keep") is True and index < len(stored):
            previous = stored[index]
            base = api_base or str(previous.get("api_base") or "").strip().rstrip("/")
            if api_base and not _valid_base(api_base):
                raise OverridesError("Base 必须是 http 或 https URL")
            kept.append({"api_key": str(previous.get("api_key") or ""), "api_base": base})
            _note_v1(base)
    if not kept:
        return [], warnings
    if not kept[0]["api_base"]:
        raise OverridesError("第 1 对 Base 不能为空")
    if not _valid_base(kept[0]["api_base"]):
        raise OverridesError("Base 必须是 http 或 https URL")
    for item in kept[1:]:
        if not item["api_base"]:
            item["api_base"] = kept[0]["api_base"]
        elif not _valid_base(item["api_base"]):
            raise OverridesError("Base 必须是 http 或 https URL")
    return kept, warnings


def merge_document(current: dict | None, body: dict) -> tuple[dict, list[str]]:
    """把页面提交合并进已有文档。空模型名删除覆盖，省略模型字段则保留。"""
    if not isinstance(body, dict):
        raise OverridesError("请求体必须是 JSON 对象")
    current = copy.deepcopy(current or {})
    groups_out: dict = dict(current.get("groups") or {})
    warnings: list[str] = []
    incoming = body.get("groups", None)
    if incoming is not None:
        if not isinstance(incoming, dict):
            raise OverridesError("groups 必须是对象")
        for group_id, payload in incoming.items():
            spec = GROUP_SPECS.get(group_id)
            if spec is None:
                raise OverridesError(f"未知分组：{group_id}")
            if not isinstance(payload, dict):
                raise OverridesError(f"{spec.label} 必须是对象")
            stored_group = groups_out.get(group_id) or {}
            stored_creds = list(stored_group.get("credentials") or [])
            group_out: dict = {}
            if "credentials" in payload:
                rows = payload["credentials"]
                if not isinstance(rows, list):
                    raise OverridesError("credentials 必须是数组")
                creds, row_warnings = _merge_rows(spec, stored_creds, rows)
                warnings.extend(row_warnings)
                if creds:
                    group_out["credentials"] = creds
            elif stored_creds:
                group_out["credentials"] = stored_creds
            if spec.model_name:
                if "model" in payload:
                    model = payload["model"]
                    if not isinstance(model, str):
                        raise OverridesError("模型名必须是字符串")
                    model = model.strip()
                    if model:
                        group_out["model"] = model
                else:
                    old = str(stored_group.get("model") or "").strip()
                    if old:
                        group_out["model"] = old
            elif "model" in payload:
                raise OverridesError(f"{spec.label} 没有单独的模型名")
            if group_out:
                groups_out[group_id] = group_out
            else:
                groups_out.pop(group_id, None)
    new: dict = {}
    if groups_out:
        new["groups"] = {key: value for key, value in groups_out.items() if value}
    if SHARED_MODEL_ID in body:
        value = body[SHARED_MODEL_ID]
        if not isinstance(value, str):
            raise OverridesError("模型名必须是字符串")
        value = value.strip()
        if value:
            new[SHARED_MODEL_ID] = value
    elif current.get(SHARED_MODEL_ID):
        new[SHARED_MODEL_ID] = current[SHARED_MODEL_ID]
    return new, warnings


def drop_group(doc: dict, group_id: str) -> dict:
    """删掉某一组的页面覆盖。1K / HD 的恢复不清共用模型名。"""
    new = copy.deepcopy(doc or {})
    if group_id == SHARED_MODEL_ID:
        new.pop(SHARED_MODEL_ID, None)
        return new
    if group_id not in GROUP_SPECS:
        raise OverridesError(f"未知分组：{group_id}")
    groups = dict(new.get("groups") or {})
    groups.pop(group_id, None)
    if groups:
        new["groups"] = groups
    else:
        new.pop("groups", None)
    return new


def read_document(path: Path | None = None) -> ReadResult:
    target = path if path is not None else overrides_path()
    if not target.exists():
        return ReadResult(True, {})
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeError) as exc:
        return ReadResult(
            False,
            {},
            f"relay_overrides.json 无法解析（{type(exc).__name__}），已忽略页面覆盖。",
        )
    if not isinstance(data, dict):
        return ReadResult(False, {}, "relay_overrides.json 不是对象，已忽略页面覆盖。")
    return ReadResult(True, data)


def _key_hint(api_key: str) -> str:
    if len(api_key) >= 4:
        return api_key[-4:]
    return ""


def _source(has_override: bool, corrupt: bool) -> str:
    if corrupt:
        return "unknown"
    return "page" if has_override else "env"


def _read_live_credentials(spec: GroupSpec) -> list[dict]:
    rows = []
    for slot in range(1, spec.max_slots + 1):
        key_name, base_name = _slot_names(spec.prefix, slot)
        api_key = os.environ.get(key_name, "").strip()
        if not api_key:
            continue
        rows.append({
            "index": slot,
            "api_base": os.environ.get(base_name, "").strip(),
            "key_hint": _key_hint(api_key),
            "configured": True,
        })
    return rows


def view_state() -> dict:
    """生效值来自当前进程；来源来自覆盖文件。文件损坏时来源为 unknown。"""
    status = read_document()
    corrupt = not status.ok
    doc = status.doc if status.ok else {}
    warnings = [status.warning] if status.warning else []
    return _render(doc, corrupt=corrupt, warnings=warnings)


def _render(doc: dict, *, corrupt: bool, warnings: list[str]) -> dict:
    groups_doc = doc.get("groups") if isinstance(doc.get("groups"), dict) else {}
    groups = {}
    for group_id, spec in GROUP_SPECS.items():
        stored = groups_doc.get(group_id) if isinstance(groups_doc, dict) else None
        stored = stored if isinstance(stored, dict) else {}
        entry = {
            "label": spec.label,
            "max_slots": spec.max_slots,
            "source": _source(bool(stored.get("credentials")), corrupt),
            "credentials": _read_live_credentials(spec),
        }
        if spec.model_name:
            entry["model"] = {
                "value": getattr(config, spec.model_name, "") or "",
                "source": _source(bool(str(stored.get("model") or "").strip()), corrupt),
            }
        groups[group_id] = entry
    shared = str(doc.get(SHARED_MODEL_ID) or "").strip()
    return {
        "groups": groups,
        SHARED_MODEL_ID: {
            "label": SHARED_MODEL_LABEL,
            "value": getattr(config, SHARED_MODEL_NAME, "") or "",
            "source": _source(bool(shared), corrupt),
        },
        "warnings": list(warnings),
    }


def _atomic_write(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _rollback() -> None:
    previous = _last_applied if _last_applied is not None else {}
    try:
        apply_document(previous)
    except Exception:
        logger.exception("回滚中转站覆盖失败")


def _commit_unlocked(new_doc: dict) -> None:
    global _last_applied
    try:
        apply_document(new_doc)
    except OverridesError:
        _rollback()
        raise
    except Exception as exc:
        _rollback()
        raise OverridesError("应用配置失败", status=500) from exc
    try:
        _atomic_write(overrides_path(), new_doc)
    except OSError as exc:
        _rollback()
        raise OverridesError("写入配置失败", status=500) from exc
    _last_applied = copy.deepcopy(new_doc)


def update_from_body(body: dict) -> dict:
    if _snapshot is None:
        raise OverridesError("中转站覆盖层尚未初始化", status=500)
    with _thread_lock:
        with _file_guard(overrides_path()):
            status = read_document()
            if not status.ok:
                raise OverridesError(
                    "覆盖文件损坏，请先把 relay_overrides.json 移走再保存",
                    status=500,
                )
            new_doc, warnings = merge_document(status.doc, body)
            _commit_unlocked(new_doc)
            payload = view_state()
            payload["warnings"] = list(warnings) + [
                item for item in payload["warnings"] if item not in warnings
            ]
            return payload


def reset_group(group_id: str) -> dict:
    if _snapshot is None:
        raise OverridesError("中转站覆盖层尚未初始化", status=500)
    with _thread_lock:
        with _file_guard(overrides_path()):
            status = read_document()
            if not status.ok:
                raise OverridesError(
                    "覆盖文件损坏，请先把 relay_overrides.json 移走再保存",
                    status=500,
                )
            new_doc = drop_group(status.doc, group_id)
            _commit_unlocked(new_doc)
            return view_state()


def bootstrap() -> None:
    """服务启动时调用：先快照，再应用能解析的覆盖文件。"""
    global _last_applied
    take_snapshot()
    status = read_document()
    if not status.ok:
        logger.warning("%s", status.warning)
        _last_applied = {}
        return
    try:
        apply_document(status.doc)
    except Exception:
        logger.exception("应用中转站覆盖失败，保持启动时的 .env")
        try:
            _restore_snapshot()
        except OverridesError:
            pass
        _last_applied = {}
        return
    _last_applied = copy.deepcopy(status.doc)


class _file_guard:
    """进程内锁之外再加一把文件锁，避免两个进程同时写坏 JSON。"""

    def __init__(self, path: Path):
        self._lockfile = path.with_suffix(path.suffix + ".lock")
        self._fh = None

    def __enter__(self):
        try:
            import fcntl

            self._lockfile.parent.mkdir(parents=True, exist_ok=True)
            self._fh = self._lockfile.open("w")
            fcntl.flock(self._fh.fileno(), fcntl.LOCK_EX)
        except (ImportError, OSError):
            self._fh = None
        return self

    def __exit__(self, *exc):
        if self._fh is not None:
            try:
                import fcntl

                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
            except (ImportError, OSError):
                pass
            finally:
                self._fh.close()
                self._fh = None
        return False
