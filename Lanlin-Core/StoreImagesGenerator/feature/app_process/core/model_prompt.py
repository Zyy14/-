"""模特人像 prompt 装配：从 model_prompt_config.json 读模板，代码只按 key 拼接。

与参考项目 beauty_workflow 的 base_prompt + themes 解耦同构：所有 prompt 文本都在
JSON 里，改 prompt 不用改代码。本模块只做「选 gender / 选 theme / 选 background →
按 template 占位符拼接」，不内嵌任何 prompt 文本。

theme_desc 解析优先级：
  1. product["theme"]（用户手动覆盖场景）非空 → LLM 扩写（正面呈现 / 不含手机）
  2. product["profile"]["corner_motif"]（画像派生的角落点缀）非空 → 直接用
     （缺失时回落旧 lifestyle_scene，向后兼容）
  3. product_theme_map[product_id] → 命中主题的 prompt
  4. themes 里按 keywords 子串匹配（name/type/id/intro 拼成的文本）→ 命中主题的 prompt
  5. default_theme（{product_name} 插值）
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

_CONFIG_PATH = Path(__file__).resolve().parent / "model_prompt_config.json"


@lru_cache(maxsize=1)
def _config() -> dict:
    """加载并缓存 JSON 配置。改 JSON 后需重启进程（与其他注册表一致）。"""
    with open(_CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def _bullets(lines: list[str]) -> str:
    """把数组每行补 '- ' 前缀，换行拼接（复刻原 style_details / quality 的 bullet 形态）。"""
    return "\n".join(f"- {ln}" for ln in lines)


def _inject_grade_hint(prompt: str, grade_hint: str) -> str:
    """把分级尺度约束段插入到 NEGATIVE PROMPTS 之前（主体描述之后、negative 之前）。

    三套模特 prompt 构造器共用：`grade.model_prompt_hint` 作为整段额外约束注入，
    不拆结构化字段。`grade_hint` 为空时**原样返回**，保证 grade=None 零回归路径逐字零漂移。
    prompt 无 NEGATIVE 段（异常结构）时也不注入，保持安全。
    """
    hint = (grade_hint or "").strip()
    if not hint:
        return prompt
    marker = "NEGATIVE PROMPTS"
    idx = prompt.find(marker)
    if idx == -1:
        return prompt
    block = f"GRADE / SCALE CONSTRAINTS:\n- {hint}\n\n"
    return prompt[:idx] + block + prompt[idx:]


def _expand_theme_or_verbatim(theme: str, product_name: str, product_intro: str) -> str:
    """用 LLM 把 App 主题扩写成「动作 + 主题相关道具元素」场景片段。

    把主题与 App 名称/简介一起喂给 LLM，让动作与道具贴合 App 主题。后端不可用
    （无 GCP 凭证）、调用失败或返回空时，回落到原样 theme，保证离线/测试可用与向后兼容。
    """
    parts = [f"THEME: {theme}"]
    if product_name:
        parts.append(f"APP NAME: {product_name}")
    if product_intro:
        parts.append(f"APP INTRO: {product_intro}")
    user = "\n".join(parts)
    try:
        from .prompt_polish import expand_scene_from_theme
        expanded = (expand_scene_from_theme(user) or "").strip()
        return expanded or theme
    except Exception:  # noqa: BLE001 — 任何失败都回落原样主题，不阻塞出图。
        return theme


def _resolve_theme_desc(cfg: dict, product: dict, page: dict) -> str:
    """按优先级解析「她在做什么」场景段。"""
    product_name = product.get("name", "").split("--")[0].strip()
    product_type = (product.get("type") or "").lower()
    product_id = (product.get("id") or "").lower()
    product_intro = (product.get("intro") or "").lower()

    # 1) 项目级自定义场景（用户手动覆盖）：交给 LLM 扩写成「动作 + 主题相关道具元素」
    #    （正面呈现、不含手机）。后端不可用 / 调用失败 → 回落原样 theme，向后兼容 & 离线可用。
    custom_theme = (product.get("theme") or "").strip()
    if custom_theme:
        return _expand_theme_or_verbatim(custom_theme, product_name, product_intro)

    # 2) 产品画像 corner_motif：derive_profile 已派生出「带主题道具的人物点缀」
    #    （正面呈现、不铺整场景、不含手机），右下角空间小 + 与背景叠放，只取这一句即可。
    #    向后兼容：旧画像只有 lifestyle_scene 时回落到它。
    profile = product.get("profile") or {}
    motif = (profile.get("corner_motif") or profile.get("lifestyle_scene") or "").strip()
    if motif:
        return motif

    themes = cfg["themes"]

    # 3) 产品 id → 主题映射。
    mapped = cfg.get("product_theme_map", {}).get(product_id)
    if mapped and mapped in themes:
        return themes[mapped]["prompt"]

    # 4) 关键词子串匹配（拼接 name/type/id/intro）。
    text = f"{product_name} {product_type} {product_id} {product_intro}".lower()
    for theme in themes.values():
        if any(k.lower() in text for k in theme.get("keywords", [])):
            return theme["prompt"]

    # 5) 默认场景。
    return cfg["default_theme"].format(product_name=product_name)


def build_corner_model_prompt(
    product: dict, page: dict, background: str = "white", grade_hint: str = ""
) -> str:
    """装配右下角主题模特 prompt。

    background: "white"（默认，纯白底供 BFS 去背）/ "transparent"（透明底供 preserve 直贴）。
    主体人像描述两版一致，仅背景/边缘两段与 OUTPUT 行随 background 切换。
    grade_hint: 分级尺度约束整段（`grade.model_prompt_hint`），非空时插入 negative 之前；
    空串（默认，grade=None 路径）时输出与现状逐字一致，零漂移。
    """
    cfg = _config()
    idx = page.get("index", 1)
    is_male = (idx == cfg.get("male_page_index", 4))
    g = cfg["gender"]["male" if is_male else "female"]
    shared = cfg["shared"]

    theme_desc = _resolve_theme_desc(cfg, product, page)

    bg_key = background if background in cfg["background"] else "white"
    bg = cfg["background"][bg_key]

    prompt = cfg["template"].format(
        gender_word=g["gender_word"],
        style_details=_bullets(g["style_details"]),
        theme_desc=theme_desc,
        pose_line=shared["pose_line"],
        lighting=g["lighting"],
        composition_line=shared["composition_line"],
        position_line=shared["position_line"],
        bg_block=bg["block"],
        quality_lines=_bullets(shared["quality"]),
        negative_prompt=g["negative"],
        output_line=bg["output"],
    ).strip()
    return _inject_grade_hint(prompt, grade_hint)


def build_breakout_model_prompt(
    product: dict, page: dict, background: str = "transparent", grade_hint: str = ""
) -> str:
    """装配「突破式内嵌」半身透明人像 prompt（与 build_corner_model_prompt 并列，互不复用）。

    用于突破式内嵌人像：人物下半身落在内嵌框内、头/上半身冲出框顶。因此构图**强制
    半身 / 上半身**（腰部或胸部以上），正面或微侧朝向镜头。背景默认透明（便于抠图叠加）。
    人物贴产品主题；以 model_ref 作为人物基调锚点，**不强制长得一模一样**（允许差异）。

    独立函数：不复用、不修改 build_corner_model_prompt —— 两条 prompt 完全独立，
    仅共享 JSON 里的 gender/style/lighting/quality/negative/background 素材片段。

    background: "transparent"（默认，透明底供抠图直贴）/ "white"（纯白底供 BFS 去背）。
    """
    cfg = _config()
    idx = page.get("index", 1)
    is_male = (idx == cfg.get("male_page_index", 4))
    g = cfg["gender"]["male" if is_male else "female"]

    theme_desc = _resolve_theme_desc(cfg, product, page)

    bg_key = background if background in cfg["background"] else "transparent"
    bg = cfg["background"][bg_key]

    prompt = f"""Generate a realistic HALF-BODY / UPPER-BODY portrait of a {g["gender_word"]} in a neat, tasteful, brand-safe casual style.

