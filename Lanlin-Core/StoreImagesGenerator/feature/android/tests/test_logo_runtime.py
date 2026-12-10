"""core/logo_runtime.py：Logo 子进程运行时校验 / 受控 job 目录 / bridge 命令拼装。

覆盖 plan logo-01 验收：
- 默认目录：不配任何 .env 时，四个配置属性取默认值（同级 chatgpt-image / 本仓库 logo_jobs）。
- 环境变量覆盖：LOGO_* 覆盖后重载 config 生效。
- 缺失目录：LOGO_WORKFLOW_ROOT 指向不存在目录 → validate_runtime() 抛可读错误，不建目录/不起子进程。
- 不可执行 python：脚本齐备但 python 缺失 / 无执行权限 → 抛可读错误。
- job_dir 越权防护 + build_bridge_command 参数列表（禁 shell）。
"""
from __future__ import annotations

import importlib
import os
import stat

import pytest

import config
from core import logo_runtime
from core.logo_runtime import LogoRuntimeError


# ---------------------------------------------------------------------------
# 默认目录 & 环境变量覆盖（重载 config，读默认值 / 覆盖值）
# ---------------------------------------------------------------------------

def test_defaults_point_at_sibling_repo_and_local_job_dir(monkeypatch):
    """不配任何 LOGO_* → 根目录默认取同级 chatgpt-image，job 目录默认本仓库 logo_jobs。"""
    for key in (
        "LOGO_WORKFLOW_ROOT",
        "LOGO_WORKFLOW_PYTHON",
        "LOGO_JOB_DIR",
        "LOGO_BRIDGE_TIMEOUT_SECONDS",
    ):
        monkeypatch.delenv(key, raising=False)
    importlib.reload(config)
    try:
        base = config.BASE_DIR
        assert config.LOGO_WORKFLOW_ROOT == base.parent / "chatgpt-image"
        assert config.LOGO_WORKFLOW_PYTHON == (
            base.parent / "chatgpt-image" / ".venv" / "bin" / "python"
        )
        assert config.LOGO_JOB_DIR == base / "logo_jobs"
        assert config.LOGO_BRIDGE_TIMEOUT_SECONDS == 1800.0
    finally:
        importlib.reload(config)


def test_env_overrides_take_effect(monkeypatch, tmp_path):
    """LOGO_* 环境变量覆盖后重载 config 生效（绝对路径 + 自定义超时）。"""
    root = tmp_path / "chatgpt-image"
    py = tmp_path / "py" / "python"
    jobs = tmp_path / "jobs"
    monkeypatch.setenv("LOGO_WORKFLOW_ROOT", str(root))
    monkeypatch.setenv("LOGO_WORKFLOW_PYTHON", str(py))
    monkeypatch.setenv("LOGO_JOB_DIR", str(jobs))
    monkeypatch.setenv("LOGO_BRIDGE_TIMEOUT_SECONDS", "42")
    importlib.reload(config)
    try:
        assert config.LOGO_WORKFLOW_ROOT == root
        assert config.LOGO_WORKFLOW_PYTHON == py
        assert config.LOGO_JOB_DIR == jobs
        assert config.LOGO_BRIDGE_TIMEOUT_SECONDS == 42.0
    finally:
        for key in (
            "LOGO_WORKFLOW_ROOT",
            "LOGO_WORKFLOW_PYTHON",
            "LOGO_JOB_DIR",
            "LOGO_BRIDGE_TIMEOUT_SECONDS",
        ):
            monkeypatch.delenv(key, raising=False)
        importlib.reload(config)


def test_bad_timeout_falls_back_to_default(monkeypatch):
    """非法 LOGO_BRIDGE_TIMEOUT_SECONDS → 回退默认 1800，不抛异常。"""
    monkeypatch.setenv("LOGO_BRIDGE_TIMEOUT_SECONDS", "not-a-number")
    importlib.reload(config)
    try:
        assert config.LOGO_BRIDGE_TIMEOUT_SECONDS == 1800.0
    finally:
        monkeypatch.delenv("LOGO_BRIDGE_TIMEOUT_SECONDS", raising=False)
        importlib.reload(config)


# ---------------------------------------------------------------------------
# validate_runtime()：缺失目录 / 缺失脚本 / 不可执行 python
# ---------------------------------------------------------------------------

def _make_valid_runtime(monkeypatch, tmp_path):
    """搭一套齐备的运行时：root 目录 + bridge 脚本 + 可执行 python + job 根。"""
    root = tmp_path / "chatgpt-image"
    root.mkdir()
    (root / logo_runtime.BRIDGE_SCRIPT_NAME).write_text("# stub bridge\n")
    py = tmp_path / "python"
    py.write_text("#!/bin/sh\n")
    py.chmod(py.stat().st_mode | stat.S_IXUSR)
    jobs = tmp_path / "jobs"
    monkeypatch.setattr(config, "LOGO_WORKFLOW_ROOT", root)
    monkeypatch.setattr(config, "LOGO_WORKFLOW_PYTHON", py)
    monkeypatch.setattr(config, "LOGO_JOB_DIR", jobs)
    return root, py, jobs


def test_validate_runtime_ok_when_all_present(monkeypatch, tmp_path):
    _make_valid_runtime(monkeypatch, tmp_path)
    # 齐备时静默通过（返回 None）。
    assert logo_runtime.validate_runtime() is None


