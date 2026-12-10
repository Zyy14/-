from pathlib import Path

from openpyxl import Workbook

from app import batch_store
from app.db import init_db
from app.workbook import export_got_xlsx, finish_prep, read_workbook


def _excel(tmp_path: Path) -> Path:
    excel = tmp_path / "证件信息_外部验证_测.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(
        [
            "姓名",
            "公司名称",
            "是否有效",
            "DUNS编码",
            "邓白氏状态",
            "邓白氏提交时间",
            "邓白氏备注",
        ]
    )
    ws.append(["甲", "甲公司", "是", "111111111", "已获编码", "t1", "111111111"])
    ws.append(["乙", "乙公司", "是", "", "相似异常", "t2", "x"])
    ws.append(["丙", "丙公司", "否", "", "", "", ""])
    ws.append(["丁", "丁公司", "是", "", "", "", ""])
    wb.save(excel)
    wb.close()
    return excel


def test_read_workbook_filters(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    init_db(tmp_path / "t.db")
    excel = _excel(tmp_path)
    b = batch_store.create_batch("测", "测", "料子资源/x", "t1", True)
    batch_store.merge_artifact_paths(b.id, qcc_verified=str(excel))

    all_rows = read_workbook(b.id, "all")
    assert all_rows["summary"]["got"] == 1
    assert all_rows["summary"]["anomaly"] == 1
    assert all_rows["summary"]["skipped"] == 1
    assert all_rows["summary"]["pending"] == 1
    assert all_rows["count"] == 4
    # 表头有什么列，接口就返回什么列
    assert all_rows["columns"] == [
        "姓名",
        "公司名称",
        "是否有效",
        "DUNS编码",
        "邓白氏状态",
        "邓白氏提交时间",
        "邓白氏备注",
    ]
    assert "邓白氏备注" in all_rows["rows"][0]

    got = read_workbook(b.id, "got")
    assert got["count"] == 1
    assert got["rows"][0]["公司名称"] == "甲公司"

    skipped = read_workbook(b.id, "skipped")
    assert skipped["count"] == 1
    assert skipped["rows"][0]["公司名称"] == "丙公司"


def test_export_got_xlsx(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    init_db(tmp_path / "t.db")
    excel = _excel(tmp_path)
    b = batch_store.create_batch("测", "测", "料子资源/x", "t1", True)
    batch_store.merge_artifact_paths(b.id, qcc_verified=str(excel))
    path = export_got_xlsx(b.id)
    assert path.is_file()
    assert path.stat().st_size > 0
    path.unlink(missing_ok=True)


def test_finish_prep(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    init_db(tmp_path / "t.db")
    b = batch_store.create_batch("测", "测", "料子资源/x", "t1", True)
    batch_store.merge_prep_status(b.id, duns="running")
    out = finish_prep(b.id)
    assert out["ok"] is True
    assert out["batch"]["stage"] == "register"
    refreshed = batch_store.get_batch(b.id)
    assert refreshed is not None
    assert refreshed.stage == "register"
    assert refreshed.prep_status.get("duns") == "done"
    assert int(refreshed.prep_status.get("duns_progress") or 0) == 100
