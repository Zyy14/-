"""级别规划器：把「级别规则 + 内容探测」合成一张确定的页计划。

这是「先规划后生成」的落地点——planner 在批量并发之前跑一次，产出
`{page_index: PagePlan}`，下游各页据此执行（none 跳过、replace 复用已定位的框
不重探 VLM、corner 外放）。

探测成本与现状持平：先用 `image_utils._largest_embedded_photo_ratio`（纯像素、
免费）粗筛，仅对通过粗筛的候选页调 `photo_locator.locate_largest_embedded_photo`
（VLM）拿内嵌框。对不允许内嵌换人的级别（5/8）整段跳过探测、不调 VLM。

本模块只做 planner 本体，不改 generate_single（下一 plan 接管线）。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import config
from core.grade import Grade
from core.image_utils import _largest_embedded_photo_ratio
from core.photo_locator import locate_largest_embedded_photo

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PagePlan:
    """单页的人像策略决策，是「级别规则 + 内容探测」的合成结果。

    - person: "none"（不放人像）| "replace"（屏内换人）| "corner"（右下角外放）。
    - replace_box: 内嵌换人时 VLM 定位到的框（原图像素四元组），下游复用不重探；
      非 replace 时为 None。
    - reason: 决策原因，用于可解释 / 日志。
    - replace_style: 内嵌换人的呈现方式（"in_frame" 框内换人 / "breakout" 突破式冲出框），
      仅对 person=="replace" 有意义；corner / none 页取默认，下游不消费。
    """

    person: str
    replace_box: tuple | None
    reason: str
    replace_style: str = "in_frame"


def _probe_pages(grade: Grade, pages, client) -> dict[int, tuple | None]:
    """探测阶段：返回 {page_index: (replace_box, counts_quota) or None}。

    5/8 级 `allow_replace is False` → 不需要内嵌信息，对所有页返回 None 并跳过探测
    （不调 VLM）。其余级逐页：先纯像素粗筛，通过者再调 VLM 定位，命中且面积达标才记框。

    counts_quota：该页 replace 是否计入美女数（配额）。以纯像素粗筛占比分档——
    占比 >= UI_PHOTO_QUOTA_THRESHOLD（大图）计配额；落在
    [UI_PHOTO_AREA_THRESHOLD, UI_PHOTO_QUOTA_THRESHOLD) 的小图页照换不计配额（免费换人）。
    """
    result: dict[int, tuple | None] = {}
    for page in pages:
        idx = page.get("index", 1)
        if not grade.allow_replace:
            result[idx] = None
            continue
        shot = page.get("screenshot")
        # 纯像素粗筛（免费）：达不到阈值直接放弃，省一次 VLM 调用。
        ratio = _largest_embedded_photo_ratio(shot)
        if ratio < config.UI_PHOTO_AREA_THRESHOLD:
            result[idx] = None
            continue
        loc = locate_largest_embedded_photo(client, shot)
        if loc and loc.get("area_frac", 0.0) >= config.UI_PHOTO_AREA_THRESHOLD:
            counts_quota = ratio >= config.UI_PHOTO_QUOTA_THRESHOLD
            result[idx] = (loc.get("box_px"), counts_quota)
        else:
            result[idx] = None
    return result


def plan_pages(grade: Grade, pages, client) -> dict[int, PagePlan]:
    """分配阶段：两趟消费 max_personages 配额，产出每页 PagePlan。

    分配不再「按 page.index 顺序抢配额」，而是**先内嵌、后外放**两趟：
    - 第一趟（内嵌优先）：允许 replace 的级别里，把配额优先分给**所有有内嵌框的页**做
      replace/突破——与页序无关，避免靠前的无框页把配额抢走、让靠后的有框页失位。
    - 第二趟（外放兜底）：允许 corner 的级别里，把第一趟后剩余的配额按 index 升序分给
      **无框页**做角落外放。

    第三趟（整套兜底外放）：`corner_fallback_when_no_big_photo` 为真的级别（6 级），
    若整套图里没有任何一页做过「大图内嵌 replace」（占比 >= UI_PHOTO_QUOTA_THRESHOLD
    的计配额换人），说明没有大图可换——给整套补**一个**角落外放美女（挑最靠前的
    none 页升为 corner，全套仅 1 个）。小图免配额 replace 不算「大图可换」，仍会触发；
    若整套已页页有 replace（无 none 页可升），则不补（已处处有模特）。

    各级效果：
    - 5 级（max==0）：全 none。
    - 6 级（allow_replace, not allow_corner, max==2, corner_fallback）：有框页优先
      replace（大图至多 2 页、小图免配额照换），其余无框页 none；整套无大图可换时，
      第三趟给一个 none 页兜底 corner；除该兜底外绝不外放。
    - 7 级（both, prefer_replace, max==3）：有框页优先 replace（大图走突破 breakout、
      小图免配额回落框内 in_frame），剩余配额给无框页 corner 兜底，配额尽的页 none。
    - 8 级（allow_corner, not allow_replace, max==-1）：无框可探测（第一趟空转），每页
      corner（无上限）；逐页等价现状。
    - 配额语义：max==-1 无上限、max==0 全 none、正数两趟合计截断。
    """
    probed = _probe_pages(grade, pages, client)
    ordered = sorted(pages, key=lambda p: p.get("index", 1))

    unlimited = grade.max_personages < 0
    remaining = grade.max_personages  # 正数表示剩余配额；<0 视作无上限

    plans: dict[int, PagePlan] = {}

    # 5 级 / max==0：整段不放人像，跳过两趟分配。
    if grade.max_personages == 0:
        for page in ordered:
            idx = page.get("index", 1)
            plans[idx] = PagePlan("none", None, f"{grade.id}级:不放人像")
        return _log_overview(grade, plans)

    def _has_quota():
        return unlimited or remaining > 0

    # 第一趟：内嵌优先。允许 replace 且有框的页做 replace/突破（与页序无关）。
    # 按内嵌照占比分两档：
    # - 计配额档（大图，占比 >= UI_PHOTO_QUOTA_THRESHOLD）：需有剩余配额才换，换后扣配额。
    # - 免费档（小图，占比落在 [AREA, QUOTA)）：一律换人、不占配额，配额耗尽也照换。
    did_big_photo_replace = False  # 整套里是否出现过「大图内嵌 replace」（占配额档）
    if grade.allow_replace:
        for page in ordered:
            idx = page.get("index", 1)
            probe = probed.get(idx)
            if probe is None:
                continue
            box, counts_quota = probe
            # 突破式（breakout）为大图内嵌设计——冲出框顶、视觉冲击强。小图本身占比就小，
            # 硬冲出框会比例失调、突兀，故免配额档（小图）一律回落框内换人（in_frame），
            # 只有计配额档（大图）才沿用 grade.replace_style。
            if counts_quota:
                if not _has_quota():
                    continue
                style = grade.replace_style
                reason = f"{grade.id}级:内嵌换人(有框,大图占配额,{style})"
            else:
                style = "in_frame"
                reason = f"{grade.id}级:内嵌换人(有框,小图免配额,{style})"
            plans[idx] = PagePlan(
                "replace",
                tuple(box),
                reason,
                replace_style=style,
            )
            if counts_quota:
                did_big_photo_replace = True
                if not unlimited:
                    remaining -= 1

    # 第二趟：外放兜底。允许 corner 的级别把剩余配额按 index 升序分给尚未定案的页。
    for page in ordered:
        idx = page.get("index", 1)
        if idx in plans:
            continue
        if grade.allow_corner and _has_quota():
            reason = (
                f"{grade.id}级:每页外放"
                if not grade.allow_replace
                else f"{grade.id}级:无框外放兜底"
            )
            plans[idx] = PagePlan("corner", None, reason)
            if not unlimited:
                remaining -= 1
            continue
        # 配额尽 / 不允许外放（6 级无框页）→ none。
        reason = (
            f"{grade.id}级:配额已尽"
            if grade.allow_corner
            else f"{grade.id}级:无内嵌框且不外放"
        )
        plans[idx] = PagePlan("none", None, reason)

    # 第三趟：整套兜底外放。开了 corner_fallback 的级别（6 级），若整套没做过任何
    # 大图 replace（没有大图可换），给整套补一个角落外放美女——挑最靠前的 none 页
    # 升为 corner，全套仅 1 个；无 none 页可升（已页页有模特）则不补。
    if grade.corner_fallback_when_no_big_photo and not did_big_photo_replace:
        for page in ordered:
            idx = page.get("index", 1)
            if plans[idx].person == "none":
                plans[idx] = PagePlan(
                    "corner", None, f"{grade.id}级:整套无大图可换,外放兜底(全套1个)"
                )
                break

    return _log_overview(grade, plans)


def _log_overview(grade: Grade, plans: dict[int, PagePlan]) -> dict[int, PagePlan]:
    def _fmt(i):
        p = plans[i]
        return f"{i}→{p.person}({p.replace_style})" if p.person == "replace" else f"{i}→{p.person}"

    overview = ", ".join(_fmt(i) for i in sorted(plans))
    logger.info(f"级别 {grade.id} 页计划: {overview}")
    return plans
