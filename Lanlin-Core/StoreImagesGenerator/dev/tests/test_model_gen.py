# tests/test_model_gen.py
"""模特工坊纯逻辑单测：prompt 装配 / 尺寸映射 / 结果文件名解析排序。"""
from __future__ import annotations

from pathlib import Path

import pytest

from core.model_gen import build_model_prompt


def test_build_prompt_appends_theme():
    out = build_model_prompt("at the beach in a white dress, sunset light")
    assert "CHROMA-KEY GREEN" in out
    assert "facial features" in out
    assert out.endswith("at the beach in a white dress, sunset light")


def test_build_prompt_empty_theme_is_base_only():
    base_only = build_model_prompt("")
    assert "CHROMA-KEY GREEN" in base_only
    assert not base_only.endswith(" ")
    # 空白主题等价于空主题
    assert build_model_prompt("   ") == base_only


from PIL import Image

from core.model_gen import pick_size_for_ref


def _make_img(tmp_path, name, w, h):
    p = tmp_path / name
    Image.new("RGB", (w, h), (180, 140, 140)).save(p)
    return str(p)


def test_pick_size_square(tmp_path):
    assert pick_size_for_ref(_make_img(tmp_path, "sq.png", 800, 800)) == "1024x1024"


def test_pick_size_portrait(tmp_path):
    assert pick_size_for_ref(_make_img(tmp_path, "por.png", 800, 1600)) == "1024x1536"


def test_pick_size_landscape(tmp_path):
    assert pick_size_for_ref(_make_img(tmp_path, "land.png", 1600, 800)) == "1536x1024"


def test_pick_size_unreadable_falls_back(tmp_path):
    bad = tmp_path / "nope.png"
    bad.write_text("not an image", encoding="utf-8")
    assert pick_size_for_ref(str(bad)) == "1024x1024"


import io as _io
import core.model_gen as mg


def _png_bytes(color, mode="RGBA", size=(32, 32)):
    buf = _io.BytesIO()
    Image.new(mode, size, color).save(buf, format="PNG")
    return buf.getvalue()


def test_generate_for_ref_saves_three(tmp_path, monkeypatch):
    ref = tmp_path / "ref.png"
    Image.new("RGB", (64, 64), (200, 150, 150)).save(ref)
    out_dir = tmp_path / "out"
    out_dir.mkdir()

    # 透明产出：中间实心、四周透明 → _has_meaningful_alpha True → 直存
    trans = _png_bytes((0, 0, 0, 0))
    img = Image.open(_io.BytesIO(trans)).convert("RGBA")
    for y in range(10, 22):
        for x in range(10, 22):
            img.putpixel((x, y), (200, 120, 120, 255))
    b = _io.BytesIO(); img.save(b, format="PNG"); trans = b.getvalue()

    monkeypatch.setattr(mg, "_openai_generate_model_variants",
                        lambda *a, **k: [trans, trans, trans])

    res = mg.generate_for_ref(str(ref), "beach", str(out_dir), "pid123", 1,
                              "20260622_000000000000", backend_id="chatgpt_image")
    assert len(res) == 3
    assert all(r["ok"] for r in res)
    assert [r["variant"] for r in res] == [1, 2, 3]
    for r in res:
        assert (out_dir / Path(r["rel_path"]).name).exists()


def test_generate_for_ref_empty_is_failure(tmp_path, monkeypatch):
    ref = tmp_path / "ref.png"
    Image.new("RGB", (16, 16), (1, 1, 1)).save(ref)
    out_dir = tmp_path / "out"; out_dir.mkdir()
    monkeypatch.setattr(mg, "_openai_generate_model_variants", lambda *a, **k: [])
    res = mg.generate_for_ref(str(ref), "x", str(out_dir), "pid", 1,
                              "20260622_000000000000", backend_id="chatgpt_image")
    assert len(res) == 1
    assert res[0]["ok"] is False
    assert res[0]["error"]


