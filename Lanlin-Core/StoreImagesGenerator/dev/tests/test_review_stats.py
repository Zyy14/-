"""core.review_stats：选套归因与过审率聚合单测。"""
from __future__ import annotations

import json
from datetime import date

import pytest

import config
from core import project_store
from core.collage_result_store import write_manifest_atomic
from core.generation_contracts import TemplateArtifact, TemplateRunManifest
from core import review_stats
from core.layers_store import save_meta


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    """隔离 OUTPUT_DIR / UPLOADS_DIR。"""
    out = tmp_path / "outputs"
    up = tmp_path / "uploads"
    out.mkdir()
    up.mkdir()
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    monkeypatch.setattr(config, "UPLOADS_DIR", up)
    return out, up


def _write_project(uploads: pytest.fixture, pid: str, *, name="App", package_name="com.test.app"):
    d = uploads / pid
    d.mkdir(parents=True, exist_ok=True)
    (d / "meta.json").write_text(
        json.dumps({"id": pid, "name": name, "package_name": package_name}, ensure_ascii=False),
        encoding="utf-8",
    )


def _write_selection(outputs, pid: str, batch: str, variant: int, **extra):
    sel = {
        "engine": extra.pop("engine", "standard"),
        "batch": batch,
        "variant": variant,
        "submit_date": extra.pop("submit_date", "2026-10-01"),
        "done": True,
        **extra,
    }
    p = outputs / pid
    p.mkdir(parents=True, exist_ok=True)
    (p / "selection.json").write_text(json.dumps(sel, ensure_ascii=False), encoding="utf-8")
    return sel


def _collage_manifest(pid: str, batch: str, variant: int, template_id: str, **meta_kw):
    return TemplateRunManifest(
        product_id=pid,
        batch_stamp=batch,
        variant=variant,
        engine="collage",
        source_pages=(1,),
        artifacts=(
            TemplateArtifact(1, f"{pid}/collage/{batch}/v{variant}/01.png", "done"),
        ),
        template_id=template_id,
        template_sha256="a" * 64,
        seed=1,
        options={},
        template_metadata=meta_kw.get("template_metadata", {}),
        status="done",
        capabilities={},
    )


def _install_collage(outputs, pid, batch, variant, template_id, *, label=None, designer=False):
    vdir = outputs / pid / "collage" / batch / f"v{variant}"
    vdir.mkdir(parents=True, exist_ok=True)
    (vdir / "01.png").write_bytes(b"x")
    manifest = _collage_manifest(pid, batch, variant, template_id)
    write_manifest_atomic(vdir / "meta.json", manifest)
    tpl = {"id": template_id, "engine": "designer_ai" if designer else "collage"}
    if label is not None:
        tpl["label"] = label
    (vdir / "template.json").write_text(json.dumps(tpl), encoding="utf-8")


def _layer_meta(outputs, pid, page, variant, batch, meta: dict):
    stem = f"{pid}_p{page}_v{variant}_{batch}"
    save_meta(pid, stem, meta)


# ── resolve_attribution：collage / designer / label ─────────────────────────


def test_resolve_collage_label_from_template_json(dirs):
    outputs, _ = dirs
    pid, batch, var = "c1", "20261001_120000", 1
    _install_collage(outputs, pid, batch, var, "tpl-a", label="粉色日志")
    sel = {"engine": "collage", "batch": batch, "variant": var}
    attr = review_stats.resolve_attribution(pid, sel)
    assert attr == {"kind": "collage", "template_id": "tpl-a", "label": "粉色日志"}


def test_resolve_collage_label_falls_back_to_id(dirs):
    outputs, _ = dirs
    pid, batch, var = "c2", "20261001_120000", 1
    _install_collage(outputs, pid, batch, var, "tpl-only-id")
    sel = {"engine": "collage", "batch": batch, "variant": var}
    attr = review_stats.resolve_attribution(pid, sel)
    assert attr["label"] == "tpl-only-id"
    assert attr["kind"] == "collage"


