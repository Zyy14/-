"""recompose 链路测试：先验证生成时持久化，再验证纯 PIL 重合成（Task 3）。"""

from __future__ import annotations

import io
from unittest import mock

import pytest
from PIL import Image

import config
from core import orchestrator as orch
from core import layers_store as ls


def _png_bytes(color=(40, 60, 90), size=(1080, 1920)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def _setup_outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(orch.config, "OUTPUT_DIR", tmp_path, raising=False)
    # generate_single 顶部会 config.get_client()；本地背景路径不真正用它，
    # 但构造时仍需一个可用对象，给个 MagicMock 兜底。
    monkeypatch.setattr(orch.config, "get_client", lambda: mock.MagicMock())


def test_generate_persists_layers_and_meta(tmp_path, monkeypatch):
    _setup_outputs(tmp_path, monkeypatch)

    # 截图层源文件（真实 PNG）。
    shot = tmp_path / "shot.png"
    shot.write_bytes(_png_bytes((200, 210, 220), (1179, 2556)))

    # 背景走「本地上传」最短路径：background_source=upload + page.background 命中
    # → data = 该文件字节，跳过 AI。
    bg = tmp_path / "bg.png"
    bg.write_bytes(_png_bytes((30, 30, 40)))

    monkeypatch.setattr(orch, "_get_ai_theme", lambda *a, **k: None)

    product = {"id": "acme", "name": "Acme", "type": "App", "pages": [
        {"index": 1, "title": "Hello World", "screenshot": str(shot),
         "background": str(bg)},
    ]}
    page = product["pages"][0]

    res = orch.generate_single(
        product, page, variant=0,
        background_source="upload",
        batch_stamp="20260615_000000000000",
        overrides={"corner_model": "off"},  # 不贴模特，最短路径
    )
    assert res["ok"] is True
    stem = ls._stem(res["rel_path"])
    assert ls.has_layers("acme", stem) is True
    meta = ls.load_meta("acme", stem)
    assert meta["title"] == "Hello World"
    assert meta["has_bg"] is True
    assert meta["has_app"] is True


def _generate_one(tmp_path, monkeypatch):
    """跑通一次本地背景最短路径生成，返回 res（含 rel_path）。"""
    _setup_outputs(tmp_path, monkeypatch)
    shot = tmp_path / "shot.png"
    shot.write_bytes(_png_bytes((200, 210, 220), (1179, 2556)))
    bg = tmp_path / "bg.png"
    bg.write_bytes(_png_bytes((30, 30, 40)))
    monkeypatch.setattr(orch, "_get_ai_theme", lambda *a, **k: None)
    product = {"id": "acme", "name": "Acme App", "type": "App", "pages": [
        {"index": 1, "title": "Hello World", "screenshot": str(shot),
         "background": str(bg)},
    ]}
    return orch.generate_single(
        product, product["pages"][0], variant=0,
        background_source="upload", batch_stamp="20260615_000000000000",
        overrides={"corner_model": "off"},
    )


def test_recompose_is_pure_pil_no_ai(tmp_path, monkeypatch):
    res = _generate_one(tmp_path, monkeypatch)
    assert res["ok"] is True
    rel = res["rel_path"]
    out_file = tmp_path / rel
    mtime_before = out_file.stat().st_mtime_ns

    # 关键断言：recompose 期间任何 AI client 调用都视为失败。
    def _boom(*a, **k):
        raise AssertionError("recompose 不得触达 AI client")
    monkeypatch.setattr(orch.config, "get_client", _boom)

    out = orch.recompose_single(rel, "acme", {"text_style_id": "plain_white", "subtitle": "off"})
    assert out["ok"] is True
    # 原位替换：路径不变、文件被重写。
    assert out_file.exists()
    assert out_file.stat().st_mtime_ns != mtime_before
    # meta 快照已更新为新文字样式。
    meta = ls.load_meta("acme", ls._stem(rel))
    assert meta["text_style_id"] == "plain_white"
    assert meta["show_subtitle"] is False


def test_generate_persists_bg_prompt_id(tmp_path, monkeypatch):
    """generate_single 落盘的 meta 应含 bg_prompt_id（背景 prompt 池新增）。"""
    _setup_outputs(tmp_path, monkeypatch)
    shot = tmp_path / "shot.png"
    shot.write_bytes(_png_bytes((200, 210, 220), (1179, 2556)))
    bg = tmp_path / "bg.png"
    bg.write_bytes(_png_bytes((30, 30, 40)))
    monkeypatch.setattr(orch, "_get_ai_theme", lambda *a, **k: None)
    product = {"id": "acme", "name": "Acme App", "type": "App", "pages": [
        {"index": 1, "title": "Hello World", "screenshot": str(shot),
         "background": str(bg)},
    ]}
    res = orch.generate_single(
        product, product["pages"][0], variant=0,
        background_source="upload", batch_stamp="20260616_000000000000",
        overrides={"corner_model": "off"}, bg_prompt_id="warm_pink",
    )
    assert res["ok"] is True
    meta = ls.load_meta("acme", ls._stem(res["rel_path"]))
    assert meta["bg_prompt_id"] == "warm_pink"


def test_recompose_legacy_meta_without_bg_prompt_id(tmp_path, monkeypatch):
    """老快照缺 bg_prompt_id → recompose 不报错，回填后 meta 带上该键（None）。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)

    # 模拟老快照：删掉 bg_prompt_id 键再写回。
    meta = ls.load_meta("acme", stem)
    meta.pop("bg_prompt_id", None)
    ls.save_meta("acme", stem, meta)

    def _boom(*a, **k):
        raise AssertionError("recompose 不得触达 AI client")
    monkeypatch.setattr(orch.config, "get_client", _boom)

    out = orch.recompose_single(rel, "acme", {"text_style_id": "plain_white"})
    assert out["ok"] is True
    # 回填后 meta 含 bg_prompt_id 键（回落 None，前端下拉退默认）。
    after = ls.load_meta("acme", stem)
    assert "bg_prompt_id" in after
    assert after["bg_prompt_id"] is None


def test_recompose_missing_layers_returns_error(tmp_path, monkeypatch):
    _setup_outputs(tmp_path, monkeypatch)
    out = orch.recompose_single("ghost/ghost_p1_v1_x.png", "ghost", {})
    assert out["ok"] is False
    assert out["error"] == "NO_LAYERS"


def _corner_rgb(path) -> tuple[int, int, int]:
    """取左上角像素色——该处只有底图、不被截图/文字覆盖，用于判断底图来源。"""
    with Image.open(path) as im:
        return im.convert("RGB").getpixel((2, 2))


def test_recompose_background_source_upload_uses_user_layer(tmp_path, monkeypatch):
    """background_source=upload 且覆盖层存在 → 用 __bg_user.png 当底图。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    out_file = tmp_path / rel

    # 写一个鲜明红色的用户上传覆盖层。
    red = (220, 30, 30)
    ls.save_layer_bytes(ls.bg_user_path("acme", stem),
                        _png_bytes(red, (1179, 2556)))

    def _boom(*a, **k):
        raise AssertionError("recompose 不得触达 AI client")
    monkeypatch.setattr(orch.config, "get_client", _boom)

    out = orch.recompose_single(rel, "acme",
                                {"background_source": "upload", "show_model": "off"})
    assert out["ok"] is True
    r, g, b = _corner_rgb(out_file)
    assert r > 150 and g < 100 and b < 100  # 红底 → 用了用户覆盖层
    # meta 写回 background_source=upload，供下次初值。
    assert ls.load_meta("acme", stem)["background_source"] == "upload"


def test_recompose_upload_missing_falls_back_to_ai(tmp_path, monkeypatch):
    """background_source=upload 但无覆盖层 → 回退 AI 底图，不报错。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    assert ls.has_user_bg("acme", stem) is False

    def _boom(*a, **k):
        raise AssertionError("recompose 不得触达 AI client")
    monkeypatch.setattr(orch.config, "get_client", _boom)

    out = orch.recompose_single(rel, "acme",
                                {"background_source": "upload", "show_model": "off"})
    assert out["ok"] is True
    # 回退后 meta 写回 background_source=ai。
    assert ls.load_meta("acme", stem)["background_source"] == "ai"


def test_recompose_show_model_toggle_persists(tmp_path, monkeypatch):
    """show_model 三态写回 meta，关掉时图层保留可切回。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)

    # 造一个模特图层，模拟「有模特可显隐」。
    ls.save_layer_bytes(ls.model_path("acme", stem), _png_bytes((10, 200, 10)))

    def _boom(*a, **k):
        raise AssertionError("recompose 不得触达 AI client")
    monkeypatch.setattr(orch.config, "get_client", _boom)

    # 关模特。
    out = orch.recompose_single(rel, "acme", {"show_model": "off"})
    assert out["ok"] is True
    assert ls.load_meta("acme", stem)["show_model"] is False
    # 图层始终保留。
    assert ls.model_path("acme", stem).exists()

    # 再切回显示。
    out = orch.recompose_single(rel, "acme", {"show_model": "on"})
    assert out["ok"] is True
    assert ls.load_meta("acme", stem)["show_model"] is True


