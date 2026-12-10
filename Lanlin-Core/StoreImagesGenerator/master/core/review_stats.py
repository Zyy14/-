"""选套归因与过审率聚合（纯本地 IO，供过审统计端点调用）。"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import config
from core import project_store
from core.collage_result_store import read_manifest, read_template_snapshot
from core.review_sync import (
    STATUS_APPROVED,
    STATUS_PENDING,
    STATUS_REJECTED,
)

_COUNTED_STATUSES = frozenset({STATUS_APPROVED, STATUS_REJECTED})

STANDARD_DIM_KEYS = (
    "text_style",
    "bg_prompt",
    "frame_style",
    "font",
    "grade",
    "headline_mode",
    "layout",
)

_DIM_META_FIELDS: dict[str, str] = {
    "text_style": "text_style_id",
    "bg_prompt": "bg_prompt_id",
    "frame_style": "frame_style_id",
    "font": "font_id",
    "grade": "grade_id",
    "headline_mode": "headline_mode",
    "layout": "layout_id",
}

_VALID_STATUSES = frozenset({
    STATUS_PENDING,
    STATUS_APPROVED,
    STATUS_REJECTED,
})

_LAYER_GLOB_RE = re.compile(
    r"^(?P<pid>.+?)_p(?P<page>\d+)_v(?P<variant>\d+)_(?P<batch>\d{8}_\d{6,})\.meta\.json$"
)

_UNRECORDED = "(未记录)"


def _engine(selection: dict) -> str:
    eng = selection.get("engine")
    if eng in {"standard", "collage"}:
        return eng
    if selection.get("batch") is not None:
        return "standard"
    return "standard"


def _manifest_file(product_id: str, batch: str, variant: int) -> Path:
    return (
        config.OUTPUT_DIR
        / product_id
        / "collage"
        / batch
        / f"v{int(variant)}"
        / "meta.json"
    )


def _pick_label(manifest, product_id: str, batch: str, variant: int, template_id: str) -> str:
    meta = manifest.template_metadata if manifest else {}
    if isinstance(meta, dict):
        label = (meta.get("label") or "").strip()
        if label:
            return label
    snap = read_template_snapshot(product_id, batch, variant)
    if isinstance(snap, dict):
        label = (snap.get("label") or "").strip()
        if label:
            return label
    return template_id


def _attribution_kind(product_id: str, batch: str, variant: int) -> str:
    snap = read_template_snapshot(product_id, batch, variant)
    if isinstance(snap, dict) and snap.get("engine") == "designer_ai":
        return "designer"
    return "collage"


def _load_layer_metas(product_id: str, batch: str, variant: int) -> list[dict]:
    layers_root = config.OUTPUT_DIR / product_id / "_layers"
    if not layers_root.is_dir():
        return []
    pattern = f"{product_id}_p*_v{int(variant)}_{batch}.meta.json"
    metas: list[dict] = []
    for path in layers_root.glob(pattern):
        if not _LAYER_GLOB_RE.match(path.name):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            metas.append(data)
    return metas


def _mode_value(values: list[str]) -> list[str]:
    if not values:
        return [_UNRECORDED]
    counts = Counter(values)
    best = max(counts.values())
    winners = sorted(k for k, v in counts.items() if v == best)
    return [winners[0]]


def _standard_dims_from_metas(metas: list[dict]) -> dict[str, list[str]]:
    dims: dict[str, list[str]] = {}
    for dim_key in STANDARD_DIM_KEYS:
        field = _DIM_META_FIELDS[dim_key]
        if dim_key == "layout":
            seen: list[str] = []
            for meta in metas:
                val = meta.get(field)
                if val is not None and str(val).strip():
                    s = str(val).strip()
                    if s not in seen:
                        seen.append(s)
            dims[dim_key] = seen if seen else [_UNRECORDED]
        else:
            vals = []
            for meta in metas:
                val = meta.get(field)
                if val is not None and str(val).strip():
                    vals.append(str(val).strip())
            dims[dim_key] = _mode_value(vals)
    return dims


def resolve_attribution(product_id: str, selection: dict) -> dict:
    """解析当前选套的生成方式归因。"""
    engine = _engine(selection)
    batch = selection.get("batch")
    variant = selection.get("variant")
    if not batch or variant is None:
        return {"kind": "unknown", "reason": "manifest_missing"}

    if engine == "collage":
        path = _manifest_file(product_id, str(batch), int(variant))
        manifest = read_manifest(path)
        if manifest is None:
            return {"kind": "unknown", "reason": "manifest_missing"}
        template_id = manifest.template_id
        label = _pick_label(manifest, product_id, str(batch), int(variant), template_id)
        kind = _attribution_kind(product_id, str(batch), int(variant))
        return {"kind": kind, "template_id": template_id, "label": label}

    metas = _load_layer_metas(product_id, str(batch), int(variant))
    if not metas:
        return {"kind": "unknown", "reason": "layers_missing"}
    return {"kind": "standard", "dims": _standard_dims_from_metas(metas)}


def _normalize_review(selection: dict) -> tuple[str, str, bool]:
    review = selection.get("review")
    if not isinstance(review, dict):
        return STATUS_PENDING, "", False
    status = review.get("status") or STATUS_PENDING
    raw = review.get("raw") or ""
    raw = raw if isinstance(raw, str) else str(raw)
    returned = bool(review.get("returned"))
    if status not in _VALID_STATUSES:
        return STATUS_PENDING, raw, returned
    return status, raw, returned


def _in_date_range(submit_date: str, date_from: str | None, date_to: str | None) -> bool:
    sd = submit_date or ""
    if date_from and sd < date_from:
        return False
    if date_to and sd > date_to:
        return False
    return True


def collect_samples(
    date_from: str | None = None,
    date_to: str | None = None,
) -> tuple[list[dict], int]:
    """收集过审样本；返回 (samples, skipped)。

    已选套：商店图是否过审有结论，且不是标准生成。
    未选套：单独归入 kind=unselected，不按模板归因。没有选套日期，
    因此只在未限定 from/to 时计入。
    """
    samples: list[dict] = []
    skipped = 0
    for sel in project_store.list_selection_records():
        try:
            pid = sel["product_id"]
            proj = project_store._load_project(pid)
            name = (proj or {}).get("name") or ""
            package_name = (proj or {}).get("package_name") or ""
            status, raw, returned = _normalize_review(sel)
            if status not in _COUNTED_STATUSES:
                continue
            if not sel.get("done"):
                if date_from or date_to:
                    continue
                attribution = {"kind": "unselected"}
                submit_date = ""
            else:
                if not _in_date_range(sel.get("submit_date") or "", date_from, date_to):
                    continue
                if _engine(sel) == "standard":
                    continue
                attribution = resolve_attribution(pid, sel)
                submit_date = sel.get("submit_date") or ""
            samples.append({
                "product_id": pid,
                "name": name,
                "package_name": package_name,
                "submit_date": submit_date,
                "status": status,
                "raw": raw,
                "returned": returned,
                "attribution": attribution,
            })
        except Exception:
            skipped += 1
    return samples, skipped


def _empty_counts() -> dict[str, int]:
    return {"approved": 0, "rejected": 0, "returned": 0}


def _rate_from_counts(counts: dict[str, int]) -> float | None:
    decided = counts["approved"] + counts["rejected"]
    if decided == 0:
        return None
    return round(counts["approved"] / decided, 3)


def _decided_from_counts(counts: dict[str, int]) -> int:
    return counts["approved"] + counts["rejected"]


def _app_entry(sample: dict, reason: str | None = None) -> dict:
    return {
        "product_id": sample["product_id"],
        "name": sample["name"],
        "package_name": sample["package_name"],
        "submit_date": sample["submit_date"],
        "status": sample["status"],
        "raw": sample["raw"],
        "returned": bool(sample.get("returned")),
        "reason": reason,
    }


def _accumulate_row(row: dict, sample: dict, reason: str | None = None) -> None:
    status = sample["status"]
    if status in ("approved", "rejected"):
        row["counts"][status] += 1
    if sample.get("returned"):
        row["counts"]["returned"] += 1
    row["apps"].append(_app_entry(sample, reason))


def _finalize_row(row: dict) -> dict:
    row["decided"] = _decided_from_counts(row["counts"])
    row["rate"] = _rate_from_counts(row["counts"])
    return row


def _new_row(key: str, label: str, kind: str) -> dict:
    return {
        "key": key,
        "label": label,
        "kind": kind,
        "counts": _empty_counts(),
        "apps": [],
    }


def _sort_rows(rows: list[dict]) -> None:
    rows.sort(
        key=lambda r: (
            r["rate"] is None,
            -(r["rate"] if r["rate"] is not None else 0.0),
            -r["decided"],
            r["key"],
        ),
    )


def _sort_group_rows(rows: list[dict]) -> None:
    """groups 排序：未知归属固定最后，其余按 _sort_rows 规则。"""
    unknown = [r for r in rows if r["key"] == "unknown"]
    rest = [r for r in rows if r["key"] != "unknown"]
    _sort_rows(rest)
    rows[:] = rest + unknown


def aggregate(samples: list[dict]) -> dict:
    """按归因分组并计算过审率。"""
    group_map: dict[str, dict] = {}
    dim_maps: dict[str, dict[str, dict]] = {k: {} for k in STANDARD_DIM_KEYS}

    for sample in samples:
        attr = sample.get("attribution") or {}
        kind = attr.get("kind")
        if kind in {"collage", "designer"}:
            key = attr["template_id"]
            label = attr.get("label") or key
            row = group_map.get(key)
            if row is None:
                row = _new_row(key, label, kind)
                group_map[key] = row
            _accumulate_row(row, sample)
        elif kind == "standard":
            # 标准生成先不进面板；归因函数仍保留，方便以后按对抗场景再打开。
            continue
        elif kind == "unselected":
            key = "unselected"
            row = group_map.get(key)
            if row is None:
                row = _new_row(key, "未选套", "unselected")
                group_map[key] = row
            _accumulate_row(row, sample)
        elif kind == "unknown":
            key = "unknown"
            reason = attr.get("reason")
            row = group_map.get(key)
            if row is None:
                row = _new_row(key, "未知归属", "unknown")
                group_map[key] = row
            _accumulate_row(row, sample, reason=reason)
        else:
            key = "unknown"
            row = group_map.get(key)
            if row is None:
                row = _new_row(key, "未知归属", "unknown")
                group_map[key] = row
            _accumulate_row(row, sample, reason="unknown")

    groups = [_finalize_row(r) for r in group_map.values()]
    _sort_group_rows(groups)

    standard_dims: dict[str, list[dict]] = {}
    for dim_key in STANDARD_DIM_KEYS:
        rows = [_finalize_row(r) for r in dim_maps[dim_key].values()]
        _sort_rows(rows)
        standard_dims[dim_key] = rows

    return {"groups": groups, "standard_dims": standard_dims}
