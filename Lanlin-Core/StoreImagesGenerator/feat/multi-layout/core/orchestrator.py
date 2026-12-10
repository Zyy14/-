import json
import logging
import tempfile
import time
from datetime import datetime
from pathlib import Path
from PIL import Image
from google.genai import types
import config
import text_overlay
from .prompt_builder import (
    resolve_palette_index,
    palette_label,
    PERSON_MODE_REPLACE,
    PERSON_MODE_OVERLAY,
    _BLOCKED_REASONS,
    _pick_style_panel,
    _pick_model_ref,
    _gender_for_index,
    _build_background_contents,
    build_background_prompt,
    _loosest_safety_settings,
    _model_refs,
)
from .image_utils import (
    THEME_STICKER_TYPES,
    _finalize_composite,
    _merge_replace_only_people,
    _has_white_block_artifact,
    _normalize_sticker_type,
    resolve_person_mode,
    should_force_corner_model,
)
from .vertex_client import (
    _ai_replace_in_screenshot,
    _ai_generate_corner_model,
    _extract_image,
    _diagnose_no_image,
    _is_input_image_person_block,
    _append_generation_log,
)
from .cache_manager import (
    get_bg_cache,
    save_bg_cache,
)
from .overrides import apply_page_override, resolve_model_override

logger = logging.getLogger(__name__)

_THEME_CACHE = {}

def _get_ai_theme(product: dict, client) -> dict | None:
    product_id = product.get("id") or ""
    product_name = product.get("name", product_id).split("--")[0].strip()
    product_type = product.get("type") or "App"
    product_intro = product.get("intro") or product.get("name", product_id)
    
    key = (product_name, product_type, product_intro)
    if key in _THEME_CACHE:
        return _THEME_CACHE[key]
        
    pages = product.get("pages") or []
    pages_list = []
    for pg in pages:
        p_idx = pg.get("index")
        p_name = pg.get("page") or ""
        p_title = pg.get("title") or ""
        pages_list.append(f"- Page {p_idx} ({p_name}): title is '{p_title}'")
    pages_info = "\n".join(pages_list)

    logger.info(f"正在调用 LLM (gemini-3.5-flash, low thinking) 分析产品主题: {product_name} ({product_type})...")
    allowed_ids = ", ".join(THEME_STICKER_TYPES)

    prompt = f"""
We have a product:
Name: "{product_name}"
Type: "{product_type}"
Description & Capabilities: "{product_intro}"
Screenshots & Page Titles:
{pages_info}

Please generate a JSON object with the following fields:
1. "theme_palette": A descriptive prompt fragment detailing a beautiful, vibrant background palette description (including 2-3 matching colors or gradient style) that matches the product name, type, and capabilities.
2. "theme_backflow": A descriptive prompt fragment detailing the lighting, overlays matching the product theme.
3. "theme_decorations": A descriptive prompt fragment detailing 3-4 specific cute, glossy 3D emoji icons for the BACKGROUND image generator, placed around the central phone mockup (upper-left, upper-right, left/right middle). Do NOT mention compact mirrors, lip gloss balls, or round droplet orbs.
4. "theme_stickers": EXACTLY 2 sticker type IDs for code-rendered glossy 3D emoji overlays placed OUTSIDE the phone screen (never on the screen). Read "Description & Capabilities" carefully and pick the two MOST representative icons. Allowed values ONLY: {allowed_ids}. Examples: beauty/lip color app -> ["lipstick","star"]; rainy mood diary -> ["cloud","heart"]; wardrobe diary -> ["hanger","star"]; coffee ritual app -> ["coffee","heart"]; desk ergonomics journal -> ["note","star"]. Prefer two different types when possible; use "star" as the second accent if unsure.

Ensure the output is valid JSON matching this schema:
{{
  "theme_palette": "string",
  "theme_backflow": "string",
  "theme_decorations": "string",
  "theme_stickers": ["string", "string"]
}}
Do not include any other markdown formatting outside the json block, return raw JSON.
"""
    try:
        resp = client.models.generate_content(
            model="gemini-3.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(thinking_level="low"),
                response_mime_type="application/json",
                response_schema=dict(
                    type="OBJECT",
                    properties=dict(
                        theme_palette=dict(type="STRING"),
                        theme_backflow=dict(type="STRING"),
                        theme_decorations=dict(type="STRING"),
                        theme_stickers=dict(
                            type="ARRAY",
                            items=dict(
                                type="STRING",
                                enum=list(THEME_STICKER_TYPES),
                            ),
                        ),
                    ),
                    required=[
                        "theme_palette",
                        "theme_backflow",
                        "theme_decorations",
                        "theme_stickers",
                    ],
                )
            )
        )
        data = json.loads(resp.text)
        raw_stickers = data.get("theme_stickers") or []
        normalized: list[str] = []
        for item in raw_stickers:
            t = _normalize_sticker_type(str(item))
            if t and t not in normalized:
                normalized.append(t)
        data["theme_stickers"] = normalized[:2] if normalized else ["star", "star"]
        logger.info(f"LLM 主题分析成功: palette={data.get('theme_palette', '')[:60]}... stickers={data['theme_stickers']}")
        _THEME_CACHE[key] = data
        return data
    except Exception as e:
        logger.warning(f"调用 LLM 分析主题失败，将回退使用本地预设规则: {e}")
        return None


