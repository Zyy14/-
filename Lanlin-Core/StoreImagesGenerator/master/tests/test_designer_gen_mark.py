"""设计台生图打点：开始、结束、失败都留下可对耗时的日志。"""
from __future__ import annotations

import logging

import pytest

from core.designer.gen_mark import bind_designer_page, mark_image_gen


def test_mark_image_gen_logs_start_and_elapsed(caplog):
    caplog.set_level(logging.INFO)
    with bind_designer_page(2):
        with mark_image_gen("绿幕", (1290, 2796)):
            pass
    assert "生图开始 P3 绿幕 1290x2796" in caplog.text
    assert "生图结束 P3 绿幕 1290x2796 耗时=" in caplog.text


def test_mark_image_gen_logs_failure_and_reraises(caplog):
    caplog.set_level(logging.INFO)
    with pytest.raises(RuntimeError, match="boom"):
        with mark_image_gen("背景", (100, 200)):
            raise RuntimeError("boom")
    assert "生图失败 P? 背景 100x200 耗时=" in caplog.text