def test_list_outputs_carries_recompose_meta(tmp_path, monkeypatch):
    """_list_outputs 应给每张图带上 recompose_meta（有图层快照时回填，否则空 dict）。"""
    import app as appmod

    pid = "metap"
    rel = f"{pid}/{pid}_p1_v1_20260615_000000000000.png"
    (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (10, 10)).save(tmp_path / rel)

    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)
    # 用核心层按 (pid, stem) 写快照，canonical 键。
    stem = ls._stem(rel)
    ls.save_meta(pid, stem, {
        "layout_id": "centered_top", "text_style_id": "bold_outline",
        "model_spec_id": "right_small", "show_subtitle": False,
    })

    items = appmod._list_outputs(pid)
    target = next(it for it in items if it["rel_path"] == rel)
    assert target["recompose_meta"]["layout_id"] == "centered_top"
    assert target["recompose_meta"]["show_subtitle"] is False


def test_list_outputs_recompose_meta_empty_when_no_layers(tmp_path, monkeypatch):
    """无图层快照的旧图：recompose_meta 为空 dict，前端回退全局下拉值。"""
    import app as appmod

    pid = "legacy"
    rel = f"{pid}/{pid}_p1_v1_20260615_000000000000.png"
    (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (10, 10)).save(tmp_path / rel)
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)

    items = appmod._list_outputs(pid)
    target = next(it for it in items if it["rel_path"] == rel)
    assert target["recompose_meta"] == {}