def test_resolve_designer_ai_kind(dirs):
    outputs, _ = dirs
    pid, batch, var = "d1", "20261001_120000", 1
    _install_collage(outputs, pid, batch, var, "des-tpl", label="设计台模板", designer=True)
    sel = {"engine": "collage", "batch": batch, "variant": var}
    attr = review_stats.resolve_attribution(pid, sel)
    assert attr["kind"] == "designer"
    assert attr["template_id"] == "des-tpl"


def test_resolve_manifest_missing_unknown(dirs):
    outputs, _ = dirs
    pid = "m0"
    sel = {"engine": "collage", "batch": "20261001_120000", "variant": 1}
    attr = review_stats.resolve_attribution(pid, sel)
    assert attr == {"kind": "unknown", "reason": "manifest_missing"}


# ── standard：众数 / 平票 / layout / 缺 engine ───────────────────────────────


def test_resolve_standard_mode_and_layout(dirs):
    outputs, _ = dirs
    pid, batch, var = "s1", "20261001_120000", 2
    _layer_meta(outputs, pid, 1, var, batch, {
        "text_style_id": "ts-b", "bg_prompt_id": "bg-1", "frame_style_id": "fr-1",
        "font_id": "f-1", "grade_id": "7", "headline_mode": "auto", "layout_id": "lay-a",
    })
    _layer_meta(outputs, pid, 2, var, batch, {
        "text_style_id": "ts-a", "bg_prompt_id": "bg-1", "frame_style_id": "fr-1",
        "font_id": "f-1", "grade_id": "7", "headline_mode": "auto", "layout_id": "lay-b",
    })
    _layer_meta(outputs, pid, 3, var, batch, {
        "text_style_id": "ts-a", "bg_prompt_id": "bg-1", "frame_style_id": "fr-1",
        "font_id": "f-1", "grade_id": "7", "headline_mode": "auto", "layout_id": "lay-a",
    })
    sel = {"engine": "standard", "batch": batch, "variant": var}
    attr = review_stats.resolve_attribution(pid, sel)
    assert attr["kind"] == "standard"
    dims = attr["dims"]
    assert dims["text_style"] == ["ts-a"]  # 2 vs 1
    assert dims["bg_prompt"] == ["bg-1"]
    assert sorted(dims["layout"]) == ["lay-a", "lay-b"]


def test_resolve_standard_tie_lexicographic(dirs):
    outputs, _ = dirs
    pid, batch, var = "s2", "20261001_120000", 1
    _layer_meta(outputs, pid, 1, var, batch, {"font_id": "font-z"})
    _layer_meta(outputs, pid, 2, var, batch, {"font_id": "font-a"})
    sel = {"engine": "standard", "batch": batch, "variant": var}
    attr = review_stats.resolve_attribution(pid, sel)
    assert attr["dims"]["font"] == ["font-a"]


def test_resolve_standard_all_missing_recorded(dirs):
    outputs, _ = dirs
    pid, batch, var = "s3", "20261001_120000", 1
    _layer_meta(outputs, pid, 1, var, batch, {})
    sel = {"engine": "standard", "batch": batch, "variant": var}
    attr = review_stats.resolve_attribution(pid, sel)
    for key in review_stats.STANDARD_DIM_KEYS:
        assert attr["dims"][key] == ["(未记录)"]


def test_resolve_standard_no_layers_unknown(dirs):
    outputs, _ = dirs
    pid = "s4"
    sel = {"engine": "standard", "batch": "20261001_120000", "variant": 1}
    attr = review_stats.resolve_attribution(pid, sel)
    assert attr == {"kind": "unknown", "reason": "layers_missing"}


def test_resolve_old_selection_without_engine(dirs):
    outputs, _ = dirs
    pid, batch, var = "s5", "20261001_120000", 1
    _layer_meta(outputs, pid, 1, var, batch, {"text_style_id": "x"})
    sel = {"batch": batch, "variant": var}
    attr = review_stats.resolve_attribution(pid, sel)
    assert attr["kind"] == "standard"


# ── collect_samples：日期 / 撤销 / skipped / meta ───────────────────────────


