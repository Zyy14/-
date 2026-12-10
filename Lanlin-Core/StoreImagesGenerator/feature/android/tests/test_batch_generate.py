"""_generate_product_images 回归测试。

守卫抽取重构：行为与原 _run_job 内核一致——variant 外层、page 内层，
每格调用一次 generate_single，on_result 回调同次数。
"""

from __future__ import annotations

import pytest

import app as app_module


def _stub_success(product, page, **kwargs):
    """打桩 generate_single：不调 Vertex AI，返回成功结果。"""
    return {
        "ok": True,
        "path": f"/fake/{product['id']}_{page['index']}_{kwargs.get('variant')}.png",
        "filename": "fake.png",
        "page_index": page["index"],
        "variant": kwargs.get("variant"),
        "batch_stamp": kwargs.get("batch_stamp"),
    }


def _make_product(pid="p1", n_pages=4):
    """构造一个含 n_pages 页的项目字典。

    每页带上 overrides 字段，模拟建项目时写入 meta 的「五项全关」默认
    （见 app.BATCH_DEFAULT_PAGE_OVERRIDE）。批量路径回落读取它。
    """
    return {
        "id": pid,
        "name": pid,
        "type": "App",
        "pages": [
            {
                "index": i, "page": f"图{i}", "title": f"t{i}",
                "file": f"src_{i}.png",
                "overrides": dict(app_module.BATCH_DEFAULT_PAGE_OVERRIDE),
            }
            for i in range(1, n_pages + 1)
        ],
    }


def test_generate_product_images_calls_once_per_variant_page(monkeypatch):
    """variants×pages 网格：每格调用一次 generate_single，on_result 回调同次数。"""
    monkeypatch.setattr(app_module.generator, "generate_single", _stub_success)

    product = _make_product(n_pages=4)
    seen = []
    results = app_module._generate_product_images(
        product,
        variants=2,
        page_indexes=[1, 2, 3, 4],
        batch_stamp="20260612_000000000000",
        model=None,
        color_family=None,
        layout_id="centered_top",
        background_source="ai",
        page_overrides=None,
        on_result=lambda res: seen.append(res),
    )

    assert len(results) == 2 * 4
    assert len(seen) == 2 * 4
    assert all(r["ok"] for r in results)
    # 顺序契约：variant 外层、page 内层。画廊依赖此顺序做「新1 新2 新3 新4」对应，
    # 批量路径即将复用本函数，故在此锁定，防止静默回归。
    assert [(r["variant"], r["page_index"]) for r in results] == [
        (0, 1), (0, 2), (0, 3), (0, 4),
        (1, 1), (1, 2), (1, 3), (1, 4),
    ]


def test_generate_product_images_layout_by_page_overrides(monkeypatch):
    """layout_id_by_page 命中页用映射布局，缺映射页回落统一 layout_id。"""
    seen: dict[int, str] = {}

    def _capture(product, page, **kwargs):
        seen[page["index"]] = kwargs.get("layout_id")
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    product = _make_product(n_pages=4)
    app_module._generate_product_images(
        product,
        variants=1,
        page_indexes=[1, 2, 3, 4],
        batch_stamp="20260612_000000000000",
        model=None,
        color_family=None,
        layout_id="centered_top",          # 缺省回落
        layout_id_by_page={1: "phone_bottom", 3: "phone_bottom"},
        background_source="ai",
    )

    # 映射命中的页用映射值；未命中的页回落统一 layout_id。
    assert seen == {
        1: "phone_bottom", 2: "centered_top",
        3: "phone_bottom", 4: "centered_top",
    }


def test_generate_product_images_respects_page_indexes(monkeypatch):
    """page_indexes 过滤：只生成被选中的页。"""
    monkeypatch.setattr(app_module.generator, "generate_single", _stub_success)

    product = _make_product(n_pages=4)
    results = app_module._generate_product_images(
        product,
        variants=1,
        page_indexes=[1, 3],
        batch_stamp="20260612_000000000000",
        model=None,
        color_family=None,
        layout_id="centered_top",
        background_source="ai",
    )

    assert len(results) == 2
    assert sorted(r["page_index"] for r in results) == [1, 3]


# ---------- Task 6: 批量托管串行生成 /api/batch_generate + /api/batch_job ----------

import time

from core.layouts import list_layouts


