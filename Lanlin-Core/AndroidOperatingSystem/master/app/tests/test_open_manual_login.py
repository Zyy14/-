from pathlib import Path

from app.duns_board import open_manual_browser


class _FakeProc:
    def __init__(self, pid: int = 4242, poll_code=None):
        self.pid = pid
        self._poll = poll_code

    def poll(self):
        return self._poll


def test_open_manual_browser_starts_login_keepopen(tmp_path: Path, monkeypatch):
    script = tmp_path / "login_keepopen.py"
    script.write_text("# fake\n", encoding="utf-8")
    py = tmp_path / "venv" / "bin" / "python"
    py.parent.mkdir(parents=True)
    py.write_text("#!/bin/sh\n", encoding="utf-8")
    profile = tmp_path / "chrome_profile_jorvani82"
    profile.mkdir()

    monkeypatch.setattr("app.duns_board.DUNS_DIR", tmp_path)
    monkeypatch.setattr("app.duns_board.DEFAULT_PROFILE", profile)
    monkeypatch.setattr("app.duns_board.PROJECT_ROOT", tmp_path)
    monkeypatch.setattr("app.duns_board.duns_autofill_alive", lambda: False)
    monkeypatch.setattr("app.duns_board.login_keepopen_alive", lambda: False)
    monkeypatch.setattr("app.duns_board._free_profile_chrome", lambda p: None)
    monkeypatch.setattr("app.duns_board.time.sleep", lambda s: None)

    calls: list[list[str]] = []

    def fake_popen(cmd, **kwargs):
        calls.append(list(cmd))
        return _FakeProc()

    monkeypatch.setattr("app.duns_board.subprocess.Popen", fake_popen)

    out = open_manual_browser()
    assert out["ok"] is True
    assert out["started"] is True
    assert out["pid"] == 4242
    assert "login_keepopen.py" in calls[0][2]
    assert (tmp_path / "data" / "logs" / "duns_manual_login.log").is_file()


def test_open_manual_browser_already_running(tmp_path: Path, monkeypatch):
    script = tmp_path / "login_keepopen.py"
    script.write_text("# fake\n", encoding="utf-8")
    py = tmp_path / "venv" / "bin" / "python"
    py.parent.mkdir(parents=True)
    py.write_text("#!/bin/sh\n", encoding="utf-8")
    profile = tmp_path / "chrome_profile_jorvani82"
    profile.mkdir()

    monkeypatch.setattr("app.duns_board.DUNS_DIR", tmp_path)
    monkeypatch.setattr("app.duns_board.DEFAULT_PROFILE", profile)
    monkeypatch.setattr("app.duns_board.duns_autofill_alive", lambda: False)
    monkeypatch.setattr("app.duns_board.login_keepopen_alive", lambda: True)
    monkeypatch.setattr("app.duns_board.profile_chrome_alive", lambda p=None: True)

    out = open_manual_browser()
    assert out["already"] is True
    assert out["started"] is False


def test_open_manual_browser_restarts_when_chrome_gone(tmp_path: Path, monkeypatch):
    script = tmp_path / "login_keepopen.py"
    script.write_text("# fake\n", encoding="utf-8")
    py = tmp_path / "venv" / "bin" / "python"
    py.parent.mkdir(parents=True)
    py.write_text("#!/bin/sh\n", encoding="utf-8")
    profile = tmp_path / "chrome_profile_jorvani82"
    profile.mkdir()

    monkeypatch.setattr("app.duns_board.DUNS_DIR", tmp_path)
    monkeypatch.setattr("app.duns_board.DEFAULT_PROFILE", profile)
    monkeypatch.setattr("app.duns_board.PROJECT_ROOT", tmp_path)
    monkeypatch.setattr("app.duns_board.duns_autofill_alive", lambda: False)
    monkeypatch.setattr("app.duns_board.login_keepopen_alive", lambda: True)
    monkeypatch.setattr("app.duns_board.profile_chrome_alive", lambda p=None: False)
    monkeypatch.setattr("app.duns_board._kill_login_keepopen", lambda: None)
    monkeypatch.setattr("app.duns_board._free_profile_chrome", lambda p: None)
    monkeypatch.setattr("app.duns_board.time.sleep", lambda s: None)

    calls: list[list[str]] = []

    def fake_popen(cmd, **kwargs):
        calls.append(list(cmd))
        return _FakeProc(pid=99)

    monkeypatch.setattr("app.duns_board.subprocess.Popen", fake_popen)

    out = open_manual_browser()
    assert out["started"] is True
    assert out["pid"] == 99
    assert calls, "should relaunch login_keepopen"


def test_open_manual_browser_blocks_when_autofill(monkeypatch):
    monkeypatch.setattr("app.duns_board.duns_autofill_alive", lambda: True)
    try:
        open_manual_browser()
        assert False, "should raise"
    except RuntimeError as exc:
        assert "自动填表" in str(exc)
