"""four-panel-showcase 模板的结构校验与关键约束基线。

本模板三大特征：
  (a) 宽画布（tiles=4）：整幅 5160×2796 一步步叠元素，最后 slice_tiles 切成 4 张上架图。
  (b) 栏0 手机右倾（tilt_angles=[-8.0]，负=顶向右）：视觉动态，机身向栏1延伸。
  (c) 栏1 生活照走 ai_image(full portrait) → crop(cover)：真实生活场景，不走绿幕
      （草地/宠物等绿色不被抠绿误伤）。

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_template_four_panel_showcase.py -v
"""
from __future__ import annotations

from pathlib import Path

from demo.collage_poster.engine import load_template
from demo.collage_poster.handlers import HANDLERS

_DEMO = Path(__file__).resolve().parents[1]
_TEMPLATE = _DEMO / "templates" / "four-panel-showcase.json"


def _steps_by_id(tpl: dict) -> dict:
    return {s["id"]: s for s in tpl["steps"]}


# ---- (a) 结构：宽画布 + slice_tiles 交付 ----

def test_template_loads_with_tiles_4():
    """模板加载零报错，canvas.tiles=4（宽画布），outputs=[tiles]（切片交付）。"""
    tpl = load_template(_TEMPLATE, HANDLERS.keys())
    assert tpl["id"] == "four-panel-showcase"
    assert tpl["tiles"] == 4
    assert tpl["outputs"] == ["tiles"]


def test_final_step_is_slice_tiles():
    """最后一步是 slice_tiles，输入叠好徽章的整幅宽图 wide_badged。"""
    tpl = load_template(_TEMPLATE, HANDLERS.keys())
    steps = _steps_by_id(tpl)
    assert steps["tiles"]["type"] == "slice_tiles"
    assert steps["tiles"]["inputs"] == ["wide_badged"]


# ---- (b) 栏0 手机右倾：内联布局 tilt_angles=[-8.0] ----

def test_g0_uses_inline_layout_with_left_tilt():
    """g0（栏0 几何）走内联布局，tilt_angles=[15.0]（左倾 15°）+ 右移向栏1延伸。"""
    tpl = load_template(_TEMPLATE, HANDLERS.keys())
    steps = _steps_by_id(tpl)
    g0 = steps["g0"]
    assert g0["type"] == "resolve_layout"
    assert g0["params"]["tile"] == 0
    assert "layout" in g0["params"], "g0 须用内联布局（不是 layout_id）"
    layout = g0["params"]["layout"]
    assert layout.get("tilt_angles") == [15.0], "栏0 手机须左倾 15°（正角度=顶向左）"
    assert layout.get("phone_overflow") is True, "出血模式，底部溢出"
    assert layout.get("phone_h_shift") > 0, "栏0 手机须右移，向栏1延伸（phone_h_shift > 0）"
    # title_center 的 x 分量偏左（给右移的手机让位）
    assert layout.get("title_center")[0] < 0.5, "标题中心 x 须偏左（给右移手机让位）"


# ---- (c) 栏1 生活照：ai_image(full portrait) + crop(cover) ----

def test_lifestyle_is_full_frame_ai_image_with_edge_fade():
    """栏1 生活照走 ai_image(full-frame) + edge_fade(四周淡出) + overlay_layer，与背景融合。

    绿幕抠图会删掉所有绿色区域（草地、树叶、宠物毛色等），导致生活场景被毁。
    故这里用 ai_image 出整幅竖图，crop_screenshot(cover) 到精确尺寸，再 edge_fade
    让四边 alpha 渐变透明，全幅照片的硬矩形边界整体溶进背景（不再像贴上去的一块）。
    """
    tpl = load_template(_TEMPLATE, HANDLERS.keys())
    steps = _steps_by_id(tpl)

    # lifestyle 走 ai_image，不是 gen_layer（后者走绿幕）
    assert steps["lifestyle"]["type"] == "ai_image"
    assert steps["lifestyle"]["params"]["size"] == "1456x3152"  # 合法档，竖图
    assert steps["lifestyle"]["inputs"][0] == "lifestyle_prompt"

    # lifestyle_prompt 走 clean_bg（纯出图），不是 foreground（绿幕模板）
    assert steps["lifestyle_prompt"]["params"]["template"] == "clean_bg"

    # crop_screenshot 把合法档 cover 到精确 1290×2796
    assert steps["lifestyle_layer"]["type"] == "crop_screenshot"
    assert steps["lifestyle_layer"]["params"]["target_size"] == [1290, 2796]
    assert steps["lifestyle_layer"]["params"]["fit"] == "cover"

    # edge_fade 让四周淡出（顶 35%、底 22%、左右各 12%，硬矩形边界溶进背景）
    assert steps["lifestyle_faded"]["type"] == "edge_fade"
    assert steps["lifestyle_faded"]["inputs"] == ["lifestyle_layer"]
    assert steps["lifestyle_faded"]["params"]["top"] == 0.35
    assert steps["lifestyle_faded"]["params"]["bottom"] == 0.22
    assert steps["lifestyle_faded"]["params"]["left"] == 0.12
    assert steps["lifestyle_faded"]["params"]["right"] == 0.12

    # overlay_layer 把淡出后的生活照层贴到栏1（offset=[1290, 0]）
    assert steps["bg_with_lifestyle"]["type"] == "overlay_layer"
    assert steps["bg_with_lifestyle"]["inputs"][1] == "lifestyle_faded"
    assert steps["bg_with_lifestyle"]["params"]["offset"] == [1290, 0]


