import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bitbrowser_window  # noqa: E402
import feishu_report  # noqa: E402

EXPIRED = {"success": False, "msg": "certificate has expired"}


def test_profile_list_raises_on_api_failure(monkeypatch):
    monkeypatch.setattr(bitbrowser_window, "post_json", lambda *a, **k: EXPIRED)
    with pytest.raises(bitbrowser_window.BitBrowserApiError, match="certificate has expired"):
        bitbrowser_window.get_profile_list()


def test_find_by_name_raises_on_api_failure(monkeypatch):
    monkeypatch.setattr(bitbrowser_window, "post_json", lambda *a, **k: EXPIRED)
    with pytest.raises(bitbrowser_window.BitBrowserApiError):
        bitbrowser_window.find_profile_id_by_name("GG-T1")


def test_empty_list_is_still_not_an_error(monkeypatch):
    monkeypatch.setattr(
        bitbrowser_window, "post_json",
        lambda *a, **k: {"success": True, "data": {"list": [], "totalNum": 0}},
    )
    assert bitbrowser_window.get_profile_list() == {}


def test_api_failure_reason_in_card():
    error = "比特接口返回失败：certificate has expired"
    assert "证书过期" in feishu_report.friendly_reason(error)
    assert feishu_report.friendly_reason("比特配置中未找到窗口「GG-T1」") == "比特里找不到窗口"
