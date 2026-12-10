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

    out = orch.recompose_single(rel, "acme", {"text_style_id": "plain_white"})
    assert out["ok"] is True
    # 原位替换：路径不变、文件被重写。
    assert out_file.exists()
    assert out_file.stat().st_mtime_ns != mtime_before
    # meta 快照已更新为新文字样式。
    meta = ls.load_meta("acme", ls._stem(rel))
    assert meta["text_style_id"] == "plain_white"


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


def test_recompose_stickers_array_merges_and_deletes(tmp_path, monkeypatch):
    """stickers_array：按 index 合并位置、新增追加、未列出的 index 视为删除。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)

    # 预置 meta.stickers 两条 + 两个图层。
    meta = ls.load_meta("acme", stem)
    meta["stickers"] = [
        {"index": 0, "type": "star", "x_frac": 0.1, "y_frac": 0.1, "w_frac": 0.1},
        {"index": 1, "type": "heart", "x_frac": 0.7, "y_frac": 0.1, "w_frac": 0.1},
    ]
    ls.save_meta("acme", stem, meta)
    ls.save_layer_bytes(ls.sticker_path("acme", stem, 0), _png_bytes((255, 0, 0), (50, 50)))
    ls.save_layer_bytes(ls.sticker_path("acme", stem, 1), _png_bytes((0, 255, 0), (50, 50)))

    def _boom(*a, **k):
        raise AssertionError("recompose 不得触达 AI client")
    monkeypatch.setattr(orch.config, "get_client", _boom)

    # 只发 index 0（改位置 + 角度 + 主体）→ index 1 应被删除（未列出）。
    out = orch.recompose_single(rel, "acme", {
        "stickers_array": [
            {"index": 0, "x_frac": 0.5, "y_frac": 0.5, "w_frac": 0.2,
             "angle": 45, "subject": "a cute lizard", "label": "蜥蜴"},
        ],
    })
    assert out["ok"] is True
    saved = ls.load_meta("acme", stem)["stickers"]
    assert len(saved) == 1
    assert saved[0]["index"] == 0
    assert saved[0]["x_frac"] == 0.5
    assert saved[0]["w_frac"] == 0.2
    assert saved[0]["angle"] == 45
    assert saved[0]["label"] == "蜥蜴"
    # type 从原 meta 继承（请求未带）。
    assert saved[0]["type"] == "star"


def test_recompose_stickers_off_keeps_specs(tmp_path, monkeypatch):
    """stickers=off 隐藏贴纸但不删 meta（可切回）。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    meta = ls.load_meta("acme", stem)
    meta["stickers"] = [{"index": 0, "type": "star", "x_frac": 0.1, "y_frac": 0.1, "w_frac": 0.1}]
    ls.save_meta("acme", stem, meta)
    ls.save_layer_bytes(ls.sticker_path("acme", stem, 0), _png_bytes((255, 0, 0), (50, 50)))

    monkeypatch.setattr(orch.config, "get_client",
                        lambda: (_ for _ in ()).throw(AssertionError("no AI")))
    out = orch.recompose_single(rel, "acme", {"stickers": "off"})
    assert out["ok"] is True
    m = ls.load_meta("acme", stem)
    assert m["show_stickers"] is False
    assert len(m["stickers"]) == 1  # 仍保留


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
        "model_spec_id": "right_small",
    })

    items = appmod._list_outputs(pid)
    target = next(it for it in items if it["rel_path"] == rel)
    assert target["recompose_meta"]["layout_id"] == "centered_top"
    assert target["recompose_meta"]["text_style_id"] == "bold_outline"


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


# ---- 即时调整：换模特（/api/recompose/model_regen）----

def _setup_model_regen_app(tmp_path, monkeypatch, pid="mreg"):
    """造一张带模特图层的产出 + 通用 monkeypatch，返回 (appmod, c, rel, stem)。"""
    import app as appmod
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(orch.config, "OUTPUT_DIR", tmp_path, raising=False)

    rel = f"{pid}/{pid}_p1_v1_20260615_000000000000.png"
    (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (10, 10)).save(tmp_path / rel)
    stem = ls._stem(rel)
    # 背景层 + 模特层 + meta（has_layers 需要 bg + meta）。
    ls.save_layer_bytes(ls.bg_path(pid, stem), _png_bytes())
    ls.save_layer_bytes(ls.model_path(pid, stem), _png_bytes((255, 255, 255), (400, 800)))
    ls.save_meta(pid, stem, {
        "product_id": pid, "page_index": 1, "variant": 1,
        "batch_stamp": "20260615_000000000000",
        "show_model": True, "model_is_user_upload": False,
    })

    product = {"id": pid, "name": "MReg", "type": "App", "theme": "demo scene",
               "pages": [{"index": 1, "title": "T1"}]}
    monkeypatch.setattr(appmod, "_resolve_product",
                        lambda x: product if x == pid else None)
    monkeypatch.setattr(appmod.config, "resolve_model", lambda m: m or "gemini-x")
    return appmod, appmod.app.test_client(), rel, stem


