"""plan 87：级别规划器 core/grade_planner.py 的单测。

用 fake client + monkeypatch 掉纯像素粗筛与 VLM 定位，不真调 VLM。
"""

import pytest

from core.grade import get_grade
from core import grade_planner


class _FakeClient:
    """占位 client，本身不被 monkeypatch 后的探测函数使用。"""


def _pages(n):
    return [{"index": i, "screenshot": f"/tmp/shot_{i}.png"} for i in range(1, n + 1)]


def _patch_probe(monkeypatch, boxes_by_index, *, ratio_ok=True, spy=None,
                 ratios_by_index=None):
    """monkeypatch 粗筛与 VLM 定位。

    boxes_by_index: {index: box_px or None}，命中返回该框。
    ratio_ok: 粗筛是否通过（True → 达阈值，默认给 1.0 大图占配额）。
    ratios_by_index: 可选 {index: 占比}，逐页指定纯像素粗筛占比，用于测分档
      （计配额 / 免配额）；给出时覆盖 ratio_ok。
    spy: 可选 list，记录 VLM 被调用的截图路径。
    """

    def fake_ratio(shot_path):
        idx = int(shot_path.rsplit("_", 1)[-1].split(".")[0])
        if ratios_by_index is not None:
            return ratios_by_index.get(idx, 0.0)
        return 1.0 if ratio_ok else 0.0

    def fake_locate(client, shot_path):
        if spy is not None:
            spy.append(shot_path)
        # 从路径末尾数字解析 index
        idx = int(shot_path.rsplit("_", 1)[-1].split(".")[0])
        box = boxes_by_index.get(idx)
        if box is None:
            return None
        return {"box_px": box, "area_frac": 1.0, "label": "photo"}

    monkeypatch.setattr(grade_planner, "_largest_embedded_photo_ratio", fake_ratio)
    monkeypatch.setattr(grade_planner, "locate_largest_embedded_photo", fake_locate)


# (a) 5 级 → 全 none
def test_grade_5_all_none(monkeypatch):
    spy = []
    _patch_probe(monkeypatch, {}, spy=spy)
    plans = grade_planner.plan_pages(get_grade("5"), _pages(4), _FakeClient())
    assert all(p.person == "none" for p in plans.values())
    assert spy == []  # allow_replace False → 不调 VLM


# (b) 6 级：2 页有框 → 那 2 页 replace，无框页 none，绝不 corner
def test_grade_6_replace_and_none(monkeypatch):
    _patch_probe(monkeypatch, {1: (0, 0, 10, 10), 3: (1, 1, 9, 9)})
    plans = grade_planner.plan_pages(get_grade("6"), _pages(3), _FakeClient())
    assert plans[1].person == "replace"
    assert plans[1].replace_box == (0, 0, 10, 10)
    assert plans[1].replace_style == "in_frame"  # 6 级框内换人
    assert plans[2].person == "none"
    assert plans[3].person == "replace"
    assert plans[3].replace_style == "in_frame"
    assert all(p.person != "corner" for p in plans.values())


# (b') 6 级：3 页全有框 → 只前 2 页 replace，第 3 页 none（配额 2 截断）
def test_grade_6_quota_truncates(monkeypatch):
    _patch_probe(
        monkeypatch, {1: (0, 0, 1, 1), 2: (0, 0, 2, 2), 3: (0, 0, 3, 3)}
    )
    plans = grade_planner.plan_pages(get_grade("6"), _pages(3), _FakeClient())
    assert plans[1].person == "replace"
    assert plans[2].person == "replace"
    assert plans[3].person == "none"
    assert all(p.person != "corner" for p in plans.values())


# (c) 7 级：有框页 replace、无框页 corner、非 none 页 ≤3
def test_grade_7_replace_and_corner(monkeypatch):
    _patch_probe(monkeypatch, {1: (0, 0, 1, 1), 3: (0, 0, 3, 3)})
    plans = grade_planner.plan_pages(get_grade("7"), _pages(4), _FakeClient())
    assert plans[1].person == "replace"
    assert plans[1].replace_style == "breakout"  # 7 级突破式冲出框
    assert plans[2].person == "corner"
    assert plans[3].person == "replace"
    assert plans[3].replace_style == "breakout"
    non_none = [p for p in plans.values() if p.person != "none"]
    assert len(non_none) <= 3


