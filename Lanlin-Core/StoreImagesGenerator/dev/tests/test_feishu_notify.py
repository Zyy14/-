"""core.feishu_notify 单测：webhook 未配跳过 / 发送成功 / 异常吞掉。

不打真实网络：monkeypatch urllib.request.urlopen。
"""
import urllib.request

from core import feishu_notify


def test_send_no_webhook_returns_false(monkeypatch):
    monkeypatch.delenv("FEISHU_WEBHOOK_URL", raising=False)
    assert feishu_notify.send("hi") is False


def test_send_ok_returns_true(monkeypatch):
    monkeypatch.setenv("FEISHU_WEBHOOK_URL", "https://example.com/hook/x")
    sent = {}

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b""

    def fake_urlopen(req, timeout=10):
        sent["url"] = req.full_url
        sent["body"] = req.data
        return _Resp()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert feishu_notify.send("你好") is True
    assert sent["url"] == "https://example.com/hook/x"
    # text 消息体应含中文原文（json 转义后仍可断言字节里有 msg_type）
    assert b"msg_type" in sent["body"]


def test_send_swallows_exception(monkeypatch):
    monkeypatch.setenv("FEISHU_WEBHOOK_URL", "https://example.com/hook/x")

    def boom(req, timeout=10):
        raise OSError("网络炸了")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    # 异常被吞、返回 False、不外抛
    assert feishu_notify.send("x") is False
