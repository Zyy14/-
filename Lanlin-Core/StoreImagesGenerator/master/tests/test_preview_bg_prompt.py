"""背景预览随机明度+光纹理测试：守护「预览像主流程那样随机抽一档明度+一档光纹理」。

覆盖 plan「让预览所见即主流程所得」的四类行为（mock 掉真实 AI 调用与落盘，只验参数
装配 / 缓存键 / 返回值 / 回退语义）：
  - 不传维度 → 返回值含合法 bg_lightness/bg_light_texture（在 IDS 内），且透传给 build。
  - 显式传合法维度 → 原样使用，且不同档 → 不同缓存 filename。
  - 经 app 层传非法维度 → 回退随机、不抛、返回合法档位。

约定（仿 test_bg_preview_cache）：tmp_path + monkeypatch config.OUTPUT_DIR 隔离落盘；
替身 generate_raw/_extract_image 避免触达真实 AI（199 清理：config.get_client() 已删除，
不再需要额外替身它）。
"""

from __future__ import annotations

import config
from core import orchestrator as orch
from core.prompt_builder import BG_LIGHTNESS_IDS, BG_LIGHT_TEXTURE_IDS, BG_PATTERN_IDS


def _patch(tmp_path, monkeypatch, sink=None):
    """OUTPUT_DIR 指向 tmp_path，替身 client/generate_raw/_extract_image，可选捕获 build 入参。

    194 关联修复：preview_bg_prompt 底层生成早已（186 迁移）改走
    core.ai_providers.gemini_image.generate_raw（中转站），本测试此前只替身了
    _extract_image，未替身 generate_raw，会真的打网络——本次一并替身，回到「零 AI」。
    """
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(orch.config, "OUTPUT_DIR", tmp_path, raising=False)
    monkeypatch.setattr(orch, "_generate_store_background", lambda prompt: b"\x89PNG_fake_bytes")
    if sink is not None:
        real = orch.build_background_prompt

        def _spy(*a, **k):
            sink.append(k)
            return real(*a, **k)

        monkeypatch.setattr(orch, "build_background_prompt", _spy)


def test_no_dimension_picks_random_legal(tmp_path, monkeypatch):
    """不传维度：返回合法档位（在 IDS 内），且原样透传给 build_background_prompt。"""
    sink = []
    _patch(tmp_path, monkeypatch, sink)

    res = orch.preview_bg_prompt("a warm pink gradient")
    assert res["ok"] is True
    assert res["bg_lightness"] in BG_LIGHTNESS_IDS
    assert res["bg_light_texture"] in BG_LIGHT_TEXTURE_IDS
    assert res["bg_pattern"] in BG_PATTERN_IDS
    # 抽定的档位原样透传给 build（而非永远 bright/none 基线）。
    assert sink[-1]["bg_lightness"] == res["bg_lightness"]
    assert sink[-1]["bg_light_texture"] == res["bg_light_texture"]
    assert sink[-1]["bg_pattern"] == res["bg_pattern"]


def test_cache_hit_carries_dimension(tmp_path, monkeypatch):
    """命中缓存也回填 bg_lightness/bg_light_texture，供前端展示。"""
    _patch(tmp_path, monkeypatch)

    first = orch.preview_bg_prompt("a warm pink gradient",
                                   bg_lightness="deep_moody",
                                   bg_light_texture="vertical_veil",
                                   bg_pattern="none")
    second = orch.preview_bg_prompt("a warm pink gradient",
                                    bg_lightness="deep_moody",
                                    bg_light_texture="vertical_veil",
                                    bg_pattern="none")
    assert second["cached"] is True
    assert second["bg_lightness"] == "deep_moody"
    assert second["bg_light_texture"] == "vertical_veil"
    assert second["bg_pattern"] == "none"
    assert second["rel_path"] == first["rel_path"]


def test_explicit_dimension_used_verbatim(tmp_path, monkeypatch):
    """显式传合法维度 → 原样使用并透传。"""
    sink = []
    _patch(tmp_path, monkeypatch, sink)

    res = orch.preview_bg_prompt("a warm pink gradient",
                                 bg_lightness="corner_glow",
                                 bg_light_texture="diagonal_beam",
                                 bg_pattern="star_grid")
    assert res["bg_lightness"] == "corner_glow"
    assert res["bg_light_texture"] == "diagonal_beam"
    assert res["bg_pattern"] == "star_grid"
    assert sink[-1]["bg_lightness"] == "corner_glow"
    assert sink[-1]["bg_light_texture"] == "diagonal_beam"
    assert sink[-1]["bg_pattern"] == "star_grid"


def test_different_dimension_different_filename(tmp_path, monkeypatch):
    """明度/光纹理纳入缓存键：不同档 → 不同 filename（随机档不会被首图永久缓存）。"""
    _patch(tmp_path, monkeypatch)

    a = orch.preview_bg_prompt("a warm pink gradient",
                               bg_lightness="bright", bg_light_texture="none",
                               bg_pattern="none")
    b = orch.preview_bg_prompt("a warm pink gradient",
                               bg_lightness="deep_moody", bg_light_texture="none",
                               bg_pattern="none")
    c = orch.preview_bg_prompt("a warm pink gradient",
                               bg_lightness="bright", bg_light_texture="radial_sunburst",
                               bg_pattern="none")
    # 图案维度也纳入缓存键：仅图案不同 → 不同 filename。
    d = orch.preview_bg_prompt("a warm pink gradient",
                               bg_lightness="bright", bg_light_texture="none",
                               bg_pattern="star_grid")
    # 四种不同的（明度,光纹理,图案）组合 → 四个不同缓存文件。
    assert len({a["rel_path"], b["rel_path"], c["rel_path"], d["rel_path"]}) == 4


def test_app_layer_illegal_value_falls_back(tmp_path, monkeypatch):
    """经 app 层传非法维度 → 后端回退随机、不抛，返回合法档位。"""
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)

    import app as appmod
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path, raising=False)
    monkeypatch.setattr(orch.config, "OUTPUT_DIR", tmp_path, raising=False)
    monkeypatch.setattr(orch, "_generate_store_background", lambda prompt: b"\x89PNG_fake_bytes")

    c = appmod.app.test_client()
    resp = c.post("/api/bg_prompts/preview", json={
        "fragment": "a warm pink gradient",
        "bg_lightness": "__nope__",
        "bg_light_texture": "__nope__",
        "bg_pattern": "__nope__",
    })
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["ok"] is True
    # 非法值被回退成随机 → 仍是合法档位。
    assert body["bg_lightness"] in BG_LIGHTNESS_IDS
    assert body["bg_light_texture"] in BG_LIGHT_TEXTURE_IDS
    assert body["bg_pattern"] in BG_PATTERN_IDS