def test_api_delete_clears_layers(tmp_path, monkeypatch):
    """删图走 /api/delete 时，应联动清理该图的持久化图层 + meta。"""
    import app as appmod

    pid = "delp"
    rel = f"{pid}/{pid}_p1_v1_20260615_000000000000.png"
    (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (10, 10)).save(tmp_path / rel)
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)

    stem = ls._stem(rel)
    ls.save_layer_bytes(ls.bg_path(pid, stem), b"BG")
    ls.save_layer_bytes(ls.app_path(pid, stem), b"APP")
    ls.save_meta(pid, stem, {"layout_id": "centered_top"})
    assert ls.has_layers(pid, stem) is True

    c = appmod.app.test_client()
    r = c.post("/api/delete", json={"rel_path": rel})
    assert r.status_code == 200
    # 产出图删除 + 图层联动清理。
    assert not (tmp_path / rel).exists()
    assert ls.has_layers(pid, stem) is False
    assert ls.read_meta(rel) == {}


def test_api_recompose_bg_saves_user_layer(tmp_path, monkeypatch):
    """/api/recompose/bg 只落盘覆盖层 __bg_user.png，不重画。"""
    import io as _io
    import app as appmod

    pid = "bgp"
    rel = f"{pid}/{pid}_p1_v1_20260615_000000000000.png"
    (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (10, 10)).save(tmp_path / rel)
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)

    stem = ls._stem(rel)
    assert ls.has_user_bg(pid, stem) is False

    c = appmod.app.test_client()
    r = c.post("/api/recompose/bg", data={
        "product_id": pid,
        "rel_path": rel,
        "bg": (_io.BytesIO(_png_bytes((9, 9, 9))), "mybg.png"),
    }, content_type="multipart/form-data")
    assert r.status_code == 200
    assert r.get_json()["ok"] is True
    assert ls.has_user_bg(pid, stem) is True