def test_collect_samples_date_range_and_revoked(dirs):
    outputs, uploads = dirs
    _write_project(uploads, "a1", name="Alpha")
    _write_selection(
        outputs, "a1", "b", 1, engine="collage", submit_date="2026-10-05",
        review={"status": "approved", "raw": "是"},
    )
    _write_selection(outputs, "a2", "b", 1, submit_date="2026-09-01")
    _write_selection(outputs, "a3", "b", 1, submit_date="2026-10-20")
    # 撤销：仅 review
    p = outputs / "revoked"
    p.mkdir()
    (p / "selection.json").write_text(json.dumps({"review": {"status": "pending", "raw": ""}}), encoding="utf-8")

    samples, skipped = review_stats.collect_samples(date_from="2026-10-01", date_to="2026-10-15")
    assert skipped == 0
    pids = {s["product_id"] for s in samples}
    assert pids == {"a1"}
    assert samples[0]["name"] == "Alpha"
    assert samples[0]["status"] == "approved"


def test_collect_samples_requires_pass_value_and_skips_standard(dirs):
    outputs, uploads = dirs
    _write_project(uploads, "empty")
    _write_selection(outputs, "empty", "b", 1, engine="collage", submit_date="2026-10-01")
    _write_selection(
        outputs, "std", "b", 1, engine="standard", submit_date="2026-10-01",
        review={"status": "approved", "raw": "是"},
    )
    _write_selection(
        outputs, "old", "b", 1, engine="collage", submit_date="2026-07-31",
        review={"status": "approved", "raw": "是"},
    )
    _write_selection(
        outputs, "hit", "b", 1, engine="collage", submit_date="2026-08-01",
        review={"status": "rejected", "raw": "否", "returned": True},
    )
    loose = outputs / "loose"
    loose.mkdir()
    (loose / "selection.json").write_text(
        json.dumps({"review": {"status": "approved", "raw": "是"}}, ensure_ascii=False),
        encoding="utf-8",
    )
    _write_project(uploads, "loose", name="未选")

    samples, _ = review_stats.collect_samples()
    # 不设起始日期：7 月有过审结论的 collage 也计入。未选套单独归类。按 submit_date 倒序。
    by_id = {s["product_id"]: s for s in samples}
    assert set(by_id) == {"hit", "old", "loose"}
    assert by_id["loose"]["attribution"] == {"kind": "unselected"}
    ranged, _ = review_stats.collect_samples(date_from="2026-08-01", date_to="2026-08-31")
    assert all(s["product_id"] != "loose" for s in ranged)
    assert [s["product_id"] for s in samples if s["product_id"] != "loose"] == ["hit", "old"]
    hit = next(s for s in samples if s["product_id"] == "hit")
    assert hit["status"] == "rejected"
    assert hit["returned"] is True


def test_collect_samples_skips_bad_project(monkeypatch, dirs):
    outputs, uploads = dirs
    _write_project(uploads, "good")
    _write_selection(
        outputs, "good", "b", 1, engine="collage", submit_date="2026-10-02",
        review={"status": "approved", "raw": "是"},
    )
    _write_selection(outputs, "bad", "b", 1)

    def _boom(pid):
        if pid == "bad":
            raise RuntimeError("parse fail")
        return {"name": "N", "package_name": ""}

    monkeypatch.setattr(review_stats.project_store, "_load_project", _boom)
    samples, skipped = review_stats.collect_samples()
    assert len(samples) == 1
    assert samples[0]["product_id"] == "good"
    assert skipped == 1


# ── aggregate：过审率 / 未知状态 / 排序 / standard_dims ─────────────────────


def _sample(pid, status, attr, submit_date="2026-10-01", returned=False):
    return {
        "product_id": pid,
        "name": pid,
        "package_name": "",
        "submit_date": submit_date,
        "status": status,
        "raw": "",
        "returned": returned,
        "attribution": attr,
    }


def test_aggregate_rate_counts_yes_over_yes_and_no():
    samples = [
        _sample("a", "approved", {"kind": "collage", "template_id": "t1", "label": "T1"}),
        _sample("b", "approved", {"kind": "collage", "template_id": "t1", "label": "T1"}, returned=True),
        _sample("c", "rejected", {"kind": "collage", "template_id": "t1", "label": "T1"}),
        _sample("d", "pending", {"kind": "collage", "template_id": "t2", "label": "T2"}),
    ]
    agg = review_stats.aggregate(samples)
    row = next(g for g in agg["groups"] if g["key"] == "t1")
    assert row["counts"] == {"approved": 2, "rejected": 1, "returned": 1}
    assert row["decided"] == 3
    assert row["rate"] == round(2 / 3, 3)
    assert row["apps"][1]["returned"] is True

    row2 = next(g for g in agg["groups"] if g["key"] == "t2")
    assert row2["decided"] == 0
    assert row2["rate"] is None