def _wait_done(client, batch_id, timeout=5.0):
    """轮询 /api/batch_job/<id> 直到 status in (done, error)，返回最终 JSON。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/api/batch_job/{batch_id}")
        assert resp.status_code == 200, resp.get_json()
        job = resp.get_json()
        if job.get("status") in ("done", "error"):
            return job
        time.sleep(0.02)
    raise AssertionError(f"batch job {batch_id} 未在 {timeout}s 内结束")


def _wait_terminal(client, batch_id, timeout=5.0):
    """轮询任务直到进入任一终态。"""
    deadline = time.time() + timeout
    terminal = {"done", "error", "paused", "canceled", "interrupted"}
    while time.time() < deadline:
        resp = client.get(f"/api/batch_job/{batch_id}")
        assert resp.status_code == 200, resp.get_json()
        job = resp.get_json()
        if job.get("status") in terminal:
            return job
        time.sleep(0.02)
    raise AssertionError(f"batch job {batch_id} 未在 {timeout}s 内进入终态")


def test_batch_generate_progress_accumulates(monkeypatch):
    """两个项目各 4 页 ×1 方案 = 8 张图，进度累加到 done。"""
    monkeypatch.setattr(app_module.generator, "generate_single", _stub_success)

    metas = {"pa": _make_product("pa", 4), "pb": _make_product("pb", 4)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["pa", "pb"], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    batch_id = resp.get_json()["batch_job_id"]

    job = _wait_done(client, batch_id)
    assert job["status"] == "done"
    # 统一进度 schema：total/done 为图片级总数，items 为按项目拆的子项。
    assert job["total"] == 8
    assert job["done"] == 8
    done_items = [it for it in job["items"] if it["status"] in ("done", "error")]
    assert len(done_items) == 2
    # 内部参数（_ 前缀）不应泄漏到对外 JSON
    assert "_variants" not in job
    assert "_model" not in job
    assert "_color_family" not in job
    # finished_at 为数值 epoch（与 _run_job 一致，画廊排序依赖数值）
    assert isinstance(job["finished_at"], (int, float))


def test_batch_generate_random_layout_is_valid(monkeypatch):
    """每个项目随机挑一个 layout，传给 generate_single 的 layout_id 必须合法。"""
    captured = []

    def _capture(product, page, **kwargs):
        captured.append(kwargs.get("layout_id"))
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    metas = {"pa": _make_product("pa", 2)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["pa"], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    batch_id = resp.get_json()["batch_job_id"]

    _wait_done(client, batch_id)
    valid = {l["id"] for l in list_layouts()}
    assert captured, "未捕获到任何 layout_id"
    assert all(lid in valid for lid in captured), captured


def test_batch_generate_alternates_layout_pair_per_page(monkeypatch):
    """手机位置上下错开：抽中配对时，同一项目内逐页在该对两成员间交替。"""
    import random as _random

    captured: dict[int, str] = {}

    def _capture(product, page, **kwargs):
        captured[page["index"]] = kwargs.get("layout_id")
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    # 强制抽中配对：layout_choices 是「str 单布局 + tuple 配对」混合列表，唯一
    # 含 tuple 的 random.choice 调用即布局抽取——命中则返回第一个配对；其余
    # random.choice 调用（文字样式/背景）委托真随机，不受影响。
    real_choice = _random.choice

    def _choice(seq):
        if any(isinstance(x, tuple) for x in seq):
            return next(x for x in seq if isinstance(x, tuple))
        return real_choice(seq)

    monkeypatch.setattr(app_module.random, "choice", _choice)

    pair = app_module.BATCH_LAYOUT_PAIRS[0]

    metas = {"pa": _make_product("pa", 4)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["pa"], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    _wait_done(client, resp.get_json()["batch_job_id"])

    # 逐页应在配对两成员间交替（起始成员随机，故不锁定具体首项）：
    # 1、3 同一成员，2、4 同另一成员，两两不同，且恰为该对两成员。
    assert captured[1] == captured[3]
    assert captured[2] == captured[4]
    assert captured[1] != captured[2]
    assert {captured[1], captured[2]} == set(pair), (captured, pair)


def test_batch_generate_follows_fixed_layout_sequence_per_page(monkeypatch):
    """固定按页序列：抽中 BATCH_LAYOUT_SEQUENCES 的 list 时，逐页严格照序列展开、不翻转。"""
    import random as _random

    captured: dict[int, str] = {}

    def _capture(product, page, **kwargs):
        captured[page["index"]] = kwargs.get("layout_id")
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    # 强制抽中固定序列：布局候选池是唯一含非 str（tuple 配对 / list 序列）的池。
    # 命中含 list 的 choice 调用即布局抽取——返回第一条序列；其余（文字/背景）走真随机。
    real_choice = _random.choice
    seq = app_module.BATCH_LAYOUT_SEQUENCES[0]

    def _choice(pool):
        if any(isinstance(x, list) for x in pool):
            return next(x for x in pool if isinstance(x, list))
        return real_choice(pool)

    monkeypatch.setattr(app_module.random, "choice", _choice)

    metas = {"pa": _make_product("pa", 4)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["pa"], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    _wait_done(client, resp.get_json()["batch_job_id"])

    # 逐页严格等于序列（不翻转）：页 i 用 seq[(i-1) % len]。
    for idx in (1, 2, 3, 4):
        assert captured[idx] == seq[(idx - 1) % len(seq)], (captured, seq)


def _find_extend_sequence():
    """从 scheduler 真相源找出包含「延伸页 + 接收页」的跨页序列。

    判据：序列里同时含 phone_extends_next 与 phone_extends_from_prev 的布局。
    找不到（配置被移除）则返回 None，让调用方 skip。
    """
    from core.layouts import get_layout
    for seq in app_module.scheduler.resolve_layout_pool(None):
        if not isinstance(seq, list):
            continue
        has_next = any(
            getattr(get_layout(m), "phone_extends_next", False) for m in seq
        )
        has_prev = any(
            getattr(get_layout(m), "phone_extends_from_prev", False) for m in seq
        )
        if has_next and has_prev:
            return seq
    return None


def test_batch_generate_pairs_extend_and_receive_across_pages(monkeypatch):
    """跨页连续构图：抽中延伸序列时，layout_id_by_page 把延伸布局排到前页、接收
    布局排到相邻后页（1→2、3→4），且接收页拿到「上一页 layout_id + 上一页截图」。"""
    import random as _random
    from core.layouts import get_layout

    ext_seq = _find_extend_sequence()
    assert ext_seq is not None, "BATCH_LAYOUT_SEQUENCES 缺少延伸+接收成对序列"

    # 捕获每页收到的 layout_id 与跨页接续参数（prev_extend_*）。
    captured: dict[int, dict] = {}

    def _capture(product, page, **kwargs):
        captured[page["index"]] = {
            "layout_id": kwargs.get("layout_id"),
            "prev_extend_layout_id": kwargs.get("prev_extend_layout_id"),
            "prev_extend_shot": kwargs.get("prev_extend_shot"),
            "prev_extend_page_index": kwargs.get("prev_extend_page_index"),
        }
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    # 强制抽中该延伸序列：布局候选池是唯一含 list 序列的池。命中含 list 的 choice
    # 调用即布局抽取——返回目标延伸序列；其余（文字/背景）走真随机。
    real_choice = _random.choice

    def _choice(pool):
        if ext_seq in pool:
            return ext_seq
        return real_choice(pool)

    monkeypatch.setattr(app_module.random, "choice", _choice)

    metas = {"pa": _make_product("pa", 4)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["pa"], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    _wait_done(client, resp.get_json()["batch_job_id"])

    expected = [ext_seq[index % len(ext_seq)] for index in range(4)]
    assert [captured[index]["layout_id"] for index in range(1, 5)] == expected

    # 实际接收页拿到上一页 layout_id = 延伸布局 + 上一页页索引 index-1
    # （供合成阶段据「上一页布局 + 上一页截图」纯算重建右溢半边）。截图路径的按页
    # 透传由 test_generate_product_images_wires_prev_shot_by_index 单独锁定——本 e2e
    # 走 _project_to_product，_make_product 无磁盘文件故 shot 解析为 None，不在此断言。
    receivers = [
        index for index, layout_id in enumerate(expected, start=1)
        if getattr(get_layout(layout_id), "phone_extends_from_prev", False)
    ]
    assert receivers
    for recv in receivers:
        prev = recv - 1
        assert getattr(get_layout(expected[prev - 1]), "phone_extends_next", False)
        assert captured[recv]["prev_extend_layout_id"] == expected[prev - 1], captured[recv]
        assert captured[recv]["prev_extend_page_index"] == prev


def test_generate_product_images_wires_prev_shot_by_index(monkeypatch):
    """按页透传上一页截图：接收页收到的 prev_extend_shot 恰为 index-1 页的
    screenshot，页 1（无上一页）为 None。"""
    seen: dict[int, tuple] = {}

    def _capture(product, page, **kwargs):
        seen[page["index"]] = (
            kwargs.get("prev_extend_shot"),
            kwargs.get("prev_extend_page_index"),
        )
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    product = _make_product(n_pages=4)
    for p in product["pages"]:
        p["screenshot"] = f"/abs/shot_{p['index']}.png"

    app_module._generate_product_images(
        product, variants=1, page_indexes=[1, 2, 3, 4],
        batch_stamp="20260715_000000000000",
        layout_id="centered_top",
        background_source="ai",
        page_overrides=None,
    )

    assert seen[1] == (None, 0)              # 页 1 无上一页 → None
    assert seen[2] == ("/abs/shot_1.png", 1)
    assert seen[3] == ("/abs/shot_2.png", 2)
    assert seen[4] == ("/abs/shot_3.png", 3)


def test_batch_generate_one_project_fails_others_continue(monkeypatch):
    """单项目失败不应让整个批次崩溃，其余项目照常完成。"""
    def _maybe_fail(product, page, **kwargs):
        if product["id"] == "pa":
            raise RuntimeError("boom")
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _maybe_fail)

    metas = {"pa": _make_product("pa", 2), "pb": _make_product("pb", 2)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["pa", "pb"], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    batch_id = resp.get_json()["batch_job_id"]

    job = _wait_done(client, batch_id)
    assert job["status"] == "done"
    # 统一 schema：子项按项目放进 items，key=pid。
    items = {it["key"]: it for it in job["items"]}
    assert items["pa"]["status"] == "error"
    assert items["pb"]["ok_count"] == 2


def test_batch_generate_passes_converted_product_to_generator(tmp_path, monkeypatch):
    """回归：批量必须像单项目一样先 _project_to_product 转换，
    让 generate_single 收到绝对的 page["screenshot"] 与解析后的 background_global。
    直接喂 raw meta 会导致截图层为空、上传背景失效却仍报 ok（静默错误）。"""
    import json as _json
    import config as config_mod

    # 把项目存储重定向到 tmp_path，_project_dir / _project_to_product 依赖它
    monkeypatch.setattr(config_mod, "UPLOADS_DIR", tmp_path)

    # 在磁盘上真造一个项目：meta.json + 一张截图 + 一张全局背景
    pid = "convproj"
    proj_dir = tmp_path / pid
    proj_dir.mkdir(parents=True, exist_ok=True)
    (proj_dir / "src_1.png").write_bytes(b"shot")
    (proj_dir / "bg_global.png").write_bytes(b"bg")
    meta = {
        "id": pid,
        "name": "ConvApp",
        "type": "App",
        "pages": [{"index": 1, "page": "图1", "title": "t1", "file": "src_1.png"}],
        "background_global": "bg_global.png",
        "background_source": "upload",
    }
    (proj_dir / "meta.json").write_text(_json.dumps(meta), encoding="utf-8")

    captured = {}

    def _capture(product, page, **kwargs):
        captured["screenshot"] = page.get("screenshot")
        captured["bg_global"] = product.get("background_global")
        captured["background_source"] = kwargs.get("background_source")
        captured["intro"] = product.get("intro")
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": [pid], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    job = _wait_done(client, batch_id=resp.get_json()["batch_job_id"])
    assert job["status"] == "done"

    # 截图被解析成磁盘上真实存在的绝对路径（不是 None、不是裸文件名）
    assert captured["screenshot"] == str(proj_dir / "src_1.png")
    # 全局背景被重写成绝对路径，且批量据此走 upload 背景
    assert captured["bg_global"] == str(proj_dir / "bg_global.png")
    assert captured["background_source"] == "upload"
    # intro 非空（单项目路径有，raw meta 没有）
    assert captured["intro"]


# ---------- 批量初始化随机：文字样式 / 背景描述 / 模特默认关闭 ----------

from core.text_style import list_text_styles
from core.bg_prompt import list_bg_prompts


def test_batch_generate_randomizes_text_style_and_bg_prompt(monkeypatch):
    """无显式文字样式时逐项目随机挑合法 text_style_id；走 AI 背景时随机挑合法
    bg_prompt_id；批量不再强制下发默认 override，generate_single 收到的 overrides
    即该页 meta 自带的 page["overrides"]（回落分支）。"""
    captured = []

    def _capture(product, page, **kwargs):
        captured.append({
            "text_style_id": kwargs.get("text_style_id"),
            "bg_prompt_id": kwargs.get("bg_prompt_id"),
            "background_source": kwargs.get("background_source"),
            "overrides": kwargs.get("overrides"),
        })
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    # 多项目放大随机覆盖面；项目无上传背景 → 走 AI 背景。
    metas = {f"p{i}": _make_product(f"p{i}", 4) for i in range(6)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": list(metas), "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    _wait_done(client, batch_id=resp.get_json()["batch_job_id"])

    assert captured, "未捕获到任何生成调用"
    valid_styles = {t["id"] for t in list_text_styles()}
    valid_bg = {b["id"] for b in list_bg_prompts()}
    for c in captured:
        # 文字样式随机但必须合法
        assert c["text_style_id"] in valid_styles, c
        # 无上传背景 → AI 背景，且随机挑了一个合法的背景描述
        assert c["background_source"] == "ai"
        assert c["bg_prompt_id"] in valid_bg, c
        # 批量不强制下发默认，generate_single 收到的 overrides 即页 meta 自带的
        # page["overrides"]（这里是建项目时写入的五项全关默认）。
        assert c["overrides"] == app_module.BATCH_DEFAULT_PAGE_OVERRIDE, c


def test_batch_generate_explicit_text_style_overrides_random(monkeypatch):
    """请求显式带 text_style 时全批沿用该样式，不随机。"""
    captured = []

    def _capture(product, page, **kwargs):
        captured.append(kwargs.get("text_style_id"))
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    metas = {f"p{i}": _make_product(f"p{i}", 2) for i in range(4)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    forced = list_text_styles()[-1]["id"]  # 取一个非默认的样式作显式值
    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": list(metas), "variants": 1, "text_style": forced,
    })
    assert resp.status_code == 200, resp.get_json()
    _wait_done(client, batch_id=resp.get_json()["batch_job_id"])

    assert captured, "未捕获到任何生成调用"
    assert all(s == forced for s in captured), captured


def test_batch_generate_explicit_layout_overrides_random(monkeypatch):
    """请求显式带 layout 时全批全页沿用该布局，不随机（新增强制维度）。"""
    captured = []

    def _capture(product, page, **kwargs):
        captured.append(kwargs.get("layout_id"))
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    metas = {f"p{i}": _make_product(f"p{i}", 4) for i in range(4)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    forced = list_layouts()[-1]["id"]  # 取一个非默认布局作显式值
    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": list(metas), "variants": 1, "layout": forced,
    })
    assert resp.status_code == 200, resp.get_json()
    _wait_done(client, batch_id=resp.get_json()["batch_job_id"])

    assert captured, "未捕获到任何生成调用"
    assert all(lid == forced for lid in captured), captured


def test_batch_generate_explicit_bg_prompt_overrides_random(monkeypatch):
    """请求显式带 bg_prompt 时全批沿用该背景描述，不随机（新增强制维度）。"""
    captured = []

    def _capture(product, page, **kwargs):
        captured.append(kwargs.get("bg_prompt_id"))
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    metas = {f"p{i}": _make_product(f"p{i}", 4) for i in range(4)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    forced = list_bg_prompts()[-1]["id"]  # 取一个非默认背景描述作显式值
    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": list(metas), "variants": 1, "bg_prompt": forced,
    })
    assert resp.status_code == 200, resp.get_json()
    _wait_done(client, batch_id=resp.get_json()["batch_job_id"])

    assert captured, "未捕获到任何生成调用"
    assert all(b == forced for b in captured), captured
    """项目页带自定义 overrides 时，批量按其原样下传给 generate_single。"""
    seen: dict[int, dict | None] = {}

    def _capture(product, page, **kwargs):
        seen[page["index"]] = kwargs.get("overrides")
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    product = _make_product("p1", 2)
    # 第 1 页自定义开启标题，第 2 页沿用默认五项全关
    product["pages"][0]["overrides"] = {"headline": "on"}
    metas = {"p1": product}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["p1"], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    _wait_done(client, batch_id=resp.get_json()["batch_job_id"])

    # 第 1 页原样下传自定义 override，第 2 页下传其默认 override
    assert seen[1] == {"headline": "on"}, seen
    assert seen[2] == app_module.BATCH_DEFAULT_PAGE_OVERRIDE, seen


def test_batch_generate_page_without_overrides_passes_none(monkeypatch):
    """页无 overrides 字段时，generate_single 收到 overrides=None（回落到全默认 on）。"""
    seen: dict[int, dict | None] = {}

    def _capture(product, page, **kwargs):
        seen[page["index"]] = kwargs.get("overrides")
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    product = _make_product("p1", 2)
    # 模拟旧项目页：无 overrides 字段
    for pg in product["pages"]:
        pg.pop("overrides", None)
    metas = {"p1": product}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["p1"], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    _wait_done(client, batch_id=resp.get_json()["batch_job_id"])

    assert seen, "未捕获到任何生成调用"
    assert all(ov is None for ov in seen.values()), seen


# ---------- 套级(variant-level)随机化：每套 layout/text_style/font/bg/配色各不相同 ----------


def _capture_by_variant(monkeypatch):
    """打桩 generate_single，按 variant 聚合每套的 layout/text/font/bg/palette。"""
    by_variant: dict[int, dict] = {}

    def _capture(product, page, **kwargs):
        v = kwargs.get("variant")
        by_variant.setdefault(v, {
            "layout_id": kwargs.get("layout_id"),
            "text_style_id": kwargs.get("text_style_id"),
            "font_id": kwargs.get("font_id"),
            "bg_prompt_id": kwargs.get("bg_prompt_id"),
            "palette_index": kwargs.get("palette_index"),
        })
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)
    return by_variant


def test_pick_variant_styles_auto_distinct_across_variants():
    """auto 维度：池足够大(≥variants)时，三套的各维度互不相同。"""
    from core.text_style import list_text_styles as _lts
    from core.bg_prompt import list_bg_prompts as _lbp
    from core.fonts import valid_font_ids as _vfi
    from core.layouts import list_layouts as _ll

    pages = [{"index": i} for i in range(1, 5)]
    layout_ids = [l["id"] for l in _ll()]
    vs = app_module._pick_variant_styles(
        3,
        layout_choices=list(layout_ids),          # 纯单布局池，无配对
        valid_ids=set(layout_ids),
        pages=pages,
        text_style_pool=[t["id"] for t in _lts()],
        font_pool=_vfi(),
        bg_prompt_pool=[b["id"] for b in _lbp()],
        background_source="ai",
        forced_text_style=None,
        forced_font=None,
        color_family="auto",
    )
    assert len(vs) == 3
    for key in ("layout_id", "text_style_id", "font_id", "bg_prompt_id", "palette_index"):
        vals = [v[key] for v in vs]
        assert len(set(vals)) == 3, (key, vals)


def test_pick_variant_styles_explicit_text_style_uniform():
    """显式文字样式：全套沿用该值，不随机。"""
    from core.layouts import list_layouts as _ll

    pages = [{"index": i} for i in range(1, 5)]
    layout_ids = [l["id"] for l in _ll()]
    vs = app_module._pick_variant_styles(
        3,
        layout_choices=list(layout_ids),
        valid_ids=set(layout_ids),
        pages=pages,
        text_style_pool=["a", "b", "c", "d"],
        font_pool=[],
        bg_prompt_pool=[],
        background_source="ai",
        forced_text_style="fixed_style",
        forced_font=None,
        color_family="auto",
    )
    assert all(v["text_style_id"] == "fixed_style" for v in vs), vs


def test_pick_variant_styles_explicit_color_family_uniform():
    """显式命名色系：全套配色同值（resolve_palette_index 命名色系确定性）。"""
    from core.layouts import list_layouts as _ll
    import generator as _gen

    pages = [{"index": i} for i in range(1, 5)]
    layout_ids = [l["id"] for l in _ll()]
    vs = app_module._pick_variant_styles(
        3,
        layout_choices=list(layout_ids),
        valid_ids=set(layout_ids),
        pages=pages,
        text_style_pool=[],
        font_pool=[],
        bg_prompt_pool=[],
        background_source="ai",
        forced_text_style=None,
        forced_font=None,
        color_family="pink",
    )
    expect = _gen.resolve_palette_index(0, "pink")
    assert all(v["palette_index"] == expect for v in vs), vs


def test_pick_variant_styles_scheduler_grade_pref_narrows(monkeypatch):
    """调度器对某维度返回偏好子集时，该维度取值只落在子集内。

    打桩 scheduler.resolve_dimension：text_style 维度返回固定两元素子集，
    其余维度返回 None（走全池随机）。隔离 117 的真实 config。
    """
    from core.layouts import list_layouts as _ll

    subset = ["ts_x", "ts_y"]

    def _fake_resolve(dim, layout_id, grade_id):
        return list(subset) if dim == "text_style" else None

    monkeypatch.setattr(app_module.scheduler, "resolve_dimension", _fake_resolve)

    pages = [{"index": i} for i in range(1, 5)]
    layout_ids = [l["id"] for l in _ll()]
    vs = app_module._pick_variant_styles(
        3,
        layout_choices=list(layout_ids),
        valid_ids=set(layout_ids),
        pages=pages,
        text_style_pool=["a", "b", "c", "d"],
        font_pool=["f1", "f2", "f3"],
        bg_prompt_pool=["bg1", "bg2", "bg3"],
        background_source="ai",
        forced_text_style=None,
        forced_font=None,
        color_family="auto",
        grade_id="8",
    )
    assert all(v["text_style_id"] in subset for v in vs), vs


def test_pick_variant_styles_scheduler_none_falls_back_to_full_random(monkeypatch):
    """调度器对所有维度返回 None（无偏好）时，行为与现状一致：全池去重随机。"""
    from core.layouts import list_layouts as _ll

    monkeypatch.setattr(app_module.scheduler, "resolve_dimension",
                        lambda dim, layout_id, grade_id: None)

    pages = [{"index": i} for i in range(1, 5)]
    layout_ids = [l["id"] for l in _ll()]
    vs = app_module._pick_variant_styles(
        3,
        layout_choices=list(layout_ids),
        valid_ids=set(layout_ids),
        pages=pages,
        text_style_pool=["a", "b", "c", "d"],
        font_pool=["f1", "f2", "f3", "f4"],
        bg_prompt_pool=["bg1", "bg2", "bg3", "bg4"],
        background_source="ai",
        forced_text_style=None,
        forced_font=None,
        color_family="auto",
        grade_id="8",
    )
    # 无偏好 → 逐套去重随机，池够大时三套各维度互不相同（同 auto_distinct 断言）。
    assert len(vs) == 3
    for key in ("text_style_id", "font_id", "bg_prompt_id"):
        vals = [v[key] for v in vs]
        assert len(set(vals)) == 3, (key, vals)
    # frame_style 无偏好回落 "auto"（零漂移）。
    assert all(v["frame_style_id"] == "auto" for v in vs), vs


def test_pick_variant_styles_scheduler_palette_subset(monkeypatch):
    """palette 偏好子集里的 id 是索引字符串，取值转 int 后必须落在子集对应索引内。"""
    from core.layouts import list_layouts as _ll

    def _fake_resolve(dim, layout_id, grade_id):
        return ["0", "1"] if dim == "palette" else None

    monkeypatch.setattr(app_module.scheduler, "resolve_dimension", _fake_resolve)

    pages = [{"index": i} for i in range(1, 5)]
    layout_ids = [l["id"] for l in _ll()]
    vs = app_module._pick_variant_styles(
        2,
        layout_choices=list(layout_ids),
        valid_ids=set(layout_ids),
        pages=pages,
        text_style_pool=["a", "b"],
        font_pool=["f1", "f2"],
        bg_prompt_pool=["bg1", "bg2"],
        background_source="ai",
        forced_text_style=None,
        forced_font=None,
        color_family="auto",
        grade_id="8",
    )
    assert all(v["palette_index"] in (0, 1) for v in vs), vs


def test_pick_variant_styles_forced_beats_scheduler(monkeypatch):
    """显式优先不变：forced_text_style 非空时全套沿用，早于调度器子集。"""
    from core.layouts import list_layouts as _ll

    monkeypatch.setattr(app_module.scheduler, "resolve_dimension",
                        lambda dim, layout_id, grade_id: (
                            ["sched_only"] if dim == "text_style" else None))

    pages = [{"index": i} for i in range(1, 5)]
    layout_ids = [l["id"] for l in _ll()]
    vs = app_module._pick_variant_styles(
        3,
        layout_choices=list(layout_ids),
        valid_ids=set(layout_ids),
        pages=pages,
        text_style_pool=["a", "b", "c"],
        font_pool=["f1", "f2", "f3"],
        bg_prompt_pool=["bg1", "bg2", "bg3"],
        background_source="ai",
        forced_text_style="fixed_style",
        forced_font=None,
        color_family="auto",
        grade_id="8",
    )
    # 显式文字样式全套沿用，不被调度器 sched_only 覆盖。
    assert all(v["text_style_id"] == "fixed_style" for v in vs), vs


def _pvs_headline(headline_mode, forced_title_style=None, variants=8):
    """_pick_variant_styles 的最小调用封装，专测标题维度（其余维度传空池）。"""
    from core.layouts import list_layouts as _ll
    layout_ids = [l["id"] for l in _ll()]
    return app_module._pick_variant_styles(
        variants,
        layout_choices=list(layout_ids),
        valid_ids=set(layout_ids),
        pages=[{"index": i} for i in range(1, 5)],
        text_style_pool=[],
        font_pool=[],
        bg_prompt_pool=[],
        background_source="ai",
        forced_text_style=None,
        forced_font=None,
        color_family="auto",
        headline_mode=headline_mode,
        forced_title_style=forced_title_style,
    )


def test_pick_variant_styles_headline_off_all_pil():
    """开关关（headline_mode=pil / None）：全套 pil、title_style_id=None，零漂移。"""
    for hm in ("pil", None, ""):
        vs = _pvs_headline(hm)
        assert all(v["headline_mode"] == "pil" for v in vs), (hm, vs)
        assert all(v["title_style_id"] is None for v in vs), (hm, vs)


def test_pick_variant_styles_headline_on_mixes_pil_and_ai():
    """开关开：加权池逐套抽 → 一批里 pil 与 ai_artword 混合出现（而非整批全 AI）。"""
    import random as _random
    _random.seed(12345)  # 固定种子让「混合」稳定可断言
    vs = _pvs_headline("ai_artword", variants=8)
    modes = {v["headline_mode"] for v in vs}
    # 加权池含两种成员，8 套里两种都应出现。
    assert modes == {"pil", "ai_artword"}, [v["headline_mode"] for v in vs]
    # 命中 ai_artword 的套必有风格；pil 的套 title_style_id 必为 None。
    from core import title_gen
    valid = set(title_gen.valid_style_ids())
    for v in vs:
        if v["headline_mode"] == "ai_artword":
            assert v["title_style_id"] in valid, v
        else:
            assert v["title_style_id"] is None, v


def test_pick_variant_styles_headline_on_forced_style_uniform():
    """开关开 + 显式风格：命中 ai_artword 的套全套沿用该风格，不逐套随机。"""
    import random as _random
    _random.seed(999)
    vs = _pvs_headline("ai_artword", forced_title_style="comic_pop_bw", variants=8)
    ai = [v for v in vs if v["headline_mode"] == "ai_artword"]
    assert ai, "加权池应至少抽中一套 ai_artword"
    assert all(v["title_style_id"] == "comic_pop_bw" for v in ai), vs


def test_batch_generate_excluded_layout_absent(monkeypatch):
    """resolve_layout_pool 排除的布局不出现在批量结果 layout_id 里。

    打桩 scheduler.resolve_layout_pool 只返回收窄后的池（无被排除布局），
    验证 generate_single 收到的 layout_id 全部落在该池内。
    """
    allowed = ["centered_top", "phone_bottom"]
    monkeypatch.setattr(app_module.scheduler, "resolve_layout_pool",
                        lambda grade_id: list(allowed))
    monkeypatch.setattr(app_module.scheduler, "resolve_dimension",
                        lambda dim, layout_id, grade_id: None)

    captured = []

    def _capture(product, page, **kwargs):
        captured.append(kwargs.get("layout_id"))
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    metas = {"pa": _make_product("pa", 4)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["pa"], "variants": 3,
    })
    assert resp.status_code == 200, resp.get_json()
    _wait_done(client, resp.get_json()["batch_job_id"])

    assert captured, "未捕获到任何 layout_id"
    assert all(lid in allowed for lid in captured), captured


def test_batch_generate_variants_distinct_per_set(monkeypatch):
    """批量 variants=3：同一项目三套的 text_style/font/bg/配色互不相同（池足够大）。"""
    by_variant = _capture_by_variant(monkeypatch)

    metas = {"pa": _make_product("pa", 4)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["pa"], "variants": 3,
    })
    assert resp.status_code == 200, resp.get_json()
    _wait_done(client, resp.get_json()["batch_job_id"])

    assert set(by_variant) == {0, 1, 2}, by_variant
    for key in ("text_style_id", "font_id", "bg_prompt_id", "palette_index"):
        vals = [by_variant[v][key] for v in (0, 1, 2)]
        assert len(set(vals)) == 3, (key, vals)


def test_batch_generate_explicit_text_style_all_variants(monkeypatch):
    """批量显式 text_style + variants=3：三套全部沿用该样式。"""
    by_variant = _capture_by_variant(monkeypatch)

    metas = {"pa": _make_product("pa", 4)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    forced = list_text_styles()[-1]["id"]
    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["pa"], "variants": 3, "text_style": forced,
    })
    assert resp.status_code == 200, resp.get_json()
    _wait_done(client, resp.get_json()["batch_job_id"])

    assert set(by_variant) == {0, 1, 2}, by_variant
    assert all(by_variant[v]["text_style_id"] == forced for v in (0, 1, 2)), by_variant


def test_single_project_variants_distinct(monkeypatch):
    """单项目 variants=3：auto 维度三套的 layout/text_style/font/bg/配色互不相同。"""
    by_variant = _capture_by_variant(monkeypatch)

    product = _make_product("solo", 4)
    monkeypatch.setattr(app_module, "_resolve_product",
                        lambda pid: product if pid == "solo" else None)

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/generate", json={
        "product_id": "solo", "variants": 3,
    })
    assert resp.status_code == 200, resp.get_json()
    job_id = resp.get_json()["job_id"]

    deadline = time.time() + 5.0
    while time.time() < deadline:
        j = client.get(f"/api/job/{job_id}").get_json()
        if j.get("status") in ("done", "error"):
            break
        time.sleep(0.02)

    assert set(by_variant) == {0, 1, 2}, by_variant
    for key in ("layout_id", "text_style_id", "font_id", "bg_prompt_id", "palette_index"):
        vals = [by_variant[v][key] for v in (0, 1, 2)]
        assert len(set(vals)) == 3, (key, vals)


def test_single_project_variants_one_zero_drift(monkeypatch):
    """单项目 variants==1：不注入 variant_styles，走原标量路径（行为不变）。

    显式 layout / 无 forced 文字样式 → 走标量 layout_id、text_style_id=None。
    """
    captured = []

    def _capture(product, page, **kwargs):
        captured.append({
            "layout_id": kwargs.get("layout_id"),
            "text_style_id": kwargs.get("text_style_id"),
            "font_id": kwargs.get("font_id"),
        })
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    product = _make_product("solo1", 2)
    monkeypatch.setattr(app_module, "_resolve_product",
                        lambda pid: product if pid == "solo1" else None)

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/generate", json={
        "product_id": "solo1", "variants": 1, "layout": "centered_top",
    })
    assert resp.status_code == 200, resp.get_json()
    job_id = resp.get_json()["job_id"]

    deadline = time.time() + 5.0
    while time.time() < deadline:
        j = client.get(f"/api/job/{job_id}").get_json()
        if j.get("status") in ("done", "error"):
            break
        time.sleep(0.02)

    assert captured, "未捕获到任何生成调用"
    # variants==1 未指定 text_style/font → 保持 None（不随机），layout 用显式值。
    assert all(c["layout_id"] == "centered_top" for c in captured), captured
    assert all(c["text_style_id"] is None for c in captured), captured
    assert all(c["font_id"] is None for c in captured), captured


def _wait_job_done(client, job_id, timeout=5.0):
    """轮询 /api/job/<id> 直到终态，返回最终 JSON。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        j = client.get(f"/api/job/{job_id}").get_json()
        if j.get("status") in ("done", "error"):
            return j
        time.sleep(0.02)
    raise AssertionError(f"job {job_id} 未在 {timeout}s 内结束")


