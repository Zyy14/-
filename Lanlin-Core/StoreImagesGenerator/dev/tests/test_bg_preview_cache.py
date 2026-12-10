"""背景描述预览缓存测试：守护「每条描述各缓存一张 + 命中即不跑 AI + force 强制重跑」。

约定（仿 test_recompose）：用 tmp_path + monkeypatch config.OUTPUT_DIR，避免污染真实
outputs；用计数器替身 generate_raw/_extract_image，断言 AI 是否被触达。

194 关联修复：preview_bg_prompt 底层生成早已（186 迁移）改走
core.ai_providers.gemini_image.generate_raw（中转站），不再调 config.get_client()——
本文件此前用 get_client 计次判断「AI 是否被触达」，迁移后该计数器永远不增，全部
assert counter["client"] == N 都会挂。改为直接对 generate_raw 计次。

199 清理：config.get_client() 已从 config.py 整体删除；本文件早前保留的
`monkeypatch.setattr(orch.config, "get_client", ...)` 兜底行随之移除（不再需要，
generate_raw 本身已被上面的 _fake_generate_raw 接管）。
"""

from __future__ import annotations

import config
from core import orchestrator as orch


def _patch(tmp_path, monkeypatch, counter):
    """把 OUTPUT_DIR 指向 tmp_path，并用计数器记录 AI（generate_raw）调用次数。"""
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(orch.config, "OUTPUT_DIR", tmp_path, raising=False)

    def _fake_background(_prompt):
        counter["client"] += 1
        return b"\x89PNG_fake_bytes"

    monkeypatch.setattr(orch, "_generate_store_background", _fake_background)


def test_preview_first_run_hits_ai_and_writes_cache(tmp_path, monkeypatch):
    counter = {"client": 0}
    _patch(tmp_path, monkeypatch, counter)

    res = orch.preview_bg_prompt("a warm pink gradient")
    assert res["ok"] is True
    assert res["cached"] is False
    assert counter["client"] == 1
    # 缓存文件已落盘。
    assert (tmp_path / res["rel_path"]).exists()


def test_preview_second_run_uses_cache_no_ai(tmp_path, monkeypatch):
    counter = {"client": 0}
    _patch(tmp_path, monkeypatch, counter)

    # 显式钉住明度/光纹理/图案，保两次调用走同一缓存键（否则随机抽档会各命各的）。
    first = orch.preview_bg_prompt("a warm pink gradient",
                                   bg_lightness="bright", bg_light_texture="none",
                                   bg_pattern="none")
    second = orch.preview_bg_prompt("a warm pink gradient",
                                    bg_lightness="bright", bg_light_texture="none",
                                    bg_pattern="none")

    # 第二次命中缓存：不触达 AI，路径与首次一致。
    assert second["cached"] is True
    assert second["rel_path"] == first["rel_path"]
    assert counter["client"] == 1


def test_preview_force_reruns_ai_same_path(tmp_path, monkeypatch):
    counter = {"client": 0}
    _patch(tmp_path, monkeypatch, counter)

    first = orch.preview_bg_prompt("a warm pink gradient",
                                   bg_lightness="bright", bg_light_texture="none",
                                   bg_pattern="none")
    forced = orch.preview_bg_prompt("a warm pink gradient", force=True,
                                    bg_lightness="bright", bg_light_texture="none",
                                    bg_pattern="none")

    # force=True 强制重跑（再触达一次 AI），但覆盖同一缓存文件。
    assert forced["cached"] is False
    assert forced["rel_path"] == first["rel_path"]
    assert counter["client"] == 2


def test_preview_different_fragment_different_cache(tmp_path, monkeypatch):
    counter = {"client": 0}
    _patch(tmp_path, monkeypatch, counter)

    a = orch.preview_bg_prompt("a warm pink gradient",
                               bg_lightness="bright", bg_light_texture="none",
                               bg_pattern="none")
    b = orch.preview_bg_prompt("a cool blue minimal gradient",
                               bg_lightness="bright", bg_light_texture="none",
                               bg_pattern="none")

    # 不同描述 → 不同缓存键 → 不同文件，互不命中。
    assert a["rel_path"] != b["rel_path"]
    assert counter["client"] == 2


def test_preview_cache_survives_prompt_template_change(tmp_path, monkeypatch):
    """守护回归：缓存键只认 fragment+model+ratio+明度+光纹理+图案，与 prompt 全文解耦。

    模拟「迭代了结构模板措辞」——让 build_background_prompt 第二次返回不同文本。
    同一 fragment（+同一明度/光纹理/图案）仍应命中同一缓存、不再触达 AI（旧实现把整段
    prompt 入键，模板一变就漂移成孤儿、每次重跑，正是本测试要堵死的 bug）。
    """
    counter = {"client": 0}
    _patch(tmp_path, monkeypatch, counter)

    first = orch.preview_bg_prompt("a warm pink gradient",
                                   bg_lightness="bright", bg_light_texture="none",
                                   bg_pattern="none")
    assert first["cached"] is False
    assert counter["client"] == 1

    # 模板变更：同一 fragment 走到不同的 prompt 全文。
    monkeypatch.setattr(
        orch, "build_background_prompt",
        lambda *a, **k: "TOTALLY DIFFERENT TEMPLATE WORDING " + (k.get("bg_fragment") or ""),
    )
    second = orch.preview_bg_prompt("a warm pink gradient",
                                    bg_lightness="bright", bg_light_texture="none",
                                    bg_pattern="none")

    # 仍命中首次缓存：路径一致、AI 调用次数不变。
    assert second["cached"] is True
    assert second["rel_path"] == first["rel_path"]
    assert counter["client"] == 1
