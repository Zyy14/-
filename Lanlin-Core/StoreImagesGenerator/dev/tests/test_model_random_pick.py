"""随机模特选取 + 一套内不重复的单测（plan 05）。

覆盖：
- pick_model_refs：池足时随机不重复；池不足时优雅回退随机可重复（不报错）。
- allocate_model_refs：一套 4 页女性参考互不相同（女池充足）；性别分组正确。
- generate_single：透传 model_ref_override → 凌驾确定性 _pick_model_ref；
  livia 特例与本地上传覆盖仍凌驾随机分配。
"""
from __future__ import annotations

import random
from pathlib import Path

import pytest

import core.prompt_builder as pb
import core.orchestrator as orch


# ---------- pick_model_refs ----------

def test_pick_model_refs_no_repeat_when_pool_enough(monkeypatch):
    pool = [f"/m/{i}.png" for i in range(10)]
    monkeypatch.setattr(pb, "_model_refs", lambda gender="female": list(pool))
    picks = pb.pick_model_refs("female", 3, rng=random.Random(0))
    assert len(picks) == 3
    assert len(set(picks)) == 3  # 互不相同
    assert all(p in pool for p in picks)


def test_pick_model_refs_excludes(monkeypatch):
    pool = [f"/m/{i}.png" for i in range(4)]
    monkeypatch.setattr(pb, "_model_refs", lambda gender="female": list(pool))
    picks = pb.pick_model_refs(
        "female", 2, rng=random.Random(1), exclude=["/m/0.png", "/m/1.png"],
    )
    assert len(picks) == 2
    assert set(picks) == {"/m/2.png", "/m/3.png"}


def test_pick_model_refs_pool_short_falls_back_repeatable(monkeypatch):
    # 池只有 2 张但要 4 张 → 不报错，补齐到 4（含重复）。
    pool = ["/m/a.png", "/m/b.png"]
    monkeypatch.setattr(pb, "_model_refs", lambda gender="female": list(pool))
    picks = pb.pick_model_refs("female", 4, rng=random.Random(2))
    assert len(picks) == 4
    assert all(p in pool for p in picks)
    # 前两张应是不重复的（穷尽可用池），后面才允许重复。
    assert set(picks[:2]) == set(pool)


def test_pick_model_refs_empty_pool(monkeypatch):
    monkeypatch.setattr(pb, "_model_refs", lambda gender="female": [])
    assert pb.pick_model_refs("female", 3, rng=random.Random(0)) == []


# ---------- allocate_model_refs ----------

def test_allocate_no_repeat_per_set(monkeypatch):
    female = [f"/f/{i}.png" for i in range(20)]
    male = [f"/m/{i}.png" for i in range(10)]

    def fake_refs(gender="female"):
        return list(female) if gender == "female" else list(male)

    monkeypatch.setattr(pb, "_model_refs", fake_refs)
    alloc = pb.allocate_model_refs([1, 2, 3, 4], rng=random.Random(7))
    # 图 1~3 女、图 4 男
    fem = [alloc[1], alloc[2], alloc[3]]
    assert len(set(fem)) == 3  # 一套内女性互不相同
    assert all(p in female for p in fem)
    assert alloc[4] in male


def test_allocate_female_pool_short_graceful(monkeypatch):
    # 女池只有 2 张，需 3 张 → 不报错，第 3 张允许重复。
    female = ["/f/a.png", "/f/b.png"]
    male = ["/m/x.png"]

    def fake_refs(gender="female"):
        return list(female) if gender == "female" else list(male)

    monkeypatch.setattr(pb, "_model_refs", fake_refs)
    alloc = pb.allocate_model_refs([1, 2, 3, 4], rng=random.Random(3))
    assert set(alloc.keys()) == {1, 2, 3, 4}
    assert all(alloc[i] in female for i in (1, 2, 3))
    assert alloc[4] in male


def test_allocate_empty_gender_pool_omitted(monkeypatch):
    # 男池为空 → 图 4 不出现在分配里（调用方回退 _pick_model_ref）。
    monkeypatch.setattr(
        pb, "_model_refs",
        lambda gender="female": (["/f/a.png", "/f/b.png", "/f/c.png"]
                                 if gender == "female" else []),
    )
    alloc = pb.allocate_model_refs([1, 2, 3, 4], rng=random.Random(0))
    assert 4 not in alloc
    assert {1, 2, 3} <= set(alloc.keys())


# ---------- plan 66: 多格式池 + 跨套去重 ----------

def test_model_refs_collects_all_formats(monkeypatch, tmp_path):
    """_model_refs 应收录 png/jpg/jpeg/webp（大小写不敏感），去重排序。"""
    d = tmp_path / "female_models"
    d.mkdir()
    for name in ("a.png", "b.jpg", "c.jpeg", "d.webp", "e.JPG", "f.PNG",
                 "note.txt", "readme.md"):
        (d / name).write_bytes(b"x")
    monkeypatch.setattr(pb.config, "ASSETS_DIR", tmp_path)
    pb._model_refs.cache_clear()
    refs = pb._model_refs("female")
    names = sorted(Path(p).name for p in refs)
    # 6 张图片全收（含大写扩展名），非图片被排除。
    assert names == ["a.png", "b.jpg", "c.jpeg", "d.webp", "e.JPG", "f.PNG"]
    assert refs == sorted(refs)  # 排序
    pb._model_refs.cache_clear()