def generate_single(product: dict, page: dict, variant: int = 0,
                    aspect_ratio: str = "9:16", max_retries: int = 2,
                    model: str | None = None, tag: str | None = None,
                    batch_stamp: str | None = None,
                    palette_index: int | None = None,
                    color_family: str | None = None,
                    layout_id: str | None = None,
                    background_source: str | None = None,
                    overrides: dict | None = None) -> dict:
    """
    生成单张商店图。返回:
        {"ok":True, "path": "...", "filename": "...", "prompt": "..."}
      或
        {"ok":False, "error": "...", "prompt": "..."}
    """
    client = config.get_client()
    model_id = config.resolve_model(model)
    person_gen = config.resolve_person_generation(model_id)

    def _load_img(p: str):
        with Image.open(p) as im:
            return im.convert("RGB")

    style_panel = _pick_style_panel(page.get("index", 1))
    shot = page.get("screenshot")
    if product.get("id") == "livia":
        idx = page.get("index", 1)
        if idx in (1, 2, 3):
            model_ref = str(config.ASSETS_DIR / "female_models" / "model_03.png")
        else:
            model_ref = str(config.ASSETS_DIR / "male_models" / "model_04.png")
        person_mode = PERSON_MODE_OVERLAY
    else:
        model_ref = _pick_model_ref(page.get("index", 1), variant)
        person_mode = resolve_person_mode(page, shot)

    # 人物图本地覆盖（三级解析的前两级：页 → 全局）。命中则凌驾 livia 特例与
    # _pick_model_ref，作为本页最终 model_ref，供屏内换人与角落模特两步共用。
    mo_path, model_is_user_upload = resolve_model_override(page, product)
    if mo_path:
        model_ref = mo_path
        logger.info(f"使用本地上传人物图覆盖 model_ref: {Path(mo_path).name}")

    # 启发式判定（auto 基线）→ 应用本页 override（显隐三态/开关）。
    # 必须在 replace 预处理与 input_meta 之前完成，使后续判断读到覆盖后的值。
    auto_force_corner = should_force_corner_model(page, shot, person_mode)
    person_mode, force_corner_overlay, show_headline, show_stickers = apply_page_override(
        person_mode, auto_force_corner, overrides,
    )

    pi = (
        palette_index
        if palette_index is not None
        else resolve_palette_index(variant, color_family)
    )

    # 解析布局策略；未知/缺省回退默认 centered_top（与历史输出像素一致）。
    from .layouts import get_layout
    layout_obj = get_layout(layout_id)

    # 本地背景：background_source == "upload" 时，按「页背景 → 项目全局背景」优先级解析；
    # 命中则跳过 AI 背景生成；找不到则回退 AI 生成（local_bg_path 保持 None）。
    local_bg_path = None
    if (background_source or "ai") == "upload":
        cand = page.get("background") or product.get("background_global")
        if cand and Path(cand).exists():
            local_bg_path = cand
            logger.info(f"使用本地上传背景: {Path(local_bg_path).name}")
        else:
            logger.info("background_source=upload 但未找到本地背景图，回退 AI 生成")

    app_layer_path = shot
    replace_prompt = None

    if (
        person_mode == PERSON_MODE_REPLACE
        and shot
        and Path(shot).exists()
        and model_ref
        and Path(model_ref).exists()
    ):
        from .prompt_builder import build_replace_prompt
        replace_prompt = build_replace_prompt(page)

    cfg = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        temperature=config.IMAGE_TEMPERATURE,
        image_config=types.ImageConfig(
            aspect_ratio=aspect_ratio,
            person_generation=person_gen,
        ),
        safety_settings=_loosest_safety_settings(),
    )

    last_err = None
    last_reason = None
    last_detail = ""
    last_diag = None
    ref_modes = config.ref_modes_for_model(model_id)
    last_ref_mode = ref_modes[0]

    if (
        person_mode == PERSON_MODE_REPLACE
        and replace_prompt
        and shot
        and model_ref
    ):
        edited = _ai_replace_in_screenshot(
            client, model_id, cfg, shot, model_ref, page, _load_img,
        )
        if edited:
            merged = _merge_replace_only_people(shot, edited)
            app_layer_path = merged or shot
        else:
            logger.warning("replace 模式预处理失败，回退为原始 App 截图")

    ai_theme = _get_ai_theme(product, client)

    for ref_mode in ref_modes:
        last_ref_mode = ref_mode
        prompt = build_background_prompt(
            product, page, variant, ref_mode=ref_mode, palette_index=pi,
            force_corner_overlay=force_corner_overlay,
            ai_theme=ai_theme,
            background_hint=layout_obj.background_hint(),
        )
        contents = _build_background_contents(
            prompt, ref_mode, style_panel, _load_img,
        )
        input_meta = {
            "palette_index": pi,
            "color_family": color_family,
            "palette_label": palette_label(pi),
            "person_mode": person_mode,
            "force_corner_overlay": force_corner_overlay,
            "style_panel": style_panel if ref_mode == "background_style" else None,
            "model_ref": model_ref,
            "screenshot": shot,
            "app_layer": app_layer_path,
            "corner_model_paste": force_corner_overlay,
            "ref_mode": ref_mode,
            "replace_prompt": replace_prompt,
            "person_generation": person_gen,
            "model_is_user_upload": model_is_user_upload,
            "show_headline": show_headline,
            "show_stickers": show_stickers,
            "overrides": overrides,
        }

        # Background caching check（本地背景不参与 AI 缓存）
        if local_bg_path:
            cache_file, cached_data = None, None
        else:
            cache_file, cached_data = get_bg_cache(
                product["id"], batch_stamp, variant, tag, layout_id=layout_id,
            )

        for attempt in range(max_retries + 1):
            try:
                if local_bg_path:
                    # 本地上传背景：直接读取字节作为底图，跳过 AI 背景生成。
                    data = Path(local_bg_path).read_bytes()
                elif cached_data:
                    data = cached_data
                else:
                    resp = client.models.generate_content(
                        model=model_id,
                        contents=contents,
                        config=cfg,
                    )
                    data = _extract_image(resp)
                    if data and cache_file:
                        save_bg_cache(cache_file, data)

                if not data:
                    if local_bg_path:
                        last_err = "Local background image is empty"
                        last_reason = "LOCAL_BG_EMPTY"
                    elif not cached_data:
                        diag = _diagnose_no_image(resp)
                        last_diag = diag
                        last_err = diag["error"]
                        last_reason = diag["reason"]
                        last_detail = diag.get("detail") or ""
                        if diag["blocked"] and _is_input_image_person_block(diag):
                            break  # Break attempt loop, try fallback ref_mode
                        if diag["blocked"]:
                            break
                    else:
                        last_err = "Cached background data is empty"
                        last_reason = "CACHE_EMPTY"
                    continue

                if tag:
                    out_dir = config.OUTPUT_DIR / product["id"] / "_compare"
                    out_dir.mkdir(parents=True, exist_ok=True)
                    stamp = datetime.now().strftime("%Y%m%d_%H%M%S%f")
                    safe_model = model_id.replace(".", "-")
                    filename = (f"{product['id']}_p{page.get('index', 0)}"
                                f"_v{variant + 1}_{safe_model}_{stamp}.png")
                    rel_path = f"{product['id']}/_compare/{filename}"
                else:
                    out_dir = config.OUTPUT_DIR / product["id"]
                    out_dir.mkdir(parents=True, exist_ok=True)
                    stamp = batch_stamp or datetime.now().strftime("%Y%m%d_%H%M%S%f")
                    filename = f"{product['id']}_p{page.get('index', 0)}_v{variant + 1}_{stamp}.png"
                    rel_path = f"{product['id']}/{filename}"
                out_path = out_dir / filename
                tmp_out_path = out_path.with_suffix(".tmp.png")
                with open(tmp_out_path, "wb") as f:
                    f.write(data)

                # Step A: AI corner model generation
                generated_corner: str | None = None
                if force_corner_overlay and not model_is_user_upload:
                    try:
                        gender = _gender_for_index(page.get("index", 1))
                        pick_refs = _model_refs(gender)[:2]
                        generated_corner = _ai_generate_corner_model(
                            client, model_id, cfg, pick_refs,
                            product, page, _load_img,
                        )
                    except Exception as ce:  # noqa: BLE001
                        logger.warning(f"AI 模特生成异常，将回退使用 model_ref: {type(ce).__name__}: {ce}")

                # Step B: PIL layers compositing
                try:
                    _finalize_composite(
                        str(tmp_out_path), app_layer_path or "", person_mode, model_ref,
                        force_corner_overlay=force_corner_overlay,
                        product=product,
                        page=page,
                        variant=variant,
                        corner_model_path=generated_corner,
                        ai_theme=ai_theme,
                        layout=layout_obj,
                        show_stickers=show_stickers,
                        model_is_user_upload=model_is_user_upload,
                    )
                except Exception as pe:  # noqa: BLE001
                    logger.warning(f"固定图层合成失败: {type(pe).__name__}: {pe}")

                # Step C: Headline text overlay
                if show_headline:
                    try:
                        accent = config.PALETTE_ACCENTS[pi % len(config.PALETTE_ACCENTS)] if hasattr(config, 'PALETTE_ACCENTS') else (255, 230, 100)
                        # Use local accents if config doesn't have it (we defined it in prompt_builder)
                        from .prompt_builder import PALETTE_ACCENTS as LOCAL_ACCENTS
                        accent = LOCAL_ACCENTS[pi % len(LOCAL_ACCENTS)]
                        # 截图尺寸用于布局推导文案带（吸底等布局需真实 frame）。
                        app_size = None
                        if app_layer_path and Path(app_layer_path).exists():
                            try:
                                with Image.open(app_layer_path) as _ashot:
                                    app_size = _ashot.size
                            except Exception:  # noqa: BLE001
                                app_size = None
                        text_overlay.add_headline(
                            str(tmp_out_path), page.get("title", ""), accent_rgb=accent,
                            layout_obj=layout_obj, app_size=app_size,
                        )
                    except Exception as te:  # noqa: BLE001
                        logger.warning(f"文案叠加失败: {type(te).__name__}: {te}")

                # Replace temporary output with actual output
                try:
                    tmp_out_path.replace(out_path)
                except Exception:
                    import shutil
                    shutil.move(str(tmp_out_path), str(out_path))

                if _has_white_block_artifact(str(out_path)):
                    _append_generation_log({
                        "ok": True,
                        "product_id": product["id"],
                        "page_index": page.get("index"),
                        "variant": variant + 1,
                        "model": model_id,
                        "rel_path": rel_path,
                        "batch_stamp": stamp,
                        "warning": "ARTIFACT_WHITE_BLOCK_DETECTED",
                    })

                _append_generation_log({
                    "ok": True,
                    "product_id": product["id"],
                    "page_index": page.get("index"),
                    "variant": variant + 1,
                    "model": model_id,
                    "rel_path": rel_path,
                    "batch_stamp": stamp,
                    "inputs": input_meta,
                })
                return {
                    "ok": True,
                    "path": str(out_path),
                    "filename": filename,
                    "rel_path": rel_path,
                    "prompt": prompt,
                    "person_mode": person_mode,
                    "page_index": page.get("index"),
                    "title": page.get("title"),
                    "variant": variant + 1,
                    "model": model_id,
                    "batch_stamp": stamp,
                    "batch": stamp,
                }
            except Exception as e:  # noqa: BLE001
                last_err = f"{type(e).__name__}: {e}"
                last_reason = "EXCEPTION"
                last_detail = str(e)
                err_msg = last_err.lower()
                if "429" in err_msg or "resource_exhausted" in err_msg or "exhausted" in err_msg or "quota" in err_msg:
                    sleep_time = 12 * (attempt + 1)
                    logger.warning(f"遭遇 Vertex AI 429/频率配额超限错误，等待 {sleep_time} 秒后重试... (Attempt {attempt+1}/{max_retries+1})")
                    time.sleep(sleep_time)
                else:
                    time.sleep(1.5 * (attempt + 1))

        if last_diag and _is_input_image_person_block(last_diag):
            if ref_mode != ref_modes[-1]:
                continue
            break
        if last_diag and last_diag.get("blocked"):
            break
        if last_reason == "EXCEPTION":
            break

    is_blocked = (
        last_diag.get("blocked", False) if last_diag
        else (last_reason in _BLOCKED_REASONS if last_reason else False)
    )

    artifact = None
    try:
        fail_dir = config.LOG_DIR / "failures"
        fail_dir.mkdir(exist_ok=True)
        fail_stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_reason = (last_reason or "FAIL").replace("/", "-")[:40]
        artifact_name = (
            f"{fail_stamp}_{product['id']}_p{page.get('index', 0)}"
            f"_v{variant + 1}_{safe_reason}.json"
        )
        payload = {
            "product_id": product["id"],
            "product_name": product.get("name"),
            "page_index": page.get("index"),
            "page": page.get("page"),
            "title": page.get("title"),
            "variant": variant + 1,
            "model": model_id,
            "reason": last_reason,
            "blocked": is_blocked,
            "error": last_err,
            "detail": last_detail,
            "batch_stamp": batch_stamp or stamp,
            "inputs": input_meta,
            "prompt": prompt,
            "person_generation": person_gen,
            "ref_mode": last_ref_mode,
        }
        artifact_path = fail_dir / artifact_name
        artifact_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        artifact = f"failures/{artifact_name}"
    except OSError:
        pass

    _append_generation_log({
        "ok": False,
        "product_id": product["id"],
        "page_index": page.get("index"),
        "variant": variant + 1,
        "model": model_id,
        "reason": last_reason,
        "blocked": is_blocked,
        "error": last_err,
        "detail": last_detail,
        "batch_stamp": batch_stamp or stamp,
        "inputs": input_meta,
        "artifact": artifact,
    })

    return {
        "ok": False,
        "error": last_err or "未知错误",
        "detail": last_detail,
        "prompt": prompt,
        "reason": last_reason,
        "blocked": is_blocked,
        "page_index": page.get("index"),
        "title": page.get("title"),
        "variant": variant + 1,
        "model": model_id,
        "batch_stamp": batch_stamp or stamp,
    }