# (c'') 7 级「不按 index」：仅靠后两页有框，配额 3 应优先喂给有框页做突破，
# 无框页拿剩余配额外放——而非让靠前无框页把配额抢光、有框页失位。
def test_grade_7_boxes_win_quota_over_index(monkeypatch):
    # 图3、图4 有内嵌框；图1、图2 无框。
    _patch_probe(monkeypatch, {3: (0, 0, 3, 3), 4: (0, 0, 4, 4)})
    plans = grade_planner.plan_pages(get_grade("7"), _pages(4), _FakeClient())
    # 第一趟：有框的图3、图4 先吃配额做突破 replace（与页序无关）。
    assert plans[3].person == "replace"
    assert plans[3].replace_style == "breakout"
    assert plans[4].person == "replace"
    assert plans[4].replace_style == "breakout"
    # 第二趟：剩余配额 1 给靠前无框页 → 图1 外放、图2 配额尽 none。
    assert plans[1].person == "corner"
    assert plans[2].person == "none"
    non_none = [p for p in plans.values() if p.person != "none"]
    assert len(non_none) == 3  # 合计不超过配额 3


# (c') 7 级：4 页全有框 → 前 3 页 replace，第 4 页 none
def test_grade_7_all_boxes_quota(monkeypatch):
    _patch_probe(
        monkeypatch,
        {1: (0, 0, 1, 1), 2: (0, 0, 2, 2), 3: (0, 0, 3, 3), 4: (0, 0, 4, 4)},
    )
    plans = grade_planner.plan_pages(get_grade("7"), _pages(4), _FakeClient())
    assert plans[1].person == "replace"
    assert plans[2].person == "replace"
    assert plans[3].person == "replace"
    assert plans[4].person == "none"


# (d) 8 级：每页 corner（配额 -1 无上限）、replace_box 恒 None，且不调 VLM
def test_grade_8_corner_every_page_no_vlm(monkeypatch):
    spy = []
    _patch_probe(monkeypatch, {1: (0, 0, 1, 1), 2: (0, 0, 2, 2)}, spy=spy)
    plans = grade_planner.plan_pages(get_grade("8"), _pages(4), _FakeClient())
    # 8 级无上限：4 页全外放，男女性别另由 _gender_for_index 决定（图4男模特）。
    assert all(p.person == "corner" for p in plans.values())
    assert all(p.replace_box is None for p in plans.values())
    # 8 级不产生 replace，不涉及 replace_style（全默认 in_frame）
    assert all(p.replace_style == "in_frame" for p in plans.values())
    assert spy == []  # allow_replace False → 跳过探测


# (e) 配额边界：乱序输入也按 index 升序截断
def test_grade_6_out_of_order_index(monkeypatch):
    _patch_probe(
        monkeypatch, {1: (0, 0, 1, 1), 2: (0, 0, 2, 2), 3: (0, 0, 3, 3)}
    )
    pages = [
        {"index": 3, "screenshot": "/tmp/shot_3.png"},
        {"index": 1, "screenshot": "/tmp/shot_1.png"},
        {"index": 2, "screenshot": "/tmp/shot_2.png"},
    ]
    plans = grade_planner.plan_pages(get_grade("6"), pages, _FakeClient())
    # 按 index 升序消费配额 2：index 1、2 得 replace，index 3 截断为 none
    assert plans[1].person == "replace"
    assert plans[2].person == "replace"
    assert plans[3].person == "none"


# 粗筛不通过 → 不调 VLM、无 replace（6 级整套无大图→第三趟兜底 1 个 corner）
def test_coarse_filter_skips_vlm(monkeypatch):
    spy = []
    _patch_probe(monkeypatch, {1: (0, 0, 1, 1)}, ratio_ok=False, spy=spy)
    plans = grade_planner.plan_pages(get_grade("6"), _pages(2), _FakeClient())
    assert spy == []  # 粗筛不通过 → 不调 VLM
    assert all(p.person != "replace" for p in plans.values())  # 无框 → 无换人
    # 6 级整套无大图可换 → 第三趟兜底 1 个 corner（最靠前的 none 页），其余 none
    assert [p.person for p in (plans[1], plans[2])] == ["corner", "none"]


# —— 内嵌照占比分档：小图免配额 / 大图占配额 ——

# (f) 6 级：全是小图（0.02~0.04）→ 4 页都换人，且都不占配额（配额 2 不封顶换人数）
def test_grade_6_small_photo_free_no_quota(monkeypatch):
    _patch_probe(
        monkeypatch,
        {1: (0, 0, 1, 1), 2: (0, 0, 2, 2), 3: (0, 0, 3, 3), 4: (0, 0, 4, 4)},
        ratios_by_index={1: 0.03, 2: 0.025, 3: 0.035, 4: 0.03},
    )
    plans = grade_planner.plan_pages(get_grade("6"), _pages(4), _FakeClient())
    # 小图免配额：4 页全 replace（不受 max_personages=2 限制）
    assert all(p.person == "replace" for p in plans.values())
    assert all("免配额" in p.reason for p in plans.values())