def test_aggregate_unknown_group_always_last_despite_high_rate():
    """未知归属行固定置底，不因 rate=1.0 排到前面。"""
    samples = [
        _sample("u1", "approved", {"kind": "unknown", "reason": "manifest_missing"}),
        _sample("u2", "approved", {"kind": "unknown", "reason": "layers_missing"}),
        _sample("low", "rejected", {"kind": "collage", "template_id": "low", "label": "L"}),
        _sample("high", "approved", {"kind": "collage", "template_id": "high", "label": "H"}),
    ]
    agg = review_stats.aggregate(samples)
    keys = [g["key"] for g in agg["groups"]]
    unk = next(g for g in agg["groups"] if g["key"] == "unknown")
    assert unk["rate"] == 1.0
    assert keys[-1] == "unknown"
    assert keys.index("high") < keys.index("unknown")


def test_aggregate_groups_sort_by_rate():
    samples = [
        _sample("a", "approved", {"kind": "collage", "template_id": "low", "label": "L"}),
        _sample("b", "rejected", {"kind": "collage", "template_id": "low", "label": "L"}),
        _sample("c", "approved", {"kind": "collage", "template_id": "high", "label": "H"}),
        _sample("d", "pending", {"kind": "collage", "template_id": "none", "label": "N"}),
    ]
    agg = review_stats.aggregate(samples)
    keys = [g["key"] for g in agg["groups"]]
    assert keys.index("high") < keys.index("low")
    assert keys.index("low") < keys.index("none")
    assert agg["groups"][-1]["rate"] is None


def test_aggregate_unselected_is_its_own_row():
    samples = [
        _sample("u", "approved", {"kind": "unselected"}),
        _sample("c", "rejected", {"kind": "collage", "template_id": "t", "label": "T"}),
    ]
    agg = review_stats.aggregate(samples)
    row = next(g for g in agg["groups"] if g["key"] == "unselected")
    assert row["label"] == "未选套"
    assert row["kind"] == "unselected"
    assert row["counts"]["approved"] == 1
    assert all(g["key"] != "unknown" for g in agg["groups"])


def test_aggregate_omits_standard_keeps_unknown():
    samples = [
        _sample("s", "approved", {
            "kind": "standard",
            "dims": {k: ["v1"] for k in review_stats.STANDARD_DIM_KEYS},
        }),
        _sample("u", "rejected", {"kind": "unknown", "reason": "manifest_missing"}),
    ]
    agg = review_stats.aggregate(samples)
    assert all(g["key"] != "standard" for g in agg["groups"])
    unk = next(g for g in agg["groups"] if g["key"] == "unknown")
    assert unk["label"] == "未知归属"
    assert unk["apps"][0]["reason"] == "manifest_missing"
    assert all(agg["standard_dims"][k] == [] for k in review_stats.STANDARD_DIM_KEYS)


def test_aggregate_standard_dims_kind_and_layout_multi():
    dims = {k: ["(未记录)"] for k in review_stats.STANDARD_DIM_KEYS}
    dims["layout"] = ["lay-a", "lay-b"]
    dims["text_style"] = ["ts-1"]
    samples = [
        _sample("s1", "approved", {"kind": "standard", "dims": dict(dims)}),
    ]
    agg = review_stats.aggregate(samples)
    assert agg["groups"] == []
    assert agg["standard_dims"]["layout"] == []
    assert agg["standard_dims"]["text_style"] == []


def test_aggregate_empty_standard_dims_keys():
    agg = review_stats.aggregate([])
    assert set(agg["standard_dims"].keys()) == set(review_stats.STANDARD_DIM_KEYS)
    assert all(agg["standard_dims"][k] == [] for k in review_stats.STANDARD_DIM_KEYS)
    assert agg["groups"] == []
