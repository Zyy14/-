"""设计台生成 worker：逐页必须用该页自己的截图；任务级只算一次主题色 + 随机标题风格。

不打真实出图网络；monkeypatch generate_store_image / extract_theme_colors /
materialize_background_prompt / pick_random_title_style。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image

from core.designer import draft_store, generator, layout_render, task_store, task_worker


@pytest.fixture(autouse=True)
def _stub_postprocess(monkeypatch):
    """贴屏和模特主题会打视觉/文本模型；worker 测试只验证编排，不打网络。"""
    monkeypatch.setattr(generator, "resolve_model_theme", lambda _doc: "")
    monkeypatch.setattr(
        generator, "replace_screenshot_model",
        lambda shot, _model, _desc="", _theme="": shot,
    )
    monkeypatch.setattr(
        "core.designer.page_review.review_page",
        lambda *_args, **_kwargs: None,
    )


def _png(path, color):
    Image.new("RGBA", (16, 16), color).save(path, format="PNG")


def _isolate(tmp_path, monkeypatch):
    root = tmp_path / "designer_drafts"
    monkeypatch.setattr(draft_store, "_DRAFTS_ROOT", root)
    monkeypatch.setattr(task_store, "_TASKS_DIR", root / "tasks")


def _make_draft(pages):
    draft = draft_store.create_draft("截图映射")
    draft_id = draft["id"]
    asset_dir = draft_store.assets_dir(draft_id)
    for page in pages:
        idx = page["index"]
        ref_name = f"ref_p{idx}.png"
        _png(asset_dir / ref_name, (200, 100, 100, 255))
        page["ref_image"] = ref_name
        ss_name = page.get("config", {}).get("screenshot")
        if ss_name:
            color = page.pop("_ss_color")
            _png(asset_dir / ss_name, color)
    draft["pages"] = pages
    draft_store.save_draft(draft_id, draft, draft["version"])
    return draft_store.load_draft(draft_id)


def test_execute_task_uses_each_page_screenshot_no_second_pass_replace(tmp_path, monkeypatch):
    """全套任务里每页必须吃自己的 screenshot_pN；设计台没有换屏二次调用（一次出图定向完成）。"""
    _isolate(tmp_path, monkeypatch)

    draft = _make_draft([
        {
            "index": 1,
            "config": {
                "prompt": "page 1 phone layout",
                "bg_prompt": "page 1 phone layout",
                "has_screenshot": True,
                "has_model": False,
                "screenshot": "screenshot_p1.png",
                "slogan": "",
            },
            "_ss_color": (10, 20, 30, 255),
        },
        {
            "index": 2,
            "config": {
                "prompt": "page 2 phone layout",
                "bg_prompt": "page 2 phone layout",
                "has_screenshot": True,
                "has_model": False,
                "screenshot": "screenshot_p2.png",
                "slogan": "",
            },
            "_ss_color": (40, 50, 60, 255),
        },
    ])

    gen_calls = []

    def fake_generate(*, screenshot, **_k):
        gen_calls.append(screenshot.getpixel((0, 0)) if screenshot else None)
        return Image.new("RGBA", (8, 8), (255, 0, 0, 255))

    monkeypatch.setattr(generator, "generate_store_image", fake_generate)
    # replace_device_screens 已随此次改造整体删除（设计台没有换屏二次调用），
    # 不再需要 monkeypatch 它来断言「不被调用」——函数本身已不存在。
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="all",
        page_indices=[1, 2],
        screenshot_path="",
    )
    task_worker._execute_task(task["id"])

    assert sorted(c[:3] for c in gen_calls) == [(10, 20, 30), (40, 50, 60)]
    done = task_store.load_task(task["id"])
    assert done["status"] == task_store.STATUS_DONE
    saved = draft_store.load_draft(draft["id"])
    sent = next(p["sent_prompt"] for p in saved["pages"] if p["index"] == 1)
    assert "You are editing reference.png" in sent
    assert sent == next(r["final_prompt"] for r in done["results"] if r["index"] == 1)
    assert all(isinstance(r.get("elapsed_sec"), (int, float)) for r in done["results"])
    assert all(isinstance(p.get("elapsed_sec"), (int, float)) for p in saved["pages"])
    listed = task_store.list_tasks(draft_id=draft["id"])
    assert [item["elapsed_sec"] for item in listed[0]["page_elapsed"]] == [
        r["elapsed_sec"] for r in done["results"]
    ]


def test_spread_group_generates_one_wide_image(tmp_path, monkeypatch):
    """点一组里的一页，也会把整组一次出成宽图再裁开。"""
    _isolate(tmp_path, monkeypatch)
    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "left",
                "ai_prompt": "left panel",
                "has_screenshot": True,
                "has_model": False,
                "screenshot": "screenshot_p0.png",
                "slogan": "",
            },
            "_ss_color": (10, 20, 30, 255),
        },
        {
            "index": 1,
            "config": {
                "prompt": "right",
                "ai_prompt": "right panel",
                "has_screenshot": True,
                "has_model": False,
                "screenshot": "screenshot_p1.png",
                "slogan": "",
            },
            "_ss_color": (40, 50, 60, 255),
        },
    ])
    from core.designer import spread
    spread.assign_groups(draft["pages"], [[0, 1]])
    asset_dir = draft_store.assets_dir(draft["id"])
    _png(asset_dir / draft["pages"][0]["spread"]["ref"], (9, 9, 9, 255))
    draft_store.save_draft(draft["id"], draft, draft["version"])
    calls = []

    def fake_generate(**kwargs):
        calls.append(kwargs.get("target_wh"))
        return Image.new("RGBA", (12, 8), (255, 0, 0, 255))

    monkeypatch.setattr(generator, "generate_store_image", fake_generate)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)
    task = task_store.create_task(
        draft_id=draft["id"], draft_name=draft["name"], scope="single",
        page_indices=[0], screenshot_path="",
    )
    task_worker._execute_task(task["id"])
    assert calls == [(2580, 2796)]
    saved = draft_store.load_draft(draft["id"])
    assert all(page.get("generated_image") for page in saved["pages"])
    assert saved["pages"][0]["sent_prompt"] == saved["pages"][1]["sent_prompt"]
    assert "2580" in saved["pages"][0]["sent_prompt"]


def test_draft_without_ai_prompt_sends_background_prompt(tmp_path, monkeypatch):
    """设计台旧页没有整图 Prompt 时，整图发送稿仍用背景 Prompt。"""
    _isolate(tmp_path, monkeypatch)
    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "page skeleton",
                "bg_prompt": "legacy background skeleton",
                "has_screenshot": False,
                "has_model": False,
                "slogan": "",
            },
        },
    ])
    assert "ai_prompt" not in draft["pages"][0]["config"]
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (255, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(
        generator, "materialize_background_prompt",
        lambda bg, _doc, colors=None: f"MATERIALIZED {bg}",
    )
    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="all",
        page_indices=[0],
        screenshot_path="",
    )
    task_worker._execute_task(task["id"])

    sent = draft_store.load_draft(draft["id"])["pages"][0]["sent_prompt"]
    assert "MATERIALIZED legacy background skeleton" in sent
    assert "What stays and what changes" not in sent


def test_ai_prompt_replaces_background_direction_for_full_image(tmp_path, monkeypatch):
    """整图有 ai_prompt 时，发送稿用它确认不变和变化，不把背景 Prompt 送出去。"""
    _isolate(tmp_path, monkeypatch)
    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "DO NOT SEND PAGE LAYOUT",
                "bg_prompt": "DO NOT SEND BACKGROUND",
                "ai_prompt": "Keep the phone centered. Change the background theme.",
                "has_screenshot": False,
                "has_model": False,
                "slogan": "",
            },
        },
    ])
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (255, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})

    def fail_materialize(*_a, **_k):
        raise AssertionError("整图已有 ai_prompt，不应再具体化背景")

    monkeypatch.setattr(generator, "materialize_background_prompt", fail_materialize)
    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="all",
        page_indices=[0],
        screenshot_path="",
    )
    task_worker._execute_task(task["id"])

    sent = draft_store.load_draft(draft["id"])["pages"][0]["sent_prompt"]
    assert "Keep the phone centered. Change the background theme." in sent
    assert "What stays and what changes" in sent
    assert "DO NOT SEND BACKGROUND" not in sent
    assert "DO NOT SEND PAGE LAYOUT" not in sent


def _run_one_page(draft):
    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="all",
        page_indices=[0],
        screenshot_path="",
    )
    task_worker._execute_task(task["id"])
    return task_store.load_task(task["id"])["results"][0]


def _stub_full_image(monkeypatch):
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (255, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(
        generator, "materialize_background_prompt",
        lambda bg, _doc, colors=None: f"MATERIALIZED {bg}",
    )


def test_full_image_runs_when_page_prompt_empty_but_ai_prompt_present(tmp_path, monkeypatch):
    """整图不看页面生成 Prompt。整图 Prompt 有字就可以出图，背景 Prompt 可空。"""
    _isolate(tmp_path, monkeypatch)
    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "",
                "bg_prompt": "",
                "ai_prompt": {"prompt": "Keep the phone. Change the theme.", "size": "1290x2796"},
                "has_screenshot": False,
                "has_model": False,
                "slogan": "",
            },
        },
    ])
    _stub_full_image(monkeypatch)

    result = _run_one_page(draft)

    assert result["error"] is None
    sent = draft_store.load_draft(draft["id"])["pages"][0]["sent_prompt"]
    assert "Keep the phone. Change the theme." in sent
    assert "MATERIALIZED" not in sent


def test_full_image_runs_when_only_background_prompt_present(tmp_path, monkeypatch):
    """整图 Prompt 为空时，背景 Prompt 有字即可出图。"""
    _isolate(tmp_path, monkeypatch)
    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "",
                "ai_prompt": "  ",
                "bg_prompt": "legacy background skeleton",
                "has_screenshot": False,
                "has_model": False,
                "slogan": "",
            },
        },
    ])
    _stub_full_image(monkeypatch)

    result = _run_one_page(draft)

    assert result["error"] is None
    sent = draft_store.load_draft(draft["id"])["pages"][0]["sent_prompt"]
    assert "MATERIALIZED legacy background skeleton" in sent


def test_full_image_rejects_when_ai_and_background_prompts_are_blank(tmp_path, monkeypatch):
    """整图只剩页面生成 Prompt 时不能出图。两个方向都是空白也一样。"""
    _isolate(tmp_path, monkeypatch)
    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "page skeleton must not be enough",
                "ai_prompt": " \n ",
                "bg_prompt": {"prompt": "  ", "size": "1x1"},
                "has_screenshot": False,
                "has_model": False,
                "slogan": "",
            },
        },
    ])
    _stub_full_image(monkeypatch)

    result = _run_one_page(draft)

    assert result["error"] == "缺少整图 Prompt 或背景 Prompt"


def test_layout_still_requires_page_prompt(tmp_path, monkeypatch):
    """布局贴图仍要求页面生成 Prompt。背景 Prompt 不能顶上。"""
    _isolate(tmp_path, monkeypatch)
    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "render_mode": "layout_decorate",
                "prompt": "",
                "bg_prompt": "background is not the page prompt",
                "ai_prompt": "full image prompt is ignored here",
                "has_screenshot": False,
                "has_model": False,
                "slogan": "",
            },
        },
    ])

    result = _run_one_page(draft)

    assert result["error"] == "缺少 Prompt"


def test_lock_layout_sends_page_prompt_as_foreground_structure(tmp_path, monkeypatch):
    """lock_layout 的页把版式 Prompt 写进发送稿；没开的页仍只发背景方向。"""
    _isolate(tmp_path, monkeypatch)
    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "STICKERS ABOVE AND BELOW THE SCREENSHOT",
                "bg_prompt": "theme margin",
                "lock_layout": True,
                "has_screenshot": False,
                "has_model": False,
                "slogan": "",
            },
            "generation_scene": {
                "mode_label": "整图 AI · 一次出图",
                "images": [{"name": "模特", "detail": "生成时抽一张女模特"}],
            },
        },
        {
            "index": 1,
            "config": {
                "prompt": "DO NOT SEND THIS SKELETON",
                "bg_prompt": "theme margin",
                "has_screenshot": False,
                "has_model": False,
                "slogan": "",
            },
        },
    ])
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (255, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="all",
        page_indices=[0, 1],
        screenshot_path="",
    )
    task_worker._execute_task(task["id"])

    saved = draft_store.load_draft(draft["id"])
    by_index = {p["index"]: p["sent_prompt"] for p in saved["pages"]}
    assert "STICKERS ABOVE AND BELOW THE SCREENSHOT" in by_index[0]
    assert "Foreground structure to keep" in by_index[0]
    assert "DO NOT SEND THIS SKELETON" not in by_index[1]
    scene = next(p["generation_scene"] for p in saved["pages"] if p["index"] == 0)
    assert scene["final_prompt"] == by_index[0]
    assert scene["images"][0]["detail"] == "生成时抽一张女模特"
    assert scene["execution"]["status"] == "done"
    assert scene["execution"]["title_note"] == "未填写 Slogan，本次未合成标题"


def test_execute_task_generates_pages_concurrently(tmp_path, monkeypatch):
    """多页出图同时进行。若仍是一页等一页，先进入的那页会一直等到超时。"""
    import threading

    _isolate(tmp_path, monkeypatch)
    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "page 0",
                "bg_prompt": "page 0",
                "has_screenshot": False,
                "has_model": False,
                "screenshot": "",
                "slogan": "",
            },
        },
        {
            "index": 1,
            "config": {
                "prompt": "page 1",
                "bg_prompt": "page 1",
                "has_screenshot": False,
                "has_model": False,
                "screenshot": "",
                "slogan": "",
            },
        },
    ])
    barrier = threading.Barrier(2, timeout=2)

    def fake_generate(**_k):
        barrier.wait()
        return Image.new("RGBA", (8, 8), (255, 0, 0, 255))

    monkeypatch.setattr(generator, "generate_store_image", fake_generate)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="all",
        page_indices=[0, 1],
        screenshot_path="",
    )
    task_worker._execute_task(task["id"])

    assert task_store.load_task(task["id"])["status"] == task_store.STATUS_DONE


def test_two_generation_tasks_run_together_and_the_third_waits(tmp_path, monkeypatch):
    """设计台同时跑的任务数受 _TASK_WORKERS 限制。固定为 2 验证第三套必须等。"""
    import threading

    _isolate(tmp_path, monkeypatch)
    monkeypatch.setattr(task_worker, "_TASK_WORKERS", 2)
    monkeypatch.setattr(task_worker, "_task_queue", task_worker.queue.Queue())
    monkeypatch.setattr(task_worker, "_started", False)
    monkeypatch.setattr(task_worker, "_worker_threads", [])
    monkeypatch.setattr(task_worker, "_current_task_ids", set())

    lock = threading.Lock()
    state = {"in_flight": 0, "peak": 0}
    release = threading.Event()
    both = threading.Event()

    def fake_generate(**_k):
        with lock:
            state["in_flight"] += 1
            state["peak"] = max(state["peak"], state["in_flight"])
            if state["in_flight"] >= 2:
                both.set()
        assert release.wait(timeout=3)
        with lock:
            state["in_flight"] -= 1
        return Image.new("RGBA", (8, 8), (255, 0, 0, 255))

    monkeypatch.setattr(generator, "generate_store_image", fake_generate)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)

    def make_task():
        draft = _make_draft([{
            "index": 0,
            "config": {
                "prompt": "one page",
                "bg_prompt": "one page",
                "has_screenshot": False,
                "has_model": False,
                "screenshot": "",
                "slogan": "",
            },
        }])
        return task_store.create_task(
            draft_id=draft["id"],
            draft_name=draft["name"],
            scope="all",
            page_indices=[0],
            screenshot_path="",
        )

    tasks = [make_task() for _ in range(3)]
    for task in tasks:
        task_worker.enqueue(task["id"])

    assert both.wait(timeout=3)
    threading.Event().wait(0.05)
    with lock:
        assert state["peak"] == 2
        assert state["in_flight"] == 2
    release.set()
    for task in tasks:
        deadline = threading.Event()
        for _ in range(50):
            if task_store.load_task(task["id"])["status"] == task_store.STATUS_DONE:
                break
            deadline.wait(0.05)
        assert task_store.load_task(task["id"])["status"] == task_store.STATUS_DONE


def test_execute_task_computes_theme_colors_once_from_representative_screenshot(tmp_path, monkeypatch):
    """主题色任务级只算一次：两页共享同一次 extract_theme_colors 调用结果。"""
    _isolate(tmp_path, monkeypatch)

    draft = _make_draft([
        {
            "index": 1,
            "config": {
                "prompt": "page 1 layout",
                "bg_prompt": "page 1 layout",
                "has_screenshot": True,
                "has_model": False,
                "screenshot": "screenshot_p1.png",
                "slogan": "",
            },
            "_ss_color": (10, 20, 30, 255),
        },
        {
            "index": 2,
            "config": {
                "prompt": "page 2 layout",
                "bg_prompt": "page 2 layout",
                "has_screenshot": True,
                "has_model": False,
                "screenshot": "screenshot_p2.png",
                "slogan": "",
            },
            "_ss_color": (40, 50, 60, 255),
        },
    ])

    extract_calls = []
    bg_calls = []

    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (255, 0, 0, 255)),
    )

    def fake_extract(screenshot):
        extract_calls.append(screenshot.getpixel((0, 0)))
        return {"primary_color": "#112233"}

    def fake_materialize_bg(bg, doc, colors=None):
        bg_calls.append((bg, doc, colors))
        return bg

    monkeypatch.setattr(generator, "extract_theme_colors", fake_extract)
    monkeypatch.setattr(generator, "materialize_background_prompt", fake_materialize_bg)

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="all",
        page_indices=[1, 2],
        screenshot_path="",
        product_doc="一个健身 App",
    )
    task_worker._execute_task(task["id"])

    # 主题色整次任务只算一次；背景按页具体化，不把两页骨架合成一段共用背景。
    assert len(extract_calls) == 1
    assert extract_calls[0][:3] == (10, 20, 30)
    assert sorted(bg_calls, key=lambda item: (item[0], item[1])) == [
        ("page 1 layout", "一个健身 App", {"primary_color": "#112233"}),
        ("page 2 layout", "一个健身 App", {"primary_color": "#112233"}),
    ]


def test_execute_task_no_screenshot_page_skips_theme_color_extraction(tmp_path, monkeypatch):
    """has_screenshot=False 且无任何截图可用时，跳过主题色提取（没有截图可分析），不报错。"""
    _isolate(tmp_path, monkeypatch)

    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "no phone portraits",
                "bg_prompt": "no phone portraits",
                "has_screenshot": False,
                "has_model": False,
                "screenshot": "",
                "slogan": "",
            },
        },
    ])

    def _boom_extract(*_a, **_k):
        raise AssertionError("没有可用截图时不应调用 extract_theme_colors")

    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (255, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", _boom_extract)
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="single",
        page_indices=[0],
        screenshot_path="",
    )
    task_worker._execute_task(task["id"])

    assert task_store.load_task(task["id"])["status"] == task_store.STATUS_DONE


def test_execute_task_resolves_random_title_style_once_and_reuses_across_pages(tmp_path, monkeypatch):
    """多页 title_style=random 时任务级只随机一次，所有页复用同一个具体风格 id。"""
    _isolate(tmp_path, monkeypatch)

    draft = _make_draft([
        {
            "index": 1,
            "config": {
                "prompt": "page 1 layout",
                "bg_prompt": "page 1 layout",
                "has_screenshot": False,
                "has_model": False,
                "screenshot": "",
                "slogan": "标题一",
                "title_style": "random",
            },
        },
        {
            "index": 2,
            "config": {
                "prompt": "page 2 layout",
                "bg_prompt": "page 2 layout",
                "has_screenshot": False,
                "has_model": False,
                "screenshot": "",
                "slogan": "标题二",
                "title_style": "random",
            },
        },
    ])

    pick_calls = []
    title_calls = []

    def fake_pick():
        pick_calls.append(1)
        return "style-fixed"

    def fake_generate_title(text, style_id, out_size=None):
        title_calls.append(style_id)
        return None  # 跳过真正的标题合成，只关心传入的 style_id

    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (255, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)
    monkeypatch.setattr(generator, "pick_random_title_style", fake_pick)
    monkeypatch.setattr(generator, "generate_title_image", fake_generate_title)

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="all",
        page_indices=[1, 2],
        screenshot_path="",
    )
    task_worker._execute_task(task["id"])

    # 只随机一次（不是每页各自 random）。
    assert len(pick_calls) == 1
    # 两页都拿到同一个已解析的具体风格 id，不再是字符串 "random"。
    assert title_calls == ["style-fixed", "style-fixed"]
    assert task_store.load_task(task["id"])["status"] == task_store.STATUS_DONE


def test_execute_task_slogan_mode_ai_generates_text_from_prompt_and_product_doc(tmp_path, monkeypatch):
    """slogan_mode="ai" 时忽略 cfg["slogan"]，改由 generate_slogan(page_prompt, product_doc) 现场写。"""
    _isolate(tmp_path, monkeypatch)

    draft = _make_draft([
        {
            "index": 1,
            "config": {
                "prompt": "page 1 phone layout",
                "bg_prompt": "page 1 phone layout",
                "has_screenshot": False,
                "has_model": False,
                "screenshot": "",
                "slogan": "手填的旧标题（应被忽略）",
                "slogan_mode": "ai",
            },
        },
    ])

    slogan_calls = []
    title_calls = []

    def fake_generate_slogan(page_prompt, product_doc):
        slogan_calls.append((page_prompt, product_doc))
        return "AI 写的标题"

    def fake_generate_title(text, style_id=None, reference_image=None, out_size=None):
        title_calls.append(text)
        return Image.new("RGBA", (4, 4), (0, 0, 0, 0))

    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (255, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)
    monkeypatch.setattr(generator, "generate_slogan", fake_generate_slogan)
    monkeypatch.setattr(generator, "generate_title_image", fake_generate_title)

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="single",
        page_indices=[1],
        screenshot_path="",
        product_doc="一个健身 App",
    )
    task_worker._execute_task(task["id"])

    assert slogan_calls == [("page 1 phone layout", "一个健身 App")]
    assert title_calls == ["AI 写的标题"]
    done = task_store.load_task(task["id"])
    assert done["status"] == task_store.STATUS_DONE
    note = done["results"][0].get("title_note", "")
    assert "AI 写的标题" in note


def test_execute_task_slogan_mode_ai_failure_skips_title_without_error(tmp_path, monkeypatch):
    """AI 生成 slogan 失败（返回空串）→ 本页不合成标题，任务仍标为成功，不阻塞。"""
    _isolate(tmp_path, monkeypatch)

    draft = _make_draft([
        {
            "index": 1,
            "config": {
                "prompt": "page 1 layout",
                "bg_prompt": "page 1 layout",
                "has_screenshot": False,
                "has_model": False,
                "screenshot": "",
                "slogan": "",
                "slogan_mode": "ai",
            },
        },
    ])

    title_calls = []

    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (255, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)
    monkeypatch.setattr(generator, "generate_slogan", lambda *_a, **_k: "")
    monkeypatch.setattr(
        generator, "generate_title_image",
        lambda *a, **k: title_calls.append(1),
    )

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="single",
        page_indices=[1],
        screenshot_path="",
        product_doc="一个健身 App",
    )
    task_worker._execute_task(task["id"])

    assert title_calls == []  # AI 生成失败，不应尝试合成标题
    done = task_store.load_task(task["id"])
    assert done["status"] == task_store.STATUS_DONE
    note = done["results"][0].get("title_note", "")
    assert "AI 生成标题文案失败" in note


def test_execute_task_ai_integrated_slogan_uses_title_copy_from_reference(tmp_path, monkeypatch):
    """AI 直出 + AI 文案：看参考图写一整组，不走单句 slogan，也不合成艺术字。"""
    _isolate(tmp_path, monkeypatch)

    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "page 0 layout",
                "bg_prompt": "page 0 layout",
                "has_screenshot": False,
                "has_model": False,
                "screenshot": "",
                "slogan": "手填的旧标题（应被忽略）",
                "slogan_mode": "ai",
                "title_mode": "ai_integrated",
            },
        },
    ])

    copy_calls = []
    slogan_calls = []
    title_calls = []
    prompts = []

    def fake_title_copy(reference_image, product_doc):
        copy_calls.append((reference_image is not None, product_doc))
        return [
            {"role": "eyebrow", "text": "Daily care"},
            {"role": "name", "text": "Pawloy"},
            {"role": "headline", "text": "Never\nMiss\na Paw"},
        ]

    def fake_store(**kwargs):
        prompts.append(kwargs.get("prompt", ""))
        return Image.new("RGBA", (8, 8), (255, 0, 0, 255))

    monkeypatch.setattr(generator, "generate_store_image", fake_store)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)
    monkeypatch.setattr(generator, "generate_title_copy", fake_title_copy)
    monkeypatch.setattr(
        generator, "generate_slogan",
        lambda *_a, **_k: slogan_calls.append(1) or "不应使用的单句",
    )
    monkeypatch.setattr(
        generator, "generate_title_image",
        lambda *a, **k: title_calls.append(1),
    )

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="single",
        page_indices=[0],
        screenshot_path="",
        product_doc="Pawloy 是宠物护理 App",
    )
    task_worker._execute_task(task["id"])

    assert copy_calls == [(True, "Pawloy 是宠物护理 App")]
    assert slogan_calls == []
    assert title_calls == []
    assert prompts and "Pawloy" in prompts[0]
    assert "Never" in prompts[0]
    done = task_store.load_task(task["id"])
    assert done["status"] == task_store.STATUS_DONE
    note = done["results"][0].get("title_note", "")
    assert "眉题「Daily care」" in note
    assert "名称「Pawloy」" in note
    assert "主标题「Never / Miss / a Paw」" in note


def test_execute_task_empty_titles_ai_integrated_uses_title_copy(tmp_path, monkeypatch):
    """草稿 titles 为空数组时，AI 直出走无槽路径，把生成文案写进出图 Prompt。"""
    _isolate(tmp_path, monkeypatch)
    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "page 0 layout",
                "bg_prompt": "page 0 layout",
                "has_screenshot": False,
                "has_model": False,
                "screenshot": "",
                "slogan_mode": "ai",
                "title_mode": "ai_integrated",
                "titles": [],
                "title_placements": [],
            },
        },
    ])
    copy_calls = []
    prompts = []

    def fake_title_copy(reference_image, product_doc):
        copy_calls.append((reference_image is not None, product_doc))
        return [{"role": "headline", "text": "Stay on the clock"}]

    def fake_store(**kwargs):
        prompts.append(kwargs.get("prompt", ""))
        return Image.new("RGBA", (8, 8), (255, 0, 0, 255))

    monkeypatch.setattr(generator, "generate_store_image", fake_store)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)
    monkeypatch.setattr(generator, "generate_title_copy", fake_title_copy)
    monkeypatch.setattr(
        generator, "generate_slogan",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("空标题槽不应逐条写 slogan")),
    )

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="single",
        page_indices=[0],
        screenshot_path="",
        product_doc="Pawloy 是宠物护理 App",
    )
    task_worker._execute_task(task["id"])

    assert copy_calls == [(True, "Pawloy 是宠物护理 App")]
    assert prompts
    assert "Stay on the clock" in prompts[0]
    assert "composited later" not in prompts[0].lower()


def test_execute_task_empty_titles_copy_failure_note_matches_prompt(tmp_path, monkeypatch):
    """文案生成失败时，说明不再写「图中不含标题」，Prompt 仍要求按产品文档写新标题。"""
    _isolate(tmp_path, monkeypatch)
    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "page 0 layout",
                "bg_prompt": "page 0 layout",
                "has_screenshot": False,
                "has_model": False,
                "screenshot": "",
                "slogan_mode": "ai",
                "title_mode": "ai_integrated",
                "titles": [],
                "title_placements": [],
            },
        },
    ])
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (255, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)
    monkeypatch.setattr(generator, "generate_title_copy", lambda *_a, **_k: [])

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="single",
        page_indices=[0],
        screenshot_path="",
        product_doc="一个记录 App",
    )
    task_worker._execute_task(task["id"])

    done = task_store.load_task(task["id"])
    note = done["results"][0].get("title_note", "")
    prompt = done["results"][0].get("final_prompt", "")
    assert "图中不含标题" not in note
    assert "原标题位置" in note
    assert "composited later" not in prompt.lower()
    assert "write a new title for my app where the title sits in reference.png" in prompt.lower()


def test_execute_task_empty_titles_ai_integrated_uses_written_title(tmp_path, monkeypatch):
    """草稿 titles 为空且来源是手填时，用已填标题，不调用 generate_title_copy。"""
    _isolate(tmp_path, monkeypatch)
    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "page 0 layout",
                "bg_prompt": "page 0 layout",
                "has_screenshot": False,
                "has_model": False,
                "screenshot": "",
                "slogan_mode": "manual",
                "title_mode": "ai_integrated",
                "main_title": "Hand Title",
                "subtitle": "",
                "titles": [],
                "title_placements": [],
            },
        },
    ])
    copy_calls = []
    prompts = []
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **kw: prompts.append(kw.get("prompt", "")) or Image.new("RGBA", (8, 8), (255, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)
    monkeypatch.setattr(
        generator, "generate_title_copy",
        lambda *_a, **_k: copy_calls.append("copy") or [],
    )
    monkeypatch.setattr(
        generator, "generate_slogan",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("手填标题不应再写 slogan")),
    )

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="single",
        page_indices=[0],
        screenshot_path="",
        product_doc="一个记录 App",
    )
    task_worker._execute_task(task["id"])

    assert copy_calls == []
    assert prompts
    assert "Hand Title" in prompts[0]
    assert "composited later" not in prompts[0].lower()


def test_execute_task_title_style_source_ai_mimic_uses_page_reference_image(tmp_path, monkeypatch):
    """title_style_source="ai_mimic_reference" 时不查本地风格库，照本页参考图现场生成。"""
    _isolate(tmp_path, monkeypatch)

    draft = _make_draft([
        {
            "index": 1,
            "config": {
                "prompt": "page 1 layout",
                "bg_prompt": "page 1 layout",
                "has_screenshot": False,
                "has_model": False,
                "screenshot": "",
                "slogan": "标题一",
                "title_style_source": "ai_mimic_reference",
            },
        },
    ])

    pick_calls = []
    title_calls = []

    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (255, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)
    monkeypatch.setattr(
        generator, "pick_random_title_style",
        lambda: pick_calls.append(1) or "should-not-be-used",
    )

    def fake_generate_title(text, style_id=None, reference_image=None, out_size=None):
        title_calls.append((text, style_id, reference_image is not None))
        return None

    monkeypatch.setattr(generator, "generate_title_image", fake_generate_title)

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="single",
        page_indices=[1],
        screenshot_path="",
    )
    task_worker._execute_task(task["id"])

    # 不参与「整任务只随机一次」预扫描——本页是唯一页且走 ai_mimic_reference，
    # 不应触发 pick_random_title_style。
    assert pick_calls == []
    assert title_calls == [("标题一", None, True)]
    assert task_store.load_task(task["id"])["status"] == task_store.STATUS_DONE


def _running_task(started_ago_min: float | None) -> dict:
    """落一条 running 任务；started_ago_min 为 None 表示缺 started_at。"""
    task = task_store.create_task("draft-x", "粉红", "single", [5], "")
    task_store.update_status(task["id"], task_store.STATUS_RUNNING)
    full = task_store.load_task(task["id"])
    if started_ago_min is None:
        full["started_at"] = None
    else:
        full["started_at"] = (
            datetime.now(timezone.utc) - timedelta(minutes=started_ago_min)
        ).isoformat()
    task_store.save_task(full)
    return full


def test_recover_stale_tasks_requeues_young_running_orphan(tmp_path, monkeypatch):
    """热重载时 running 未满 10 分钟也是孤儿，必须重新入队，否则界面会一直转。"""
    _isolate(tmp_path, monkeypatch)
    enqueued: list[str] = []
    monkeypatch.setattr(task_worker, "enqueue", enqueued.append)
    monkeypatch.setattr(task_worker, "_current_task_ids", set(), raising=False)

    task = _running_task(2)

    n = task_worker.recover_stale_tasks()

    assert n == 1
    assert enqueued == [task["id"]]
    restored = task_store.load_task(task["id"])
    assert restored["status"] == task_store.STATUS_QUEUED
    assert restored["started_at"] is None


def test_recover_stale_tasks_marks_old_running_orphan_error(tmp_path, monkeypatch):
    """孤儿 running 超过 10 分钟标失败，避免无限重试一个已经丢失的任务。"""
    _isolate(tmp_path, monkeypatch)
    enqueued: list[str] = []
    monkeypatch.setattr(task_worker, "enqueue", enqueued.append)
    monkeypatch.setattr(task_worker, "_current_task_ids", set(), raising=False)

    task = _running_task(15)

    n = task_worker.recover_stale_tasks()

    assert n == 1
    assert enqueued == []
    restored = task_store.load_task(task["id"])
    assert restored["status"] == task_store.STATUS_ERROR
    assert restored["error"]


def test_execute_task_reads_object_prompts_as_text(tmp_path, monkeypatch):
    """生成时把配置里的 Prompt 对象收成正文，草稿磁盘上的对象保持不动。"""
    _isolate(tmp_path, monkeypatch)
    nested = {"prompt": "版式正文", "size": "1290x2796"}
    bg = {"prompt": "背景正文", "background": "pink"}
    decor = {"prompt": "装饰正文", "size": "1x1"}
    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": nested,
                "bg_prompt": bg,
                "decor_prompt": decor,
                "has_screenshot": True,
                "has_model": False,
                "screenshot": "screenshot_p0.png",
                "slogan": "固定标题",
                "render_mode": "layout_decorate",
                "layout_id": "centered_top",
            },
            "_ss_color": (10, 20, 30, 255),
        },
    ])
    seen = {}

    def fake_bg(value, _doc, colors=None):
        seen["bg"] = value
        return value

    def fake_render(**kwargs):
        seen["page_prompt"] = kwargs["page_prompt"]
        seen["decor_prompt"] = kwargs["decor_prompt"]
        return {
            "image": Image.new("RGBA", (6, 6), (1, 2, 3, 255)),
            "prompt": "DECORATE-ONLY",
            "title_status": "pasted",
        }

    monkeypatch.setattr(layout_render, "render_layout_page", fake_render)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", fake_bg)
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: (_ for _ in ()).throw(AssertionError("布局贴图不应走整图 AI")),
    )

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="page",
        page_indices=[0],
        screenshot_path="",
        product_doc="一个专注 App",
    )
    task_worker._execute_task(task["id"])

    assert task_store.load_task(task["id"])["status"] == task_store.STATUS_DONE
    assert seen["bg"] == "背景正文"
    assert seen["page_prompt"] == "版式正文"
    assert seen["decor_prompt"] == "装饰正文"
    disk = draft_store.load_draft(draft["id"])["pages"][0]["config"]
    assert disk["prompt"] == nested
    assert disk["bg_prompt"] == bg
    assert disk["decor_prompt"] == decor


def test_execute_task_layout_decorate_uses_layout_render_not_full_ai(tmp_path, monkeypatch):
    """布局贴图页把截图、标题参数和模特交给 layout_render，不再走整图 AI。"""
    _isolate(tmp_path, monkeypatch)
    model_path = tmp_path / "model.png"
    Image.new("RGBA", (4, 4), (9, 9, 9, 255)).save(model_path)
    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "page skeleton that must not be sent",
                "bg_prompt": "forest",
                "has_screenshot": True,
                "has_model": True,
                "model_gender": "male",
                "screenshot": "screenshot_p0.png",
                "slogan": "固定标题",
                "title_mode": "ai_integrated",
                "title_style_source": "library",
                "title_style": "chat_bubble",
                "title_x": 12,
                "title_y": 34,
                "render_mode": "layout_decorate",
                "layout_id": "centered_top",
                "frame_style_id": "white",
            },
            "_ss_color": (10, 20, 30, 255),
        },
    ])
    calls = []

    def fake_render(**kwargs):
        calls.append(kwargs)
        return {
            "image": Image.new("RGBA", (6, 6), (1, 2, 3, 255)),
            "prompt": "DECORATE-ONLY",
            "title_status": "pasted",
        }

    monkeypatch.setattr(layout_render, "render_layout_page", fake_render)
    monkeypatch.setattr(generator, "pick_model_image", lambda *_a, **_k: str(model_path))
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: (_ for _ in ()).throw(AssertionError("整图 AI 不应被调用")),
    )
    monkeypatch.setattr(
        generator, "generate_title_copy",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("布局贴图不走标题直出文案")),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, _doc, colors=None: f"material:{bg}")

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="page",
        page_indices=[0],
        screenshot_path="",
        product_doc="一个专注 App",
    )
    task_worker._execute_task(task["id"])

    assert task_store.load_task(task["id"])["status"] == task_store.STATUS_DONE
    assert len(calls) == 1
    got = calls[0]
    assert got["bg_prompt"] == "material:forest"
    assert got["slogan"] == "固定标题"
    assert got["title_style"] == "chat_bubble"
    assert got["title_x"] == 12
    assert got["title_y"] == 34
    assert got["layout_id"] == "centered_top"
    assert got["frame_style_id"] == "white"
    assert got["model_gender"] == "male"
    assert got["screenshot"].getpixel((0, 0))[:3] == (10, 20, 30)
    assert got["model_image"].getpixel((0, 0))[:3] == (9, 9, 9)
    assert "page skeleton" not in got["bg_prompt"]
    saved = draft_store.load_draft(draft["id"])
    assert saved["pages"][0]["sent_prompt"] == "DECORATE-ONLY"


def test_execute_task_saves_greenscreen_raw_and_keyed(tmp_path, monkeypatch):
    """绿幕页把原图和抠图落到资产目录，并写进草稿和任务结果。"""
    _isolate(tmp_path, monkeypatch)
    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "decoration only",
                "bg_prompt": "forest",
                "has_screenshot": True,
                "has_model": False,
                "screenshot": "screenshot_p0.png",
                "slogan": "",
                "render_mode": "layout_decorate",
                "decorate_mode": "overlay",
            },
            "_ss_color": (10, 20, 30, 255),
        },
    ])

    def fake_render(**_kwargs):
        return {
            "image": Image.new("RGBA", (6, 6), (1, 2, 3, 255)),
            "intermediate": Image.new("RGBA", (6, 6), (4, 5, 6, 255)),
            "greenscreen_raw": Image.new("RGBA", (6, 6), (0, 255, 0, 255)),
            "greenscreen_keyed": Image.new("RGBA", (6, 6), (255, 0, 0, 255)),
            "prompt": "GREEN",
            "title_status": "pasted",
        }

    monkeypatch.setattr(layout_render, "render_layout_page", fake_render)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, _doc, colors=None: bg)
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: (_ for _ in ()).throw(AssertionError("整图 AI 不应被调用")),
    )

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="page",
        page_indices=[0],
        screenshot_path="",
        product_doc="衣柜",
    )
    task_worker._execute_task(task["id"])

    asset_dir = draft_store.assets_dir(draft["id"])
    raw = Image.open(asset_dir / "greenscreen_raw_0.png")
    keyed = Image.open(asset_dir / "greenscreen_keyed_0.png")
    assert raw.getpixel((0, 0))[:3] == (0, 255, 0)
    assert keyed.getpixel((0, 0))[:3] == (255, 0, 0)
    page = draft_store.load_draft(draft["id"])["pages"][0]
    assert page["greenscreen_raw_image"] == "greenscreen_raw_0.png"
    assert page["greenscreen_keyed_image"] == "greenscreen_keyed_0.png"
    saved = task_store.load_task(task["id"])["results"][0]
    assert saved["greenscreen_raw_url"].endswith("/greenscreen_raw_0.png")
    assert saved["greenscreen_keyed_url"].endswith("/greenscreen_keyed_0.png")


def test_execute_task_without_render_mode_does_not_call_layout_render(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "page 0 phone layout",
                "bg_prompt": "page 0 phone layout",
                "has_screenshot": True,
                "has_model": False,
                "screenshot": "screenshot_p0.png",
                "slogan": "",
            },
            "_ss_color": (10, 20, 30, 255),
        },
    ])
    calls = []
    monkeypatch.setattr(layout_render, "render_layout_page", lambda **kwargs: calls.append(kwargs))
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (255, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, _doc, colors=None: bg)

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="page",
        page_indices=[0],
        screenshot_path="",
    )
    task_worker._execute_task(task["id"])

    assert calls == []
    assert task_store.load_task(task["id"])["status"] == task_store.STATUS_DONE


def test_execute_task_layout_decorate_fails_without_screenshot(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "hero turned layout",
                "has_screenshot": False,
                "has_model": False,
                "screenshot": "",
                "slogan": "",
                "render_mode": "layout_decorate",
            },
        },
    ])
    monkeypatch.setattr(
        layout_render, "render_layout_page",
        lambda **_k: (_ for _ in ()).throw(AssertionError("没有截图不应进入贴图")),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, _doc, colors=None: bg)
    monkeypatch.setattr(generator, "generate_store_image", lambda **_k: Image.new("RGBA", (4, 4), (1, 1, 1, 255)))
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="page",
        page_indices=[0],
        screenshot_path="",
    )
    task_worker._execute_task(task["id"])

    done = task_store.load_task(task["id"])
    assert done["status"] == task_store.STATUS_ERROR
    assert "截图" in done["results"][0]["error"]


def test_recover_stale_tasks_skips_task_this_worker_is_running(tmp_path, monkeypatch):
    """本进程正在执行的 running 不是孤儿，恢复逻辑不得把它踢掉。"""
    _isolate(tmp_path, monkeypatch)
    enqueued: list[str] = []
    monkeypatch.setattr(task_worker, "enqueue", enqueued.append)

    task = _running_task(20)
    monkeypatch.setattr(task_worker, "_current_task_ids", {task["id"]}, raising=False)

    n = task_worker.recover_stale_tasks()

    assert n == 0
    assert enqueued == []
    assert task_store.load_task(task["id"])["status"] == task_store.STATUS_RUNNING


def test_reap_orphaned_running_marks_old_noncurrent_error(tmp_path, monkeypatch):
    """进程还活着时，磁盘上残留的别人的 running 也要被清掉，不能只等下次启动。"""
    _isolate(tmp_path, monkeypatch)
    monkeypatch.setattr(task_worker, "_current_task_ids", {"live-task"}, raising=False)

    zombie = _running_task(12)

    n = task_worker.reap_orphaned_running()

    assert n == 1
    assert task_store.load_task(zombie["id"])["status"] == task_store.STATUS_ERROR


def test_execute_task_reserves_one_model_per_slot(tmp_path, monkeypatch):
    """每个画面外名额在并行前各抽一张；标题按摆放出图，失败序号写进说明。"""
    _isolate(tmp_path, monkeypatch)
    female = tmp_path / "female.png"
    male = tmp_path / "male.png"
    Image.new("RGBA", (4, 4), (10, 20, 30, 255)).save(female)
    Image.new("RGBA", (4, 4), (40, 50, 60, 255)).save(male)
    paths = [str(female), str(male)]
    picks = []
    store_counts = []
    sizes = []

    def fake_pick(exclude=None, gender="female"):
        picks.append((gender, list(exclude or [])))
        return paths[len(picks) - 1]

    def fake_store(**kwargs):
        store_counts.append(len(kwargs.get("model_images") or []))
        return Image.new("RGBA", (8, 8), (255, 0, 0, 255))

    def fake_title(text, style_id=None, reference_image=None, out_size=None):
        sizes.append(out_size)
        # 半幅那一处失败。两处并行时，完成顺序不一定是摆放顺序。
        if out_size == (645, 272):
            return None
        return Image.new("RGBA", (4, 4), (0, 255, 0, 255))

    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "two people outside the screen",
                "bg_prompt": "two people outside the screen",
                "has_screenshot": False,
                "models": [{"gender": "female"}, {"gender": "male"}],
                "main_title": "Track",
                "subtitle": "Daily",
                "title_placements": [
                    {"x": 1, "y": 2, "scale": 1},
                    {"x": 3, "y": 4, "scale": 0.5},
                ],
                "title_mode": "separate",
            },
        },
    ])
    monkeypatch.setattr(generator, "pick_model_image", fake_pick)
    monkeypatch.setattr(generator, "generate_store_image", fake_store)
    monkeypatch.setattr(generator, "generate_title_image", fake_title)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="single",
        page_indices=[0],
        screenshot_path="",
    )
    task_worker._execute_task(task["id"])

    assert [gender for gender, _exclude in picks] == ["female", "male"]
    assert paths[0] in picks[1][1]
    assert store_counts == [2]
    assert sorted(sizes) == [(645, 272), (1290, 543)]
    note = task_store.load_task(task["id"])["results"][0].get("title_note", "")
    assert "第 2 处" in note


def test_execute_task_empty_placements_skips_title_like_empty_copy(tmp_path, monkeypatch):
    """单独合成时 title_placements 为空：不贴标题，说明与空文案同类，不写标题生成失败。"""
    _isolate(tmp_path, monkeypatch)
    title_calls = []

    def fake_title(text, style_id=None, reference_image=None, out_size=None):
        title_calls.append(text)
        return Image.new("RGBA", (4, 4), (0, 255, 0, 255))

    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "phone only",
                "bg_prompt": "phone only",
                "has_screenshot": False,
                "has_model": False,
                "main_title": "Track",
                "subtitle": "Daily",
                "title_placements": [],
                "title_mode": "separate",
            },
        },
    ])
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (255, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "generate_title_image", fake_title)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="single",
        page_indices=[0],
        screenshot_path="",
    )
    task_worker._execute_task(task["id"])

    note = task_store.load_task(task["id"])["results"][0].get("title_note", "")
    assert title_calls == []
    assert note == "未填写 Slogan，本次未合成标题"
    assert "标题生成失败" not in note


def test_execute_task_legacy_page_still_picks_one_model(tmp_path, monkeypatch):
    """旧页没有新字段时仍只抽一名男模特，标题按单点坐标用 1290×543。"""
    _isolate(tmp_path, monkeypatch)
    male = tmp_path / "male.png"
    Image.new("RGBA", (4, 4), (7, 8, 9, 255)).save(male)
    picks = []
    sizes = []

    def fake_pick(exclude=None, gender="female"):
        picks.append((gender, list(exclude or [])))
        return str(male)

    def fake_title(text, style_id=None, reference_image=None, out_size=None):
        sizes.append(out_size)
        return Image.new("RGBA", (4, 4), (0, 255, 0, 255))

    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "legacy single model",
                "bg_prompt": "legacy single model",
                # 没有截图文件，避免先占屏内名额；旧字段本身不含新的 models / placements。
                "has_screenshot": False,
                "has_model": True,
                "model_gender": "male",
                "slogan": "Old",
                "title_x": 7,
                "title_y": 8,
            },
        },
    ])
    monkeypatch.setattr(generator, "pick_model_image", fake_pick)
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (255, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "generate_title_image", fake_title)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="single",
        page_indices=[0],
        screenshot_path="",
    )
    task_worker._execute_task(task["id"])

    assert picks == [("male", [])]
    assert sizes == [(1290, 543)]


def test_execute_task_slogan_mode_chooses_ai_even_when_copy_is_filled(tmp_path, monkeypatch):
    """手填留空不叫 AI；slogan_mode 为 ai 时忽略已填主副标题。"""
    _isolate(tmp_path, monkeypatch)
    prompts = []

    def fake_slogan(page_prompt, _product_doc):
        prompts.append(page_prompt)
        if page_prompt == "ai fail":
            return ""
        return "Fresh Copy"

    def fake_title(text, style_id=None, reference_image=None, out_size=None):
        return Image.new("RGBA", (4, 4), (0, 255, 0, 255))

    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "blank manual",
                "bg_prompt": "blank manual",
                "has_screenshot": False,
                "main_title": "",
                "subtitle": "",
            },
        },
        {
            "index": 1,
            "config": {
                "prompt": "ai ok",
                "bg_prompt": "ai ok",
                "has_screenshot": False,
                "slogan_mode": "ai",
                "main_title": "Keep",
                "subtitle": "Me",
            },
        },
        {
            "index": 2,
            "config": {
                "prompt": "ai fail",
                "bg_prompt": "ai fail",
                "has_screenshot": False,
                "slogan_mode": "ai",
                "main_title": "Keep",
            },
        },
    ])
    monkeypatch.setattr(generator, "generate_slogan", fake_slogan)
    monkeypatch.setattr(generator, "generate_title_image", fake_title)
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (255, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="all",
        page_indices=[0, 1, 2],
        screenshot_path="",
        product_doc="一个记录 App",
    )
    task_worker._execute_task(task["id"])

    done = task_store.load_task(task["id"])
    notes = {item["index"]: item.get("title_note", "") for item in done["results"]}
    assert sorted(prompts) == ["ai fail", "ai ok"]
    assert "未填写 Slogan" in notes[0]
    assert "Fresh Copy" in notes[1]
    assert "AI 生成标题文案失败" in notes[2]
    assert "Keep" not in notes[1]


def test_execute_task_title_slots_fill_blank_extras_with_ai(tmp_path, monkeypatch):
    """手填时第 1 条留空不贴；第 2 条空则由 AI 写。整页 AI 时不使用已填文字。"""
    _isolate(tmp_path, monkeypatch)
    prompts = []

    def fake_slogan(page_prompt, _product_doc, *, avoid=None, single_line=False):
        prompts.append((page_prompt, list(avoid or []), single_line))
        if page_prompt == "ai page":
            return "Line A" if not avoid else ""
        return "Second Line"

    drawn = []

    def fake_title(text, style_id=None, reference_image=None, out_size=None):
        drawn.append(text)
        return Image.new("RGBA", (4, 4), (0, 255, 0, 255))

    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "manual page",
                "bg_prompt": "manual page",
                "has_screenshot": False,
                "slogan_mode": "manual",
                "titles": [
                    {"text": "", "x": 0, "y": 0, "scale": 1},
                    {"text": "", "x": 40, "y": 40, "scale": 1},
                ],
            },
        },
        {
            "index": 1,
            "config": {
                "prompt": "ai page",
                "bg_prompt": "ai page",
                "has_screenshot": False,
                "slogan_mode": "ai",
                "titles": [
                    {"text": "Keep", "x": 0, "y": 0, "scale": 1},
                    {"text": "Keep", "x": 10, "y": 10, "scale": 1},
                ],
            },
        },
    ])
    monkeypatch.setattr(generator, "generate_slogan", fake_slogan)
    monkeypatch.setattr(generator, "generate_title_image", fake_title)
    monkeypatch.setattr(
        generator, "generate_store_image",
        lambda **_k: Image.new("RGBA", (8, 8), (255, 0, 0, 255)),
    )
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, doc, colors=None: bg)

    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="all",
        page_indices=[0, 1],
        screenshot_path="",
        product_doc="一个记录 App",
    )
    task_worker._execute_task(task["id"])

    done = task_store.load_task(task["id"])
    notes = {item["index"]: item.get("title_note", "") for item in done["results"]}
    assert drawn.count("Second Line") == 1
    assert "Keep" not in drawn
    assert "Second Line" in notes[0]
    assert "第 2 条标题没有贴上" in notes[1]
    assert all(single for _prompt, _avoid, single in prompts)


def test_preview_with_one_screenshot_ignores_larger_count(tmp_path, monkeypatch):
    """预览只有一张截图时，张数设成 3 仍只附这一张，提示继续叫 screenshot.png。"""
    _isolate(tmp_path, monkeypatch)
    draft = _make_draft([
        {
            "index": 0,
            "config": {
                "prompt": "one phone",
                "bg_prompt": "one phone",
                "has_screenshot": True,
                "has_model": False,
                "screenshot": "screenshot_p0.png",
                "screenshot_count": 3,
                "slogan": "",
            },
            "_ss_color": (4, 5, 6, 255),
        },
    ])
    prompts = []

    def fake_generate(*, prompt, screenshot, screenshots=None, **_k):
        prompts.append(prompt)
        assert screenshot is not None
        assert screenshots is None or len(screenshots) <= 1
        return Image.new("RGBA", (8, 8), (1, 2, 3, 255))

    monkeypatch.setattr(generator, "generate_store_image", fake_generate)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, _doc, colors=None: bg)
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)
    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="all",
        page_indices=[0],
        screenshot_path="",
    )
    task_worker._execute_task(task["id"])
    assert prompts
    assert "screenshot.png" in prompts[0].lower()
    assert "screenshot-1.png" not in prompts[0].lower()


def test_preview_with_several_page_screenshots_attaches_the_requested_count(tmp_path, monkeypatch):
    """草稿里已有多张截图时，整图按张数从页序开头连续附上，并写成 screenshot-N.png。"""
    _isolate(tmp_path, monkeypatch)
    pages = []
    for index, color in enumerate((
        (1, 0, 0, 255),
        (0, 2, 0, 255),
        (0, 0, 3, 255),
        (4, 4, 0, 255),
    )):
        pages.append({
            "index": index,
            "config": {
                "prompt": f"page {index}",
                "bg_prompt": f"page {index}",
                "ai_prompt": "Replace every lower phone screen.",
                "has_screenshot": True,
                "has_model": False,
                "screenshot": f"screenshot_p{index}.png",
                "screenshot_count": 4 if index == 1 else 1,
                "slogan": "",
            },
            "_ss_color": color,
        })
    draft = _make_draft(pages)
    seen = {}

    def fake_generate(*, prompt, screenshot, screenshots=None, **_k):
        shots = screenshots if screenshots else [screenshot]
        seen["colors"] = [shot.getpixel((0, 0))[:3] for shot in shots]
        seen["prompt"] = prompt
        return Image.new("RGBA", (8, 8), (1, 2, 3, 255))

    monkeypatch.setattr(generator, "generate_store_image", fake_generate)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, _doc, colors=None: bg)
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)
    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="selected",
        page_indices=[1],
        screenshot_path="",
    )
    task_worker._execute_task(task["id"])
    assert seen["colors"] == [(1, 0, 0), (0, 2, 0), (0, 0, 3), (4, 4, 0)]
    lower = seen["prompt"].lower()
    assert "2. **screenshot-1.png**" in lower
    assert "screenshot-4.png" in lower
    assert "2. **screenshot.png**" not in lower


def test_single_page_retries_once_and_keeps_the_higher_score(tmp_path, monkeypatch):
    """设计台单张生成：第一张不合格就再出一张，留下分数更高的。"""
    from core.designer import page_review

    _isolate(tmp_path, monkeypatch)
    draft = _make_draft([{
        "index": 0,
        "config": {
            "prompt": "one page",
            "bg_prompt": "soft background",
            "has_screenshot": False,
            "has_model": False,
            "screenshot": "",
            "slogan": "",
        },
    }])
    made = []

    def fake_generate(**_kwargs):
        color = (255, 0, 0, 255) if not made else (0, 255, 0, 255)
        made.append(color)
        return Image.new("RGBA", (8, 8), color)

    def fake_review(image, **_kwargs):
        red = image.getpixel((0, 0))[0] == 255
        score = 30 if red else 90
        return {
            "score": score,
            "passed": not red,
            "hard_fail": red,
            "summary": "多了一只手" if red else "通过",
            "issues": ["extra hand"] if red else [],
            "retry_hint": "remove the extra hand",
            "dimensions": {"person_anatomy": score},
        }

    monkeypatch.setattr(generator, "generate_store_image", fake_generate)
    monkeypatch.setattr(generator, "extract_theme_colors", lambda *_a, **_k: {})
    monkeypatch.setattr(generator, "materialize_background_prompt", lambda bg, _doc, colors=None: bg)
    monkeypatch.setattr(page_review, "review_page", fake_review)
    task = task_store.create_task(
        draft_id=draft["id"],
        draft_name=draft["name"],
        scope="single",
        page_indices=[0],
        screenshot_path="",
        quality_gate=True,
    )
    task_worker._execute_task(task["id"])

    assert len(made) == 2
    saved = draft_store.load_draft(draft["id"])
    with Image.open(draft_store.assets_dir(draft["id"]) / saved["pages"][0]["generated_image"]) as image:
        assert image.getpixel((0, 0))[:3] == (0, 255, 0)
    done = task_store.load_task(task["id"])
    quality = done["results"][0]["quality"]
    assert quality["selected_attempt"] == 2
    assert quality["selected_score"] == 90
    assert "质量分 90" in done["results"][0]["title_note"]
