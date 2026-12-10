"""core/logo_jobs.py：Logo 任务编排器（run_job）+ 归档 + 取消/重试 单元测试。

用「假 bridge 脚本」（不调模型、不碰飞书，直接按 request 里的 fake 指令写事件/result/PNG）
覆盖 plan logo-03 验收：
- 成功：所有 item 成功，退出 0，logo+splash 归档到 outputs/<pid>/logo/v<N>/，写 meta.json。
- 部分失败：一项 Logo 失败（retryable），一项成功；只归档成功项，失败项 error 可读且可重试性正确。
- 异常退出：bridge 写出合法 result 后非零退出 → run_job 仍返回可读 result（部分结果）。
- 坏 JSON：result.json 非法 → read_result 返回 None，run_job 不抛、status=failed。
- 超时：bridge 睡过超时窗 → run_job 发受控终止，timed_out=True、status=timeout、不留子进程。
- 取消：should_cancel 返回 True → status=cancelled，已成功资产保留。
- 归档拒绝越界：manifest 里的 logo_path 落在 work_dir 之外一律不归档。
- retry_failed_items：仅重跑 retryable 失败项，不覆盖已成功方案。
"""
from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path

import pytest

import config
from core import logo_jobs, logo_runtime


# ---------------------------------------------------------------------------
# 假 bridge 脚本：按 request.items[i]["fake"] 指令行为，不依赖 chatgpt-image。
# ---------------------------------------------------------------------------
# fake 字段：
#   {"logo": "success"|"fail", "splash": "success"|"fail"|"skip",
#    "retryable": bool, "sleep": float, "logo_outside": bool}
# 顶层 request 可含 "_fake_job": {"bad_json": bool, "exit_code": int}
_FAKE_BRIDGE = textwrap.dedent(
    '''
    import argparse, json, os, signal, sys, time
    from pathlib import Path
    from PIL import Image

    SCHEMA = "1.0"

    def parse():
        p = argparse.ArgumentParser()
        p.add_argument("--request", required=True)
        p.add_argument("--events", required=True)
        p.add_argument("--result", required=True)
        return p.parse_args()

    class EW:
        def __init__(self, path, job_id):
            self.fh = open(path, "w", encoding="utf-8")
            self.job_id = job_id
        def emit(self, t, **kw):
            rec = {"schema_version": SCHEMA, "ts": "now", "job_id": self.job_id, "type": t}
            rec.update(kw)
            self.fh.write(json.dumps(rec) + "\\n")
            self.fh.flush()
            os.fsync(self.fh.fileno())
        def close(self):
            try: self.fh.close()
            except Exception: pass

    def write_png(path, size=(200, 200)):
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGBA", size, (255, 0, 0, 255)).save(path)

    def main():
        a = parse()
        req = json.loads(Path(a.request).read_text(encoding="utf-8"))
        job_id = req["job_id"]
        work_dir = Path(req["work_dir"])
        work_dir.mkdir(parents=True, exist_ok=True)
        # 任务级控制项从第一个 item 的 fake 里读（避免改动主项目 build_request）：
        #   _job_exit_code: int  —— 写完 result 后用它退出（模拟异常退出）
        #   _job_bad_json:  bool —— result.json 写非法 JSON
        _f0 = (req["items"][0].get("fake", {}) if req.get("items") else {})
        fake_job = {"exit_code": _f0.get("_job_exit_code", 0),
                    "bad_json": bool(_f0.get("_job_bad_json"))}
        ev = EW(a.events, job_id)
        items_out = []
        cancelled = {"v": False}

        def on_sigint(signum, frame):
            cancelled["v"] = True
            raise KeyboardInterrupt()
        signal.signal(signal.SIGINT, on_sigint)

        try:
            ev.emit("job_started", work_dir=str(work_dir), total=len(req["items"]))
            for item in req["items"]:
                pid = item["project_id"]; variant = int(item["variant"])
                fake = item.get("fake", {})
                ev.emit("item_started", project_id=pid, variant=variant)
                slug = f"{pid}__v{variant}"
                idir = work_dir / slug
                out = {"project_id": pid, "variant": variant,
                       "app_name": item.get("app_name", ""),
                       "theme": item.get("theme", ""), "mode": item.get("mode", ""),
                       "metadata": {"seed": 7, **fake.get("metadata", {})}}
                if fake.get("sleep"):
                    time.sleep(float(fake["sleep"]))
                ev.emit("stage", project_id=pid, variant=variant, stage="logo_generating")
                if fake.get("logo") == "fail":
                    out["logo_status"] = "failed"
                    out["splash_status"] = "skipped"
                    out["error"] = {"code": "logo_generation_failed",
                                    "message": "mock logo fail",
                                    "retryable": bool(fake.get("retryable", True))}
                    items_out.append(out)
                    ev.emit("item_completed", project_id=pid, variant=variant,
                            logo_status="failed", splash_status="skipped",
                            error=out["error"])
                    continue
                if fake.get("logo_outside"):
                    logo_path = work_dir.parent / f"{slug}_logo.png"  # 越界
                else:
                    logo_path = idir / "logo.png"
                write_png(logo_path)
                out["logo_status"] = "success"
                out["logo_path"] = str(logo_path)
                out["logo_prompt"] = "mock logo prompt"
                ev.emit("stage", project_id=pid, variant=variant, stage="splash_generating")
                sp = fake.get("splash", "success")
                if sp == "success":
                    splash_path = idir / "splash.png"
                    write_png(splash_path, (300, 600))
                    out["splash_status"] = "success"
                    out["splash_path"] = str(splash_path)
                    out["splash_prompt_variant"] = "clean_gradient"
                elif sp == "skip":
                    out["splash_status"] = "skipped"
                else:
                    out["splash_status"] = "failed"
                    out["error"] = {"code": "splash_generation_failed",
                                    "message": "mock splash fail", "retryable": True}
                items_out.append(out)
                ev.emit("item_completed", project_id=pid, variant=variant,
                        logo_status=out.get("logo_status"),
                        splash_status=out.get("splash_status"),
                        error=out.get("error"))
            result = {"schema_version": SCHEMA, "job_id": job_id, "generated_at": "now",
                      "work_dir": str(work_dir), "status": "completed", "items": items_out}
            if fake_job.get("bad_json"):
                Path(a.result).write_text("{ not json ", encoding="utf-8")
            else:
                Path(a.result).write_text(json.dumps(result), encoding="utf-8")
            ev.emit("job_completed", total=len(items_out),
                    succeeded=sum(1 for it in items_out if it.get("logo_status") == "success"))
            sys.exit(int(fake_job.get("exit_code", 0)))
        except KeyboardInterrupt:
            result = {"schema_version": SCHEMA, "job_id": job_id, "generated_at": "now",
                      "work_dir": str(work_dir), "status": "cancelled", "items": items_out}
            Path(a.result).write_text(json.dumps(result), encoding="utf-8")
            ev.emit("job_cancelled", completed=len(items_out))
            sys.exit(0)
        finally:
            ev.close()

    main()
    '''
)


