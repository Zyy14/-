from pathlib import Path

from openpyxl import Workbook, load_workbook

from app.duns_board import fill_duns, list_manual_rows, snapshot, sync_duns_prep
from app.models import Batch


def _batch(excel: str) -> Batch:
    now = "2026-09-09T00:00:00+00:00"
    return Batch(
        id="b1",
        name="9月第二批次",
        tag="9月第二批次",
        material_dir="料子资源/9月第二批料子",
        zip_start="t1410",
        skip_compress=False,
        stage="prep",
        prep_status={"qcc_import": "done", "duns": "running", "duns_progress": 0},
        artifact_paths={"qcc_verified": excel},
        created_at=now,
        updated_at=now,
    )


def _excel(tmp_path: Path) -> Path:
    excel = tmp_path / "证件信息_外部验证_9月第二批次.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(
        [
            "公司名称",
            "是否有效",
            "邓白氏状态",
            "邓白氏提交时间",
            "邓白氏备注",
            "DUNS编码",
        ]
    )
    ws.append(["甲公司", "是", "已获编码", "2026-09-10 10:00:00", "111111111", "111111111"])
    ws.append(["乙公司", "是", "相似异常", "2026-09-10 11:00:00", "Local无精确", ""])
    ws.append(["丙公司", "是", "未找到组织", "2026-09-10 12:00:00", "not found", ""])
    ws.append(["丁公司", "是", "", "", "", ""])
    wb.save(excel)
    wb.close()
    return excel


def test_snapshot_includes_submitted_at(tmp_path: Path, monkeypatch):
    excel = _excel(tmp_path)
    monkeypatch.setattr("app.duns_board.list_batches", lambda: [_batch(str(excel))])
    monkeypatch.setattr("app.duns_board._pgrep", lambda pattern: False)
    monkeypatch.setattr("app.duns_board._latest_log", lambda tag: None)
    monkeypatch.setattr("app.duns_board.sync_duns_prep", lambda batch_id: None)

    data = snapshot()
    assert any(r.get("submitted_at") for r in data["recent"])
    assert data["manual_count"] == 0
    assert data["anomaly_count"] == 2
    assert len(data["anomalies"]) == 2
    assert {r["status"] for r in data["anomalies"]} == {"相似异常", "未找到组织"}


def test_list_manual_rows(tmp_path: Path, monkeypatch):
    excel = _excel(tmp_path)
    monkeypatch.setattr("app.duns_board.list_batches", lambda: [_batch(str(excel))])
    rows = list_manual_rows("b1")
    assert len(rows) == 0


def test_list_anomaly_rows(tmp_path: Path, monkeypatch):
    from app.duns_board import list_anomaly_rows

    excel = _excel(tmp_path)
    monkeypatch.setattr("app.duns_board.list_batches", lambda: [_batch(str(excel))])
    monkeypatch.setattr("app.duns_board.find_screenshots", lambda company: [])
    rows = list_anomaly_rows("b1")
    assert len(rows) == 2
    assert {r["status"] for r in rows} == {"相似异常", "未找到组织"}


def test_find_screenshots(tmp_path: Path, monkeypatch):
    from app.duns_board import find_screenshots, resolve_screenshot_file

    shot_dir = tmp_path / "错误截图"
    shot_dir.mkdir()
    (shot_dir / "甲公司.png").write_bytes(b"png")
    (shot_dir / "甲公司_名称不匹配.png").write_bytes(b"png2")
    (shot_dir / "乙公司.png").write_bytes(b"other")
    monkeypatch.setattr("app.duns_board.ERROR_SCREENSHOT_DIR", shot_dir)

    files = find_screenshots("甲公司")
    assert {f["name"] for f in files} == {"甲公司.png", "甲公司_名称不匹配.png"}
    path = resolve_screenshot_file("甲公司.png")
    assert path.name == "甲公司.png"
    try:
        resolve_screenshot_file("../乙公司.png")
        assert False, "should reject"
    except FileNotFoundError:
        pass


def test_fill_duns_writes_excel(tmp_path: Path, monkeypatch):
    excel = _excel(tmp_path)
    monkeypatch.setattr("app.duns_board.list_batches", lambda: [_batch(str(excel))])
    out = fill_duns("b1", row=3, duns="510946813")
    assert out["ok"] is True
    wb = load_workbook(excel)
    ws = wb.active
    assert ws.cell(3, 3).value == "已获编码"
    assert str(ws.cell(3, 6).value) == "510946813"
    wb.close()


def test_sync_duns_prep_marks_done_when_process_dead(tmp_path: Path, monkeypatch):
    from app import batch_store
    from app.db import init_db

    excel = _excel(tmp_path)
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    init_db(tmp_path / "t.db")
    created = batch_store.create_batch(
        name="9月第二批次",
        tag="9月第二批次",
        material_dir="料子资源/x",
        zip_start="t1",
        skip_compress=True,
    )
    batch_store.merge_artifact_paths(created.id, qcc_verified=str(excel))
    batch_store.merge_prep_status(created.id, qcc_import="done", duns="running", duns_progress=0)

    monkeypatch.setattr("app.duns_board._pgrep", lambda pattern: False)
    sync_duns_prep(created.id)
    batch = batch_store.get_batch(created.id)
    assert batch is not None
    assert batch.prep_status["duns"] == "done"
    assert int(batch.prep_status["duns_progress"]) >= 25