def _wait_job(c, job_id, tries=60):
    import time
    for _ in range(tries):
        j = c.get(f"/api/job/{job_id}").get_json()
        if j["status"] in ("done", "error"):
            return j
        time.sleep(0.05)
    return j


def test_model_regen_missing_params(tmp_path, monkeypatch):
    appmod, c, rel, stem = _setup_model_regen_app(tmp_path, monkeypatch)
    # 缺 rel_path
    r = c.post("/api/recompose/model_regen", data={"product_id": "mreg", "model": "g"})
    assert r.status_code == 400


def test_model_regen_path_traversal_blocked(tmp_path, monkeypatch):
    appmod, c, rel, stem = _setup_model_regen_app(tmp_path, monkeypatch)
    r = c.post("/api/recompose/model_regen", data={
        "product_id": "mreg", "rel_path": "other/x.png", "model": "g",
    })
    assert r.status_code == 403


def test_model_regen_no_reference_model_400(tmp_path, monkeypatch):
    """无模特图层、又没上传参考图 → 400。"""
    appmod, c, rel, stem = _setup_model_regen_app(tmp_path, monkeypatch)
    ls.model_path("mreg", stem).unlink()  # 删掉模特层
    r = c.post("/api/recompose/model_regen", data={
        "product_id": "mreg", "rel_path": rel, "model": "g",
    })
    assert r.status_code == 400


def test_model_regen_success_overwrites_layer_and_recomposes(tmp_path, monkeypatch):
    """job 成功：生成白底模特→覆盖 __model.png→删 crop→meta 回写→recompose。"""
    appmod, c, rel, stem = _setup_model_regen_app(tmp_path, monkeypatch)

    # 旧 crop 预览存在，应被删除。
    crop = ls.model_crop_path("mreg", stem)
    ls.save_layer_bytes(crop, b"OLDCROP")

    # AI 生成：返回一张可识别的白底临时 PNG。
    gen_file = tmp_path / "gen_model.png"
    gen_file.write_bytes(_png_bytes((123, 45, 67), (300, 600)))
    gen_calls = []

    def _fake_gen(product, page, ref_paths, model=None):
        gen_calls.append({"product": product, "page": page, "refs": list(ref_paths)})
        return str(gen_file)

    monkeypatch.setattr(appmod.generator, "generate_corner_model_single", _fake_gen)
    # recompose 不真跑 PIL：记录调用并伪造成功（产出图已存在）。
    rc_calls = []

    def _fake_recompose(rp, p, params):
        rc_calls.append((rp, p, dict(params)))
        return {"ok": True, "rel_path": rp}

    monkeypatch.setattr(appmod.generator, "recompose_single", _fake_recompose)

    r = c.post("/api/recompose/model_regen", data={
        "product_id": "mreg", "rel_path": rel, "model": "gemini-x",
    })
    assert r.status_code == 200
    job_id = r.get_json()["job_id"]
    j = _wait_job(c, job_id)

    assert j["status"] == "done"
    # 生成被调用，参考图 = 现有模特层。
    assert len(gen_calls) == 1
    assert gen_calls[0]["refs"] == [str(ls.model_path("mreg", stem))]
    assert gen_calls[0]["page"]["index"] == 1
    # 模特层被新生成图覆盖。
    assert ls.model_path("mreg", stem).read_bytes() == gen_file.read_bytes()
    # 旧 crop 被删。
    assert not crop.exists()
    # meta 回写：回预设位、显示、AI 白底。
    meta = ls.load_meta("mreg", stem)
    assert meta["model_box"] is None
    assert meta["show_model"] is True
    assert meta["model_is_user_upload"] is False
    # recompose 被调用且带 show_model=on。
    assert len(rc_calls) == 1
    assert rc_calls[0][2]["show_model"] == "on"
    # job 结果带 rel_path。
    assert j["results"][0]["rel_path"] == rel


