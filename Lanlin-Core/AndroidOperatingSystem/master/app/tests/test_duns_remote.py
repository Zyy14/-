from pathlib import Path

from openpyxl import Workbook

from app import batch_store
from app.db import init_db
from app.duns_remote import form_meta, prefill_row, submit_remote_apply, _validate_payload


def _excel(tmp_path: Path) -> Path:
    excel = tmp_path / "v.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(
        [
            "公司名称",
            "英文名称",
            "公司住址街道",
            "公司住址城市",
            "公司住址省份",
            "公司住址邮编",
            "是否有效",
            "邓白氏状态",
            "邓白氏备注",
            "邓白氏提交时间",
            "DUNS编码",
        ]
    )
    ws.append(
        [
            "测试公司",
            "Test Co Ltd",
            "No.1 Road",
            "Wuhan",
            "湖北省",
            "430000",
            "是",
            "相似异常",
            "x",
            "t",
            "",
        ]
    )
    wb.save(excel)
    wb.close()
    return excel


def test_form_meta():
    m = form_meta()
    assert "China mainland" in m["regions"]
    assert "Hubei" in m["provinces"]


def test_validate_and_prefill(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    init_db(tmp_path / "t.db")
    excel = _excel(tmp_path)
    b = batch_store.create_batch("测", "测", "料子资源/x", "t1", True)
    batch_store.merge_artifact_paths(b.id, qcc_verified=str(excel))

    pref = prefill_row(b.id, 2)
    assert pref["公司中文名"] == "测试公司"
    assert pref["公司英文名"] == "Test Co Ltd"
    assert pref["省份"] == "Hubei"
    assert pref["国家地区"] == "China mainland"

    company = _validate_payload(
        {
            "公司中文名": "测试公司",
            "公司英文名": "Test Co Ltd",
            "公司地址": "No.1 Road",
            "城市": "Wuhan",
            "省份": "Hubei",
            "邮政编码": "430000",
            "国家地区": "China mainland",
        }
    )
    assert company["省份"] == "Hubei"


def test_submit_queues_job(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    init_db(tmp_path / "t.db")
    excel = _excel(tmp_path)
    b = batch_store.create_batch("测", "测", "料子资源/x", "t1", True)
    batch_store.merge_artifact_paths(b.id, qcc_verified=str(excel))

    monkeypatch.setattr("app.duns_remote.duns_autofill_alive", lambda: False)
    monkeypatch.setattr("app.duns_remote.login_keepopen_alive", lambda: False)
    monkeypatch.setattr("app.duns_remote._free_profile_chrome", lambda p: None)
    monkeypatch.setattr("app.duns_remote.QUEUE_DIR", tmp_path / "q")
    monkeypatch.setattr("app.duns_remote.WORKER", tmp_path / "worker.py")
    (tmp_path / "worker.py").write_text("# noop\n", encoding="utf-8")
    monkeypatch.setattr("app.duns_remote.DUNS_DIR", tmp_path)
    (tmp_path / "venv" / "bin").mkdir(parents=True)
    (tmp_path / "venv" / "bin" / "python").write_text("#!/bin/sh\n", encoding="utf-8")
    (tmp_path / "venv" / "bin" / "python").chmod(0o755)

    class FakeProc:
        pid = 4242

        def poll(self):
            return None

    calls: list = []

    def fake_popen(cmd, **kwargs):
        calls.append(cmd)
        return FakeProc()

    monkeypatch.setattr("app.duns_remote.subprocess.Popen", fake_popen)
    monkeypatch.setattr("app.duns_remote.time.sleep", lambda s: None)
    monkeypatch.setattr("app.duns_remote.sync_duns_prep", lambda batch_id: None)

    out = submit_remote_apply(
        b.id,
        {
            "row": 2,
            "公司中文名": "测试公司",
            "公司英文名": "Test Co Ltd",
            "公司地址": "No.1 Road",
            "城市": "Wuhan",
            "省份": "Hubei",
            "邮政编码": "430000",
            "国家地区": "China mainland",
        },
    )
    assert out["ok"] is True
    assert out["pid"] == 4242
    assert calls and "worker.py" in str(calls[0][2])
    assert (tmp_path / "q" / f"{out['job_id']}.json").is_file()