def test_allocate_used_excludes_prior_set(monkeypatch):
    """传 used 时新套避开旧套已用的模特，并把本次结果并入 used。"""
    female = [f"/f/{i}.png" for i in range(20)]
    male = [f"/m/{i}.png" for i in range(10)]

    def fake_refs(gender="female"):
        return list(female) if gender == "female" else list(male)

    monkeypatch.setattr(pb, "_model_refs", fake_refs)
    used: set[str] = set()
    rng = random.Random(11)
    a1 = pb.allocate_model_refs([1, 2, 3, 4], rng=rng, used=used)
    a2 = pb.allocate_model_refs([1, 2, 3, 4], rng=rng, used=used)
    # 两套的模特应互不相交（池足够大，used 生效）。
    set1 = set(a1.values())
    set2 = set(a2.values())
    assert set1.isdisjoint(set2)
    # used 收录了两套全部选择。
    assert set1 | set2 <= used


def test_allocate_used_pool_short_graceful(monkeypatch):
    """池不足以支撑跨套去重时优雅回退（不抛异常，仍产出分配）。"""
    female = ["/f/a.png", "/f/b.png", "/f/c.png"]
    male = ["/m/x.png"]

    def fake_refs(gender="female"):
        return list(female) if gender == "female" else list(male)

    monkeypatch.setattr(pb, "_model_refs", fake_refs)
    # 女池只 3 张，第一套用光；第二套 exclude 全池 → 回退随机可重复，不抛。
    used: set[str] = set()
    rng = random.Random(5)
    a1 = pb.allocate_model_refs([1, 2, 3, 4], rng=rng, used=used)
    a2 = pb.allocate_model_refs([1, 2, 3, 4], rng=rng, used=used)
    assert set(a1.keys()) == {1, 2, 3, 4}
    assert set(a2.keys()) == {1, 2, 3, 4}
    assert all(a2[i] in female for i in (1, 2, 3))
    assert a2[4] in male


# ---------- generate_single 透传 ----------

def _patch_generate_single_noop(monkeypatch):
    """把 generate_single 内的 AI/PIL 全打桩，只让它跑到记录 model_ref 就停。"""
    seen = {}

    def fake_finalize(out_path, app_layer, person_mode, model_ref, **k):
        seen["model_ref"] = model_ref
        raise RuntimeError("stop-after-record")  # 提前中断，不写盘

    monkeypatch.setattr(orch, "_finalize_composite", fake_finalize)
    monkeypatch.setattr(orch, "_get_ai_theme", lambda *a, **k: None)
    monkeypatch.setattr(orch, "should_force_corner_model", lambda *a, **k: False)
    import core.ai_providers.gemini_image as _gi
    monkeypatch.setattr(orch, "_generate_store_background", lambda prompt: b"\x89PNG_fake")
    monkeypatch.setattr(
        "core.sticker_gen.generate_sticker_bytes", lambda *a, **k: None,
    )
    return seen


def test_generate_single_uses_override(monkeypatch, tmp_path):
    ref = tmp_path / "chosen.png"
    ref.write_bytes(b"x")
    seen = _patch_generate_single_noop(monkeypatch)
    product = {"id": "t", "name": "T", "type": "App",
               "pages": [{"index": 1, "title": "Hi"}]}
    try:
        orch.generate_single(
            product, product["pages"][0], variant=0,
            batch_stamp="20260615_000000000000",
            model_ref_override=str(ref),
        )
    except Exception:
        pass
    assert seen.get("model_ref") == str(ref)


def test_generate_single_without_override_redraws_excluding_blacklist(monkeypatch):
    """没有指定模特时每次重新抽，并走会看黑名单的 pick_model_refs。"""
    seen = _patch_generate_single_noop(monkeypatch)
    monkeypatch.setattr(orch, "pick_model_refs", lambda gender, n, **_k: ["/fresh/model.png"])
    monkeypatch.setattr(orch, "_pick_model_ref", lambda *a, **k: "/det/ref.png")
    product = {"id": "t", "name": "T", "type": "App",
               "pages": [{"index": 1, "title": "Hi"}]}
    try:
        orch.generate_single(
            product, product["pages"][0], variant=0,
            batch_stamp="20260615_000000000000",
        )
    except Exception:
        pass
    assert seen.get("model_ref") == "/fresh/model.png"


def test_generate_single_override_missing_falls_back(monkeypatch):
    """override 指向不存在的文件 → 重新抽取，不回固定轮换。"""
    seen = _patch_generate_single_noop(monkeypatch)
    monkeypatch.setattr(orch, "pick_model_refs", lambda gender, n, **_k: ["/fresh/model.png"])
    monkeypatch.setattr(orch, "_pick_model_ref", lambda idx, v: "/det/ref.png")
    product = {"id": "t", "name": "T", "type": "App",
               "pages": [{"index": 1, "title": "Hi"}]}
    try:
        orch.generate_single(
            product, product["pages"][0], variant=0,
            batch_stamp="20260615_000000000000",
            model_ref_override="/nope/missing.png",
        )
    except Exception:
        pass
    assert seen.get("model_ref") == "/fresh/model.png"


def test_generate_single_livia_overrides_random(monkeypatch, tmp_path):
    """livia 特例凌驾随机分配：忽略 model_ref_override。"""
    ref = tmp_path / "rand.png"
    ref.write_bytes(b"x")
    seen = _patch_generate_single_noop(monkeypatch)
    product = {"id": "livia", "name": "L", "type": "App",
               "pages": [{"index": 1, "title": "Hi"}]}
    try:
        orch.generate_single(
            product, product["pages"][0], variant=0,
            batch_stamp="20260615_000000000000",
            model_ref_override=str(ref),
        )
    except Exception:
        pass
    assert seen.get("model_ref", "").endswith("model_03.png")