def test_generate_for_ref_white_bg_triggers_bfs(tmp_path, monkeypatch):
    ref = tmp_path / "ref.png"
    Image.new("RGB", (16, 16), (1, 1, 1)).save(ref)
    out_dir = tmp_path / "out"; out_dir.mkdir()
    # 本例验证 BFS 去白底路径，显式钉住 bfs 后端（避免 .env 配 rembg 时走软边抠图）
    monkeypatch.setattr(_config, "MATTING_BACKEND", "bfs")
    # 纯白不透明 → _has_meaningful_alpha False → 走 BFS → 边缘变透明
    white = _png_bytes((255, 255, 255, 255), size=(32, 32))
    monkeypatch.setattr(mg, "_openai_generate_model_variants", lambda *a, **k: [white])
    res = mg.generate_for_ref(str(ref), "x", str(out_dir), "pid", 2,
                              "20260622_000000000000", backend_id="chatgpt_image")
    assert res[0]["ok"] is True
    saved = Image.open(out_dir / Path(res[0]["rel_path"]).name).convert("RGBA")
    # 角落像素应被 BFS 去白成透明
    assert saved.getpixel((0, 0))[3] == 0


import config as _config


def test_generate_for_ref_default_backend_is_chatgpt_image(tmp_path, monkeypatch):
    """不传 backend_id 时走 chatgpt_image（默认），不碰 gemini 路径。"""
    monkeypatch.setattr(_config, "MATTING_BACKEND", "bfs")
    ref = tmp_path / "ref.png"
    Image.new("RGB", (16, 16), (1, 1, 1)).save(ref)
    out_dir = tmp_path / "out"; out_dir.mkdir()
    white = _png_bytes((255, 255, 255, 255), size=(32, 32))

    seen = {"gemini": 0, "openai": 0}
    monkeypatch.setattr(mg, "_gemini_generate_model_variants",
                        lambda *a, **k: (seen.__setitem__("gemini", seen["gemini"] + 1), [])[1])
    monkeypatch.setattr(mg, "_openai_generate_model_variants",
                        lambda *a, **k: (seen.__setitem__("openai", seen["openai"] + 1), [white])[1])

    res = mg.generate_for_ref(str(ref), "x", str(out_dir), "pid", 1, "20260622_000000000000")
    assert res[0]["ok"] is True
    assert seen == {"gemini": 0, "openai": 1}


def test_generate_for_ref_chatgpt_backend_uses_openai(tmp_path, monkeypatch):
    """backend_id=chatgpt_image 时走 openai，不碰 gemini 路径。"""
    monkeypatch.setattr(_config, "MATTING_BACKEND", "bfs")
    ref = tmp_path / "ref.png"
    Image.new("RGB", (16, 16), (1, 1, 1)).save(ref)
    out_dir = tmp_path / "out"; out_dir.mkdir()
    white = _png_bytes((255, 255, 255, 255), size=(32, 32))

    seen = {"gemini": 0, "openai": 0}
    monkeypatch.setattr(mg, "_gemini_generate_model_variants",
                        lambda *a, **k: (seen.__setitem__("gemini", seen["gemini"] + 1), [])[1])
    monkeypatch.setattr(mg, "_openai_generate_model_variants",
                        lambda *a, **k: (seen.__setitem__("openai", seen["openai"] + 1), [white])[1])

    res = mg.generate_for_ref(str(ref), "x", str(out_dir), "pid", 1,
                              "20260622_000000000000", backend_id="chatgpt_image")
    assert res[0]["ok"] is True
    assert seen == {"gemini": 0, "openai": 1}


def test_size_to_wh_mapping():
    assert mg._size_to_wh("1024x1024") == (1024, 1024)
    assert mg._size_to_wh("1024x1536") == (1024, 1536)
    assert mg._size_to_wh("1536x1024") == (1536, 1024)
    assert mg._size_to_wh("weird") == (1024, 1024)