def test_model_regen_upload_ref_used_and_cleaned(tmp_path, monkeypatch):
    """带上传参考图：用上传文件作 AI 参考，且临时文件用完即删。"""
    appmod, c, rel, stem = _setup_model_regen_app(tmp_path, monkeypatch)

    gen_file = tmp_path / "gen2.png"
    gen_file.write_bytes(_png_bytes((9, 9, 9), (300, 600)))
    seen_refs = {}

    def _fake_gen(product, page, ref_paths, model=None):
        seen_refs["refs"] = list(ref_paths)
        # 生成时参考文件应存在（尚未清理）。
        seen_refs["ref_exists"] = all(__import__("os").path.exists(p) for p in ref_paths)
        return str(gen_file)

    monkeypatch.setattr(appmod.generator, "generate_corner_model_single", _fake_gen)
    monkeypatch.setattr(appmod.generator, "recompose_single",
                        lambda rp, p, params: {"ok": True, "rel_path": rp})

    r = c.post("/api/recompose/model_regen", data={
        "product_id": "mreg", "rel_path": rel, "model": "gemini-x",
        "ref": (io.BytesIO(_png_bytes((1, 2, 3))), "ref.png"),
    }, content_type="multipart/form-data")
    assert r.status_code == 200
    j = _wait_job(c, r.get_json()["job_id"])
    assert j["status"] == "done"

    # 参考图 = 上传的临时文件（不是模特层），生成时存在，结束后已删。
    ref_used = seen_refs["refs"][0]
    assert ref_used != str(ls.model_path("mreg", stem))
    assert seen_refs["ref_exists"] is True
    import os
    assert not os.path.exists(ref_used)


def test_model_regen_ai_fail_marks_job_error(tmp_path, monkeypatch):
    """AI 生成返回 None → job error，模特层不被破坏。"""
    appmod, c, rel, stem = _setup_model_regen_app(tmp_path, monkeypatch)
    before = ls.model_path("mreg", stem).read_bytes()
    monkeypatch.setattr(appmod.generator, "generate_corner_model_single",
                        lambda *a, **k: None)

    def _no_recompose(*a, **k):
        raise AssertionError("生成失败时不应调用 recompose")
    monkeypatch.setattr(appmod.generator, "recompose_single", _no_recompose)

    r = c.post("/api/recompose/model_regen", data={
        "product_id": "mreg", "rel_path": rel, "model": "gemini-x",
    })
    j = _wait_job(c, r.get_json()["job_id"])
    assert j["status"] == "error"
    # 模特层未被改动。
    assert ls.model_path("mreg", stem).read_bytes() == before




def test_recompose_app_box_persists_to_meta(tmp_path, monkeypatch):
    """带 app_box 重画 → 写回 meta；下次缺省回落该 box。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)

    def _boom(*a, **k):
        raise AssertionError("recompose 不得触达 AI client")
    monkeypatch.setattr(orch.config, "get_client", _boom)

    box = {"x_frac": 0.12, "y_frac": 0.2, "w_frac": 0.55}
    out = orch.recompose_single(rel, "acme", {"app_box": box})
    assert out["ok"] is True
    meta = ls.load_meta("acme", stem)
    assert meta["app_box"]["x_frac"] == 0.12
    assert meta["app_box"]["w_frac"] == 0.55

    # 不带 box 再重画 → 回落 meta.app_box（仍保留）。
    out = orch.recompose_single(rel, "acme", {"text_style_id": "plain_white"})
    assert out["ok"] is True
    assert ls.load_meta("acme", stem)["app_box"]["x_frac"] == 0.12


def test_recompose_legacy_meta_without_app_box(tmp_path, monkeypatch):
    """老快照无 app_box → 不报错，截图走布局默认，回填 app_box=None。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    meta = ls.load_meta("acme", stem)
    meta.pop("app_box", None)
    ls.save_meta("acme", stem, meta)

    def _boom(*a, **k):
        raise AssertionError("recompose 不得触达 AI client")
    monkeypatch.setattr(orch.config, "get_client", _boom)

    out = orch.recompose_single(rel, "acme", {"text_style_id": "plain_white"})
    assert out["ok"] is True
    after = ls.load_meta("acme", stem)
    assert "app_box" in after
    assert after["app_box"] is None


