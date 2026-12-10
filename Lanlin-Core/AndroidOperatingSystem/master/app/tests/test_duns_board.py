from pathlib import Path

from openpyxl import Workbook

from app.duns_board import snapshot
from app.models import Batch


def _batch(tmp_path: Path, excel: str) -> Batch:
    now = "2026-09-09T00:00:00+00:00"
    return Batch(
        id="b1",
        name="9月第二批次",
        tag="9月第二批次",
        material_dir="料子资源/9月第二批料子",
        zip_start="t1410",
        skip_compress=False,
        stage="prep",
        prep_status={"qcc_import": "done", "duns": "idle"},
        artifact_paths={"qcc_verified": excel},
        created_at=now,
        updated_at=now,
    )


def test_duns_board_snapshot(tmp_path: Path, monkeypatch):
    excel = tmp_path / "证件信息_外部验证_9月第二批次.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["公司名称", "邓白氏状态", "邓白氏备注", "DUNS编码"])
    ws.append(["甲公司", "已获编码", "123456789", "123456789"])
    ws.append(["乙公司", "填写中", "", ""])
    ws.append(["丙公司", "", "", ""])
    wb.save(excel)
    wb.close()

    monkeypatch.setattr(
        "app.duns_board.list_batches",
        lambda: [_batch(tmp_path, str(excel))],
    )
    monkeypatch.setattr("app.duns_board._pgrep", lambda pattern: True)
    monkeypatch.setattr("app.duns_board._latest_log", lambda tag: None)

    data = snapshot()
    assert data["batch_name"] == "9月第二批次"
    assert data["got"] == 1
    assert data["filling"] == 1
    assert data["empty"] == 1
    assert data["alive"] is True
    assert data["current"] == "乙公司"
