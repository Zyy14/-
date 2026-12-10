from pathlib import Path

from openpyxl import Workbook, load_workbook

from app.duns_board import prep_summary, reset_anomalies_for_retry
from app import batch_store
from app.db import init_db


def test_reset_anomalies_for_retry(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    init_db(tmp_path / "t.db")
    excel = tmp_path / "v.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["公司名称", "邓白氏状态", "邓白氏备注", "邓白氏提交时间", "DUNS编码"])
    ws.append(["甲", "已获编码", "111111111", "t", "111111111"])
    ws.append(["乙", "相似异常", "x", "t", ""])
    ws.append(["丙", "未找到组织", "y", "t", ""])
    wb.save(excel)
    wb.close()

    b = batch_store.create_batch("测", "测", "料子资源/x", "t1", True)
    batch_store.merge_artifact_paths(b.id, qcc_verified=str(excel))
    monkeypatch.setattr("app.duns_board._pgrep", lambda p: False)

    out = reset_anomalies_for_retry(b.id)
    assert out["reset"] == 2
    wb2 = load_workbook(excel)
    assert wb2.active.cell(2, 2).value == "已获编码"
    assert wb2.active.cell(3, 2).value == "未处理"
    assert wb2.active.cell(4, 2).value == "未处理"
    wb2.close()


def test_prep_summary(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    init_db(tmp_path / "t.db")
    excel = tmp_path / "v.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["公司名称", "邓白氏状态", "邓白氏备注", "邓白氏提交时间", "DUNS编码"])
    ws.append(["甲", "已获编码", "111111111", "t", "111111111"])
    ws.append(["乙", "相似异常", "x", "t", ""])
    wb.save(excel)
    wb.close()
    b = batch_store.create_batch("测", "测", "料子资源/x", "t1", True)
    batch_store.merge_artifact_paths(b.id, qcc_verified=str(excel), id_info=str(excel))
    batch_store.merge_prep_status(b.id, ocr="done", qcc_import="done")
    monkeypatch.setattr("app.duns_board._pgrep", lambda p: False)

    s = prep_summary(b.id)
    assert s["got"] == 1
    assert s["failed"] == 1
    assert s["has_verified"] is True