def test_recompose_rejects_invalid_app_box(tmp_path, monkeypatch):
    """app_box 缺字段 → 丢弃，回落布局默认，不报错。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)

    def _boom(*a, **k):
        raise AssertionError("recompose 不得触达 AI client")
    monkeypatch.setattr(orch.config, "get_client", _boom)

    out = orch.recompose_single(rel, "acme", {"app_box": {"x_frac": 0.1}})  # 缺 y/w
    assert out["ok"] is True
    assert ls.load_meta("acme", stem)["app_box"] is None


def test_recompose_picking_layout_clears_app_box(tmp_path, monkeypatch):
    """拖拽设过 app_box 后，显式选 layout 预设 → 清掉自由定位框。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)

    def _boom(*a, **k):
        raise AssertionError("recompose 不得触达 AI client")
    monkeypatch.setattr(orch.config, "get_client", _boom)

    box = {"x_frac": 0.12, "y_frac": 0.2, "w_frac": 0.55}
    orch.recompose_single(rel, "acme", {"app_box": box})
    assert ls.load_meta("acme", stem)["app_box"] is not None

    # 显式选布局预设 → 框被清掉，回落布局默认。
    from core.layouts import DEFAULT_LAYOUT_ID
    out = orch.recompose_single(rel, "acme", {"layout_id": DEFAULT_LAYOUT_ID})
    assert out["ok"] is True
    assert ls.load_meta("acme", stem)["app_box"] is None


def test_api_recompose_app_box_no_app_layer(tmp_path, monkeypatch):
    """无截图图层 → has_app=false。"""
    import app as appmod
    pid = "abp"
    rel = f"{pid}/{pid}_p1_v1_20260615_000000000000.png"
    (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (10, 10)).save(tmp_path / rel)
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)

    c = appmod.app.test_client()
    r = c.get(f"/api/recompose/app_box?product_id={pid}&rel_path={rel}")
    assert r.status_code == 200
    body = r.get_json()
    assert body["ok"] is True
    assert body["has_app"] is False


def test_api_recompose_app_box_returns_box(tmp_path, monkeypatch):
    """有截图图层 → 返回 box 比例与 app_rel + 画布尺寸。"""
    import app as appmod
    import config as _cfg
    pid = "abp2"
    rel = f"{pid}/{pid}_p1_v1_20260615_000000000000.png"
    (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (10, 10)).save(tmp_path / rel)
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)

    stem = ls._stem(rel)
    ls.save_layer_bytes(ls.app_path(pid, stem), _png_bytes((200, 200, 200), (1179, 2556)))
    ls.save_meta(pid, stem, {})

    c = appmod.app.test_client()
    r = c.get(f"/api/recompose/app_box?product_id={pid}&rel_path={rel}")
    assert r.status_code == 200
    body = r.get_json()
    assert body["ok"] is True
    assert body["has_app"] is True
    assert 0 <= body["box"]["x_frac"] <= 1
    assert 0 < body["box"]["w_frac"] <= 1
    assert body["box"]["app_ar"] > 0
    assert body["app_rel"] == f"{pid}/_layers/{ls.app_path(pid, stem).name}"
    assert body["canvas_w"] == _cfg.CANVAS_WIDTH


def test_api_recompose_app_box_uses_meta_box(tmp_path, monkeypatch):
    """meta 已有 app_box → 直接复原该框（编辑器复原上次拖拽）。"""
    import app as appmod
    pid = "abp3"
    rel = f"{pid}/{pid}_p1_v1_20260615_000000000000.png"
    (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (10, 10)).save(tmp_path / rel)
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)

    stem = ls._stem(rel)
    ls.save_layer_bytes(ls.app_path(pid, stem), _png_bytes((200, 200, 200), (1179, 2556)))
    ls.save_meta(pid, stem, {"app_box": {"x_frac": 0.2, "y_frac": 0.3, "w_frac": 0.4}})

    c = appmod.app.test_client()
    r = c.get(f"/api/recompose/app_box?product_id={pid}&rel_path={rel}")
    body = r.get_json()
    assert body["box"]["x_frac"] == 0.2
    assert body["box"]["w_frac"] == 0.4