def test_gemini_variants_missing_ref_returns_empty(tmp_path):
    """参考图不存在时安全返回 []，并写明原因。

    189 迁移：旧版 `GCP_PROJECT_ID` 前置检查（官方 Vertex 专属）已随统一入口一起
    移除，改用「参考图缺失」这一仍然存在的校验路径覆盖同一「安全返回 []」契约。
    """
    errs: list[str] = []
    out = mg._gemini_generate_model_variants(
        str(tmp_path / "missing.png"), "p", "1024x1024", n=3, errors_out=errs
    )
    assert out == []
    assert errs and "参考图" in errs[0]


import threading as _threading


def _reset_gen_pool(monkeypatch, workers):
    """钉住并发上限并清掉已建的全局池，让 _gen_pool() 按新上限重建。"""
    monkeypatch.setattr(_config, "MODEL_GEN_CONCURRENCY", workers)
    monkeypatch.setattr(mg, "_GEN_POOL", None)


def test_gemini_variants_run_concurrently(monkeypatch, tmp_path):
    """3 张变体经全局池并发：用 Barrier(3) 证明三路同时在飞（串行会触发屏障超时）。

    189 迁移：底层改走 generate_image_with_fallback（单张一次调用），直接在桩函数里
    挂屏障即可证明并发，不再需要 _FakeClient/_extract_image 那套官方 Vertex 客户端
    模拟。
    """
    ref = tmp_path / "ref.png"
    Image.new("RGB", (16, 16), (1, 1, 1)).save(ref)
    _reset_gen_pool(monkeypatch, 3)

    png = _png_bytes((10, 20, 30, 255))
    barrier = _threading.Barrier(3)

    prefers = []

    def fake_generate(prompt, target_wh, *, ref_images=None, ref_bg=None,
                       n=1, temperature=None, prefer="gemini"):
        prefers.append(prefer)
        barrier.wait(timeout=5)  # 串行执行会在此超时 → BrokenBarrierError
        return [png]

    monkeypatch.setattr(mg, "generate_image_with_fallback", fake_generate)

    out = mg._gemini_generate_model_variants(str(ref), "p", "1024x1024", n=3)
    assert len(out) == 3
    assert all(b == png for b in out)
    assert prefers == ["openai", "openai", "openai"]


def test_gemini_variants_aggregate_failures(monkeypatch, tmp_path):
    """全 3 张都拿不到图时返回 []，errors_out 落最后一次失败原因。

    189 迁移：失败信号改由 generate_image_with_fallback 抛 AIGenerationError 表达
    （原 _diagnose_no_image 分支属官方 Vertex 客户端内部诊断，已随迁移移除）。
    """
    from core.ai_providers.errors import AIGenerationError

    ref = tmp_path / "ref.png"
    Image.new("RGB", (16, 16), (1, 1, 1)).save(ref)
    _reset_gen_pool(monkeypatch, 3)

    def fake_generate(*a, **k):
        raise AIGenerationError("EMPTY_RESPONSE")

    monkeypatch.setattr(mg, "generate_image_with_fallback", fake_generate)

    errs: list[str] = []
    out = mg._gemini_generate_model_variants(str(ref), "p", "1024x1024", n=3, errors_out=errs)
    assert out == []
    assert errs == ["EMPTY_RESPONSE"]


def test_flatten_rembg_matting_backend(monkeypatch):
    """MATTING_BACKEND=rembg 时白底图走 core.matting.cutout，而非 BFS。"""
    monkeypatch.setattr(_config, "MATTING_BACKEND", "rembg")
    white = _png_bytes((255, 255, 255, 255), size=(24, 24))

    called = {"n": 0}
    sentinel = Image.new("RGBA", (24, 24), (5, 6, 7, 128))

    def fake_cutout(img, top_frac=None):
        called["n"] += 1
        return sentinel

    import core.matting as matting
    monkeypatch.setattr(matting, "cutout", fake_cutout)
    # BFS 不应被调用
    monkeypatch.setattr(mg, "_remove_white_background",
                        lambda *a, **k: pytest.fail("不应回退 BFS"))

    out = mg._flatten_to_transparent(white)
    assert called["n"] == 1
    assert out is sentinel