@pytest.fixture()
def logo_env(tmp_path, monkeypatch):
    """搭好假 bridge 运行时：workflow_root 放假 logo_bridge.py，python 用 sys.executable，
    job/输出目录都指向 tmp。"""
    root = tmp_path / "chatgpt-image"
    root.mkdir()
    (root / "logo_bridge.py").write_text(_FAKE_BRIDGE, encoding="utf-8")

    monkeypatch.setattr(config, "LOGO_WORKFLOW_ROOT", root)
    monkeypatch.setattr(config, "LOGO_WORKFLOW_PYTHON", Path(sys.executable))
    monkeypatch.setattr(config, "LOGO_JOB_DIR", tmp_path / "logo_jobs")
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    return tmp_path


# ---------------------------------------------------------------------------
# 成功
# ---------------------------------------------------------------------------

def test_run_job_success_archives_logo_and_splash(logo_env):
    items = [
        {"project_id": "proj_a", "variant": 1, "app_name": "A", "theme": "cartoon",
         "mode": "direct", "fake": {"logo": "success", "splash": "success"}},
    ]
    stages = []
    summary = logo_jobs.run_job(
        "jobok", items, on_event=lambda e: stages.append(e.get("type")),
    )
    assert summary["status"] == "completed"
    assert summary["returncode"] == 0
    assert Path(summary["stdout_log"]).is_file()
    assert Path(summary["stderr_log"]).is_file()
    assert "job_started" in stages and "item_completed" in stages
    archived = summary["archived"]
    assert "proj_a" in archived and 1 in archived["proj_a"]
    out_base = config.OUTPUT_DIR / "proj_a" / "logo" / "v1"
    assert (out_base / "logo.png").is_file()
    assert (out_base / "splash.png").is_file()
    meta = json.loads((out_base / "meta.json").read_text(encoding="utf-8"))
    assert meta["job_id"] == "jobok"
    assert meta["logo_status"] == "success"
    assert meta["logo_prompt"] == "mock logo prompt"