def test_api_recompose_app_box_apply_batch(tmp_path, monkeypatch):
    """批量套用：一个框应用到多张图，逐张重画返回 ok+mtime。"""
    import app as appmod
    _setup_outputs(tmp_path, monkeypatch)
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)

    # 造两张完整图层的图（复用 _generate_one 但要两张 → 直接 generate 两次不同 page）。
    shot = tmp_path / "shot.png"
    shot.write_bytes(_png_bytes((200, 210, 220), (1179, 2556)))
    bg = tmp_path / "bg.png"
    bg.write_bytes(_png_bytes((30, 30, 40)))
    monkeypatch.setattr(orch, "_get_ai_theme", lambda *a, **k: None)
    product = {"id": "acme", "name": "Acme App", "type": "App", "pages": [
        {"index": 1, "title": "P1", "screenshot": str(shot), "background": str(bg)},
        {"index": 2, "title": "P2", "screenshot": str(shot), "background": str(bg)},
    ]}
    r1 = orch.generate_single(product, product["pages"][0], variant=0,
                              background_source="upload",
                              batch_stamp="20260615_000000000000",
                              overrides={"corner_model": "off"})
    r2 = orch.generate_single(product, product["pages"][1], variant=0,
                              background_source="upload",
                              batch_stamp="20260615_000000000000",
                              overrides={"corner_model": "off"})
    rels = [r1["rel_path"], r2["rel_path"]]

    def _boom(*a, **k):
        raise AssertionError("recompose 不得触达 AI client")
    monkeypatch.setattr(orch.config, "get_client", _boom)

    c = appmod.app.test_client()
    box = {"x_frac": 0.1, "y_frac": 0.15, "w_frac": 0.6}
    r = c.post("/api/recompose/app_box_apply", json={
        "product_id": "acme", "rel_paths": rels, "app_box": box,
    })
    assert r.status_code == 200
    body = r.get_json()
    assert body["ok"] is True
    assert len(body["results"]) == 2
    assert all(it["ok"] for it in body["results"])
    assert all(it.get("mtime") for it in body["results"])
    # 两张 meta 都写入了该框。
    for rel in rels:
        assert ls.load_meta("acme", ls._stem(rel))["app_box"]["x_frac"] == 0.1


def test_api_recompose_app_box_apply_skips_foreign_path(tmp_path, monkeypatch):
    """混入不属于该 pid 的 rel_path → 该条 ok:false，其余正常。"""
    import app as appmod
    _setup_outputs(tmp_path, monkeypatch)
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)
    res = _generate_one(tmp_path, monkeypatch)
    good = res["rel_path"]

    def _boom(*a, **k):
        raise AssertionError("recompose 不得触达 AI client")
    monkeypatch.setattr(orch.config, "get_client", _boom)

    c = appmod.app.test_client()
    box = {"x_frac": 0.1, "y_frac": 0.15, "w_frac": 0.6}
    r = c.post("/api/recompose/app_box_apply", json={
        "product_id": "acme", "rel_paths": [good, "other/evil.png"], "app_box": box,
    })
    body = r.get_json()
    assert body["ok"] is True
    by_rel = {it["rel_path"]: it for it in body["results"]}
    assert by_rel[good]["ok"] is True
    assert by_rel["other/evil.png"]["ok"] is False
    assert by_rel["other/evil.png"]["error"] == "非法路径"


def test_api_recompose_app_box_apply_validates_input(tmp_path, monkeypatch):
    """缺 app_box 字段 / rel_paths 非列表 → 400。"""
    import app as appmod
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)
    c = appmod.app.test_client()

    r = c.post("/api/recompose/app_box_apply", json={
        "product_id": "acme", "rel_paths": [], "app_box": {"x_frac": 0.1, "y_frac": 0.1, "w_frac": 0.5},
    })
    assert r.status_code == 400

    r = c.post("/api/recompose/app_box_apply", json={
        "product_id": "acme", "rel_paths": ["acme/x.png"], "app_box": {"x_frac": 0.1},
    })
    assert r.status_code == 400


# ---------------------------------------------------------------------------
# AI 艺术字标题（headline_mode="ai_artword"）的 recompose 分叉
# ---------------------------------------------------------------------------

_ARTWORD_RGB = (255, 0, 255)  # 品红，底图/截图/PIL 标题都不会出现 → 可用来判定贴回


def _artword_layer_bytes(size=(600, 200)) -> bytes:
    """一整块不透明品红的假艺术字图层（透明底 PNG，与真图层同格式）。"""
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    im.paste(Image.new("RGBA", size, _ARTWORD_RGB + (255,)), (0, 0))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def _has_artword_pixels(path, tol=12) -> bool:
    with Image.open(path) as im:
        rgb = im.convert("RGB")
        for r, g, b in rgb.getdata():
            if (abs(r - _ARTWORD_RGB[0]) <= tol and abs(g - _ARTWORD_RGB[1]) <= tol
                    and abs(b - _ARTWORD_RGB[2]) <= tol):
                return True
    return False


def _mark_ai_artword(stem: str, *, with_layer: bool) -> None:
    """把 meta 改成 AI 艺术字模式，可选同时落一张假图层。"""
    meta = ls.load_meta("acme", stem)
    meta["headline_mode"] = "ai_artword"
    meta["title_style_id"] = "chat_bubble_gradient"
    meta["main_color"] = [255, 0, 255]
    layer = ls.headline_ai_path("acme", stem)
    meta["headline_ai_layer"] = f"acme/_layers/{layer.name}"
    ls.save_meta("acme", stem, meta)
    if with_layer:
        ls.save_layer_bytes(layer, _artword_layer_bytes())