def test_api_recompose_bg_rejects_bad_ext(tmp_path, monkeypatch):
    """不支持的扩展名应被拒。"""
    import io as _io
    import app as appmod

    pid = "bgp2"
    rel = f"{pid}/{pid}_p1_v1_20260615_000000000000.png"
    (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (10, 10)).save(tmp_path / rel)
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)

    c = appmod.app.test_client()
    r = c.post("/api/recompose/bg", data={
        "product_id": pid,
        "rel_path": rel,
        "bg": (_io.BytesIO(b"x"), "evil.gif"),
    }, content_type="multipart/form-data")
    assert r.status_code == 400


def test_api_recompose_bg_blocks_path_traversal(tmp_path, monkeypatch):
    """rel_path 不属于该产品 → 403。"""
    import io as _io
    import app as appmod

    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)

    c = appmod.app.test_client()
    r = c.post("/api/recompose/bg", data={
        "product_id": "bgp3",
        "rel_path": "other/other_p1_v1_x.png",
        "bg": (_io.BytesIO(b"x"), "a.png"),
    }, content_type="multipart/form-data")
    assert r.status_code == 403


# ---------- 模特自由定位框（前端拖拽/缩放）----------

def test_recompose_model_box_persists_to_meta(tmp_path, monkeypatch):
    """带 model_box 重画 → 写回 meta；下次缺省回落该 box。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    # 造模特图层，使 show_model 有效。
    ls.save_layer_bytes(ls.model_path("acme", stem), _png_bytes((10, 200, 10)))

    def _boom(*a, **k):
        raise AssertionError("recompose 不得触达 AI client")
    monkeypatch.setattr(orch.config, "get_client", _boom)

    box = {"x_frac": 0.15, "y_frac": 0.5, "w_frac": 0.3}
    out = orch.recompose_single(rel, "acme", {"show_model": "on", "model_box": box})
    assert out["ok"] is True
    meta = ls.load_meta("acme", stem)
    assert meta["model_box"]["x_frac"] == 0.15
    assert meta["model_box"]["w_frac"] == 0.3

    # 不带 box 再重画 → 回落 meta.model_box（仍保留）。
    out = orch.recompose_single(rel, "acme", {"text_style_id": "plain_white"})
    assert out["ok"] is True
    assert ls.load_meta("acme", stem)["model_box"]["x_frac"] == 0.15


def test_recompose_legacy_meta_without_model_box(tmp_path, monkeypatch):
    """老快照无 model_box → 不报错，model_spec 走预设，回填 model_box=None。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    meta = ls.load_meta("acme", stem)
    meta.pop("model_box", None)
    ls.save_meta("acme", stem, meta)

    def _boom(*a, **k):
        raise AssertionError("recompose 不得触达 AI client")
    monkeypatch.setattr(orch.config, "get_client", _boom)

    out = orch.recompose_single(rel, "acme", {"text_style_id": "plain_white"})
    assert out["ok"] is True
    after = ls.load_meta("acme", stem)
    assert "model_box" in after
    assert after["model_box"] is None


def test_recompose_rejects_invalid_model_box(tmp_path, monkeypatch):
    """model_box 缺字段/非法值 → 丢弃，回落预设，不报错。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)

    def _boom(*a, **k):
        raise AssertionError("recompose 不得触达 AI client")
    monkeypatch.setattr(orch.config, "get_client", _boom)

    out = orch.recompose_single(rel, "acme",
                                {"model_box": {"x_frac": 0.1}})  # 缺 y/w
    assert out["ok"] is True
    assert ls.load_meta("acme", stem)["model_box"] is None


def test_recompose_picking_preset_clears_free_box(tmp_path, monkeypatch):
    """拖拽设过 model_box 后，显式选 model_spec_id 预设 → 清掉自由定位框。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    ls.save_layer_bytes(ls.model_path("acme", stem), _png_bytes((10, 200, 10)))

    def _boom(*a, **k):
        raise AssertionError("recompose 不得触达 AI client")
    monkeypatch.setattr(orch.config, "get_client", _boom)

    box = {"x_frac": 0.15, "y_frac": 0.5, "w_frac": 0.3}
    orch.recompose_single(rel, "acme", {"show_model": "on", "model_box": box})
    assert ls.load_meta("acme", stem)["model_box"] is not None

    # 显式选预设 → 框被清掉，回落预设。
    out = orch.recompose_single(rel, "acme", {"model_spec_id": "left_large"})
    assert out["ok"] is True
    assert ls.load_meta("acme", stem)["model_box"] is None


