from pathlib import Path
from app.db import init_db
from app import batch_store

def test_create_and_list(tmp_path: Path, monkeypatch):
    db = tmp_path / "t.db"
    monkeypatch.setenv("BATCHES_DB", str(db))
    init_db(db)
    b = batch_store.create_batch(
        name="9月第一批次",
        tag="9月第一批",
        material_dir="料子资源/9月第一批次料子",
        zip_start="t760",
        skip_compress=False,
    )
    assert b.name == "9月第一批次"
    assert b.stage == "prep"
    assert b.prep_status["ocr"] == "idle"
    rows = batch_store.list_batches()
    assert len(rows) == 1
    assert rows[0].id == b.id