def _no_ai_guards(monkeypatch):
    """recompose 全程零 AI：client 与艺术字生成都视为不可触达。"""
    from core import title_gen

    def _boom(*a, **k):
        raise AssertionError("recompose 不得触达 AI client")

    monkeypatch.setattr(orch.config, "get_client", _boom)
    monkeypatch.setattr(title_gen, "generate_title_bytes", _boom)


def test_recompose_ai_artword_pastes_cached_layer(tmp_path, monkeypatch):
    """headline_mode=ai_artword 且图层在 → 贴回缓存艺术字，不调 AI、不走 PIL 标题。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    _mark_ai_artword(stem, with_layer=True)
    _no_ai_guards(monkeypatch)

    with mock.patch.object(orch.text_overlay, "add_headline") as m_pil:
        out = orch.recompose_single(rel, "acme", {})
    assert out["ok"] is True
    # PIL 标题被完全跳过。
    m_pil.assert_not_called()
    # 产出里有艺术字图层的像素。
    assert _has_artword_pixels(tmp_path / rel) is True


def test_recompose_ai_artword_center_follows_layout(tmp_path, monkeypatch):
    """换布局后艺术字中心随 resolve_headline_center 重算（位置跟随布局）。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    _mark_ai_artword(stem, with_layer=True)
    _no_ai_guards(monkeypatch)

    seen = []
    real_paste = orch.paste_ai_headline_layer

    def _spy(image_path, layer_path, **kw):
        from core.layouts import get_layout, resolve_headline_center
        layout = kw.get("layout_obj") or get_layout(None)
        with Image.open(image_path) as im:
            wh = im.size
        frame = layout.app_frame(wh, kw.get("app_size") or (1179, 2556))
        seen.append(resolve_headline_center(wh, frame, text_pos=kw.get("text_pos")))
        return real_paste(image_path, layer_path, **kw)

    monkeypatch.setattr(orch, "paste_ai_headline_layer", _spy)

    from core.layouts import list_layouts
    ids = [lo["id"] for lo in list_layouts()]
    assert len(ids) >= 2
    for lid in ids:
        out = orch.recompose_single(rel, "acme", {"layout_id": lid})
        assert out["ok"] is True
    assert len(seen) == len(ids)
    # 不同布局算出的标题中心不应全都一样（否则说明没按布局重算）。
    assert len(set(seen)) >= 2


def test_recompose_ai_artword_missing_layer_falls_back_to_pil(tmp_path, monkeypatch):
    """图层文件缺失 → 不崩、回退 PIL add_headline，图仍有标题。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    _mark_ai_artword(stem, with_layer=False)  # 只标 mode，不落图层
    assert ls.headline_ai_path("acme", stem).exists() is False
    _no_ai_guards(monkeypatch)

    with mock.patch.object(orch.text_overlay, "add_headline") as m_pil:
        out = orch.recompose_single(rel, "acme", {})
    assert out["ok"] is True
    m_pil.assert_called_once()

    # 不 mock 时也要真画出标题（与底图不同的像素），且没有艺术字残留。
    out = orch.recompose_single(rel, "acme", {})
    assert out["ok"] is True
    assert _has_artword_pixels(tmp_path / rel) is False


def test_recompose_ai_artword_broken_layer_falls_back_to_pil(tmp_path, monkeypatch):
    """图层文件损坏（非法 PNG）→ paste 返回 False，回退 PIL，不抛。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    _mark_ai_artword(stem, with_layer=True)
    ls.headline_ai_path("acme", stem).write_bytes(b"not a png at all")
    _no_ai_guards(monkeypatch)

    with mock.patch.object(orch.text_overlay, "add_headline") as m_pil:
        out = orch.recompose_single(rel, "acme", {})
    assert out["ok"] is True
    m_pil.assert_called_once()


