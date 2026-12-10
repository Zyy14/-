"""pick_person handler：按性别从主工具模特池随机挑一张人像，产出 RGBA 图 + 元信息。

池子直读主工具 `config.ASSETS_DIR/{female,male}_models`（复用主工具素材与随机语义，
不另建 demo 私有池）。随机源用 run-level `ctx.seed` 派生的 `random.Random`——同 seed
同结果，跑图可复现。

元信息 `{picked_path, gender, seed}` 挂在返回图的 `.info` 上（PIL 原生字段），
下游既能直接把它当参考图用，也能从 `.info` 回溯这次挑了谁。

同一次生成里：`params.picked_path` 已抽定且不在黑名单时直接读回，不再改人。
黑名单里的固化路径会丢掉，从池里重新抽。
"""
from __future__ import annotations

import random
from typing import Any

from PIL import Image

import config

_MODEL_IMG_EXTS = (".png", ".jpg", ".jpeg", ".webp")


def _person_pool(gender: str) -> list[str]:
    """按性别列出主工具模特池（去重排序的绝对路径列表）；目录缺失返回空。

    仿 `core.prompt_builder._model_refs` 精简一份（不 import core）：收录 png/jpg/
    jpeg/webp（大小写不敏感），排序稳定，便于 rng 复现。
    """
    model_dir = config.ASSETS_DIR / f"{gender}_models"
    if not model_dir.exists():
        return []
    refs = {
        str(p) for p in model_dir.iterdir()
        if p.is_file() and p.suffix.lower() in _MODEL_IMG_EXTS
    }
    return sorted(refs)


def handle_pick_person(ctx, inputs: Any, params: dict) -> Image.Image:
    """按 params.gender 从池随机挑一张人像；已固化选择则读回不重掷。产出带 .info 的 RGBA 图。

    `params.index`（可选整数，默认 0）：同一 run 里多次挑同性别时的区分位。rng 由
    `(ctx.seed, gender, index)` 派生——只用 run seed 会让同性别多次 choice 撞成同一张，
    加 index 后各格独立且仍随 seed 复现（同 seed+index 同结果）。

    `params.distinct_group`（可选非空字符串）：要求同一组内人物绝不重复。此时按
    `(ctx.seed, gender, distinct_group)` 确定性洗牌，`index` 是该洗牌池的槽位；组内人数
    多于可用模特数时明确报错，而不是悄悄复用人物。
    """
    gender = str(params.get("gender", "female")).lower()

    from core.model_blacklist import blacklisted_refs

    blocked = blacklisted_refs()
    picked = params.get("picked_path")
    if isinstance(picked, str) and picked.strip() and picked not in blocked:
        # 本次运行已经抽定、且不在黑名单：直接读回，同一次生成里不再改人。
        picked_path = picked
    else:
        pool = [path for path in _person_pool(gender) if path not in blocked] or _person_pool(gender)
        if not pool:
            raise ValueError(f"pick_person 模特池为空：{gender}_models（检查 assets 目录）")
        idx = params.get("index", 0)
        if not isinstance(idx, int) or isinstance(idx, bool):
            raise ValueError(f"pick_person params.index 必须为整数，得到 {idx!r}")
        group = params.get("distinct_group")
        if group is not None:
            if not isinstance(group, str) or not group.strip():
                raise ValueError(f"pick_person params.distinct_group 必须为非空字符串，得到 {group!r}")
            if idx < 0 or idx >= len(pool):
                raise ValueError(
                    f"pick_person distinct_group={group!r} 的 index={idx} 超出模特池 {len(pool)} 人；"
                    "无法保证人物不重复"
                )
            ordered = list(pool)
            random.Random(f"{ctx.seed}|{gender}|{group}").shuffle(ordered)
            picked_path = ordered[idx]
        else:
            # 以 (seed, gender, index) 派生子 rng：同性别多次挑不撞、且仍随 seed 复现。
            # 拼成字符串做种（random.Random 不收 tuple；str 种确定且跨进程稳定）。
            rng = random.Random(f"{ctx.seed}|{gender}|{idx}")
            picked_path = rng.choice(pool)

    with Image.open(picked_path) as im:
        out = im.convert("RGBA")
    out.info["picked_path"] = picked_path
    out.info["gender"] = gender
    out.info["seed"] = ctx.seed
    return out
