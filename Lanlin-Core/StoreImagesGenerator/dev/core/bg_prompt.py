"""背景 prompt 池：把背景描述与产品主题解耦，做成可下拉、可扩充、可管理的片段库。

与 core/text_style.py / core/model_spec.py 同构（frozen dataclass + 预设 +
get_/list_ 查找），但多一层「内置 + 用户合并」：

- 内置条目写在代码（_BUILTIN），与主题无关的通用背景描述，第一条即全局默认。
- 用户条目由「上传背景图反推」或「管理页手动/批量录入」产生，原子追加进
  OUTPUT_DIR/bg_prompts.json，支持增删改。

约定：
- 本模块只依赖标准库 + config（用其 OUTPUT_DIR 定位 JSON），不 import PIL /
  image_utils，保持纯数据抽象。
- fragment 是塞进背景 prompt「可变描述」槽位的英文片段——只描述底板色彩 / 光效 /
  氛围，不含手机 / UI / 文字 / 人物（那些由结构铁律与 PIL 合成负责）。
- 内置条目只读：update/delete 仅作用于用户条目，命中内置 id 抛 ValueError。
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import config

logger = logging.getLogger(__name__)

# fragment 入池上限，防超长 prompt。
_MAX_FRAGMENT_LEN = 800
_MAX_LABEL_LEN = 40


@dataclass(frozen=True)
class BgPrompt:
    id: str                   # 稳定标识；下拉 value、meta 快照都存它
    label: str                # 中文下拉显示名
    fragment: str             # 塞进背景 prompt「可变描述」槽位的英文片段
    source: str = "builtin"   # "builtin" | "user"，仅用于前端分组/标识


# ---- 内置条目：与主题无关的通用背景描述。第一条即全局默认 ----
# 均不含手机/UI/文字描述，只描述底板色彩与光效氛围。
_BUILTIN: list[BgPrompt] = [
    # ---- 撞色渐变（社交感主推）：第一条即全局默认 ----
    BgPrompt(
        id="clash_orange_pink",
        label="橙粉撞色（默认）",
        fragment=(
            "A bold two-tone clashing gradient blending vibrant sunset orange into hot "
            "candy pink (analogous 同类色), high-saturation and fresh with a lively hue "
            "tension. Glossy social-media energy; no muddy, washed-out, or monochrome tones."
        ),
    ),
    BgPrompt(
        id="clash_pink_blue",
        label="粉蓝撞色",
        fragment=(
            "A bold two-tone clashing gradient blending electric hot pink into vivid "
            "sky blue (complementary 互补色), high-saturation with a punchy, eye-catching "
            "hue contrast. Glossy social-media energy; no muddy, washed-out, or "
            "low-contrast tones."
        ),
    ),
    BgPrompt(
        id="clash_orange_purple",
        label="橙紫撞色",
        fragment=(
            "A bold two-tone clashing gradient blending warm glowing orange into vivid "
            "neon purple (intermediate 中差色), high-saturation with a vibrant dusk-like "
            "hue tension. Glossy social-media energy; no muddy, washed-out, or "
            "low-contrast tones."
        ),
    ),
    BgPrompt(
        id="clash_orange_red",
        label="橙红撞色",
        fragment=(
            "A bold two-tone clashing gradient blending bright golden orange into "
            "energetic coral red (analogous 同类色), high-saturation and warm with a "
            "fiery, lively hue flow. Glossy social-media energy; no muddy, washed-out, "
            "or low-contrast tones."
        ),
    ),
    # ---- 冷色撞色（补现池冷色空缺）----
    BgPrompt(
        id="clash_cyan_purple",
        label="青紫撞色",
        fragment=(
            "A bold two-tone clashing gradient blending electric cyan into vivid neon "
            "purple (complementary 互补色), high-saturation with a cool, futuristic hue "
            "contrast. Glossy social-media energy; no muddy, washed-out, or "
            "low-contrast tones."
        ),
    ),
    BgPrompt(
        id="clash_teal_blue",
        label="青蓝撞色",
        fragment=(
            "A bold two-tone clashing gradient blending fresh teal-green into vivid "
            "sky blue (analogous 同类色), high-saturation and refreshing with a cool, "
            "aquatic hue flow. Glossy social-media energy; no muddy, washed-out, or "
            "low-contrast tones."
        ),
    ),
    BgPrompt(
        id="clash_mint_skyblue",
        label="薄荷天蓝撞色",
        fragment=(
            "A bold two-tone clashing gradient blending cool mint green into bright "
            "sky blue (analogous 同类色), high-saturation and airy with a crisp, fresh "
            "hue tension. Glossy social-media energy; no muddy, washed-out, or "
            "low-contrast tones."
        ),
    ),
    BgPrompt(
        id="clash_blue_violet",
        label="蓝紫撞色",
        fragment=(
            "A bold two-tone clashing gradient blending electric cyber-blue into rich "
            "neon violet (intermediate 中差色), high-saturation with a cool, cyber dusk "
            "hue tension. Glossy social-media energy; no muddy, washed-out, or "
            "low-contrast tones."
        ),
    ),
    # ---- 高对比互补撞色（视觉冲击最强）----
    BgPrompt(
        id="clash_yellow_purple",
        label="黄紫撞色",
        fragment=(
            "A bold two-tone clashing gradient blending bright golden yellow into vivid "
            "electric purple (complementary 互补色), high-saturation with a punchy, "
            "high-contrast hue clash. Glossy social-media energy; no muddy, washed-out, "
            "or low-contrast tones."
        ),
    ),
    BgPrompt(
        id="clash_green_magenta",
        label="绿品红撞色",
        fragment=(
            "A bold two-tone clashing gradient blending vivid lime green into electric "
            "magenta (complementary 互补色), high-saturation with a bold, eye-popping "
            "hue clash. Glossy social-media energy; no muddy, washed-out, or "
            "low-contrast tones."
        ),
    ),
    BgPrompt(
        id="clash_cyan_coral",
        label="青珊瑚撞色",
        fragment=(
            "A bold two-tone clashing gradient blending fresh cyan into warm coral "
            "(complementary 互补色), high-saturation with a lively cool-warm hue "
            "contrast. Glossy social-media energy; no muddy, washed-out, or "
            "low-contrast tones."
        ),
    ),
    # ---- 补空缺色相的两色撞色 ----
    BgPrompt(
        id="clash_red_blue",
        label="红蓝撞色",
        fragment=(
            "A bold two-tone clashing gradient blending vivid crimson red into electric "
            "cobalt blue (complementary 互补色), high-saturation with a punchy cool-warm "
            "hue clash. Glossy social-media energy; no muddy, washed-out, or "
            "low-contrast tones."
        ),
    ),
    BgPrompt(
        id="clash_lime_orange",
        label="青柠橙撞色",
        fragment=(
            "A bold two-tone clashing gradient blending zesty lime green into bright "
            "tangerine orange (intermediate 中差色), high-saturation and juicy with a "
            "fresh, energetic hue flow. Glossy social-media energy; no muddy, "
            "washed-out, or low-contrast tones."
        ),
    ),
    BgPrompt(
        id="clash_peach_coral",
        label="桃橘珊瑚暖撞",
        fragment=(
            "A bold two-tone clashing gradient blending soft peach into warm "
            "coral-tangerine (analogous 同类色), high-saturation and warm with a sweet, "
            "sunlit hue flow. Glossy social-media energy; no muddy, washed-out, or "
            "low-contrast tones."
        ),
    ),
    BgPrompt(
        id="clash_purple_pink",
        label="紫粉撞色",
        fragment=(
            "A bold two-tone clashing gradient blending deep violet-purple into hot "
            "candy pink (analogous 同类色), high-saturation and dreamy with a vibrant "
            "twilight hue flow. Glossy social-media energy; no muddy, washed-out, or "
            "low-contrast tones."
        ),
    ),
    # ---- 三色撞色渐变（跨三色带扫掠，非两色）----
    BgPrompt(
        id="tri_orange_pink_purple",
        label="橙粉紫三色撞",
        fragment=(
            "A bold three-tone clashing gradient sweeping through vibrant sunset orange, "
            "hot candy pink and vivid neon purple (tri-tone 三色撞色), high-saturation "
            "with a lively dusk-like hue flow across all three bands. Glossy "
            "social-media energy; no muddy, washed-out, or low-contrast tones."
        ),
    ),
    BgPrompt(
        id="tri_yellow_orange_red",
        label="黄橙红三色撞",
        fragment=(
            "A bold three-tone clashing gradient sweeping through bright golden yellow, "
            "warm tangerine orange and energetic coral red (tri-tone 三色撞色), "
            "high-saturation and fiery with a warm sunburst hue flow. Glossy "
            "social-media energy; no muddy, washed-out, or low-contrast tones."
        ),
    ),
    BgPrompt(
        id="tri_cyan_blue_purple",
        label="青蓝紫三色撞",
        fragment=(
            "A bold three-tone clashing gradient sweeping through electric cyan, vivid "
            "sky blue and rich neon violet (tri-tone 三色撞色), high-saturation with a "
            "cool, futuristic hue flow across all three bands. Glossy social-media "
            "energy; no muddy, washed-out, or low-contrast tones."
        ),
    ),
    BgPrompt(
        id="tri_pink_purple_blue",
        label="粉紫蓝三色撞",
        fragment=(
            "A bold three-tone clashing gradient sweeping through hot pink, vivid "
            "violet-purple and electric cobalt blue (tri-tone 三色撞色), high-saturation "
            "and dreamy with a vibrant twilight hue flow. Glossy social-media energy; "
            "no muddy, washed-out, or low-contrast tones."
        ),
    ),
    BgPrompt(
        id="tri_lime_yellow_orange",
        label="青柠黄橙三色撞",
        fragment=(
            "A bold three-tone clashing gradient sweeping through zesty lime green, "
            "bright golden yellow and warm tangerine orange (tri-tone 三色撞色), "
            "high-saturation and juicy with a fresh, sunlit hue flow. Glossy "
            "social-media energy; no muddy, washed-out, or low-contrast tones."
        ),
    ),
    BgPrompt(
        id="tri_teal_green_yellow",
        label="蓝绿黄三色撞",
        fragment=(
            "A bold three-tone clashing gradient sweeping through vivid teal, fresh lime "
            "green and bright golden yellow (tri-tone 三色撞色), high-saturation and "
            "refreshing with a cool-to-warm hue flow. Glossy social-media energy; no "
            "muddy, washed-out, or low-contrast tones."
        ),
    ),
    BgPrompt(
        id="tri_coral_pink_cyan",
        label="珊瑚粉青三色撞",
        fragment=(
            "A bold three-tone clashing gradient sweeping through warm coral, hot pink "
            "and fresh cyan (tri-tone 三色撞色), high-saturation with a lively "
            "warm-to-cool hue clash. Glossy social-media energy; no muddy, washed-out, "
            "or low-contrast tones."
        ),
    ),
    # ---- 单色系柔和渐变（非撞色，同色相深浅过渡）----
    BgPrompt(
        id="mono_blue_indigo",
        label="蓝紫单色渐变",
        fragment=(
            "A smooth single-hue gradient flowing from a light airy sky blue at the top "
            "down through rich royal cobalt blue into deep indigo blue-violet at the "
            "bottom (monochromatic 单色系, same blue-violet hue family, not a clashing "
            "two-tone). Saturated, dreamy and premium with a cool nocturnal depth; no "
            "muddy or washed-out tones."
        ),
    ),
    # ---- 低饱和雅致系：保留但不作默认，需要时手动选 ----
    BgPrompt(
        id="mono_pink_magenta",
        label="粉品红单色渐变",
        fragment=(
            "A smooth single-hue gradient flowing from a light blush pink at the top "
            "through vivid rose into deep magenta at the bottom (monochromatic 单色系, "
            "same pink-magenta hue family, not a clashing two-tone). Saturated, dreamy "
            "and premium; no muddy or washed-out tones."
        ),
    ),
    BgPrompt(
        id="mono_orange_amber",
        label="橙金单色渐变",
        fragment=(
            "A smooth single-hue gradient flowing from a light warm apricot at the top "
            "through vivid orange into deep amber-gold at the bottom (monochromatic "
            "单色系, same warm orange hue family, not a clashing two-tone). Saturated, "
            "glowing and premium; no muddy or washed-out tones."
        ),
    ),
    BgPrompt(
        id="mono_teal_green",
        label="青绿单色渐变",
        fragment=(
            "A smooth single-hue gradient flowing from a light aqua-mint at the top "
            "through vivid teal into deep emerald green at the bottom (monochromatic "
            "单色系, same teal-green hue family, not a clashing two-tone). Saturated, "
            "fresh and premium; no muddy or washed-out tones."
        ),
    ),
    BgPrompt(
        id="mono_violet",
        label="紫罗兰单色渐变",
        fragment=(
            "A smooth single-hue gradient flowing from a light lavender at the top "
            "through vivid violet into deep purple at the bottom (monochromatic 单色系, "
            "same violet hue family, not a clashing two-tone). Saturated, dreamy and "
            "premium; no muddy or washed-out tones."
        ),
    ),
    BgPrompt(
        id="warm_pink",
        label="暖粉星芒",
        fragment=(
            "A warm pink to champagne-gold soft-glow gradient. Premium, dreamy, "
            "high-fashion ambient lighting with gentle luminous highlights."
        ),
    ),
    BgPrompt(
        id="cool_minimal",
        label="冷调极简",
        fragment=(
            "A cool, minimal, low-saturation blue-gray gradient with soft studio "
            "lighting. Calm, refined, premium with subtle smooth tonal transitions."
        ),
    ),
    BgPrompt(
        id="lux_gray",
        label="高级灰",
        fragment=(
            "A premium luxury-gray studio backdrop with a soft warm light halo. "
            "Elegant, high-end editorial feel; smooth seamless gradient with a gentle "
            "ambient glow."
        ),
    ),
    # ---- 莫兰迪 / 奶油系（低饱和雅致补充）----
    BgPrompt(
        id="soft_cream",
        label="奶油米白",
        fragment=(
            "A soft cream-to-ivory warm gradient with gentle studio lighting. Clean, "
            "cozy and premium with smooth seamless tonal transitions and a subtle warm "
            "glow."
        ),
    ),
    BgPrompt(
        id="soft_hazy_blue",
        label="雾霾蓝",
        fragment=(
            "A muted hazy blue-gray gradient with soft diffused light. Calm, airy and "
            "refined with gentle low-saturation tonal transitions."
        ),
    ),
    BgPrompt(
        id="soft_sage_green",
        label="鼠尾草绿",
        fragment=(
            "A muted sage-green to soft eucalyptus gradient with gentle ambient light. "
            "Calm, natural and premium with smooth low-saturation tonal transitions."
        ),
    ),
    BgPrompt(
        id="soft_oat_latte",
        label="燕麦奶茶",
        fragment=(
            "A warm oat-beige to soft milk-tea gradient with cozy diffused lighting. "
            "Gentle, minimal and premium with smooth low-saturation tonal transitions."
        ),
    ),
]

_BUILTIN_BY_ID = {b.id: b for b in _BUILTIN}


def _json_path() -> Path:
    """用户条目持久化路径（与 layers_store 同盘，outputs/ 已被 .gitignore 覆盖）。"""
    return config.OUTPUT_DIR / "bg_prompts.json"


def _read_user_raw() -> list[dict]:
    """读用户池原始 list（仅做 dict 过滤）；文件缺失/损坏/非 list 一律视作空，不抛。"""
    p = _json_path()
    if not p.exists():
        return []
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return []
    if not isinstance(raw, list):
        return []
    return [it for it in raw if isinstance(it, dict)]


def _write_user_raw(items: list[dict]) -> None:
    """原子写用户池（.tmp → replace，仿 layers_store.save_meta）。"""
    p = _json_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def _load_user() -> list[BgPrompt]:
    """读用户池并校验为 BgPrompt 列表（缺字段的条目跳过）。"""
    items: list[BgPrompt] = []
    for it in _read_user_raw():
        iid = str(it.get("id") or "").strip()
        label = str(it.get("label") or "").strip()
        fragment = str(it.get("fragment") or "").strip()
        if not iid or not label or not fragment:
            continue
        items.append(BgPrompt(id=iid, label=label, fragment=fragment, source="user"))
    return items


def _gen_id(index: int = 0) -> str:
    """用户条目 id：时间戳（含微秒）天然唯一且不撞内置；批量时附 index 防同毫秒碰撞。"""
    base = f"user_{datetime.now().strftime('%Y%m%d_%H%M%S%f')}"
    return f"{base}_{index}" if index else base


def _clean(label: str, fragment: str) -> tuple[str, str]:
    """去空白 + 截断；任一为空抛 ValueError。"""
    label = (label or "").strip()[:_MAX_LABEL_LEN]
    fragment = (fragment or "").strip()[:_MAX_FRAGMENT_LEN]
    if not label or not fragment:
        raise ValueError("label 与 fragment 去空白后均不可为空")
    return label, fragment


# ---- 读取 / 查找 ----

def list_bg_prompts() -> list[dict]:
    """内置 + 用户，顺序：内置在前、用户在后（按入池时间）。

    返回 [{"id","label","source"}, ...]（不含 fragment，下拉无需）。
    """
    out = [{"id": b.id, "label": b.label, "source": b.source} for b in _BUILTIN]
    for u in _load_user():
        out.append({"id": u.id, "label": u.label, "source": u.source})
    return out


def list_bg_prompts_full() -> list[dict]:
    """同 list_bg_prompts 但带 fragment，供管理页编辑用。"""
    out = [
        {"id": b.id, "label": b.label, "fragment": b.fragment, "source": b.source}
        for b in _BUILTIN
    ]
    for u in _load_user():
        out.append(
            {"id": u.id, "label": u.label, "fragment": u.fragment, "source": u.source}
        )
    return out


def get_bg_prompt(bg_prompt_id: str | None) -> dict | None:
    """按 id 取完整条目 {"id","label","fragment","source"}；未知返回 None。"""
    sid = (bg_prompt_id or "").strip()
    if not sid:
        return None
    b = _BUILTIN_BY_ID.get(sid)
    if b:
        return {"id": b.id, "label": b.label, "fragment": b.fragment, "source": b.source}
    for u in _load_user():
        if u.id == sid:
            return {"id": u.id, "label": u.label, "fragment": u.fragment, "source": u.source}
    return None


def get_bg_fragment(bg_prompt_id: str | None) -> str:
    """按 id 取 fragment（先查内置再查用户）；None/空/未知 → _BUILTIN[0].fragment。"""
    sid = (bg_prompt_id or "").strip()
    if sid:
        b = _BUILTIN_BY_ID.get(sid)
        if b:
            return b.fragment
        for u in _load_user():
            if u.id == sid:
                return u.fragment
    return _BUILTIN[0].fragment


def get_default_id() -> str:
    """_BUILTIN[0].id，供前端/快照需要显式默认时取用。"""
    return _BUILTIN[0].id


# ---- 写入 / 修改 / 删除（仅作用于用户条目）----

def add_user_bg_prompt(label: str, fragment: str) -> dict:
    """原子追加一条用户条目。自动生成 id；返回 {"id","label","source":"user"}。

    label / fragment 去空白后非空才入池，fragment 截断到合理上限。
    """
    label, fragment = _clean(label, fragment)
    new_id = _gen_id()
    existing = _read_user_raw()
    existing.append({"id": new_id, "label": label, "fragment": fragment})
    _write_user_raw(existing)
    logger.info(f"背景 prompt 入池: id={new_id} label={label}")
    return {"id": new_id, "label": label, "source": "user"}


def add_user_bg_prompts_bulk(items: list[dict]) -> list[dict]:
    """批量追加用户条目（一次原子写）。

    items: [{"label","fragment"}, ...]。逐条校验，跳过 label/fragment 任一为空者。
    返回成功入池的条目 [{"id","label","source":"user"}, ...]。
    """
    existing = _read_user_raw()
    created: list[dict] = []
    for i, it in enumerate(items or []):
        try:
            label, fragment = _clean(
                str((it or {}).get("label") or ""),
                str((it or {}).get("fragment") or ""),
            )
        except ValueError:
            continue
        new_id = _gen_id(i + 1)
        existing.append({"id": new_id, "label": label, "fragment": fragment})
        created.append({"id": new_id, "label": label, "source": "user"})
    if created:
        _write_user_raw(existing)
        logger.info(f"批量入池背景 prompt: {len(created)} 条")
    return created


def update_user_bg_prompt(bg_prompt_id: str, label: str, fragment: str) -> dict:
    """改一条用户条目（id 不变）。命中内置或不存在抛 ValueError。"""
    sid = (bg_prompt_id or "").strip()
    if sid in _BUILTIN_BY_ID:
        raise ValueError("内置背景描述不可修改")
    label, fragment = _clean(label, fragment)
    existing = _read_user_raw()
    hit = False
    for it in existing:
        if str(it.get("id") or "").strip() == sid:
            it["label"] = label
            it["fragment"] = fragment
            hit = True
            break
    if not hit:
        raise ValueError("未找到该背景描述")
    _write_user_raw(existing)
    logger.info(f"背景 prompt 更新: id={sid} label={label}")
    return {"id": sid, "label": label, "source": "user"}


def delete_user_bg_prompt(bg_prompt_id: str) -> bool:
    """删一条用户条目。命中内置抛 ValueError；不存在返回 False（幂等）。"""
    sid = (bg_prompt_id or "").strip()
    if sid in _BUILTIN_BY_ID:
        raise ValueError("内置背景描述不可删除")
    existing = _read_user_raw()
    kept = [it for it in existing if str(it.get("id") or "").strip() != sid]
    if len(kept) == len(existing):
        return False
    _write_user_raw(kept)
    logger.info(f"背景 prompt 删除: id={sid}")
    return True


def parse_bulk_text(text: str) -> list[dict]:
    """解析批量导入文本 → [{"label","fragment"}, ...]。

    每行一条，格式 `label | fragment`（首个竖线分隔）；空行 / 无分隔符行跳过。
    label 与 fragment 两侧空白被去掉。供管理页「批量导入」粘贴用。
    """
    out: list[dict] = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or "|" not in line:
            continue
        label, _, fragment = line.partition("|")
        label, fragment = label.strip(), fragment.strip()
        if label and fragment:
            out.append({"label": label, "fragment": fragment})
    return out