def test_recompose_preserves_headline_mode_fields(tmp_path, monkeypatch):
    """recompose 的 meta 快照更新不得丢掉标题维度字段（下次仍能找到图层）。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    _mark_ai_artword(stem, with_layer=True)
    _no_ai_guards(monkeypatch)

    out = orch.recompose_single(rel, "acme", {"text_style_id": "plain_white"})
    assert out["ok"] is True
    meta = ls.load_meta("acme", stem)
    assert meta["headline_mode"] == "ai_artword"
    assert meta["title_style_id"] == "chat_bubble_gradient"
    assert meta["main_color"] == [255, 0, 255]
    assert meta["headline_ai_layer"].endswith("__headline_ai.png")
    # 图层文件本身不被 recompose 删除（与 __headline.png 预览缓存不同）。
    assert ls.headline_ai_path("acme", stem).exists() is True
    # 连跑两次仍走贴回（不因首次 recompose 丢字段而退回 PIL）。
    with mock.patch.object(orch.text_overlay, "add_headline") as m_pil:
        out = orch.recompose_single(rel, "acme", {})
    assert out["ok"] is True
    m_pil.assert_not_called()


def test_recompose_legacy_meta_without_headline_mode_uses_pil(tmp_path, monkeypatch):
    """老快照无 headline_mode → 走原 PIL 重画路径（零漂移）。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    meta = ls.load_meta("acme", stem)
    meta.pop("headline_mode", None)
    ls.save_meta("acme", stem, meta)
    # 即便图层文件意外存在，也不该被 pil 模式读取。
    ls.save_layer_bytes(ls.headline_ai_path("acme", stem), _artword_layer_bytes())
    _no_ai_guards(monkeypatch)

    with mock.patch.object(orch.text_overlay, "add_headline") as m_pil:
        out = orch.recompose_single(rel, "acme", {})
    assert out["ok"] is True
    m_pil.assert_called_once()
    assert _has_artword_pixels(tmp_path / rel) is False


# ---------------------------------------------------------------------------
# 结果页即时切「标题类型」：转普通 PIL（即时）/ 转艺术字·换风格（现调 AI）
# ---------------------------------------------------------------------------


def test_recompose_force_pil_switches_ai_artword_to_pil(tmp_path, monkeypatch):
    """params.headline_mode='pil' → 无视 meta 的 ai_artword，走 PIL 并把 meta 落回 pil。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    _mark_ai_artword(stem, with_layer=True)
    _no_ai_guards(monkeypatch)

    with mock.patch.object(orch.text_overlay, "add_headline") as m_pil:
        out = orch.recompose_single(rel, "acme", {"headline_mode": "pil"})
    assert out["ok"] is True
    # 强制走 PIL 标题，不贴艺术字图层。
    m_pil.assert_called_once()
    assert _has_artword_pixels(tmp_path / rel) is False
    # meta 持久化为 pil：下次 recompose 即便不带参数也不再找艺术字图层。
    meta = ls.load_meta("acme", stem)
    assert meta["headline_mode"] == "pil"
    with mock.patch.object(orch.text_overlay, "add_headline") as m_pil2:
        out = orch.recompose_single(rel, "acme", {})
    assert out["ok"] is True
    m_pil2.assert_called_once()


def test_recompose_no_headline_mode_param_preserves_ai_artword(tmp_path, monkeypatch):
    """不带 headline_mode 参数 → 维持 ai_artword，仍贴回图层（force 只认显式 'pil'）。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    _mark_ai_artword(stem, with_layer=True)
    _no_ai_guards(monkeypatch)

    with mock.patch.object(orch.text_overlay, "add_headline") as m_pil:
        out = orch.recompose_single(rel, "acme", {"text_style_id": "plain_white"})
    assert out["ok"] is True
    m_pil.assert_not_called()
    assert ls.load_meta("acme", stem)["headline_mode"] == "ai_artword"


def test_regen_ai_headline_reuses_cached_layer_when_same_style(tmp_path, monkeypatch):
    """已是同风格 ai_artword 且图层在 → 跳过生成，仅纯 PIL 贴回缓存（零 AI）。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    _mark_ai_artword(stem, with_layer=True)  # 风格 chat_bubble_gradient
    _no_ai_guards(monkeypatch)  # 触达 AI 即断言失败

    out = orch.regen_ai_headline(
        rel, "acme", title_style_id="chat_bubble_gradient", model="g")
    assert out["ok"] is True
    assert _has_artword_pixels(tmp_path / rel) is True


def test_regen_ai_headline_generates_and_updates_meta(tmp_path, monkeypatch):
    """普通标题 → 艺术字：现调 AI 生成图层，写回 meta 四键，再纯 PIL 贴回。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    # 出生态是 pil（generate 未开艺术字）。
    assert ls.load_meta("acme", stem).get("headline_mode") in (None, "pil")

    from core import title_gen
    monkeypatch.setattr(orch.config, "get_client", lambda: mock.MagicMock())
    monkeypatch.setattr(orch.config, "resolve_model", lambda m: m or "gemini-x")
    gen_calls = []

    def _fake_gen(main_text, sub_text, **kw):
        gen_calls.append({"main": main_text, "style": kw.get("style_id")})
        return _artword_layer_bytes()

    monkeypatch.setattr(title_gen, "generate_title_bytes", _fake_gen)

    out = orch.regen_ai_headline(
        rel, "acme", title_style_id="chat_bubble_gradient", model="gemini-x")
    assert out["ok"] is True
    assert len(gen_calls) == 1
    assert gen_calls[0]["style"] == "chat_bubble_gradient"
    # meta 四键写对。
    meta = ls.load_meta("acme", stem)
    assert meta["headline_mode"] == "ai_artword"
    assert meta["title_style_id"] == "chat_bubble_gradient"
    assert "main_color" in meta
    assert meta["headline_ai_layer"].endswith("__headline_ai.png")
    # 图层落盘 + 产出含艺术字像素。
    assert ls.headline_ai_path("acme", stem).exists() is True
    assert _has_artword_pixels(tmp_path / rel) is True