SUBJECT STYLE & WARDROBE:
{_bullets(g["style_details"])}

SCENE & POSE:
- {theme_desc}
- Facing the camera head-on: body and shoulders squared toward the front, face and eyes looking straight toward the camera (facing the viewer), with a bright, confident, sunny smile that can show teeth and open, cheerful eyes; relaxed and energetic posture, not stiff.
- The subject either naturally holds one themed prop related to the product, OR simply showcases the product theme on herself/himself in a gender-appropriate way (for example, for a nail / manicure theme she can elegantly display her own manicured nails instead of holding a prop; do NOT show a man displaying manicured nails); keep any hands, shown nails or held prop comfortably within the frame (do NOT crop them).
- {g["lighting"]}

COMPOSITION — CRITICAL:
- HALF-BODY / UPPER-BODY portrait ONLY: framed from the WAIST or CHEST up. Show head, shoulders, torso and hands.
- Do NOT show hips, thighs, legs, or feet. This is an upper-body cutout meant to be composited bursting up out of a frame.
- The subject fills the frame comfortably, roughly centered.

{bg["block"]}

QUALITY:
{_bullets(cfg["shared"]["quality"])}

NEGATIVE PROMPTS (Strictly avoid):
- {g["negative"]}

REFERENCE PERSON:
- Use the reference image only as a loose tone / vibe anchor for the person; the result does NOT need to look identical to the reference — some natural difference in the person is acceptable.

