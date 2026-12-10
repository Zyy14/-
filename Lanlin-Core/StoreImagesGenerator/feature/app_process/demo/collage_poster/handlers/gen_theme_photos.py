"""gen_theme_photos handler：备齐一批「照片素材」喂给 photo_collage 拼网格。

两种来源由 run-level 开关 `ctx.options["person_grid"]` 决定（前端「模特网格」开关）：

  - **主题模式（默认，开关关）**：本地没有 App 主题的真实图库（婚礼/健身/美食…），
    故用 AI 文生图按主题现生成方形真实感照片。**只发一个请求、n=theme_count（默认 4）**，
    拿回的几张交给 photo_collage 循环复用铺满网格——比一格一张省下大半调用次数，
    代价是网格里同一张会重复出现（拼贴底图上可接受）。上游实际给的张数可能少于 n，
    有几张用几张；一张都没拿到才报错，异常里带真实原因供 .error.txt 排查。

  - **模特模式（开关开）**：从主工具模特池按「女:男 = 3:1」随机挑 count 张真人像，
    零额度、纯本地。复用 pick_person 的池与「(seed,gender,index) 派生 rng」——同 seed
    同结果、同性别多张不撞车。

inputs 契约（均可选）：
  - 唯一 dict = analyze_theme 主题，主题模式据它把照片风格向 App 调性（vibe_words / 主题）
    对齐；不给则退回按 app_desc 生成。模特模式不读主题。
  - 唯一 str = build_prompt(theme_photo) 产出的外部 prompt。主题模式优先用它；不给则退回
    内部 `_PHOTO_PROMPT`（零回归）。模特模式忽略它（不出 AI 图）。多个 str 报错。

params：
  - count：**模特模式**要备多少张，默认 12（photo_collage 默认 4×3 网格正好一张一格）。
  - theme_count：**主题模式**一个请求要几张（n），默认 4；不足网格数由 photo_collage 复用补满。
  - female_ratio：模特模式女性占比，默认 0.75（即 3:1）。
  - square_size：主题模式单张出图边长档（传给 text_to_images），默认 1024（会就近取合法方档）。

产物：`list[Image.Image]`（RGBA），供 photo_collage 当格子素材；顺序确定、可复现。
"""
from __future__ import annotations

import logging
import random
from typing import Any

from PIL import Image

from .pick_person import _person_pool

_logger = logging.getLogger("collage_poster.gen_theme_photos")

# 主题模式单张照片 prompt 骨架：一张竖构图无关、贴主题的真实感生活照，不带任何文字/UI。
_PHOTO_PROMPT = (
    "生成一张与这款 App 主题相符的真实感生活照片，用作宣传拼贴背景的一格素材。"
    "App 描述：{app_desc}。{vibe}"
    "要求：真实摄影质感、自然光线、居中主体、构图干净；"
    "画面中不得出现任何文字、水印、UI 界面、logo 或手机；单张独立成图，不要拼贴或分格。"
)


def _theme_dict(inputs: Any) -> dict | None:
    """从 inputs 里取唯一的主题 dict；没有则 None。"""
    items = inputs if isinstance(inputs, list) else [inputs]
    for it in items:
        if isinstance(it, dict):
            return it
    return None


def _prompt_override(inputs: Any) -> str | None:
    """从 inputs 里取唯一的外部 prompt（str）；没有则 None，多个则报错。"""
    items = inputs if isinstance(inputs, list) else [inputs]
    strs = [it for it in items if isinstance(it, str)]
    if len(strs) > 1:
        raise ValueError(
            f"gen_theme_photos inputs 里最多允许一个 str（外部 prompt），得到 {len(strs)} 个"
        )
    return strs[0] if strs else None


def _gender_plan(count: int, female_ratio: float) -> list[str]:
    """按女性占比排出长度 count 的性别序列（确定性：先按比例算女性数，其余为男）。"""
    female_ratio = max(0.0, min(1.0, female_ratio))
    n_female = round(count * female_ratio)
    plan = ["female"] * n_female + ["male"] * (count - n_female)
    return plan