def test_retry_job_enters_task_center_with_targets(monkeypatch):
    """/api/retry 升格为正式任务：进任务中心（kind==retry），带统一 schema + targets。"""
    monkeypatch.setattr(app_module.generator, "generate_single", _stub_success)
    monkeypatch.setattr(app_module.generator, "resolve_palette_index",
                        lambda *a, **k: 0)
    monkeypatch.setattr(app_module, "_sync_result_to_failures_store",
                        lambda *a, **k: None)

    product = _make_product("retryp", 4)
    monkeypatch.setattr(app_module, "_resolve_product",
                        lambda pid: product if pid == "retryp" else None)
    # retry 会尝试删除旧图；用不存在的 rel_path 让 full.exists() 为 False，跳过删除。
    monkeypatch.setattr(app_module, "_safe_output_path",
                        lambda rel: app_module.Path("/nonexistent") / rel)

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    stamp = "20260713_000000000000"
    resp = client.post("/api/retry", json={
        "product_id": "retryp",
        "rel_path": f"retryp/retryp_p2_v1_{stamp}.png",
        "model": "gemini",
        "page_index": 2,
        "variant": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    job_id = resp.get_json()["job_id"]

    j = _wait_job_done(client, job_id)
    # 终态：done、current 清空、含统一 schema 字段。
    assert j["status"] == "done", j
    assert j["kind"] == "retry"
    assert j.get("current") is None
    assert "created_at" in j
    assert j.get("items"), j
    # targets 单元素、四键齐全。
    targets = j.get("targets")
    assert isinstance(targets, list) and len(targets) == 1, targets
    tgt = targets[0]
    assert tgt["product_id"] == "retryp"
    assert tgt["variant"] == 1
    assert tgt["page_index"] == 2
    assert tgt["batch_stamp"] == stamp
    # results 仍含该张结果供画廊渲染。
    assert j.get("results"), j

    # 任务中心列表含该 retry 任务，且 targets 随公开视图透出。
    center = client.get("/api/batch_jobs").get_json()
    hit = next((x for x in center["jobs"] if x["id"] == job_id), None)
    assert hit is not None, center
    assert hit["kind"] == "retry"
    assert hit["targets"][0]["batch_stamp"] == stamp


def test_single_generate_targets_backfilled(monkeypatch):
    """/api/generate：targets 长度==pages×variants；提交瞬间 batch_stamp=None，
    终态被回填为真实 stamp，且与结果文件名里的 stamp 一致。"""
    monkeypatch.setattr(app_module.generator, "generate_single", _stub_success)
    monkeypatch.setattr(app_module.generator, "resolve_palette_index",
                        lambda *a, **k: 0)

    product = _make_product("solot", 4)
    monkeypatch.setattr(app_module, "_resolve_product",
                        lambda pid: product if pid == "solot" else None)

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/generate", json={
        "product_id": "solot", "variants": 2, "pages": [1, 2, 3, 4],
    })
    assert resp.status_code == 200, resp.get_json()
    job_id = resp.get_json()["job_id"]

    # 提交后（可能已 running）：targets 长度 == pages×variants，四键齐全。
    j0 = client.get(f"/api/job/{job_id}").get_json()
    targets0 = j0.get("targets")
    assert isinstance(targets0, list) and len(targets0) == 4 * 2, targets0
    for t in targets0:
        assert set(t) == {"product_id", "variant", "page_index", "batch_stamp"}, t
        assert t["product_id"] == "solot"
        assert t["variant"] in (1, 2)
        assert t["page_index"] in (1, 2, 3, 4)

    j = _wait_job_done(client, job_id)
    assert j["status"] == "done", j
    stamp = j.get("batch_stamp")
    assert stamp, j
    targets = j["targets"]
    assert len(targets) == 4 * 2, targets
    # 全部回填成同一真实 stamp（single 一次提交共用）。
    assert all(t["batch_stamp"] == stamp for t in targets), targets
    # 与实际输出结果文件名里的 stamp 一致（_stub_success 透传 batch_stamp）。
    assert all(r.get("batch_stamp") == stamp for r in j.get("results") or []), j