def test_background_uses_app_description_and_all_screenshots():
    """整幅背景须以 App 语义、统一主题和四张截图共同作为生成依据。"""
    tpl = load_template(_TEMPLATE, HANDLERS.keys())
    steps = _steps_by_id(tpl)
    assert steps["bg_prompt"]["inputs"] == ["theme"]
    assert steps["bg_prompt"]["params"].get("include_app_desc") is True
    assert steps["bg"]["inputs"] == ["bg_prompt", "screen1", "screen2", "screen3", "screen4"]

    # 背景视觉方案由一次 theme 分析产出，prompt 再消费，不能只靠下游写死背景风格。
    derive = steps["theme"]["params"].get("derive")
    assert isinstance(derive, dict) and "bg_prompt" in derive
    assert "高饱和" in derive["bg_prompt"] and "生动" in derive["bg_prompt"]
    assert "{bg_prompt}" in steps["bg_prompt"]["params"]["prompt_hint"]


# ---- (d) 栏1(第二张) 底部麦穗徽章；栏0 无印章、栏2 无按钮 ----

def test_badge_on_tile1_bottom():
    """栏1(第二张)底部叠麦穗徽章：gen_badge 出 600×380 透明层，overlay_layer 摆到 tile1 底部。

    gen_badge 读 wheat 参考素材 + theme 出徽章层（不吃 prompt 字符串；出图 prompt 末尾带纯绿幕
    硬约束 → 抠绿成透明）、抠绿后垫暗色圆角底板（backdrop=true）令文字在杂底照片上可读；
    overlay_layer 以 anchor=bottom-left + offset 摆到 tile 索引1：右边距 tile1 右界留 5% 宽度
    margin、距整幅底边约 5%(≈140px)；因构图全在切片前的整幅宽画布上，徽章须排在 slice_tiles 前。
    """
    tpl = load_template(_TEMPLATE, HANDLERS.keys())
    steps = _steps_by_id(tpl)

    # 麦穗素材经 load_asset 读进来
    assert steps["wheat"]["type"] == "load_asset"
    assert steps["wheat"]["params"]["path"] == "references/badge/wheat_laurel.png"

    # gen_badge：吃 wheat + theme，出 600×380 透明徽章层 + 暗色底板
    assert steps["badge"]["type"] == "gen_badge"
    assert steps["badge"]["inputs"] == ["wheat", "theme"]
    assert steps["badge"]["params"]["out_size"] == [600, 380]
    assert steps["badge"]["params"]["backdrop"] is True

    # overlay_layer：叠到 wide_final 上，bottom-left 锚点 + offset 定位到 tile1 底部
    assert steps["wide_badged"]["type"] == "overlay_layer"
    assert steps["wide_badged"]["inputs"] == ["wide_final", "badge"]
    assert steps["wide_badged"]["params"]["anchor"] == "bottom-left"
    dx, dy = steps["wide_badged"]["params"]["offset"]
    # 水平：徽章(宽600)右边距 tile1 右界(2580)留 5% 宽度(1290*5%≈65px)margin → 左上角 x=2515-600=1915
    assert dx == 1915
    # 徽章整体落在 tile1 内、右边留 margin（不溢出到栏2）
    assert dx + 600 <= 2580, "徽章右边须留 margin、不溢出 tile1"
    assert 2580 - (dx + 600) == 65, "右 margin = 5% tile 宽(≈65px)"
    # 垂直：距整幅底边约 5%（2796*0.05≈140），dy 为负=上抬
    assert dy == -140

    # 徽章排在 slice_tiles 之前（构图都在整幅宽画布上）
    ids = [s["id"] for s in tpl["steps"]]
    assert ids.index("badge") < ids.index("tiles")
    assert ids.index("wide_badged") < ids.index("tiles")