def test_flatten_rembg_failure_falls_back_to_bfs(monkeypatch):
    """rembg 抠图抛异常（未装/下载失败/推理错）时回退 BFS，不影响出图。"""
    monkeypatch.setattr(_config, "MATTING_BACKEND", "rembg")
    white = _png_bytes((255, 255, 255, 255), size=(32, 32))

    import core.matting as matting

    def boom(img):
        raise RuntimeError("rembg 未安装")

    monkeypatch.setattr(matting, "cutout", boom)

    out = mg._flatten_to_transparent(white)
    # 回退 BFS：角落白像素被去成透明
    assert out.getpixel((0, 0))[3] == 0


def test_flatten_bfs_backend_skips_rembg(monkeypatch):
    """默认 bfs 后端不触碰 rembg（不 import、不调用 cutout）。"""
    monkeypatch.setattr(_config, "MATTING_BACKEND", "bfs")
    white = _png_bytes((255, 255, 255, 255), size=(32, 32))

    import core.matting as matting
    monkeypatch.setattr(matting, "cutout",
                        lambda *a, **k: pytest.fail("bfs 后端不应调用 rembg"))

    out = mg._flatten_to_transparent(white)
    assert out.getpixel((0, 0))[3] == 0



from core.model_gen import RESULT_FNAME_RE, sort_gallery_items


def test_result_fname_regex():
    m = RESULT_FNAME_RE.match("pid123_r2_v3_20260622_153012123456.png")
    assert m
    assert m.group("pid") == "pid123"
    assert m.group("ref") == "2"
    assert m.group("variant") == "3"
    assert m.group("stamp") == "20260622_153012123456"


def test_sort_gallery_groups_by_batch_then_ref_variant():
    items = [
        {"ref": 2, "variant": 1, "batch": "20260622_000000000001"},
        {"ref": 1, "variant": 2, "batch": "20260622_000000000002"},
        {"ref": 1, "variant": 1, "batch": "20260622_000000000002"},
    ]
    out = sort_gallery_items(items)
    # 新批次(...002)在前，组内 (ref,variant) 升序
    assert out[0] == {"ref": 1, "variant": 1, "batch": "20260622_000000000002"}
    assert out[1] == {"ref": 1, "variant": 2, "batch": "20260622_000000000002"}
    assert out[2]["batch"] == "20260622_000000000001"


from core.model_gen import get_base_prompt, set_base_prompt


def test_base_prompt_roundtrip(tmp_path, monkeypatch):
    """set_base_prompt 写回 JSON、清缓存，get_base_prompt 立即读到新值。"""
    p = tmp_path / "prompt.json"
    p.write_text('{"base": "OLD BASE"}', encoding="utf-8")
    monkeypatch.setattr(mg, "_PROMPT_PATH", p)
    mg._load_base_prompt.cache_clear()

    assert get_base_prompt() == "OLD BASE"
    saved = set_base_prompt("  NEW BASE PROMPT  ")
    assert saved == "NEW BASE PROMPT"
    assert get_base_prompt() == "NEW BASE PROMPT"
    # 真落盘
    import json as _json
    assert _json.loads(p.read_text(encoding="utf-8"))["base"] == "NEW BASE PROMPT"
    mg._load_base_prompt.cache_clear()


def test_set_base_prompt_rejects_empty(tmp_path, monkeypatch):
    p = tmp_path / "prompt.json"
    p.write_text('{"base": "KEEP"}', encoding="utf-8")
    monkeypatch.setattr(mg, "_PROMPT_PATH", p)
    mg._load_base_prompt.cache_clear()
    with pytest.raises(ValueError):
        set_base_prompt("   ")
    mg._load_base_prompt.cache_clear()