def test_batch_generate_targets_cover_pages_variants(monkeypatch):
    """/api/batch_generate：targets 覆盖所选可加载项目的 pages×variants，
    各项带正确 product_id，终态按 pid 回填为该项目的真实 stamp。"""
    monkeypatch.setattr(app_module.generator, "generate_single", _stub_success)

    metas = {"pa": _make_product("pa", 4), "pb": _make_product("pb", 2)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["pa", "pb"], "variants": 2,
    })
    assert resp.status_code == 200, resp.get_json()
    batch_id = resp.get_json()["batch_job_id"]

    job = _wait_done(client, batch_id)
    assert job["status"] == "done", job
    targets = job.get("targets")
    # pa: 4 页×2 = 8；pb: 2 页×2 = 4；共 12。
    assert isinstance(targets, list) and len(targets) == 12, targets
    by_pid: dict[str, list] = {}
    for t in targets:
        assert set(t) == {"product_id", "variant", "page_index", "batch_stamp"}, t
        by_pid.setdefault(t["product_id"], []).append(t)
    assert len(by_pid["pa"]) == 8
    assert len(by_pid["pb"]) == 4
    # 各 pid 名下 targets 回填为非 None 的真实 stamp。
    for pid, ts in by_pid.items():
        stamps = {t["batch_stamp"] for t in ts}
        assert None not in stamps, (pid, stamps)
        # 同项目一次生成共用同一 stamp。
        assert len(stamps) == 1, (pid, stamps)


