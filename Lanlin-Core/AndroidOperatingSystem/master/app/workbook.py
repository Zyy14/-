"""批次总表（证件信息 / 外部验证）读写与导出。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from openpyxl import Workbook, load_workbook

from app import batch_store
from app.duns_board import _ANOMALY_STATUS, _MANUAL_STATUS, _pick_excel

# 固定列优先置前（若表里有）；其余按 Excel 表头原序全部带上
_PRIORITY_COLS = (
    "姓名",
    "公司名称",
    "统一社会信用代码",
    "信用代码",
    "社会信用代码",
    "是否有效",
    "是否可用",
    "DUNS编码",
    "邓白氏状态",
    "邓白氏提交时间",
    "邓白氏备注",
)


def _usable_value(raw) -> str:
    s = str(raw).strip() if raw is not None else ""
    if s in ("是", "可用", "Y", "y", "1", "true", "True"):
        return "是"
    if s in ("否", "不可用", "N", "n", "0", "false", "False"):
        return "否"
    return s or ""


def _ordered_columns(headers: list[str]) -> list[str]:
    """表头有什么就返回什么；优先列靠前，其余保持 Excel 原序。"""
    present = [h for h in headers if h]
    seen: set[str] = set()
    out: list[str] = []
    for c in _PRIORITY_COLS:
        if c in present and c not in seen:
            out.append(c)
            seen.add(c)
    for h in present:
        if h not in seen:
            out.append(h)
            seen.add(h)
    return out


def _pick_workbook(batch) -> tuple[str, str]:
    """返回 (path, source_key)。优先外部验证表。"""
    paths = batch.artifact_paths or {}
    for key in ("qcc_verified", "id_info"):
        p = paths.get(key)
        if p and Path(p).is_file():
            return str(p), key
    excel = _pick_excel(batch)
    if excel:
        return excel, "qcc_verified"
    raise FileNotFoundError("该批次还没有总表（证件信息 / 外部验证）")


def read_workbook(batch_id: str, filter_key: str = "all") -> dict:
    batch = batch_store.get_batch(batch_id)
    if batch is None:
        raise KeyError(batch_id)
    excel, source = _pick_workbook(batch)

    wb = load_workbook(excel, data_only=True, read_only=True)
    try:
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)
        headers = [str(c).strip() if c else "" for c in next(rows_iter)]
        idx = {h: i for i, h in enumerate(headers) if h}
        show_cols = _ordered_columns(headers)

        us_i = idx.get("是否有效") or idx.get("是否可用")
        st_i = idx.get("邓白氏状态")
        duns_i = idx.get("DUNS编码")

        out_rows: list[dict] = []
        summary = {
            "total": 0,
            "usable": 0,
            "unusable": 0,
            "got": 0,
            "anomaly": 0,
            "manual": 0,
            "skipped": 0,
            "pending": 0,
            "submitted": 0,
            "filling": 0,
        }

        for rno, row in enumerate(rows_iter, start=2):
            summary["total"] += 1
            usable = _usable_value(
                row[us_i] if us_i is not None and us_i < len(row) else None
            )
            raw_st = row[st_i] if st_i is not None and st_i < len(row) else None
            st = str(raw_st).strip() if raw_st is not None else ""
            if not st or st in ("None", "—", "-"):
                st = "(空)"
            duns = (
                str(row[duns_i]).strip()
                if duns_i is not None and duns_i < len(row) and row[duns_i]
                else ""
            )

            if usable == "是":
                summary["usable"] += 1
            elif usable == "否":
                summary["unusable"] += 1

            if st == "已获编码":
                summary["got"] += 1
            elif st == "已提交":
                summary["submitted"] += 1
            elif st == "填写中":
                summary["filling"] += 1
            elif st in _ANOMALY_STATUS:
                summary["anomaly"] += 1
            elif st in _MANUAL_STATUS:
                summary["manual"] += 1
            elif st == "(空)":
                if usable == "否":
                    summary["skipped"] += 1
                else:
                    summary["pending"] += 1

            bucket = "other"
            if st == "已获编码":
                bucket = "got"
            elif st == "已提交":
                bucket = "submitted"
            elif st == "填写中":
                bucket = "filling"
            elif st in _ANOMALY_STATUS:
                bucket = "anomaly"
            elif st in _MANUAL_STATUS:
                bucket = "manual"
            elif st == "(空)" and usable == "否":
                bucket = "skipped"
            elif st == "(空)":
                bucket = "pending"
            elif usable == "是":
                bucket = "usable"
            elif usable == "否":
                bucket = "unusable"

            if filter_key == "all":
                pass
            elif filter_key == "usable":
                if usable != "是":
                    continue
            elif filter_key == "unusable":
                if usable != "否":
                    continue
            elif bucket != filter_key:
                continue

            cells: dict = {"row": rno, "usable": usable, "status": st, "duns": duns}
            for col in show_cols:
                i = idx[col]
                val = row[i] if i < len(row) else None
                cells[col] = "" if val is None else str(val)
            out_rows.append(cells)
    finally:
        wb.close()

    return {
        "batch_id": batch.id,
        "batch_name": batch.name,
        "excel": excel,
        "source": source,
        "filter": filter_key,
        "columns": show_cols,
        "summary": summary,
        "rows": out_rows,
        "count": len(out_rows),
    }


def export_got_xlsx(batch_id: str) -> Path:
    """导出「已获编码一览」临时 xlsx，调用方负责发送后可删。"""
    data = read_workbook(batch_id, filter_key="got")
    cols = ["行号", *data["columns"]]
    wb = Workbook()
    ws = wb.active
    ws.title = "已获编码"
    ws.append(cols)
    for r in data["rows"]:
        ws.append([r.get("row"), *[r.get(c, "") for c in data["columns"]]])
    # 汇总 sheet
    ws2 = wb.create_sheet("汇总")
    s = data["summary"]
    ws2.append(["批次", data["batch_name"]])
    ws2.append(["来源表", data["excel"]])
    ws2.append(["导出时间", datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
    ws2.append([])
    for k, label in (
        ("total", "总行数"),
        ("usable", "有效=是"),
        ("unusable", "有效=否"),
        ("got", "已获编码"),
        ("anomaly", "未获邓白氏"),
        ("manual", "需人工"),
        ("skipped", "料子异常"),
        ("pending", "有效未跑"),
    ):
        ws2.append([label, s.get(k, 0)])

    tmp = NamedTemporaryFile(
        delete=False,
        suffix=f"_{batch_id[:8]}_已获编码.xlsx",
        prefix="got_",
    )
    path = Path(tmp.name)
    tmp.close()
    wb.save(path)
    wb.close()
    return path


def finish_prep(batch_id: str) -> dict:
    batch = batch_store.get_batch(batch_id)
    if batch is None:
        raise KeyError(batch_id)
    # 第一阶段收口：邓白氏记完成，进入注册阶段
    batch_store.merge_prep_status(batch_id, duns="done", duns_progress=100)
    updated = batch_store.update_batch_fields(batch_id, stage="register")
    return {
        "ok": True,
        "batch": updated.model_dump(),
        "message": "已结束准备阶段，进入注册阶段",
    }