def test_validate_runtime_missing_root(monkeypatch, tmp_path):
    """根目录不存在 → 抛可读错误且提到 LOGO_WORKFLOW_ROOT，不创建 job 目录。"""
    missing = tmp_path / "nope"
    jobs = tmp_path / "jobs"
    monkeypatch.setattr(config, "LOGO_WORKFLOW_ROOT", missing)
    monkeypatch.setattr(config, "LOGO_WORKFLOW_PYTHON", tmp_path / "python")
    monkeypatch.setattr(config, "LOGO_JOB_DIR", jobs)
    with pytest.raises(LogoRuntimeError) as ei:
        logo_runtime.validate_runtime()
    msg = str(ei.value)
    assert "LOGO_WORKFLOW_ROOT" in msg
    assert str(missing) in msg
    # 校验失败不应产生任何副作用（不建 job 根目录）。
    assert not jobs.exists()


def test_validate_runtime_missing_bridge_script(monkeypatch, tmp_path):
    """根目录在但缺 bridge 脚本 → 报脚本缺失并指名文件。"""
    root = tmp_path / "chatgpt-image"
    root.mkdir()
    py = tmp_path / "python"
    py.write_text("#!/bin/sh\n")
    py.chmod(py.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setattr(config, "LOGO_WORKFLOW_ROOT", root)
    monkeypatch.setattr(config, "LOGO_WORKFLOW_PYTHON", py)
    monkeypatch.setattr(config, "LOGO_JOB_DIR", tmp_path / "jobs")
    with pytest.raises(LogoRuntimeError) as ei:
        logo_runtime.validate_runtime()
    assert logo_runtime.BRIDGE_SCRIPT_NAME in str(ei.value)


def test_validate_runtime_missing_python(monkeypatch, tmp_path):
    """python 文件不存在 → 报缺失并提示建 venv / 配 LOGO_WORKFLOW_PYTHON。"""
    root = tmp_path / "chatgpt-image"
    root.mkdir()
    (root / logo_runtime.BRIDGE_SCRIPT_NAME).write_text("# stub\n")
    monkeypatch.setattr(config, "LOGO_WORKFLOW_ROOT", root)
    monkeypatch.setattr(config, "LOGO_WORKFLOW_PYTHON", tmp_path / "absent-python")
    monkeypatch.setattr(config, "LOGO_JOB_DIR", tmp_path / "jobs")
    with pytest.raises(LogoRuntimeError) as ei:
        logo_runtime.validate_runtime()
    assert "LOGO_WORKFLOW_PYTHON" in str(ei.value)


def test_validate_runtime_non_executable_python(monkeypatch, tmp_path):
    """python 存在但无执行权限 → 报不可执行并提示 chmod +x。"""
    root, py, _ = _make_valid_runtime(monkeypatch, tmp_path)
    # 去掉全部执行位。
    py.chmod(py.stat().st_mode & ~0o111)
    # root skip 若当前进程为 root，无视权限位，跳过。
    if os.access(py, os.X_OK):
        pytest.skip("以 root 运行时 X_OK 被无视，无法测不可执行分支")
    with pytest.raises(LogoRuntimeError) as ei:
        logo_runtime.validate_runtime()
    assert "chmod" in str(ei.value)


# ---------------------------------------------------------------------------
# job_dir()：受控子目录 + 越权防护
# ---------------------------------------------------------------------------

def test_job_dir_creates_controlled_subdir(monkeypatch, tmp_path):
    jobs = tmp_path / "jobs"
    monkeypatch.setattr(config, "LOGO_JOB_DIR", jobs)
    d = logo_runtime.job_dir("job_abc-123")
    assert d == (jobs.resolve() / "job_abc-123")
    assert d.is_dir()
    # 落在受控根目录内。
    assert jobs.resolve() in d.parents


def test_job_dir_no_create(monkeypatch, tmp_path):
    jobs = tmp_path / "jobs"
    monkeypatch.setattr(config, "LOGO_JOB_DIR", jobs)
    d = logo_runtime.job_dir("readonly", create=False)
    assert not d.exists()


@pytest.mark.parametrize(
    "bad",
    ["", "..", "../evil", "a/b", "a\\b", "with space", "dot.dot", "x" * 129, "/abs"],
)
def test_job_dir_rejects_traversal_and_bad_ids(monkeypatch, tmp_path, bad):
    monkeypatch.setattr(config, "LOGO_JOB_DIR", tmp_path / "jobs")
    with pytest.raises(LogoRuntimeError):
        logo_runtime.job_dir(bad)


# ---------------------------------------------------------------------------
# build_bridge_command()：参数列表、绝对路径、禁 shell
# ---------------------------------------------------------------------------

def test_build_bridge_command_is_arg_list_with_abs_paths(monkeypatch, tmp_path):
    root = tmp_path / "chatgpt-image"
    py = tmp_path / "python"
    monkeypatch.setattr(config, "LOGO_WORKFLOW_ROOT", root)
    monkeypatch.setattr(config, "LOGO_WORKFLOW_PYTHON", py)
    monkeypatch.setattr(config, "LOGO_JOB_DIR", tmp_path / "jobs")

    cmd = logo_runtime.build_bridge_command(
        "job1",
        request_path="req.json",
        events_path="events.jsonl",
        result_path="result.json",
    )
    assert isinstance(cmd, list)
    assert all(isinstance(part, str) for part in cmd)
    assert cmd[0] == str(py)
    assert cmd[1] == str(root / logo_runtime.BRIDGE_SCRIPT_NAME)
    assert "--request" in cmd and "--events" in cmd and "--result" in cmd
    # 三个 IO 路径都被转成绝对路径。
    for flag in ("--request", "--events", "--result"):
        val = cmd[cmd.index(flag) + 1]
        assert os.path.isabs(val)