def test_store_archive_keeps_compiler_provenance(logo_env):
    items = [{
        "project_id": "p1",
        "variant": 1,
        "app_name": "TraceApp",
        "theme": "word",
        "mode": "direct",
        "fake": {
            "logo": "success",
            "splash": "success",
            "metadata": {
                "revision_id": "word-r000002-abcd1234",
                "snapshot_hash": "sha256:snapshot",
                "compiler_seed": 42,
                "selection_trace": {"option_ids": {"letter_style": "bubble"}},
                "production_reference_asset_ids": ["asset-1"],
                "provider": "fake-provider",
            },
        },
    }]

    summary = logo_jobs.run_job("jobtrace", items)

    assert summary["status"] == "completed"
    meta = json.loads(
        (config.OUTPUT_DIR / "p1" / "logo" / "v1" / "meta.json").read_text(
            encoding="utf-8"
        )
    )
    assert meta["revision_id"] == "word-r000002-abcd1234"
    assert meta["compiler_seed"] == 42
    assert meta["selection_trace"]["option_ids"]["letter_style"] == "bubble"
    assert meta["production_reference_asset_ids"] == ["asset-1"]


# ---------------------------------------------------------------------------
# 部分失败：一项 logo 失败（retryable），一项成功
# ---------------------------------------------------------------------------

def test_run_job_partial_failure(logo_env):
    items = [
        {"project_id": "ok", "variant": 1, "fake": {"logo": "success", "splash": "skip"}},
        {"project_id": "bad", "variant": 1,
         "fake": {"logo": "fail", "retryable": True}},
    ]
    summary = logo_jobs.run_job("jobpart", items)
    assert summary["status"] == "partial"
    # 只有 ok 项被归档；bad 项没有目录。
    assert "ok" in summary["archived"]
    assert "bad" not in summary["archived"]
    assert not (config.OUTPUT_DIR / "bad").exists()
    # result 里 bad 项 error 可读、retryable 正确。
    result_items = {it["project_id"]: it for it in summary["result"]["items"]}
    assert result_items["bad"]["logo_status"] == "failed"
    assert result_items["bad"]["error"]["retryable"] is True


# ---------------------------------------------------------------------------
# 异常退出：写出合法 result 后非零退出 → 仍有可读部分结果
# ---------------------------------------------------------------------------

def test_run_job_nonzero_exit_with_valid_result(logo_env):
    """bridge 写完合法 result 后以非零退出 → run_job 仍返回可读 result + 部分归档。"""
    items = [
        {"project_id": "ok", "variant": 1,
         "fake": {"logo": "success", "splash": "success", "_job_exit_code": 3}},
    ]
    summary = logo_jobs.run_job("jobexit", items, timeout=30)
    assert summary["returncode"] == 3
    assert summary["result"] is not None
    assert summary["result"]["status"] == "completed"
    # 已成功的产物仍归档。
    assert "ok" in summary["archived"]


# ---------------------------------------------------------------------------
# 坏 JSON：result.json 非法 → read_result 返回 None，不抛
# ---------------------------------------------------------------------------

def test_run_job_bad_json_result(logo_env):
    items = [
        {"project_id": "x", "variant": 1,
         "fake": {"logo": "success", "_job_bad_json": True}},
    ]
    summary = logo_jobs.run_job("jobbad", items, timeout=30)
    assert summary["result"] is None
    assert summary["status"] == "failed"  # 无 result → failed
    assert summary["archived"] == {}