# ---------- Plan 03: /api/task/<job_id>/retry_failed 一键重试失败图 ----------


def _stub_fail_pages(fail_pages):
    """打桩 generate_single：指定 page_index 集返回 ok=False，其余成功。

    失败结果携带 page_index/variant/batch_stamp（与真实 orchestrator 失败分支一致）。
    """
    def _inner(product, page, **kwargs):
        variant = kwargs.get("variant")
        stamp = kwargs.get("batch_stamp")
        if page["index"] in fail_pages:
            return {
                "ok": False,
                "error": "stub 失败",
                "page_index": page["index"],
                "variant": (variant + 1) if isinstance(variant, int) else variant,
                "batch_stamp": stamp,
            }
        return {
            "ok": True,
            "path": f"/fake/{product['id']}_{page['index']}_{variant}.png",
            "filename": "fake.png",
            "page_index": page["index"],
            "variant": (variant + 1) if isinstance(variant, int) else variant,
            "batch_stamp": stamp,
        }
    return _inner


def test_retry_failed_starts_retry_jobs_for_failed_targets(monkeypatch):
    """含失败图位的 job → retry_failed 起 kind==retry 任务，targets 精确对应失败图位。"""
    # 原 job：2 页×1 方案，图2 失败。
    monkeypatch.setattr(app_module.generator, "generate_single",
                        _stub_fail_pages({2}))
    monkeypatch.setattr(app_module.generator, "resolve_palette_index",
                        lambda *a, **k: 0)
    monkeypatch.setattr(app_module, "_sync_result_to_failures_store",
                        lambda *a, **k: None)

    product = _make_product("rfp", 2)
    monkeypatch.setattr(app_module, "_resolve_product",
                        lambda pid: product if pid == "rfp" else None)
    monkeypatch.setattr(app_module, "_safe_output_path",
                        lambda rel: app_module.Path("/nonexistent") / rel)

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/generate", json={
        "product_id": "rfp", "variants": 1, "pages": [1, 2], "model": "gemini",
    })
    assert resp.status_code == 200, resp.get_json()
    src_job = _wait_job_done(client, resp.get_json()["job_id"])
    assert src_job["status"] in ("done", "error"), src_job
    src_stamp = src_job.get("batch_stamp")
    assert src_stamp, src_job
    # 确认原 job 确有失败图位（图2）。
    fails = [r for r in src_job.get("results") or [] if not r.get("ok")]
    assert [r["page_index"] for r in fails] == [2], src_job["results"]

    # 一键重试失败图。
    r2 = client.post(f"/api/task/{src_job['id']}/retry_failed")
    assert r2.status_code == 200, r2.get_json()
    body = r2.get_json()
    assert body.get("job_ids"), body
    assert body.get("job_id") == body["job_ids"][0], body
    assert len(body["job_ids"]) == 1, body  # 只有图2 一个失败图位

    new_id = body["job_ids"][0]
    nj = _wait_job_done(client, new_id)
    assert nj["kind"] == "retry", nj
    # targets 精确对应原失败图位 (pid, variant, page_index, batch_stamp)。
    tgts = nj.get("targets")
    assert isinstance(tgts, list) and len(tgts) == 1, tgts
    tgt = tgts[0]
    assert tgt["product_id"] == "rfp"
    assert tgt["variant"] == 1
    assert tgt["page_index"] == 2
    assert tgt["batch_stamp"] == src_stamp  # 同 stamp → 原位替换


