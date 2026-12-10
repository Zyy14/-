"""ChatGPT Image（OpenAI Images API）角落模特薄壳。

199 清理：189/190 迁移后，本模块只剩一个仍被生产代码（core/orchestrator.py）依赖的
函数——`_openai_generate_corner_model`（薄壳，底层已改走 core.ai_providers.openai_image
统一入口）。189 时代因 core/logo_prompt_v2/provider.py 还依赖而保留的
`_request_once`/`_request_with_retry`/`_resolve_credentials`/`_is_moderation_blocked`/
`_prepare_ref_upload`/`_parse_images_response` 及其专属单测
（`tests/test_model_variants_client.py`/`tests/test_openai_multi_credential.py`/
`tests/test_logo_prompt_v2_generation_retry.py`）均已随本次清理整体删除——provider.py
在 190 迁移后已不再调用它们，它们在生产路径上早已是死代码，只是单测还在直接测。
"""
from __future__ import annotations

import logging
import tempfile
from datetime import datetime
from pathlib import Path

from PIL import Image

import config
from .prompt_builder import _build_corner_model_prompt
from core.ai_providers import openai_image
from core.ai_providers.errors import AIGenerationError, ModerationBlocked

logger = logging.getLogger(__name__)

# 角落模特一直是方图，边长沿用历史默认档位（与 core/vertex_client.py 的
# _CORNER_MODEL_EDGE 同一约定，两个模块各自独立维护同名常量，不引入跨模块依赖）；
# 下游 _paste_corner_model 会按版式再裁剪/缩放，边长本身不敏感。
_CORNER_MODEL_EDGE = 1024


def _openai_generate_corner_model(
    model_refs: list[str],
    product: dict,
    page: dict,
    max_retries: int = 2,
    prompt_override: str | None = None,
    grade_hint: str = "",
) -> str | None:
    """用统一入口（core.ai_providers.openai_image）生成白底主题模特图，返回本地临时
    PNG 路径。

    189 迁移：底层生成改走 core.ai_providers.openai_image.generate_many（180 的
    1K/HD 池路由，凭据轮换/重试/慢重试都在 provider 层完成，不再有本模块自建的
    「秒级快重试 + 180s 慢重试轮」）。命中内容安全审核时仍对 picked[0]（本页锚点
    参考图）调 record_moderation_hit，与历史行为一致。`max_retries` 因此变为死参数
    （历史调用方还在传，保留签名不做瘦身，控制改动面）。

    prompt_override 非空时用它替代角落模特 prompt（供突破式半身人像等复用双后端管线）；
    缺省 None 时行为与历史逐字一致（零漂移）。grade_hint 仅在走内建角落 prompt
    （prompt_override 为空）时注入分级尺度约束段，空串（默认）时零漂移。
    """
    prompt = prompt_override or _build_corner_model_prompt(
        product, page, background="white", grade_hint=grade_hint
    )
    logger.info(f"正在调用 ChatGPT Image 生成白底主题模特图（page {page.get('index', 1)}）...")

    # 本次实际会传给 /images/edits 的参考图：主选 picked[0] 是本页锚点，被内容审核
    # 拦截时只对它计数（补齐锚点不计，方案 b）。
    valid_refs = [p for p in (model_refs or []) if p and Path(p).exists()]
    picked = valid_refs[: max(1, int(config.CORNER_MODEL_REF_COUNT))]

    ref_images = []
    for ref_path in picked:
        try:
            with Image.open(ref_path) as im:
                ref_images.append(im.convert("RGB"))
        except Exception:  # noqa: BLE001 — 坏图跳过，不阻断出图
            pass

    from core.model_redraw import redraw_model_ref

    paths = list(picked)
    data = None
    try:
        for attempt in range(3):
            try:
                data = openai_image.generate_many(
                    prompt, (_CORNER_MODEL_EDGE, _CORNER_MODEL_EDGE),
                    ref_images=ref_images or None, fit="cover",
                )[0]
                break
            except ModerationBlocked as e:
                anchor = paths[0] if paths else ""
                if anchor:
                    from .model_blacklist import record_moderation_hit
                    record_moderation_hit(anchor)
                nxt = redraw_model_ref(anchor, set(paths)) if anchor else None
                if not nxt or attempt >= 2:
                    logger.warning(f"命中内容安全审核，没有可换的模特，回退 model_ref: {e}")
                    return None
                logger.info(
                    "内容安全拦截，换模特重新生成：%s -> %s",
                    Path(anchor).name, Path(nxt).name,
                )
                paths = [nxt]
                ref_images = []
                try:
                    with Image.open(nxt) as im:
                        ref_images.append(im.convert("RGB"))
                except Exception:  # noqa: BLE001 — 换到的图打不开就停止
                    return None
    except AIGenerationError as e:
        logger.warning(f"ChatGPT Image 生成失败（全部凭据/池耗尽）: {type(e).__name__}: {e}")
        return None
    if data is None:
        return None

    tmp = Path(tempfile.gettempdir()) / (
        f"bsi_openai_corner_{datetime.now().strftime('%Y%m%d_%H%M%S%f')}.png"
    )
    tmp.write_bytes(data)
    logger.info(f"ChatGPT Image 模特生成成功: {tmp.name}")
    return str(tmp)