# ---------------------------------------------------------------------------
# 超时：bridge 睡过超时窗 → 发受控终止，timed_out=True，不留子进程
# ---------------------------------------------------------------------------

def test_run_job_timeout_kills_subprocess(logo_env):
    items = [
        {"project_id": "slow", "variant": 1,
         "fake": {"logo": "success", "sleep": 100}},  # 睡 100s 远超 timeout
    ]
    summary = logo_jobs.run_job("jobslow", items, timeout=1.0, poll_interval=0.1)
    assert summary["timed_out"] is True
    assert summary["status"] == "timeout"
    # bridge 收到 SIGINT 应写出 job_cancelled + 部分 result；这里验证不留僵尸。
    assert summary["returncode"] is not None  # 进程已回收


# ---------------------------------------------------------------------------
# 取消：should_cancel 返回 True → status=cancelled，已成功资产保留
# ---------------------------------------------------------------------------

def test_run_job_cancel_preserves_completed_items(logo_env):
    """第一项完成后取消 → 第一项已归档，第二项未跑。"""
    items = [
        {"project_id": "done", "variant": 1, "fake": {"logo": "success"}},
        {"project_id": "skip", "variant": 1, "fake": {"logo": "success", "sleep": 50}},
    ]
    poll_count = {"n": 0}

    def should_cancel():
        poll_count["n"] += 1
        # 等 poll 几次（让第一项完成），然后取消。
        return poll_count["n"] > 5

    summary = logo_jobs.run_job(
        "jobcancel", items, should_cancel=should_cancel, poll_interval=0.1, timeout=30,
    )
    assert summary["cancelled"] is True
    assert summary["status"] == "cancelled"
    # 已完成项仍归档。
    assert "done" in summary["archived"]


# ---------------------------------------------------------------------------
# 归档拒绝越界：manifest 里的 logo_path 落在 work_dir 之外一律不归档
# ---------------------------------------------------------------------------

def test_validate_and_archive_rejects_traversal(logo_env):
    """logo_path 在 work_dir 外 → _validate_png 返回 None，整项不归档。"""
    items = [
        {"project_id": "evil", "variant": 1,
         "fake": {"logo": "success", "logo_outside": True}},
    ]
    summary = logo_jobs.run_job("jobevil", items, timeout=30)
    # bridge 写成功，但归档时校验拒绝越界路径 → archived 空。
    assert summary["result"]["items"][0]["logo_status"] == "success"
    assert "evil" not in summary["archived"]


# ---------------------------------------------------------------------------
# retry_failed_items：仅重跑 retryable 失败项，不覆盖已成功方案
# ---------------------------------------------------------------------------

def test_retry_failed_items_only_retryable(logo_env):
    """成功项 + retryable 失败项 + 不可重试失败项 → 只返回 retryable 项。"""
    orig = [
        {"project_id": "ok", "variant": 1},
        {"project_id": "bad_retry", "variant": 1},
        {"project_id": "bad_no", "variant": 1},
    ]
    result = {
        "items": [
            {"project_id": "ok", "variant": 1, "logo_status": "success",
             "splash_status": "success"},
            {"project_id": "bad_retry", "variant": 1, "logo_status": "failed",
             "error": {"retryable": True}},
            {"project_id": "bad_no", "variant": 1, "logo_status": "failed",
             "error": {"retryable": False}},
        ]
    }
    retry = logo_jobs.retry_failed_items("j1", result, orig)
    assert retry is not None
    assert len(retry) == 1
    assert retry[0]["project_id"] == "bad_retry"


def test_retry_failed_items_all_success_returns_none(logo_env):
    orig = [{"project_id": "ok", "variant": 1}]
    result = {"items": [{"project_id": "ok", "variant": 1,
                          "logo_status": "success", "splash_status": "success"}]}
    retry = logo_jobs.retry_failed_items("j2", result, orig)
    assert retry is None


def test_retry_failed_items_retries_splash_failure(logo_env):
    orig = [{"project_id": "partial", "variant": 2, "splash": True}]
    result = {"items": [{
        "project_id": "partial", "variant": 2,
        "logo_status": "success", "splash_status": "failed",
        "error": {"retryable": True},
    }]}
    assert logo_jobs.retry_failed_items("j3", result, orig) == orig