def test_retry_failed_job_not_found_404(monkeypatch):
    """目标 job 不存在 → 404。"""
    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()
    resp = client.post("/api/task/nonexistent_job/retry_failed")
    assert resp.status_code == 404, resp.get_json()


def test_retry_failed_all_ok_400_no_new_job(monkeypatch):
    """job 全 ok（无失败图位）→ 400，且不新建任务（/api/batch_jobs 任务数不增）。"""
    monkeypatch.setattr(app_module.generator, "generate_single", _stub_success)
    monkeypatch.setattr(app_module.generator, "resolve_palette_index",
                        lambda *a, **k: 0)

    product = _make_product("allok", 2)
    monkeypatch.setattr(app_module, "_resolve_product",
                        lambda pid: product if pid == "allok" else None)

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/generate", json={
        "product_id": "allok", "variants": 1, "pages": [1, 2], "model": "gemini",
    })
    assert resp.status_code == 200, resp.get_json()
    src_job = _wait_job_done(client, resp.get_json()["job_id"])
    assert all(r.get("ok") for r in src_job.get("results") or []), src_job

    before = len(client.get("/api/batch_jobs").get_json()["jobs"])
    r2 = client.post(f"/api/task/{src_job['id']}/retry_failed")
    assert r2.status_code == 400, r2.get_json()
    after = len(client.get("/api/batch_jobs").get_json()["jobs"])
    assert after == before, (before, after)



