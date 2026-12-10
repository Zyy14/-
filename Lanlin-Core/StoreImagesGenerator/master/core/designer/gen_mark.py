"""设计台生图打点。一次出图写开始和结束，卡住时也能从日志看出停在哪一步。"""
from __future__ import annotations

import logging
import time
from contextlib import contextmanager
from contextvars import ContextVar, copy_context

logger = logging.getLogger(__name__)

_page_index: ContextVar[int | None] = ContextVar("designer_page_index", default=None)


def _page_label() -> str:
    index = _page_index.get()
    if index is None:
        return "P?"
    return f"P{index + 1}"


def _size_label(size: tuple[int, int] | None) -> str:
    if not size:
        return "-"
    return f"{size[0]}x{size[1]}"


def open_designer_page(index: int):
    """记下当前页，供这一页里的生图日志使用。返回的 token 交给 close。"""
    return _page_index.set(index)


def close_designer_page(token) -> None:
    _page_index.reset(token)


def submit_keeping_page(pool, fn, *args):
    """线程池里的生图仍能读到当前页号。"""
    return pool.submit(copy_context().run, fn, *args)


@contextmanager
def bind_designer_page(index: int):
    """把当前页号放进上下文，生图日志写成界面上的 P1、P2。"""
    token = open_designer_page(index)
    try:
        yield
    finally:
        close_designer_page(token)


@contextmanager
def mark_image_gen(kind: str, size: tuple[int, int] | None = None):
    """包住一次生图。开始立刻落日志，结束或失败再写耗时。"""
    page = _page_label()
    pixels = _size_label(size)
    logger.info("[designer] 生图开始 %s %s %s", page, kind, pixels)
    started = time.perf_counter()
    try:
        yield
    except Exception:
        elapsed = time.perf_counter() - started
        logger.info("[designer] 生图失败 %s %s %s 耗时=%.1fs", page, kind, pixels, elapsed)
        raise
    elapsed = time.perf_counter() - started
    logger.info("[designer] 生图结束 %s %s %s 耗时=%.1fs", page, kind, pixels, elapsed)