def test_api_recompose_model_box_no_model_layer(tmp_path, monkeypatch):
    """无模特图层 → has_model=false。"""
    import app as appmod
    pid = "mbp"
    rel = f"{pid}/{pid}_p1_v1_20260615_000000000000.png"
    (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (10, 10)).save(tmp_path / rel)
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)

    c = appmod.app.test_client()
    r = c.get(f"/api/recompose/model_box?product_id={pid}&rel_path={rel}")
    assert r.status_code == 200
    body = r.get_json()
    assert body["ok"] is True
    assert body["has_model"] is False


def test_api_recompose_model_box_returns_box(tmp_path, monkeypatch):
    """有模特图层 + 背景层 → 返回 box 比例与 model_rel。"""
    import app as appmod
    pid = "mbp2"
    rel = f"{pid}/{pid}_p1_v1_20260615_000000000000.png"
    (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (10, 10)).save(tmp_path / rel)
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)

    stem = ls._stem(rel)
    ls.save_layer_bytes(ls.bg_path(pid, stem), _png_bytes((20, 20, 20), (1000, 2000)))
    ls.save_layer_bytes(ls.model_path(pid, stem), _png_bytes((50, 120, 50), (200, 400)))
    ls.save_meta(pid, stem, {"model_spec_id": "right_large"})

    c = appmod.app.test_client()
    r = c.get(f"/api/recompose/model_box?product_id={pid}&rel_path={rel}")
    assert r.status_code == 200
    body = r.get_json()
    assert body["has_model"] is True
    assert {"x_frac", "y_frac", "w_frac"} <= set(body["box"].keys())
    assert body["box"]["model_ar"] > 0  # 裁剪后人物宽高比，供编辑器定框高
    assert body["model_rel"].endswith(".png")
    # 画布尺寸下传：编辑器据此把舞台锁到归一化画布宽高比 + 背景 cover 裁切，
    # 使框选所见即 recompose 所得（修复旧图宽高比≠当前画布导致的模特大小漂移）。
    import config as _cfg
    assert body["canvas_w"] == _cfg.CANVAS_WIDTH
    assert body["canvas_h"] == _cfg.CANVAS_HEIGHT


# ---------- 行级背景套用（4 张共享）----------

def _make_row(tmp_path, pid, batch, variant, n_pages=4):
    """造一行 n_pages 张产出 + 完整图层（供 bg_set 重画）。"""
    rels = []
    for p in range(1, n_pages + 1):
        rel = f"{pid}/{pid}_p{p}_v{variant}_{batch}.png"
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (100, 200), (30, 30, 30)).save(tmp_path / rel)
        stem = ls._stem(rel)
        ls.save_layer_bytes(ls.bg_path(pid, stem), _png_bytes((20, 20, 20), (100, 200)))
        ls.save_meta(pid, stem, {"layout_id": "centered_top", "title": f"T{p}",
                                 "page_index": p, "variant": variant})
        rels.append(rel)
    return rels


def test_api_recompose_bg_set_applies_to_row(tmp_path, monkeypatch):
    """bg_set：一张背景写到该行每个 stem 的覆盖层 + 各自 recompose。"""
    import io as _io
    import app as appmod
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(orch.config, "OUTPUT_DIR", tmp_path, raising=False)

    pid, batch, variant = "rowp", "20260622_000000000000", 1
    rels = _make_row(tmp_path, pid, batch, variant)

    c = appmod.app.test_client()
    r = c.post("/api/recompose/bg_set", data={
        "product_id": pid, "batch_stamp": batch, "variant": str(variant),
        "bg": (_io.BytesIO(_png_bytes((220, 30, 30), (100, 200))), "shared.png"),
    }, content_type="multipart/form-data")
    assert r.status_code == 200
    assert r.get_json()["count"] == 4
    # 每个 stem 都拿到覆盖层，且 meta 写回 upload。
    for rel in rels:
        stem = ls._stem(rel)
        assert ls.has_user_bg(pid, stem) is True
        assert ls.load_meta(pid, stem)["background_source"] == "upload"


def test_api_recompose_bg_set_empty_row_404(tmp_path, monkeypatch):
    import io as _io
    import app as appmod
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)

    c = appmod.app.test_client()
    r = c.post("/api/recompose/bg_set", data={
        "product_id": "nope", "batch_stamp": "20260622_000000000000", "variant": "1",
        "bg": (_io.BytesIO(_png_bytes()), "x.png"),
    }, content_type="multipart/form-data")
    assert r.status_code == 404