# ---------- Plan 128: 生成期跳过空标题/缺图项目 + 飞书通知 ----------


def _stub_no_feishu(monkeypatch):
    """打桩 feishu_notify.send，返回记录调用文本的列表。"""
    sent: list[str] = []
    monkeypatch.setattr(app_module.feishu_notify, "send",
                        lambda text: (sent.append(text), True)[1])
    return sent


def test_incomplete_pages_flags_empty_title_and_missing_file():
    """_incomplete_pages：标题为空 / file 为空各自命中，齐全不命中。"""
    meta = {"pages": [
        {"index": 1, "title": "ok", "file": "src_1.png"},
        {"index": 2, "title": "  ", "file": "src_2.png"},   # 空标题
        {"index": 3, "title": "ok", "file": ""},            # 缺图
        {"index": 4, "title": "", "file": ""},              # 两者皆空
    ]}
    bad = app_module._incomplete_pages(meta)
    assert len(bad) == 3
    assert "第2页标题为空" in bad
    assert "第3页图片缺失" in bad
    assert "第4页标题为空、图片缺失" in bad
    # 全齐全项目返回空列表
    assert app_module._incomplete_pages(_make_product("x", 4)) == []


def test_batch_generate_skips_project_with_empty_title(monkeypatch):
    """某项目一页标题为空 → 整个项目跳过：不调 generate_single、子项 error、发飞书。"""
    calls: list[str] = []

    def _capture(product, page, **kwargs):
        calls.append(product["id"])
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)
    sent = _stub_no_feishu(monkeypatch)

    bad_meta = _make_product("bad", 4)
    bad_meta["pages"][1]["title"] = "   "     # 第2页标题为空
    metas = {"bad": bad_meta, "good": _make_product("good", 4)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["bad", "good"], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    job = _wait_done(client, resp.get_json()["batch_job_id"])
    assert job["status"] == "done"

    # bad 未生成任何图；good 正常生成 4 张。
    assert "bad" not in calls
    assert calls.count("good") == 4

    items = {it["key"]: it for it in job["items"]}
    assert items["bad"]["status"] == "error"
    assert "已跳过" in items["bad"]["error"]
    assert "第2页标题为空" in items["bad"]["error"]
    assert items["good"]["ok_count"] == 4

    # total 扣掉 bad 的 4 张，done 到满（进度不卡）。
    assert job["total"] == 4
    assert job["done"] == 4

    # 发了一条汇总飞书，含被跳过项目。
    assert len(sent) == 1
    assert "bad" in sent[0] and "1 个项目" in sent[0]


def test_batch_generate_skips_project_with_missing_image(monkeypatch):
    """某项目一页 file 为空（未配图）→ 整个项目跳过。"""
    monkeypatch.setattr(app_module.generator, "generate_single", _stub_success)
    sent = _stub_no_feishu(monkeypatch)

    bad_meta = _make_product("noimg", 3)
    bad_meta["pages"][0]["file"] = ""         # 第1页缺图
    metas = {"noimg": bad_meta}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["noimg"], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    job = _wait_done(client, resp.get_json()["batch_job_id"])
    assert job["status"] == "done"

    items = {it["key"]: it for it in job["items"]}
    assert items["noimg"]["status"] == "error"
    assert "图片缺失" in items["noimg"]["error"]
    assert job["total"] == 0
    assert len(sent) == 1


def test_batch_job_becomes_terminal_only_after_skip_notification(monkeypatch):
    """Terminal status means the skipped-project notification side effect has finished."""
    import threading

    monkeypatch.setattr(app_module.generator, "generate_single", _stub_success)
    entered = threading.Event()
    release = threading.Event()

    def blocking_send(text):
        entered.set()
        release.wait(timeout=2)
        return True

    monkeypatch.setattr(app_module.feishu_notify, "send", blocking_send)
    bad_meta = _make_product("noimg", 1)
    bad_meta["pages"][0]["file"] = ""
    monkeypatch.setattr(app_module, "_load_project", lambda pid: bad_meta)
    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    response = client.post("/api/batch_generate", json={
        "project_ids": ["noimg"], "variants": 1,
    })
    batch_id = response.get_json()["batch_job_id"]
    assert entered.wait(timeout=1)
    try:
        job = client.get(f"/api/batch_job/{batch_id}").get_json()
        assert job["status"] not in {"done", "error", "paused", "canceled"}
    finally:
        release.set()

    assert _wait_done(client, batch_id)["status"] == "done"


@pytest.mark.parametrize(("action", "expected"), [
    ("pause", "paused"),
    ("cancel", "canceled"),
])
def test_batch_job_honors_control_requested_during_skip_notification(
    monkeypatch, action, expected,
):
    """A control request accepted while notifying must determine final status."""
    import threading

    monkeypatch.setattr(app_module.generator, "generate_single", _stub_success)
    entered = threading.Event()
    release = threading.Event()

    def blocking_send(text):
        entered.set()
        release.wait(timeout=2)
        return True

    monkeypatch.setattr(app_module.feishu_notify, "send", blocking_send)
    bad_meta = _make_product("noimg", 1)
    bad_meta["pages"][0]["file"] = ""
    monkeypatch.setattr(app_module, "_load_project", lambda pid: bad_meta)
    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    response = client.post("/api/batch_generate", json={
        "project_ids": ["noimg"], "variants": 1,
    })
    batch_id = response.get_json()["batch_job_id"]
    assert entered.wait(timeout=1)
    control = client.post(f"/api/task/{batch_id}/{action}")
    assert control.status_code == 200, control.get_json()
    release.set()

    assert _wait_terminal(client, batch_id)["status"] == expected


def test_batch_generate_no_skip_no_feishu_when_all_complete(monkeypatch):
    """全部项目齐全 → 不跳过、不发飞书、正常生成。"""
    monkeypatch.setattr(app_module.generator, "generate_single", _stub_success)
    sent = _stub_no_feishu(monkeypatch)

    metas = {"pa": _make_product("pa", 2), "pb": _make_product("pb", 2)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["pa", "pb"], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    job = _wait_done(client, resp.get_json()["batch_job_id"])
    assert job["status"] == "done"
    assert job["total"] == 4 and job["done"] == 4
    assert sent == []


def test_batch_generate_skip_clears_targets(monkeypatch):
    """跳过的项目其 targets 占位被清除（前端不再预铺其在途空行）。"""
    monkeypatch.setattr(app_module.generator, "generate_single", _stub_success)
    _stub_no_feishu(monkeypatch)

    bad_meta = _make_product("bad", 2)
    bad_meta["pages"][0]["title"] = ""
    metas = {"bad": bad_meta, "good": _make_product("good", 2)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["bad", "good"], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    job = _wait_done(client, resp.get_json()["batch_job_id"])

    pids_in_targets = {t["product_id"] for t in job.get("targets") or []}
    assert "bad" not in pids_in_targets
    assert "good" in pids_in_targets