{bg["output"]}""".strip()
    return _inject_grade_hint(prompt, grade_hint)


def build_breakout_scene_model_prompt(
    product: dict, page: dict, background: str = "scene", grade_hint: str = ""
) -> str:
    """装配「突破式内嵌 · 单图变体」的实景人像 prompt（与 build_breakout_model_prompt 并列）。

    单图突破路径：一张图同时承担「上半（人物+背景上部）去背透明冲出框顶 + 下半（保留场景
    背景）铺满内嵌框」。因此与半身透明版不同，本 prompt 要求：
      - 人物**头/上半身位于画面上部三分之一**，身体向下延伸；
      - 相机纵向留白，使**下半画面为贴合产品主题的真实实景背景**（非透明、非纯白），
        供半图抠图（top_frac）后填内嵌框；
      - 人物不要占满下半，给背景留出可见区域。

    独立函数：不复用、不修改 build_breakout_model_prompt / build_corner_model_prompt。
    仅共享 JSON 里的 gender/style/lighting/quality/negative 素材片段；背景块与构图块不同。

    background: 语义占位（本变体固定实景背景），保留形参与兄弟函数签名一致。
    """
    cfg = _config()
    idx = page.get("index", 1)
    is_male = (idx == cfg.get("male_page_index", 4))
    g = cfg["gender"]["male" if is_male else "female"]

    theme_desc = _resolve_theme_desc(cfg, product, page)
    shared = cfg["shared"]

    # base 与角落模特（build_corner_model_prompt）同构：共用 JSON 的 style/pose/lighting/
    # quality/negative 平实措辞，只保留两条单图路径的几何刚需 —— 半身 + 水平居中，且
    # 「头/上半身在画面上部、下半为实景」（供 top_frac 半图抠图上半冲出框顶、下半填框）。
    prompt = f"""Generate a realistic upper-body / waist-up lifestyle portrait of a {g["gender_word"]} placed inside a real, product-themed scene, in a neat, tasteful, brand-safe casual style.

SUBJECT STYLE & WARDROBE:
{_bullets(g["style_details"])}

SCENE & POSE:
- {theme_desc}
- {shared["pose_line"]}
- {g["lighting"]}

COMPOSITION:
- Upper-body / waist-up portrait framed from roughly the waist or chest up; the person is the clear main subject, horizontally CENTERED.
- The head and upper body sit near the TOP of the frame (head within the top third); the torso continues downward, so the BOTTOM portion shows the torso together with the scene as one coherent, believable setting.
- Do NOT show hips, thighs, legs, or feet.

BACKGROUND:
- A real, immersive, product-themed scene / environment surrounding the person, fully rendered and opaque — an actual setting with real depth, props and atmosphere, never a plain studio cutout or blank backdrop.

QUALITY:
{_bullets(shared["quality"])}

NEGATIVE PROMPTS (Strictly avoid):
- {g["negative"]}
- More than one person; extra faces, bystanders or a crowd anywhere in the frame.

REFERENCE PERSON:
- Use the reference image only as a loose tone / vibe anchor for the person; the result does NOT need to look identical to the reference — some natural difference in the person is acceptable.

OUTPUT: one realistic upper-body lifestyle portrait inside a full product-themed scene, head near the top of the frame and the torso with the scene filling the rest.""".strip()
    return _inject_grade_hint(prompt, grade_hint)