def test_no_button_or_stamp_steps():
    """栏0 无印章、栏2 无按钮贴纸（此前按用户要求删除；徽章是本次新增、不在此列）。"""
    tpl = load_template(_TEMPLATE, HANDLERS.keys())
    steps = _steps_by_id(tpl)
    assert "badge_prompt" not in steps
    assert "bg_with_badge" not in steps
    assert "button" not in steps
    assert "button_prompt" not in steps
    assert "bg_with_button" not in steps

    # p0 直接吃 bg_with_lifestyle（不经过 button 层）
    assert steps["p0"]["inputs"][0] == "bg_with_lifestyle"


# ---- (e) 四栏都有手机或标题：g0/g1/g2/g3 几何都产出 ----

def test_all_four_tiles_have_geometry():
    """四格都走 resolve_layout 算几何（即使栏1 无手机，gen_title 仍需 headline_center）。"""
    tpl = load_template(_TEMPLATE, HANDLERS.keys())
    steps = _steps_by_id(tpl)
    for i, gid in enumerate(["g0", "g1", "g2", "g3"]):
        assert gid in steps
        assert steps[gid]["type"] == "resolve_layout"
        assert steps[gid]["params"]["tile"] == i


def test_three_phones_placed():
    """栏0/2/3 各贴一台手机；栏1 无手机（生活照占据该格）。"""
    tpl = load_template(_TEMPLATE, HANDLERS.keys())
    steps = _steps_by_id(tpl)

    # 三台手机：p0(栏0)、p2(栏2)、p3(栏3)
    for pid, geom_id in [("p0", "g0"), ("p2", "g2"), ("p3", "g3")]:
        assert steps[pid]["type"] == "place_phone"
        assert geom_id in steps[pid]["inputs"]

    # 无 p1（栏1 没手机）
    assert "p1" not in steps


def test_four_titles_wired_to_project_slogans():
    """四栏各接到项目 slogans 的对应下标（slogan_index 0/1/2/3）。

    plan 174 起，四格模板不再用 params.text 写死示例句，而是用 params.slogan_index
    从项目 slogans 数组按序取文案（截图数==标题数==4 天然一一对应）；
    项目未配 slogans 时 gen_title 回落全局 ctx.shared.slogan（见
    test_gen_title_falls_back_to_shared_slogan），故文案仍非写死。
    """
    tpl = load_template(_TEMPLATE, HANDLERS.keys())
    steps = _steps_by_id(tpl)

    indices = []
    for tid in ["t0", "t1", "t2", "wide_final"]:
        assert steps[tid]["type"] == "gen_title"
        # 不再写死 text，改由 slogan_index 从项目 slogans 取
        assert "text" not in steps[tid]["params"], f"{tid} 不应再写死 params.text"
        idx = steps[tid]["params"].get("slogan_index")
        assert idx is not None, f"{tid} 缺 params.slogan_index"
        indices.append(idx)

    # 四栏按序接到 0/1/2/3，一一对应四张截图
    assert indices == [0, 1, 2, 3], f"slogan_index 应按序为 0~3，实得 {indices}"


def test_four_titles_lock_to_fixed_white():
    """四栏标题必须固定纯白，不读取主题分析的深浅标题色。"""
    tpl = load_template(_TEMPLATE, HANDLERS.keys())
    steps = _steps_by_id(tpl)
    for tid in ["t0", "t1", "t2", "wide_final"]:
        assert steps[tid]["params"].get("color_mode") == "fixed_white"


def test_gen_title_falls_back_to_shared_slogan():
    """验证 gen_title 无 params.text 时回落 ctx.shared.slogan（证明 slogan 非写死）。"""
    from demo.collage_poster.handlers.gen_title import _resolve_text

    class _Shared:
        slogan = "External Slogan"

    class _Ctx:
        shared = _Shared()

    # 给了 params.text → 用它
    assert _resolve_text(_Ctx(), {"text": "Per-step Text"}) == "Per-step Text"
    # 没给 params.text → 回落外部传入的 slogan
    assert _resolve_text(_Ctx(), {}) == "External Slogan"
    assert _resolve_text(_Ctx(), {"text": ""}) == "External Slogan"