# ---------- 行级重生背景（AI 只产 1 张背景 + 各页纯本地 recompose）----------

def test_api_recompose_bg_regen_one_ai_bg_then_local_recompose(tmp_path, monkeypatch):
    """bg_regen：AI 只调一次产背景，4 页共享后各自纯本地 recompose（不再跑 generate_single）。"""
    import app as appmod
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(orch.config, "OUTPUT_DIR", tmp_path, raising=False)

    pid, batch, variant = "regp", "20260622_111111111111", 2
    rels = _make_row(tmp_path, pid, batch, variant)

    product = {"id": pid, "name": "Reg", "type": "App", "pages": [
        {"index": i, "title": f"T{i}", "screenshot": None} for i in range(1, 5)
    ]}
    monkeypatch.setattr(appmod, "_resolve_product", lambda x: product if x == pid else None)

    # AI 背景生成：mock 成只调一次、返回固定字节。
    bg_calls = []
    new_bg = _png_bytes((220, 30, 30), (100, 200))
    def _fake_bg(prod, page, **kw):
        bg_calls.append(page["index"])
        return {"ok": True, "data": new_bg}
    monkeypatch.setattr(appmod.generator, "generate_bg_image_bytes", _fake_bg)
    # generate_single 绝不该被调（新流程纯本地）。
    monkeypatch.setattr(appmod.generator, "generate_single",
                        lambda *a, **k: pytest.fail("不应调用 generate_single"))
    monkeypatch.setattr(appmod, "_sync_result_to_failures_store", lambda *a, **k: None)

    c = appmod.app.test_client()
    r = c.post("/api/recompose/bg_regen", json={
        "product_id": pid, "batch_stamp": batch, "variant": variant,
        "model": "gemini-3-pro-image",
    })
    assert r.status_code == 200
    job_id = r.get_json()["job_id"]
    import time
    for _ in range(50):
        j = c.get(f"/api/job/{job_id}").get_json()
        if j["status"] in ("done", "error"):
            break
        time.sleep(0.05)
    assert j["status"] == "done"
    # AI 背景只产一次；4 页都成功；每页拿到共享覆盖层且 meta 记为 upload。
    assert len(bg_calls) == 1
    assert j["done"] == 4
    assert all(res.get("ok") for res in j["results"])
    for rel in rels:
        stem = ls._stem(rel)
        assert ls.has_user_bg(pid, stem) is True
        assert ls.bg_user_path(pid, stem).read_bytes() == new_bg
        assert ls.load_meta(pid, stem)["background_source"] == "upload"


def test_api_recompose_bg_regen_ai_fail_marks_row(tmp_path, monkeypatch):
    """bg_regen：AI 背景生成失败 → 整行标失败，不写覆盖层。"""
    import app as appmod
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(orch.config, "OUTPUT_DIR", tmp_path, raising=False)

    pid, batch, variant = "regf", "20260622_222222222222", 1
    rels = _make_row(tmp_path, pid, batch, variant)
    product = {"id": pid, "name": "Reg", "type": "App", "pages": [
        {"index": i, "title": f"T{i}", "screenshot": None} for i in range(1, 5)
    ]}
    monkeypatch.setattr(appmod, "_resolve_product", lambda x: product if x == pid else None)
    monkeypatch.setattr(appmod.generator, "generate_bg_image_bytes",
                        lambda *a, **k: {"ok": False, "error": "BLOCKED", "reason": "x"})
    monkeypatch.setattr(appmod, "_sync_result_to_failures_store", lambda *a, **k: None)

    c = appmod.app.test_client()
    r = c.post("/api/recompose/bg_regen", json={
        "product_id": pid, "batch_stamp": batch, "variant": variant,
        "model": "gemini-3-pro-image",
    })
    job_id = r.get_json()["job_id"]
    import time
    for _ in range(50):
        j = c.get(f"/api/job/{job_id}").get_json()
        if j["status"] in ("done", "error"):
            break
        time.sleep(0.05)
    assert j["status"] == "done"
    assert j["done"] == 4
    assert all(not res.get("ok") for res in j["results"])
    for rel in rels:
        assert ls.has_user_bg(pid, ls._stem(rel)) is False

