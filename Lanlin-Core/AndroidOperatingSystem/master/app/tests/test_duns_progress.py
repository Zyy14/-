from pathlib import Path

from openpyxl import Workbook

from app import batch_store
from app.db import init_db
from app.duns_board import prep_summary, sync_duns_prep


def _write_excel(path: Path, rows: list[tuple]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.append(["公司名称", "是否有效", "邓白氏状态", "邓白氏备注", "邓白氏提交时间", "DUNS编码"])
    for r in rows:
        ws.append(list(r))
    wb.save(path)
    wb.close()


def test_duns_progress_ignores_anomaly(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    init_db(tmp_path / "t.db")
    excel = tmp_path / "v.xlsx"
    _write_excel(
        excel,
        [
            ("甲", "是", "已获编码", "1", "t", "111111111"),
            ("乙", "是", "相似异常", "x", "t", ""),
            ("丙", "否", "", "", "", ""),
            ("丁", "是", "待人工检查", "y", "t", ""),
        ],
    )
    b = batch_store.create_batch("测", "测", "料子资源/x", "t1", True)
    batch_store.merge_artifact_paths(b.id, qcc_verified=str(excel))
    monkeypatch.setattr("app.duns_board._pgrep", lambda p: False)

    out = sync_duns_prep(b.id)
    # 完成 = 已获编码1 + 需人工1；异常不计 → 2/2 = 100%
    assert out["duns_progress"] == 100
    assert out["duns"] == "done"

    # sync 会按终态回写：无码结论 → 是否有效=否
    from openpyxl import load_workbook

    wb = load_workbook(excel, data_only=True)
    assert wb.active.cell(3, 2).value == "否"  # 相似异常
    assert wb.active.cell(5, 2).value == "否"  # 待人工检查
    assert wb.active.cell(2, 2).value == "是"  # 有码
    wb.close()

    s = prep_summary(b.id)
    assert s["got"] == 1
    assert s["manual"] == 1
    assert s["failed"] == 1
    assert s["total_rows"] == 4
    assert s["usable_label"] == "1/4"
    assert s["usable_ratio"] == 25.0


def test_sync_complete_stays_done_even_if_alive(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    init_db(tmp_path / "t.db")
    excel = tmp_path / "v.xlsx"
    _write_excel(
        excel,
        [
            ("甲", "是", "已获编码", "1", "t", "111111111"),
            ("乙", "是", "相似异常", "x", "t", ""),
        ],
    )
    b = batch_store.create_batch("测", "测", "料子资源/x", "t1", True)
    batch_store.merge_artifact_paths(b.id, qcc_verified=str(excel))
    monkeypatch.setattr("app.duns_board.duns_alive", lambda: True)

    out = sync_duns_prep(b.id)
    assert out["duns"] == "done"
    assert out["duns_progress"] == 100
