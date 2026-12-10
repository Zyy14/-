"""模特人像 prompt 装配：从 model_prompt_config.json 读模板，代码只按 key 拼接。

与参考项目 beauty_workflow 的 base_prompt + themes 解耦同构：所有 prompt 文本都在
JSON 里，改 prompt 不用改代码。本模块只做「选 gender / 选 theme / 选 background →
按 template 占位符拼接」，不内嵌任何 prompt 文本。

theme_desc 解析优先级（与历史 _build_corner_model_prompt 逐字一致，保证零漂移）：
  1. product["theme"]（项目级自定义场景）非空 → 原样用
  2. product_theme_map[product_id] → 命中主题的 prompt
  3. themes 里按 keywords 子串匹配（name/type/id/intro 拼成的文本）→ 命中主题的 prompt
  4. default_theme（{product_name} 插值）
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


def _resolve_theme_desc(cfg: dict, product: dict, page: dict) -> str:
    """按四级优先级解析「她在做什么」场景段。"""
    product_name = product.get("name", "").split("--")[0].strip()
    product_type = (product.get("type") or "").lower()
    product_id = (product.get("id") or "").lower()
    product_intro = (product.get("intro") or "").lower()

    # 1) 项目级自定义场景：非空原样用，完全替代关键词识别。
    custom_theme = (product.get("theme") or "").strip()
    if custom_theme:
        return custom_theme

    themes = cfg["themes"]

    # 2) 产品 id → 主题映射。
    mapped = cfg.get("product_theme_map", {}).get(product_id)
    if mapped and mapped in themes:
        return themes[mapped]["prompt"]

    # 3) 关键词子串匹配（拼接 name/type/id/intro）。
    text = f"{product_name} {product_type} {product_id} {product_intro}".lower()
    for theme in themes.values():
        if any(k.lower() in text for k in theme.get("keywords", [])):
            return theme["prompt"]

    # 4) 默认场景。
    return cfg["default_theme"].format(product_name=product_name)


def build_corner_model_prompt(product: dict, page: dict, background: str = "white") -> str:
    """装配右下角主题模特 prompt。

    background: "white"（默认，纯白底供 BFS 去背）/ "transparent"（透明底供 preserve 直贴）。
    主体人像描述两版一致，仅背景/边缘两段与 OUTPUT 行随 background 切换。
    """
    cfg = _config()
    idx = page.get("index", 1)
    is_male = (idx == cfg.get("male_page_index", 4))
    g = cfg["gender"]["male" if is_male else "female"]
    shared = cfg["shared"]

    theme_desc = _resolve_theme_desc(cfg, product, page)

    bg_key = background if background in cfg["background"] else "white"
    bg = cfg["background"][bg_key]

    return cfg["template"].format(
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