def test_regen_ai_headline_gen_failure_keeps_meta(tmp_path, monkeypatch):
    """AI 生成返回 None → 返回 error 且不改 meta（保持原 pil 态）。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    before = dict(ls.load_meta("acme", stem))

    from core import title_gen
    monkeypatch.setattr(orch.config, "get_client", lambda: mock.MagicMock())
    monkeypatch.setattr(orch.config, "resolve_model", lambda m: m or "gemini-x")
    monkeypatch.setattr(title_gen, "generate_title_bytes", lambda *a, **k: None)

    out = orch.regen_ai_headline(rel, "acme", title_style_id="chat_bubble_gradient", model="g")
    assert out["ok"] is False
    assert out["error"] == "AI_HEADLINE_FAILED"
    # meta 未被改写。
    after = ls.load_meta("acme", stem)
    assert after.get("headline_mode") == before.get("headline_mode")
    assert "headline_ai_layer" not in after


def test_render_headline_preview_ai_artword_returns_layer_crop(tmp_path, monkeypatch):
    """AI 艺术字图：预览返回真实图层裁切 + 合理几何（所见即所得）。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    stem = ls._stem(rel)
    _mark_ai_artword(stem, with_layer=True)

    out = orch.render_headline_preview(rel, "acme")
    assert out["ok"] is True
    assert out["has_title"] is True
    assert out.get("ai_headline") is True
    assert out["data_url"].startswith("data:image/png;base64,")
    for k in ("w_frac", "h_frac", "dx_frac", "dy_frac"):
        assert isinstance(out[k], (int, float))
    assert 0 < out["w_frac"] <= 1 and 0 < out["h_frac"] <= 1


def test_render_headline_preview_pil_unaffected(tmp_path, monkeypatch):
    """普通标题图：预览走原 PIL 分支（无 ai_headline 标记）。"""
    res = _generate_one(tmp_path, monkeypatch)
    rel = res["rel_path"]
    out = orch.render_headline_preview(rel, "acme")
    assert out["ok"] is True
    if out.get("has_title"):
        assert out.get("ai_headline") is not True


def test_api_headline_regen_endpoint(tmp_path, monkeypatch):
    """端点：建立 job + 透传参数到 regen_ai_headline，返回原位换好的 rel_path。"""
    appmod, c, rel, stem = _setup_model_regen_app(tmp_path, monkeypatch)
    calls = []

    def _fake_regen(rp, pid, title_style_id=None, model=None):
        calls.append((rp, pid, title_style_id, model))
        return {"ok": True, "rel_path": rp}

    monkeypatch.setattr(appmod.generator, "regen_ai_headline", _fake_regen)
    r = c.post("/api/recompose/headline_regen", json={
        "product_id": "mreg", "rel_path": rel,
        "title_style": "chat_bubble_gradient", "model": "gemini-x",
    })
    assert r.status_code == 200
    j = _wait_job(c, r.get_json()["job_id"])
    assert j["status"] == "done"
    assert len(calls) == 1
    assert calls[0][0] == rel and calls[0][2] == "chat_bubble_gradient"
    assert j["results"][0]["rel_path"] == rel


def test_api_headline_regen_path_traversal_blocked(tmp_path, monkeypatch):
    appmod, c, rel, stem = _setup_model_regen_app(tmp_path, monkeypatch)
    r = c.post("/api/recompose/headline_regen", json={
        "product_id": "mreg", "rel_path": "other/x.png", "model": "g",
    })
    assert r.status_code == 403


def test_api_headline_regen_missing_params(tmp_path, monkeypatch):
    appmod, c, rel, stem = _setup_model_regen_app(tmp_path, monkeypatch)
    r = c.post("/api/recompose/headline_regen", json={"product_id": "mreg", "model": "g"})
    assert r.status_code == 400