# (g) 6 级：大图占配额，超配额的大图页落 none；小图页照换不受影响
def test_grade_6_big_photo_counts_quota(monkeypatch):
    _patch_probe(
        monkeypatch,
        {1: (0, 0, 1, 1), 2: (0, 0, 2, 2), 3: (0, 0, 3, 3), 4: (0, 0, 4, 4)},
        # 图1/2/3 大图（占配额），图4 小图（免配额）
        ratios_by_index={1: 0.10, 2: 0.10, 3: 0.10, 4: 0.03},
    )
    plans = grade_planner.plan_pages(get_grade("6"), _pages(4), _FakeClient())
    # 配额 2：图1、图2 大图占满配额
    assert plans[1].person == "replace" and "占配额" in plans[1].reason
    assert plans[2].person == "replace" and "占配额" in plans[2].reason
    # 图3 大图但配额已尽 → none（6 级不外放）
    assert plans[3].person == "none"
    # 图4 小图免配额 → 照换（配额尽也不影响）
    assert plans[4].person == "replace" and "免配额" in plans[4].reason


# (h) 7 级：大图突破占配额、小图突破免配额，无框页拿剩余配额外放
def test_grade_7_mixed_quota_and_free(monkeypatch):
    _patch_probe(
        monkeypatch,
        {1: (0, 0, 1, 1), 2: (0, 0, 2, 2), 4: (0, 0, 4, 4)},
        # 图1 大图占配额；图2 小图免配额；图3 无框；图4 大图占配额
        ratios_by_index={1: 0.10, 2: 0.03, 3: 0.0, 4: 0.10},
    )
    plans = grade_planner.plan_pages(get_grade("7"), _pages(4), _FakeClient())
    assert plans[1].person == "replace" and plans[1].replace_style == "breakout"
    assert "占配额" in plans[1].reason
    assert plans[2].person == "replace" and "免配额" in plans[2].reason
    assert plans[4].person == "replace" and "占配额" in plans[4].reason
    # 图1、图4 各占 1 配额（共 2），剩 1 配额给无框图3 外放
    assert plans[3].person == "corner"


# —— 6 级整套兜底外放：没有大图可换时，全套补 1 个角落外放 ——

# (i) 6 级：整套全无框 → 第三趟兜底，仅最靠前 none 页升 corner，其余仍 none
def test_grade_6_fallback_corner_when_all_none(monkeypatch):
    _patch_probe(monkeypatch, {}, ratio_ok=False)  # 全页粗筛不过 → 无框
    plans = grade_planner.plan_pages(get_grade("6"), _pages(3), _FakeClient())
    assert plans[1].person == "corner"  # 最靠前 none 页兜底外放
    assert "外放兜底" in plans[1].reason
    assert plans[2].person == "none"
    assert plans[3].person == "none"
    # 全套仅 1 个外放
    assert sum(1 for p in plans.values() if p.person == "corner") == 1


# (j) 6 级：有大图 replace（占配额）→ 不触发兜底，无框页仍 none
def test_grade_6_no_fallback_when_big_photo_replaced(monkeypatch):
    _patch_probe(
        monkeypatch,
        {1: (0, 0, 1, 1)},
        ratios_by_index={1: 0.10, 2: 0.0, 3: 0.0},  # 图1 大图占配额，2/3 无框
    )
    plans = grade_planner.plan_pages(get_grade("6"), _pages(3), _FakeClient())
    assert plans[1].person == "replace" and "占配额" in plans[1].reason
    assert all(p.person == "none" for p in (plans[2], plans[3]))  # 无兜底 corner
    assert not any(p.person == "corner" for p in plans.values())


# (k) 6 级：只有小图免配额 replace（无大图）→ 仍触发兜底外放 1 个
def test_grade_6_fallback_when_only_small_photo(monkeypatch):
    _patch_probe(
        monkeypatch,
        {1: (0, 0, 1, 1)},
        ratios_by_index={1: 0.03, 2: 0.0, 3: 0.0},  # 图1 小图免配额，2/3 无框
    )
    plans = grade_planner.plan_pages(get_grade("6"), _pages(3), _FakeClient())
    assert plans[1].person == "replace" and "免配额" in plans[1].reason
    # 小图不算「大图可换」→ 第三趟给最靠前 none 页（图2）兜底 corner
    assert plans[2].person == "corner" and "外放兜底" in plans[2].reason
    assert plans[3].person == "none"
    assert sum(1 for p in plans.values() if p.person == "corner") == 1


# (l) 6 级：页页都 replace（无 none 页可升）→ 不补 corner
def test_grade_6_no_fallback_when_no_none_page(monkeypatch):
    _patch_probe(
        monkeypatch,
        {1: (0, 0, 1, 1), 2: (0, 0, 2, 2)},
        ratios_by_index={1: 0.03, 2: 0.03},  # 全小图免配额 → 页页 replace
    )
    plans = grade_planner.plan_pages(get_grade("6"), _pages(2), _FakeClient())
    assert all(p.person == "replace" for p in plans.values())
    assert not any(p.person == "corner" for p in plans.values())
