from __future__ import annotations

import csv
from pathlib import Path
from typing import Any


def read_rows(path: str | Path, sheet_name: str | None = None) -> list[dict[str, Any]]:
    source = Path(path)
    suffix = source.suffix.lower()
    if suffix == ".xlsx":
        return _read_xlsx(source, sheet_name)
    if suffix in {".csv", ".tsv"}:
        delimiter = "\t" if suffix == ".tsv" else ","
        with source.open("r", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle, delimiter=delimiter))
    raise ValueError(f"不支持的输入格式: {suffix}（仅支持 .xlsx、.csv、.tsv）")


def write_rows(path: str | Path, rows: list[dict[str, Any]]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    suffix = target.suffix.lower()
    headers = _headers(rows)
    if suffix == ".xlsx":
        _write_xlsx(target, rows, headers)
        return
    if suffix in {".csv", ".tsv"}:
        delimiter = "\t" if suffix == ".tsv" else ","
        with target.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=headers, delimiter=delimiter, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        return
    raise ValueError(f"不支持的输出格式: {suffix}（仅支持 .xlsx、.csv、.tsv）")


def _headers(rows: list[dict[str, Any]]) -> list[str]:
    headers: list[str] = []
    for row in rows:
        for key in row:
            if key not in headers:
                headers.append(key)
    return headers


def _read_xlsx(path: Path, sheet_name: str | None) -> list[dict[str, Any]]:
    from openpyxl import load_workbook

    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        if sheet_name and sheet_name not in workbook.sheetnames:
            raise ValueError(f"工作表不存在: {sheet_name}")
        sheet = workbook[sheet_name] if sheet_name else workbook.active
        values = sheet.iter_rows(values_only=True)
        first = next(values, None)
        if first is None:
            return []
        headers = [str(value).strip() if value is not None else "" for value in first]
        if not all(headers) or len(headers) != len(set(headers)):
            raise ValueError("表头不能为空或重复")
        return [dict(zip(headers, row)) for row in values]
    finally:
        workbook.close()


def _write_xlsx(path: Path, rows: list[dict[str, Any]], headers: list[str]) -> None:
    from openpyxl import Workbook

    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("清洗结果")
    sheet.append(headers)
    for row in rows:
        sheet.append([row.get(header) for header in headers])
    workbook.save(path)