def _pick_models(ctx, count: int, female_ratio: float) -> list[Image.Image]:
    """模特模式：按 3:1 从池挑 count 张。同性别用递增 index 派生 rng 不撞车。"""
    plan = _gender_plan(count, female_ratio)
    per_gender_idx: dict[str, int] = {}
    photos: list[Image.Image] = []
    for gender in plan:
        pool = _person_pool(gender)
        if not pool:
            # 某性别池空（如无 male_models）：跳过该张，靠另一性别补。
            _logger.info("[gen_theme_photos] %s 池为空，跳过一张", gender)
            continue
        idx = per_gender_idx.get(gender, 0)
        per_gender_idx[gender] = idx + 1
        rng = random.Random(f"{ctx.seed}|{gender}|{idx}")
        path = rng.choice(pool)
        with Image.open(path) as im:
            photos.append(im.convert("RGBA"))
    if not photos:
        raise ValueError("gen_theme_photos 模特模式挑不到任何人像（检查 assets 模特池）")
    return photos


def _gen_theme(ctx, n: int, square_size: int, theme: dict | None,
               backend: str | None = None,
               prompt_override: str | None = None) -> list[Image.Image]:
    """主题模式：**一个请求 n 张**方形照片；实得可少于 n，一张都没有才报错。

    `prompt_override` 非空则用它（build_prompt(theme_photo) 产出）；否则退回内部
    `_PHOTO_PROMPT`（零回归）。
    """
    if prompt_override and prompt_override.strip():
        prompt = prompt_override.strip()
    else:
        vibe = ""
        if theme is not None:
            words = theme.get("vibe_words")
            if isinstance(words, (list, tuple)) and words:
                vibe = "整体氛围关键词：" + "、".join(str(w) for w in words) + "。"
        prompt = _PHOTO_PROMPT.format(app_desc=ctx.shared.app_desc, vibe=vibe)

    try:
        got = ctx.ai.text_to_images(prompt, (square_size, square_size), n, backend=backend)
    except Exception as e:  # noqa: BLE001 — 把真实原因带进异常，落 .error.txt 便于排查
        raise ValueError(
            f"gen_theme_photos 主题模式一次请求 n={n} 生成失败：{type(e).__name__}: {e}"
        ) from e

    photos = [im.convert("RGBA") for im in (got or [])]
    if not photos:
        raise ValueError(f"gen_theme_photos 主题模式一次请求 n={n} 未拿到任何图像（上游返回空）")
    if len(photos) < n:
        # 实得少于 n 不算失败：photo_collage 会循环复用补满网格，只记一行日志。
        _logger.info("[gen_theme_photos] 主题模式请求 %d 张、实得 %d 张，交下游复用补满", n, len(photos))
    return photos


def handle_gen_theme_photos(ctx, inputs: Any, params: dict) -> list[Image.Image]:
    """按 ctx.options['person_grid'] 分派：开→模特池挑 count 张；关→一个请求出 theme_count 张。"""
    params = params or {}
    count = int(params.get("count", 12))
    if count <= 0:
        raise ValueError(f"gen_theme_photos count 必须为正整数，得到 {count!r}")

    person_grid = bool(ctx.options.get("person_grid", False))

    if person_grid:
        _logger.info("[gen_theme_photos] mode=models count=%d", count)
        female_ratio = float(params.get("female_ratio", 0.75))
        return _pick_models(ctx, count, female_ratio)

    theme_count = int(params.get("theme_count", 4))
    if theme_count <= 0:
        raise ValueError(f"gen_theme_photos theme_count 必须为正整数，得到 {theme_count!r}")
    _logger.info("[gen_theme_photos] mode=theme n=%d（单请求）", theme_count)
    square_size = int(params.get("square_size", 1024))
    return _gen_theme(ctx, theme_count, square_size, _theme_dict(inputs),
                      backend=params.get("backend"),
                      prompt_override=_prompt_override(inputs))
