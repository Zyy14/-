"""
Google Play 上架图批量生成工作流。

输入：
  N 张 APP 截图（社交类） + 可选 APP 名称 + 可选 APP 图标。

输出：
  N 张上架图（每张截图配一张三星机模上架图，1242×2208）+
  1 张商店图（Feature Graphic 1024×500，混合型）。

差异性策略（方案 A）：
  布局模板 × 视觉变量（背景/光效/装饰）× LLM 生成 slogan，
  并用 used_combinations.json 记录已用组合，在长周期生成时去重。

命令：
  generate    生成一套上架图 + 商店图
  approve     标记选中图，prompt 写入反馈词库（达到阈值时蒸馏成 hint）
  regenerate  保留 session，重新生成单张上架图（换组合）
  repair      扫描所有 session，补齐生成失败/缺失的上架图 + 商店图
  variants    维护 layouts / backgrounds / lights / decorations / feature_layouts

示例：
  python store_listing_workflow.py generate \
    --screenshots ./input/my_screens --provider openai_images_edits

  python store_listing_workflow.py generate \
    --screenshots ./input/my_screens --app-name "ChatApp" \
    --app-icon ./input/icon.png --provider openai_images_edits

  python store_listing_workflow.py approve \
    --session 20260601_120000 --listing-ids 1,3 --feature-approved

  python store_listing_workflow.py variants list --kind layouts
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()

from config.settings import settings
from core.image_generator import ImageGenerator, ImageInput
from core.style_analyzer import StyleAnalyzer
from utils.logger import setup_logger


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _call_llm_text(prompt: str, max_tokens: int = 2000) -> str | None:
    """调用 LLM 文本生成（OpenAI 兼容格式）。失败返回 None。

    注意：STYLE_ANALYZER_MODEL 可能是思考模型（如 gemini-2.5-pro），
    它会先消耗 reasoning_tokens 再输出正文。max_tokens 必须足够大，
    否则推理把额度耗尽（finish_reason="length"），正文为空，导致降级到静态文案。
    """
    import httpx

    # Vertex 后端：走 google-genai 原生（复用 IMAGE_GEMINI_* 凭证 + 文本模型）
    if settings.use_vertex_text:
        from core.gemini_text import call_vertex_text
        return call_vertex_text(prompt, max_tokens=max_tokens)

    api_key = settings.style_analyzer_api_key
    base_url = settings.STYLE_ANALYZER_API_BASE.rstrip("/")
    model = settings.STYLE_ANALYZER_MODEL
    if not api_key:
        print("   [LLM] ⚠️  无 API Key，跳过 LLM 调用")
        return None

    url = f"{base_url}/v1/chat/completions"
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
    }
    print(f"   [LLM] 调用 {model}（max_tokens={max_tokens}）...")
    try:
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                url,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json=body,
            )
        if resp.status_code == 200:
            data = resp.json()
            choice = data["choices"][0]
            text = (choice["message"].get("content") or "").strip()
            finish = choice.get("finish_reason", "")
            if not text:
                # 思考模型把 token 全用在 reasoning 上、正文被截断的典型症状
                usage = data.get("usage", {})
                detail = usage.get("completion_tokens_details", {})
                reasoning = detail.get("reasoning_tokens", "?")
                print(
                    f"   [LLM] ⚠️  返回空内容（finish_reason={finish}, "
                    f"reasoning_tokens={reasoning}）。可能 max_tokens 太小被推理耗尽，将降级"
                )
                return None
            print(f"   [LLM] ✅ 生成成功（{len(text)} 字符, finish_reason={finish}）")
            return text
        print(f"   [LLM] ❌ HTTP {resp.status_code}: {resp.text[:200]}")
    except Exception as e:
        print(f"   [LLM] ❌ 异常: {e}")
    return None


def _detect_sparse_chat(screenshot_bytes: bytes) -> bool:
    """
    检测截图是否为稀疏聊天界面（聊天消息少于 4 条）。
    使用 Vision API 分析截图（先压缩到小尺寸以加速传输）。

    返回：True = 需要增强，False = 无需增强或检测失败
    """
    import base64
    from io import BytesIO

    import httpx
    from PIL import Image

    api_key = settings.vision_detect_api_key
    base_url = settings.vision_detect_api_base.rstrip("/")
    model = settings.vision_detect_model

    if not api_key:
        return False

    # 压缩截图到 512px 长边，减少传输体积和 API 处理时间
    try:
        img = Image.open(BytesIO(screenshot_bytes))
        if img.mode == "RGBA":
            img = img.convert("RGB")
        max_side = max(img.size)
        if max_side > 512:
            scale = 512 / max_side
            new_size = (int(img.size[0] * scale), int(img.size[1] * scale))
            img = img.resize(new_size, Image.Resampling.LANCZOS)
        buf = BytesIO()
        img.save(buf, format="JPEG", quality=70)
        compressed_bytes = buf.getvalue()
    except Exception:
        compressed_bytes = screenshot_bytes

    img_b64 = base64.b64encode(compressed_bytes).decode("utf-8")

    prompt = (
        "Look at this mobile app screenshot. Answer ONLY 'YES' or 'NO'.\n\n"
        "Question: Is this a chat or messaging interface with fewer than 4 visible messages/bubbles?\n\n"
        "YES = it is clearly a chat UI AND has fewer than 4 messages.\n"
        "NO = not a chat UI, OR has 4+ messages, OR unclear.\n\n"
        "Answer:"
    )

    url = f"{base_url}/v1/chat/completions"
    body = {
        "model": model,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}}
            ]
        }],
        "max_tokens": 5,
        "temperature": 0,
    }

    try:
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                url,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json=body,
            )
        if resp.status_code == 200:
            answer = resp.json()["choices"][0]["message"]["content"].strip().upper()
            return "YES" in answer
    except Exception as e:
        print(f"   [聊天检测] ⚠️  检测失败: {e}")

    return False

_ROOT = Path(__file__).parent
_DATA_DIR = _ROOT / "store_listing"
_SESSIONS_DIR = _ROOT / "output" / "store_listing_sessions"
_USED_COMB_FILE = _SESSIONS_DIR / "used_combinations.json"
_GOOD_LISTING_FILE = _ROOT / "output" / "good_listing_prompts.json"
_GOOD_FEATURE_FILE = _ROOT / "output" / "good_feature_prompts.json"

_LAYOUTS_FILE = _DATA_DIR / "layouts.json"
_VISUAL_VARS_FILE = _DATA_DIR / "visual_variables.json"
_FEATURE_LAYOUTS_FILE = _DATA_DIR / "feature_layouts.json"
_FEEDBACK_FILE = _DATA_DIR / "feedback_library.json"
_FEATURE_FEEDBACK_FILE = _DATA_DIR / "feature_feedback_library.json"

_DISTILL_THRESHOLD = 5
_MIN_SCREENSHOTS = 1

# ── 统一机模参考图（用图片锁定机型外观，prompt 不再写任何品牌型号名，避免审核拦截） ──
_DEVICE_REF_FILE = _DATA_DIR / "device_reference.png"

# 仅用于日志与 session.json 记录；不再拼进任何发送给生图 API 的 prompt
_DEVICE_MODEL = "unified reference device frame (device_reference.png)"

# 机型锁定说明：按参考图的视觉特征指代那张空白白屏机模，不出现任何品牌词
_DEVICE_REF_CLAUSE = (
    "DEVICE TEMPLATE: among the reference images, one is a blank smartphone frame "
    "with a completely empty white screen and no UI content. Render every phone in "
    "the image to match this exact frame — its bezel thickness, corner radius, "
    "centered front-camera punch-hole, side-button placement and proportions. "
    "Use it ONLY to define the device shape; never place it on screen as content, "
    "and never substitute a phone of a different shape."
)

# ── 界面元素禁令（中性表述，不含任何品牌词，避免触发商标审核） ──────────────────────
_NO_GOOGLE_CLAUSE = (
    "Do NOT render any app-store badges, download buttons, store rating widgets, "
    "platform logos, operating-system UI chrome, or third-party brand marks anywhere "
    "in the image. Keep the canvas free of any store-listing or system interface elements."
)

_LISTING_SIZE = "1242x2208"       # 最终目标尺寸（iOS App Store 竖版）
_LISTING_GEN_SIZE = "1248x2208"   # API 生成尺寸（必须被 16 整除）
_FEATURE_SIZE = "1024x500"        # 最终目标尺寸
_FEATURE_GEN_SIZE = "1024x512"    # API 生成尺寸（必须被 16 整除）

# 别名常量（向后兼容）
_LISTING_SIZE_ALIGNED = _LISTING_GEN_SIZE   # 1248x2208
_LISTING_TARGET_SIZE = _LISTING_SIZE        # 1242x2208
_LISTING_SIZE_API = _LISTING_GEN_SIZE       # 1248x2208

# 别名常量（向后兼容）
_LISTING_SIZE_ALIGNED = _LISTING_GEN_SIZE   # API 生成尺寸
_LISTING_TARGET_SIZE = _LISTING_SIZE        # 最终目标尺寸
_LISTING_SIZE_API = _LISTING_GEN_SIZE       # API 生成尺寸

_STATIC_SLOGANS = [
    "Find your circle.",
    "Connect that feels real.",
    "Your story starts here.",
    "Where every chat matters.",
    "Discover. Talk. Belong.",
    "Share moments. Make friends.",
]
_STATIC_FEATURE_HEADLINE = "Connect that feels real."

_SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


# ── 数据 I/O ────────────────────────────────────────────────────────────────

def _load_layouts() -> list[dict]:
    return _load_json(_LAYOUTS_FILE, [])


def _load_visual_vars() -> dict[str, list[dict]]:
    return _load_json(_VISUAL_VARS_FILE, {"backgrounds": [], "lights": [], "decorations": []})


def _load_feature_layouts() -> list[dict]:
    return _load_json(_FEATURE_LAYOUTS_FILE, [])


def _load_feedback_library(path: Path = _FEEDBACK_FILE) -> dict:
    return _load_json(path, {"categories": {}}).get("categories", {})


def _save_feedback_library(categories: dict, path: Path = _FEEDBACK_FILE) -> None:
    _save_json(path, {"categories": categories})


# ── 已用组合追踪 ─────────────────────────────────────────────────────────────

def _combo_key(layout_id: str, bg_id: str, light_id: str, deco_id: str) -> str:
    return f"{layout_id}|{bg_id}|{light_id}|{deco_id}"


def _combo_bucket(app_name: str) -> str:
    """已用组合记录的分组 key。无 app_name 时归入 __unnamed__ 桶。"""
    return app_name.strip() if app_name and app_name.strip() else "__unnamed__"


def _slug_dir_name(name: str) -> str:
    """把原始截图文件夹名清洗成可安全用于路径的片段（保留可读性）。"""
    slug = re.sub(r"[^\w.-]+", "_", name.strip(), flags=re.UNICODE).strip("_.")
    return slug or "session"


def _load_used_combinations(app_name: str) -> set[str]:
    data = _load_json(_USED_COMB_FILE, {})
    return set(data.get(_combo_bucket(app_name), []))


def _save_used_combinations(app_name: str, combos: list[str]) -> None:
    data = _load_json(_USED_COMB_FILE, {})
    bucket = _combo_bucket(app_name)
    existing = set(data.get(bucket, []))
    existing.update(combos)
    data[bucket] = sorted(existing)
    _save_json(_USED_COMB_FILE, data)


# ── 维度分配 ─────────────────────────────────────────────────────────────────

def _assign_dimensions(
    app_name: str,
    layouts: list[dict],
    visual_vars: dict,
    count: int,
) -> list[dict]:
    """
    为本批次的 count 张上架图分配维度组合。

    统一视觉风格（同一套图全部一致）：
      - layout（截图摆放位置）
      - background（背景）
      - light（光效）
      - slogan_style（slogan 字体/设计风格）
    逐张变化：
      - decoration（装饰细节）
      - slogan 文案（由 _generate_slogans 提供）

    去重 combo_key = layout|bg|light|deco，同一套图 N 张 deco 各不相同。
    """
    if not layouts:
        raise RuntimeError("layouts.json 为空")

    used = _load_used_combinations(app_name)
    bgs = visual_vars["backgrounds"]
    lights = visual_vars["lights"]
    decos = visual_vars["decorations"]
    slogan_styles = visual_vars.get("slogan_styles", [])

    # 统一风格：批次内固定 layout + background + light + slogan_style
    unified_layout = random.choice(layouts)
    unified_bg = random.choice(bgs)
    unified_light = random.choice(lights)
    unified_slogan_style = random.choice(slogan_styles) if slogan_styles else None
    style_id = unified_slogan_style["id"] if unified_slogan_style else "-"
    print(f"   🎨 统一视觉风格: layout={unified_layout['id']}, background={unified_bg['id']}, light={unified_light['id']}, slogan_style={style_id}")

    assignments: list[dict] = []

    for _ in range(count):
        for _ in range(50):
            deco = random.choice(decos)
            key = _combo_key(unified_layout["id"], unified_bg["id"], unified_light["id"], deco["id"])
            if key not in used:
                used.add(key)
                assignments.append({
                    "layout": unified_layout, "background": unified_bg, "light": unified_light, "decoration": deco,
                    "slogan_style": unified_slogan_style,
                    "combo_key": key, "is_fresh": True,
                })
                break
        else:
            deco = random.choice(decos)
            key = _combo_key(unified_layout["id"], unified_bg["id"], unified_light["id"], deco["id"])
            print(f"   ⚠️  decoration 候选似已枯竭，复用旧组合 {key}")
            assignments.append({
                "layout": unified_layout, "background": unified_bg, "light": unified_light, "decoration": deco,
                "slogan_style": unified_slogan_style,
                "combo_key": key, "is_fresh": False,
            })

    return assignments


def _assign_feature_dimensions(visual_vars: dict, feature_layouts: list[dict]) -> dict:
    if not feature_layouts:
        raise RuntimeError("feature_layouts.json 为空")
    layout = random.choice(feature_layouts)
    bg = random.choice(visual_vars["backgrounds"])
    light = random.choice(visual_vars["lights"])
    return {"layout": layout, "background": bg, "light": light}


# ── 截图 / 图标加载 ──────────────────────────────────────────────────────────

def _detect_mime(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in (".jpg", ".jpeg"):
        return "image/jpeg"
    if ext == ".webp":
        return "image/webp"
    return "image/png"


def _collect_screenshots(screenshots_dir: Path) -> list[Path]:
    if not screenshots_dir.exists() or not screenshots_dir.is_dir():
        raise RuntimeError(f"截图目录不存在: {screenshots_dir}")
    files = sorted(
        p for p in screenshots_dir.iterdir()
        if p.is_file() and p.suffix.lower() in _SUPPORTED_IMAGE_EXTS
    )
    if len(files) < _MIN_SCREENSHOTS:
        raise RuntimeError(
            f"截图目录 {screenshots_dir} 中没有可用图片，至少需要 {_MIN_SCREENSHOTS} 张"
        )
    return files


def _load_image_input(path: Path) -> ImageInput:
    return ImageInput(image_bytes=path.read_bytes(), media_type=_detect_mime(path))


def _load_device_ref() -> ImageInput:
    """加载统一机模参考图（device_reference.png）。缺失时报错——它是机型一致性的唯一来源。"""
    if not _DEVICE_REF_FILE.exists():
        raise RuntimeError(
            f"机模参考图缺失: {_DEVICE_REF_FILE}。它用于锁定所有上架图/商店图的机型外观，必须存在。"
        )
    return _load_image_input(_DEVICE_REF_FILE)


def _resize_image_bytes(image_bytes: bytes, target_size: str) -> bytes:
    """缩放图片到目标尺寸，返回 PNG 格式字节流。"""
    from io import BytesIO
    from PIL import Image

    w, h = map(int, target_size.split("x"))
    img = Image.open(BytesIO(image_bytes))
    if img.size != (w, h):
        img = img.resize((w, h), Image.Resampling.LANCZOS)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _resize_image(image_bytes: bytes, target_size: str) -> bytes:
    """_resize_image_bytes 的别名（向后兼容）。"""
    return _resize_image_bytes(image_bytes, target_size)


def _align_size_to_16(size: str) -> str:
    """将尺寸对齐到 16 的倍数（API 要求）。"""
    w, h = map(int, size.split("x"))
    w = ((w + 15) // 16) * 16
    h = ((h + 15) // 16) * 16
    return f"{w}x{h}"


def _resize_image(image_bytes: bytes, target_size: str) -> bytes:
    """_resize_image_bytes 的别名，向后兼容。"""
    return _resize_image_bytes(image_bytes, target_size)


def _align_size_to_16(size: str) -> str:
    """将尺寸对齐到 16 的倍数（API 要求）。"""
    w, h = map(int, size.split("x"))
    w = ((w + 15) // 16) * 16
    h = ((h + 15) // 16) * 16
    return f"{w}x{h}"


# ── Slogan 生成 ──────────────────────────────────────────────────────────────

def _generate_slogans(app_name: str, style_summary: str, count: int) -> tuple[list[str], str]:
    """一次 LLM 调用生成 count 条不同但风格统一的 slogan + 1 条 feature headline。失败降级。"""
    app_line = f"App name: {app_name}\n" if app_name else "App name: (not provided — keep slogans brand-agnostic)\n"
    prompt = (
        f"You are a senior creative copywriter for a social mobile app.\n\n"
        f"{app_line}"
        f"Visual style of the app: {style_summary or '(unknown — assume modern, friendly, social)'}\n\n"
        f"Write copy for Google Play store assets:\n"
        f"  - {count} short slogans, each 3-6 words, English. Each slogan MUST highlight a DIFFERENT "
        f"functional scenario or use case (e.g., discovering content, starting conversations, "
        f"building identity, finding community, sharing moments, making connections). "
        f"Make each slogan distinct in meaning and angle — they will appear on separate screenshots "
        f"showcasing different app features, with consistent visual style.\n"
        f"  - 1 main headline for the Feature Graphic banner, 4-7 words, punchy, English.\n\n"
        f"Return STRICT JSON only, no prose, no code fences:\n"
        f"{{\n"
        f"  \"slogans\": [\"...\", \"...\", \"...\", \"...\"],\n"
        f"  \"headline\": \"...\"\n"
        f"}}"
    )
    raw = _call_llm_text(prompt, max_tokens=2000)
    if raw:
        try:
            cleaned = _strip_code_fence(raw)
            data = json.loads(cleaned)
            slogans = data.get("slogans", [])
            headline = data.get("headline", "").strip()
            if isinstance(slogans, list) and len(slogans) >= count and headline:
                return [s.strip() for s in slogans[:count]], headline
        except Exception as e:
            print(f"   ⚠️  解析 slogan JSON 失败 ({e})，降级使用静态文案")
    fallback = random.sample(_STATIC_SLOGANS, k=min(count, len(_STATIC_SLOGANS)))
    while len(fallback) < count:
        fallback.append(random.choice(_STATIC_SLOGANS))
    return fallback, _STATIC_FEATURE_HEADLINE


def _strip_code_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


# ── Prompt 构建 ─────────────────────────────────────────────────────────────

def _build_listing_base(
    *,
    app_name: str,
    style_summary: str,
    bg: dict,
    light: dict,
    feedback_library: dict,
) -> str:
    """一次 LLM 调用，生成整批上架图共享的视觉基底。失败降级到静态基底。"""
    app_subject = f"a social mobile app called \"{app_name}\"" if app_name else "a social mobile app"
    style_block = f"In-app visual style (analyzed): {style_summary.strip()}\n" if style_summary else ""
    no_brand_note = " Do NOT render any app name or brand text on the canvas." if not app_name else ""

    llm_prompt = (
        f"You are writing a shared visual base paragraph for a batch of mobile app store "
        f"marketing screenshots (portrait, 1242x2208) for {app_subject}.\n\n"
        f"CRITICAL: These are MARKETING IMAGES — a phone device mockup on a designed background. "
        f"NOT screenshots of an app-store page itself. Never render store UI, install buttons, "
        f"ratings, or app listing page chrome.\n\n"
        f"{style_block}"
        f"SHARED VISUAL VARIABLES (same across all images in this batch):\n"
        f"- Background: {bg['desc']}\n"
        f"- Lighting: {light['desc']}\n\n"
        f"DEVICE (FIXED — match the blank device-frame reference image exactly): "
        f"A photorealistic smartphone in portrait matching the provided device-frame reference — "
        f"thin matte black bezel, subtle metallic side highlights. "
        f"The reference screenshot fills 100% of the screen, no cropping.\n\n"
        f"TYPOGRAPHY: clean modern geometric sans-serif (SF Pro / Inter / Manrope style), "
        f"high contrast against background, never overlapping the device frame.\n\n"
        f"{_NO_GOOGLE_CLAUSE}\n\n"
        f"Write a base paragraph (80-120 words) describing ONLY the shared visual foundation: "
        f"background, lighting, device rendering (refer to it as 'the device matching the reference frame'), and typography style. "
        f"Do NOT include any slogan, layout composition, or decoration — those vary per image. "
        f"End the paragraph naturally so layout/slogan instructions can be appended after it.{no_brand_note}\n\n"
        f"Output ONLY the base paragraph, no commentary, no headers, no quotes."
    )

    generated = _call_llm_text(llm_prompt, max_tokens=2000)
    if generated and len(generated) > 100:
        return _strip_code_fence(generated)
    return _static_listing_base(app_name, style_summary, bg, light)


def _static_listing_base(app_name: str, style_summary: str, bg: dict, light: dict) -> str:
    style_line = f"Match the visual mood: {style_summary}. " if style_summary else ""
    subject = f"the social app \"{app_name}\"" if app_name else "a social app"
    no_brand_line = " Do NOT render any app name or brand text on the canvas." if not app_name else ""
    return (
        f"A marketing image for {subject}'s app store listing — "
        f"a promotional asset featuring a device mockup on a designed background, "
        f"NOT a screenshot of any store page. "
        f"Background: {bg['desc']} "
        f"Lighting: {light['desc']} "
        f"Render a photorealistic phone device frame in portrait, matching the blank reference "
        f"device frame's shape, bezel and proportions, with the reference screenshot filling 100% "
        f"of the screen, no cropping. "
        f"Typography: clean modern geometric sans-serif, high contrast. "
        f"{style_line}"
        f"No watermarks, no lorem ipsum, photoreal device frame only. "
        f"{_DEVICE_REF_CLAUSE} {_NO_GOOGLE_CLAUSE}{no_brand_line}"
    )


def _compose_listing_prompt(base: str, assignment: dict, slogan: str, app_name: str, chat_enhancement: str | None = None) -> str:
    """将共享基底与单张图的 layout + decoration + slogan 拼装成完整 prompt。无 LLM 调用。"""
    layout = assignment["layout"]
    deco = assignment["decoration"]
    slogan_style = assignment.get("slogan_style")
    no_brand = " Do NOT render any app name or brand text on the canvas." if not app_name else ""

    # 如果需要聊天增强，添加增强指令
    chat_hint = ""
    if chat_enhancement:
        chat_hint = f"\n\nSCREENSHOT ENHANCEMENT: {chat_enhancement}"

    # slogan 的排版/设计风格：有分配则用，否则退回到默认描述
    slogan_design = slogan_style["desc"] if slogan_style else "bold clean modern sans-serif, high contrast against background"

    return (
        f"{base}\n\n"
        f"CRITICAL: This image is part of a batch with consistent visual identity — "
        f"use the EXACT background style, lighting, color palette, device rendering style, "
        f"and typography family specified in the base description above. Only the layout composition, "
        f"decoration, and slogan text should vary.\n\n"
        f"{_DEVICE_REF_CLAUSE}\n\n"
        f"{_NO_GOOGLE_CLAUSE}\n\n"
        f"LAYOUT — {layout['name']} ({layout['id']}): {layout['rules']}\n\n"
        f"DECORATION: {deco['desc']}\n\n"
        f"SLOGAN: render \"{slogan}\" with this typographic treatment — {slogan_design}. "
        f"Keep it highly legible and never overlapping the device frame.{no_brand}{chat_hint}"
    )


def _compose_batch_listing_prompt(
    base: str,
    assignments: list[dict],
    slogans: list[str],
    app_name: str,
) -> str:
    """构建批量生成 prompt：统一 base + N 种不同的 layout/slogan 组合。"""
    no_brand = " Do NOT render any app name or brand text on the canvas." if not app_name else ""

    # 统一基底
    prompt_parts = [
        base,
        "\n\n",
        "IMPORTANT: You will receive multiple reference screenshots. Generate one marketing image for EACH screenshot, "
        "applying the corresponding layout and slogan below. Maintain consistent visual style (background, lighting, typography) "
        "across all images, but vary the layout composition and slogan text.\n\n",
    ]

    # 为每张图添加布局和 slogan 说明
    for i, (assignment, slogan) in enumerate(zip(assignments, slogans), 1):
        layout = assignment["layout"]
        deco = assignment["decoration"]
        slogan_style = assignment.get("slogan_style")
        style_desc = slogan_style["desc"] if slogan_style else "bold clean modern sans-serif, high contrast against background"
        prompt_parts.append(
            f"IMAGE {i}:\n"
            f"- Reference screenshot: screenshot_{i}\n"
            f"- Layout: {layout['name']} ({layout['id']})\n"
            f"  {layout['rules']}\n"
            f"- Decoration: {deco['desc']}\n"
            f"- Slogan: \"{slogan}\" (render with: {style_desc}; never overlapping device)\n\n"
        )

    prompt_parts.append(
        f"ALL IMAGES: Use the same background style, lighting, device rendering, and typography style. "
        f"Only vary the layout composition, decoration, and slogan text as specified above.{no_brand}\n\n"
        f"{_DEVICE_REF_CLAUSE}\n\n"
        f"{_NO_GOOGLE_CLAUSE}"
    )

    return "".join(prompt_parts)


def _build_feature_prompt(
    *,
    assignment: dict,
    app_name: str,
    headline: str,
    style_summary: str,
    has_icon: bool,
    feedback_library: dict,
) -> str:
    layout = assignment["layout"]
    bg = assignment["background"]
    light = assignment["light"]

    feedback_hint = ""
    same_layout = feedback_library.get(layout["id"], [])
    if same_layout:
        samples = random.sample(same_layout, min(2, len(same_layout)))
        snippets = "\n".join(f"- {e['prompt'][:400]}" for e in samples)
        feedback_hint = (
            f"\n\nApproved examples for feature layout '{layout['id']}' "
            f"(study structure — do NOT copy):\n{snippets}"
        )

    distilled = (layout.get("distilled_hint") or "").strip()
    distilled_hint = f"\n\nDistilled insights: {distilled}" if distilled else ""

    style_block = f"App visual style (analyzed): {style_summary.strip()}\n" if style_summary else ""
    if has_icon:
        icon_block = (
            "Use the FIRST reference image as the app icon — render it faithfully as a circular badge.\n"
            "Use the IN-BETWEEN reference images (every image except the first and the last) as the "
            "in-device screenshots.\n"
            "The LAST reference image is a blank device frame (empty white screen) — it is NOT a "
            "screenshot; use it ONLY to define the phone shape, never render its blank screen as content."
        )
        icon_override = ""
    else:
        icon_block = (
            "Use ALL reference images EXCEPT the last one as in-device screenshots.\n"
            "The LAST reference image is a blank device frame (empty white screen) — it is NOT a "
            "screenshot; use it ONLY to define the phone shape, never render its blank screen as content."
        )
        icon_override = (
            "OVERRIDE: do NOT render any app icon at all. Ignore any 'app icon' or 'circular badge' "
            "instruction in the LAYOUT rules above — that element must be omitted entirely. "
            "Rebalance the composition so the brand area is replaced by clean negative space "
            "(or expanded device area), and the headline carries the brand presence on its own.\n\n"
        )
    app_subject = f"a social mobile app called \"{app_name}\"" if app_name else "a social mobile app"
    if app_name and has_icon:
        brand_block = (
            f"BRAND BLOCK: render the app name \"{app_name}\" prominently next to the app icon "
            f"in a clean modern geometric sans-serif."
        )
    elif app_name and not has_icon:
        brand_block = (
            f"BRAND BLOCK: render only the app name \"{app_name}\" as the brand mark "
            f"in a clean modern geometric sans-serif (no icon, no badge)."
        )
    elif not app_name and has_icon:
        brand_block = (
            "BRAND BLOCK: do NOT render any app name text. The brand block contains only the app icon "
            "(no name lockup). The headline below carries the message."
        )
    else:
        brand_block = (
            "BRAND BLOCK: omit the entire brand block (no icon, no app name). "
            "Only the headline and the device(s) appear on the canvas."
        )

    llm_prompt = (
        f"You are designing a mobile app store Feature Graphic banner (horizontal, 1024x500) "
        f"for {app_subject}.\n\n"
        f"{style_block}"
        f"HEADLINE to render: \"{headline}\"\n\n"
        f"LAYOUT — {layout['name']} ({layout['id']}):\n{layout['rules']}\n\n"
        f"{icon_override}"
        f"VISUAL VARIABLES:\n"
        f"- Background: {bg['desc']}\n"
        f"- Light: {light['desc']}\n\n"
        f"DEVICE (FIXED — match the blank device-frame reference image exactly): "
        f"photorealistic phone frame(s) matching the provided device-frame reference, "
        f"thin matte black bezel, subtle metallic side highlights.\n\n"
        f"REFERENCE IMAGES:\n{icon_block}\n\n"
        f"{brand_block}\n\n"
        f"TYPOGRAPHY: clean modern geometric sans-serif, premium feel.\n\n"
        f"{_NO_GOOGLE_CLAUSE}\n\n"
        f"AVOID: lorem ipsum, watermarks, cropped icon, cartoon device, "
        f"text overlapping the device(s), any platform logos or store-listing elements.\n"
        f"{feedback_hint}{distilled_hint}\n\n"
        f"Output ONLY the final image prompt as a single English paragraph, "
        f"around 130-180 words. No commentary, no headers, no quotes."
    )

    generated = _call_llm_text(llm_prompt, max_tokens=2000)
    if generated and len(generated) > 80:
        return _strip_code_fence(generated)
    return _static_feature_prompt(layout, bg, light, app_name, headline, style_summary, has_icon)


def _static_feature_prompt(layout, bg, light, app_name, headline, style_summary, has_icon) -> str:
    style_line = f"Match the app's visual mood: {style_summary}. " if style_summary else ""
    if has_icon:
        icon_line = "Use the first reference image as the app icon, rendered faithfully as a circular badge. "
        no_icon_override = ""
    else:
        icon_line = ""
        no_icon_override = (
            "Do NOT render any app icon — omit the circular badge entirely; "
            "ignore the icon instruction in the layout rules and rebalance the composition with "
            "extra negative space or a larger device area instead. "
        )
    subject = f"the social app \"{app_name}\"" if app_name else "a social app"
    if app_name and has_icon:
        brand_line = (
            f"Render the app name \"{app_name}\" next to the app icon, clean modern geometric sans-serif. "
        )
    elif app_name and not has_icon:
        brand_line = (
            f"Render only the app name \"{app_name}\" as the brand mark in a clean modern geometric sans-serif "
            f"(no icon, no badge). "
        )
    elif not app_name and has_icon:
        brand_line = "Do NOT render any app name text; the brand block contains only the icon. "
    else:
        brand_line = "Omit the entire brand block — no icon, no app name. Only headline and device(s) appear. "
    return (
        f"A mobile app store Feature Graphic (horizontal banner) for {subject}. "
        f"Layout: {layout['rules']} "
        f"{no_icon_override}"
        f"Background: {bg['desc']} "
        f"Lighting: {light['desc']} "
        f"{icon_line}"
        f"{brand_line}"
        f"Render photorealistic phone device frames matching the blank device-frame reference image "
        f"(same bezel, corner radius, proportions — no substitutions), "
        f"with the reference screenshots filling 100% of each device screen, no cropping. "
        f"{style_line}"
        f"Render the headline \"{headline}\" in a clean modern geometric sans-serif. "
        f"Premium, polished, no watermarks, no lorem ipsum, photoreal devices. "
        f"{_DEVICE_REF_CLAUSE} {_NO_GOOGLE_CLAUSE}"
    )


# ── 风格分析 ─────────────────────────────────────────────────────────────────

def _analyze_style(screenshots: list[Path]) -> str:
    try:
        analyzer = StyleAnalyzer(settings)
        images = [_load_image_input(p) for p in screenshots]
        return analyzer.analyze(
            images,
            prompt=(
                "Analyze the visual style of these social-app screenshots collectively. "
                "Describe in concise English (under 120 words): primary color palette, mood, "
                "typography vibe, dominant UI patterns, and overall personality. "
                "Output a single paragraph, no headers."
            ),
        )
    except Exception as e:
        print(f"   ⚠️  风格分析失败（{e}），style_summary 留空")
        return ""


# ── generate ────────────────────────────────────────────────────────────────

def cmd_generate(args: argparse.Namespace) -> None:
    setup_logger()

    screenshots_dir = Path(args.screenshots).expanduser().resolve()
    icon_path = Path(args.app_icon).expanduser().resolve() if args.app_icon else None
    if icon_path and not icon_path.exists():
        print(f"❌ 图标文件不存在: {icon_path}")
        sys.exit(1)

    app_name = (args.app_name or "").strip()

    provider = args.provider or settings.IMAGE_PROVIDER
    screenshots = _collect_screenshots(screenshots_dir)
    # icon 若位于截图目录内（批量模式约定 icon.png），从截图列表中剔除，避免被当成一张上架图截图
    if icon_path and icon_path.parent == screenshots_dir:
        screenshots = [p for p in screenshots if p != icon_path]
        if not screenshots:
            raise RuntimeError(f"截图目录 {screenshots_dir} 除 icon 外没有可用截图")
    listing_count = len(screenshots)
    print(f"📂 截图目录: {screenshots_dir}（共 {listing_count} 张）")
    for i, p in enumerate(screenshots, 1):
        print(f"   [{i}] {p.name}")
    if icon_path:
        print(f"🔖 APP 图标: {icon_path.name}")
    print(f"🏷️  APP 名称: {app_name or '(未提供)'}")
    print(f"📱 手机机模: {_DEVICE_MODEL}（已固定，整套图统一）")
    print(f"⚙️  供应商   : {provider}")

    layouts = _load_layouts()
    visual_vars = _load_visual_vars()
    feature_layouts = _load_feature_layouts()
    feedback_library = _load_feedback_library(_FEEDBACK_FILE)
    feature_feedback = _load_feedback_library(_FEATURE_FEEDBACK_FILE)

    print("🎨 分析截图视觉风格 ...")
    style_summary = _analyze_style(screenshots)
    if style_summary:
        print(f"   → {style_summary[:120]}{'...' if len(style_summary) > 120 else ''}")

    print(f"✍️  生成 {listing_count} 条不同场景的 slogan + 1 条 headline ...")
    slogans, headline = _generate_slogans(app_name, style_summary, count=listing_count)
    print(f"   生成的 slogans:")
    for i, slogan in enumerate(slogans, 1):
        print(f"      [{i}] {slogan}")
    print(f"   headline: {headline}")

    assignments = _assign_dimensions(app_name, layouts, visual_vars, count=listing_count)
    feature_assignment = _assign_feature_dimensions(visual_vars, feature_layouts)

    # 一次 LLM 调用生成整批上架图共享的视觉基底
    unified_bg = assignments[0]["background"]
    unified_light = assignments[0]["light"]
    print(f"✍️  生成上架图视觉基底（共享背景={unified_bg['id']}, 光效={unified_light['id']}）...")
    listing_base = _build_listing_base(
        app_name=app_name,
        style_summary=style_summary,
        bg=unified_bg,
        light=unified_light,
        feedback_library=feedback_library,
    )
    print(f"   → {listing_base[:100]}...")

    # session_id 保留原始截图文件夹名（前缀），追加时间戳保证唯一 + 可排序
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    session_id = f"{_slug_dir_name(screenshots_dir.name)}_{timestamp}"
    session_dir = _SESSIONS_DIR / session_id
    input_dir = session_dir / "input"
    input_dir.mkdir(parents=True, exist_ok=True)

    saved_screenshots: list[str] = []
    for i, p in enumerate(screenshots, 1):
        target = input_dir / f"screenshot_{i}{p.suffix.lower()}"
        shutil.copy2(p, target)
        saved_screenshots.append(target.name)

    saved_icon = ""
    if icon_path:
        target = input_dir / f"icon{icon_path.suffix.lower()}"
        shutil.copy2(icon_path, target)
        saved_icon = target.name

    session_meta: dict[str, Any] = {
        "session_id": session_id,
        "created_at": datetime.now().isoformat(),
        "app_name": app_name,
        "app_icon_file": saved_icon,
        "provider": provider,
        "device_model": _DEVICE_MODEL,
        "style_summary": style_summary,
        "headline": headline,
        "listing_base_prompt": listing_base,
        "listings": [],
        "feature_graphic": {
            "id": "feature_001",
            "file": "",
            "feature_layout_id": feature_assignment["layout"]["id"],
            "background_id": feature_assignment["background"]["id"],
            "light_id": feature_assignment["light"]["id"],
            "headline": headline,
            "prompt": "",
            "approved": False,
            "note": "",
        },
    }
    session_meta_file = session_dir / "session.json"
    _save_json(session_meta_file, session_meta)

    gen = ImageGenerator()

    print(f"\n🚀 并发生成 {listing_count} 张上架图（每张独立调用，统一视觉风格）...")

    # 为每张图预览 decoration 和 slogan（layout/slogan_style 已统一）
    for i, (assignment, slogan) in enumerate(zip(assignments, slogans), 1):
        print(f"   [{i}] deco={assignment['decoration']['id']}, slogan=\"{slogan[:40]}\"")

    t0 = time.time()

    # 定义单张图生成任务
    def _generate_single_listing(idx: int, assignment: dict, slogan: str, screenshot_file: str) -> tuple[int, bytes, str]:
        """生成单张上架图，返回 (索引, 图片字节, prompt)。失败抛异常。"""
        screenshot_path = input_dir / screenshot_file
        screenshot_bytes = screenshot_path.read_bytes()
        reference_image = ImageInput(
            image_bytes=screenshot_bytes,
            media_type=_detect_mime(screenshot_path),
        )

        # 检测是否为稀疏聊天界面，需要轻度增强
        chat_enhancement: str | None = None
        if _detect_sparse_chat(screenshot_bytes):
            print(f"   🔍 [{idx}] 检测到稀疏聊天界面，将轻度增强")
            chat_enhancement = (
                "The reference screenshot shows a chat/messaging interface with very few messages. "
                "When rendering this screenshot on the device screen, subtly add 2-3 additional "
                "realistic chat bubbles in a natural conversational style to make the screen feel "
                "more lively and populated. The added messages should feel like a real social "
                "conversation between friends — e.g. making plans ('want to grab dinner tonight?'), "
                "sharing updates ('just got back from the trip, it was amazing!'), reacting to "
                "something ('haha no way, send me the photo'), or casual banter. Avoid generic "
                "greetings like 'hi' or 'hello' — make it mid-conversation and engaging. "
                "Maintain the exact same UI style, bubble colors, fonts, and layout as the "
                "existing messages."
            )

        prompt = _compose_listing_prompt(listing_base, assignment, slogan, app_name, chat_enhancement=chat_enhancement)
        result = gen.generate(
            prompt,
            size=_LISTING_SIZE_ALIGNED,
            n=1,
            provider=provider,
            reference_images=[reference_image, _load_device_ref()],
        )
        return (idx, result.image_bytes, prompt)

    # 并发生成（ThreadPoolExecutor）
    listing_results: list[tuple[int, bytes, str]] = []
    failed_indices: list[int] = []

    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = {
            executor.submit(
                _generate_single_listing,
                idx,
                assignments[idx - 1],
                slogans[idx - 1],
                saved_screenshots[idx - 1],
            ): idx
            for idx in range(1, listing_count + 1)
        }
        for future in as_completed(futures):
            idx = futures[future]
            try:
                result = future.result()
                listing_results.append(result)
                print(f"   ✅ [{result[0]}/{listing_count}] 生成完成")
            except Exception as e:
                failed_indices.append(idx)
                print(f"   ❌ [{idx}/{listing_count}] 生成失败: {e}")

    if failed_indices:
        print(f"❌ {len(failed_indices)} 张图生成失败，索引: {failed_indices}")
        print("提示：可以稍后使用 regenerate 命令重新生成")

    elapsed = time.time() - t0
    print(f"✅ 并发生成完成，成功 {len(listing_results)}/{listing_count} 张，耗时 {elapsed:.1f}s")

    # 按索引排序，保存图片和元数据
    listing_results.sort(key=lambda x: x[0])
    listing_files: list[Path] = []

    for idx, raw_bytes, prompt in listing_results:
        out_file = session_dir / f"listing_{idx:03d}.png"
        final_bytes = _resize_image_bytes(raw_bytes, _LISTING_TARGET_SIZE)
        out_file.write_bytes(final_bytes)
        listing_files.append(out_file)
        print(f"   💾 [{idx}/{listing_count}] → {out_file.name}")

        assignment = assignments[idx - 1]
        slogan = slogans[idx - 1]
        screenshot_file = saved_screenshots[idx - 1]

        session_meta["listings"].append({
            "id": f"listing_{idx:03d}",
            "file": out_file.name,
            "screenshot_file": screenshot_file,
            "layout_id": assignment["layout"]["id"],
            "background_id": assignment["background"]["id"],
            "light_id": assignment["light"]["id"],
            "decoration_id": assignment["decoration"]["id"],
            "slogan_style_id": assignment["slogan_style"]["id"] if assignment.get("slogan_style") else "",
            "combo_key": assignment["combo_key"],
            "slogan": slogan,
            "prompt": prompt,  # 保存单张图的完整 prompt
            "approved": False,
            "note": "",
        })

    _save_json(session_meta_file, session_meta)

    print(f"\n🖼️  生成商店图 (Feature Graphic, {_FEATURE_SIZE}) ...")
    feature_refs: list[ImageInput] = []
    if saved_icon:
        feature_refs.append(_load_image_input(input_dir / saved_icon))
    for fname in saved_screenshots:
        feature_refs.append(_load_image_input(input_dir / fname))
    # 机模参考图固定放在末尾（prompt 中以 "LAST reference image" 指代，用于锁定机型外观）
    feature_refs.append(_load_device_ref())

    feature_prompt = _build_feature_prompt(
        assignment=feature_assignment,
        app_name=app_name,
        headline=headline,
        style_summary=style_summary,
        has_icon=bool(saved_icon),
        feedback_library=feature_feedback,
    )
    t0 = time.time()
    try:
        # 使用对齐后的尺寸生成
        gen_size = _align_size_to_16(_FEATURE_SIZE)
        result = gen.generate(
            feature_prompt,
            size=gen_size,
            n=1,
            provider=provider,
            reference_images=feature_refs,
        )
        feature_file = session_dir / "feature_graphic.png"
        # 缩放到目标尺寸再保存
        final_bytes = _resize_image_bytes(result.image_bytes, _FEATURE_SIZE)
        feature_file.write_bytes(final_bytes)
        print(f"   ✅ {time.time()-t0:.1f}s → {feature_file.name} (缩放: {gen_size} → {_FEATURE_SIZE})")
        session_meta["feature_graphic"]["file"] = feature_file.name
        session_meta["feature_graphic"]["prompt"] = feature_prompt
        _save_json(session_meta_file, session_meta)
    except Exception as e:
        print(f"   ❌ {time.time()-t0:.1f}s 商店图生成失败: {e}")

    fresh_combos = [a["combo_key"] for a in assignments if a.get("is_fresh")]
    if fresh_combos:
        _save_used_combinations(app_name, fresh_combos)

    print(f"\n✅ 完成！session: {session_id}")
    print(f"   目录: {session_dir}")
    print(f"\n下一步：")
    print(f"  python store_listing_workflow.py approve --session {session_id} --listing-ids 1,2 --feature-approved")


# ── batch ──────────────────────────────────────────────────────────────────

def cmd_batch(args: argparse.Namespace) -> None:
    """批量生成：遍历 --root 下每个子目录，目录名作为 app_name，逐个跑 generate。"""
    setup_logger()

    root_dir = Path(args.root).expanduser().resolve()
    if not root_dir.exists() or not root_dir.is_dir():
        print(f"❌ 根目录不存在: {root_dir}")
        sys.exit(1)

    provider = args.provider or settings.IMAGE_PROVIDER

    # 收集子目录（排除隐藏目录）
    app_dirs = sorted(
        d for d in root_dir.iterdir()
        if d.is_dir() and not d.name.startswith(".")
    )
    if not app_dirs:
        print(f"❌ {root_dir} 下没有子目录")
        sys.exit(1)

    print(f"📦 批量模式：共发现 {len(app_dirs)} 个 App 目录")
    print(f"   App 名：{'不渲染品牌名（--no-app-name）' if args.no_app_name else '使用目录名'}")
    for i, d in enumerate(app_dirs, 1):
        print(f"   [{i}] {d.name}")
    print()

    succeeded: list[str] = []
    failed: list[tuple[str, str]] = []

    no_app_name = getattr(args, "no_app_name", False)

    for i, app_dir in enumerate(app_dirs, 1):
        app_name = app_dir.name  # 仅用于日志/汇总追踪
        print(f"\n{'='*60}")
        print(f"[{i}/{len(app_dirs)}] 🚀 {app_name}")
        print(f"{'='*60}")

        # 检测 icon.png
        icon_path: str | None = None
        for candidate in ("icon.png", "icon.jpg", "icon.jpeg", "icon.webp"):
            p = app_dir / candidate
            if p.exists():
                icon_path = str(p)
                break

        # 构造 generate 的参数；--no-app-name 时不把目录名传作品牌名
        gen_args = argparse.Namespace(
            screenshots=str(app_dir),
            app_name=None if no_app_name else app_name,
            app_icon=icon_path,
            provider=provider,
        )

        try:
            cmd_generate(gen_args)
            succeeded.append(app_name)
        except SystemExit:
            print(f"   ❌ {app_name} 生成失败（参数错误或截图不足）")
            failed.append((app_name, "参数错误或截图不足"))
        except Exception as e:
            print(f"   ❌ {app_name} 生成失败: {e}")
            failed.append((app_name, str(e)))

    # 汇总
    print(f"\n{'='*60}")
    print(f"📊 批量生成完成")
    print(f"{'='*60}")
    print(f"   ✅ 成功: {len(succeeded)}/{len(app_dirs)}")
    if succeeded:
        for name in succeeded:
            print(f"      • {name}")
    if failed:
        print(f"   ❌ 失败: {len(failed)}/{len(app_dirs)}")
        for name, reason in failed:
            print(f"      • {name} — {reason}")


# ── approve ─────────────────────────────────────────────────────────────────

def cmd_approve(args: argparse.Namespace) -> None:
    setup_logger()
    session_id = args.session
    session_dir = _SESSIONS_DIR / session_id
    meta_file = session_dir / "session.json"
    if not meta_file.exists():
        print(f"❌ session 不存在: {meta_file}")
        sys.exit(1)
    meta = _load_json(meta_file, {})

    listing_ids: set[int] = set()
    if args.listing_ids:
        for tok in args.listing_ids.split(","):
            tok = tok.strip()
            if tok.isdigit():
                listing_ids.add(int(tok))

    approved_listings = []
    for entry in meta.get("listings", []):
        try:
            num = int(entry["id"].split("_")[1])
        except (ValueError, IndexError, KeyError):
            continue
        if num in listing_ids:
            entry["approved"] = True
            approved_listings.append(entry)

    if approved_listings:
        feedback_library = _load_feedback_library(_FEEDBACK_FILE)
        good_prompts = _load_json(_GOOD_LISTING_FILE, [])
        existing_ids = {p["id"] for p in good_prompts}

        for entry in approved_listings:
            layout_id = entry["layout_id"]
            feedback_library.setdefault(layout_id, [])
            feedback_library[layout_id].append({
                "id": f"{session_id}_{entry['id']}",
                "session_id": session_id,
                "app_name": meta.get("app_name", ""),
                "layout_id": layout_id,
                "background_id": entry["background_id"],
                "light_id": entry["light_id"],
                "decoration_id": entry["decoration_id"],
                "slogan": entry["slogan"],
                "prompt": entry["prompt"],
                "approved_at": datetime.now().isoformat(),
            })
            good_id = f"{session_id}_{entry['id']}"
            if good_id not in existing_ids:
                good_prompts.append({
                    "id": good_id,
                    "session_id": session_id,
                    "app_name": meta.get("app_name", ""),
                    "layout_id": layout_id,
                    "prompt": entry["prompt"],
                    "approved_at": datetime.now().isoformat(),
                })
                existing_ids.add(good_id)

        _save_feedback_library(feedback_library, _FEEDBACK_FILE)
        _save_json(_GOOD_LISTING_FILE, good_prompts)
        print(f"✅ 上架图反馈词库更新：+{len(approved_listings)} 条")

        for layout_id in {e["layout_id"] for e in approved_listings}:
            _maybe_distill_layout(layout_id, feedback_library, _LAYOUTS_FILE)

    if args.feature_approved:
        feature = meta.get("feature_graphic", {})
        if feature.get("file") and feature.get("prompt"):
            feature["approved"] = True
            feature_layout_id = feature["feature_layout_id"]
            feature_feedback = _load_feedback_library(_FEATURE_FEEDBACK_FILE)
            feature_feedback.setdefault(feature_layout_id, [])
            feature_feedback[feature_layout_id].append({
                "id": f"{session_id}_{feature['id']}",
                "session_id": session_id,
                "app_name": meta.get("app_name", ""),
                "feature_layout_id": feature_layout_id,
                "headline": feature.get("headline", ""),
                "prompt": feature["prompt"],
                "approved_at": datetime.now().isoformat(),
            })
            good_features = _load_json(_GOOD_FEATURE_FILE, [])
            existing_ids = {p["id"] for p in good_features}
            good_id = f"{session_id}_{feature['id']}"
            if good_id not in existing_ids:
                good_features.append({
                    "id": good_id,
                    "session_id": session_id,
                    "app_name": meta.get("app_name", ""),
                    "feature_layout_id": feature_layout_id,
                    "prompt": feature["prompt"],
                    "approved_at": datetime.now().isoformat(),
                })
            _save_feedback_library(feature_feedback, _FEATURE_FEEDBACK_FILE)
            _save_json(_GOOD_FEATURE_FILE, good_features)
            print(f"✅ 商店图反馈词库更新")

            _maybe_distill_layout(feature_layout_id, feature_feedback, _FEATURE_LAYOUTS_FILE)

    _save_json(meta_file, meta)
    print(f"✅ session.json 已更新")


def _maybe_distill_layout(layout_id: str, feedback_library: dict, layouts_file: Path) -> None:
    """同 layout approved ≥ 阈值时蒸馏 hint，回填到 layouts.json 的 distilled_hint。"""
    entries = feedback_library.get(layout_id, [])
    if len(entries) < _DISTILL_THRESHOLD:
        return
    layouts = _load_json(layouts_file, [])
    layout = next((l for l in layouts if l["id"] == layout_id), None)
    if not layout:
        return
    snippets = "\n".join(f"- {e['prompt'][:300]}" for e in entries[-10:])
    llm_prompt = (
        f"You are a creative director specializing in mobile app store assets.\n"
        f"Below are {len(entries)} approved prompts using the layout '{layout['name']}'. "
        f"Extract 3-5 concise insights about what makes this layout work well "
        f"(typography placement, device emphasis, color treatment, mood). "
        f"Write English, plain sentences, no bullets, under 120 words.\n\n{snippets}"
    )
    hint = _call_llm_text(llm_prompt, max_tokens=2000)
    if hint:
        layout["distilled_hint"] = hint.strip()
        _save_json(layouts_file, layouts)
        print(f"🧪 已为 layout '{layout_id}' 蒸馏 hint（{len(entries)} 条样本）")


# ── regenerate ──────────────────────────────────────────────────────────────

def cmd_regenerate(args: argparse.Namespace) -> None:
    setup_logger()
    session_id = args.session
    target_idx = args.listing_id
    session_dir = _SESSIONS_DIR / session_id
    meta_file = session_dir / "session.json"
    if not meta_file.exists():
        print(f"❌ session 不存在: {meta_file}")
        sys.exit(1)
    meta = _load_json(meta_file, {})

    target_id_str = f"listing_{target_idx:03d}"
    target_entry = next((l for l in meta["listings"] if l["id"] == target_id_str), None)
    if not target_entry:
        print(f"❌ 找不到 {target_id_str}")
        sys.exit(1)

    app_name = meta.get("app_name", "") or ""
    style_summary = meta.get("style_summary", "")
    provider = args.provider or meta.get("provider") or settings.IMAGE_PROVIDER

    layouts = _load_layouts()
    visual_vars = _load_visual_vars()

    # 复用 session 中已生成的共享基底；若旧 session 没有则重建
    listing_base = meta.get("listing_base_prompt") or ""
    if not listing_base:
        feedback_library = _load_feedback_library(_FEEDBACK_FILE)
        bg_id = target_entry.get("background_id", "")
        light_id = target_entry.get("light_id", "")
        bg = next((b for b in visual_vars["backgrounds"] if b["id"] == bg_id), random.choice(visual_vars["backgrounds"]))
        light = next((l for l in visual_vars["lights"] if l["id"] == light_id), random.choice(visual_vars["lights"]))
        listing_base = _build_listing_base(
            app_name=app_name, style_summary=style_summary,
            bg=bg, light=light, feedback_library=feedback_library,
        )
        print("   ℹ️  旧 session 无基底，已重建")

    # 从 session 还原统一 layout/bg/light/slogan_style（同一套图保持一致，只改 decoration）
    first = meta["listings"][0] if meta["listings"] else {}
    layout_id = first.get("layout_id", "")
    bg_id = first.get("background_id", "")
    light_id = first.get("light_id", "")
    style_id = first.get("slogan_style_id", "")
    slogan_styles = visual_vars.get("slogan_styles", [])
    unified_layout = next((l for l in layouts if l["id"] == layout_id), random.choice(layouts))
    unified_bg = next((b for b in visual_vars["backgrounds"] if b["id"] == bg_id), random.choice(visual_vars["backgrounds"]))
    unified_light = next((l for l in visual_vars["lights"] if l["id"] == light_id), random.choice(visual_vars["lights"]))
    unified_slogan_style = next((s for s in slogan_styles if s["id"] == style_id), (random.choice(slogan_styles) if slogan_styles else None))

    used = _load_used_combinations(app_name)
    used.add(target_entry["combo_key"])
    other_keys = {l["combo_key"] for l in meta["listings"] if l["id"] != target_id_str}

    new_assign = None
    for _ in range(50):
        deco = random.choice(visual_vars["decorations"])
        key = _combo_key(unified_layout["id"], unified_bg["id"], unified_light["id"], deco["id"])
        if key not in used and key not in other_keys:
            new_assign = {
                "layout": unified_layout, "background": unified_bg, "light": unified_light, "decoration": deco,
                "slogan_style": unified_slogan_style,
                "combo_key": key, "is_fresh": True,
            }
            break
    if not new_assign:
        print("⚠️  decoration 候选枯竭，强制随机一组")
        deco = random.choice(visual_vars["decorations"])
        new_assign = {
            "layout": unified_layout, "background": unified_bg, "light": unified_light, "decoration": deco,
            "slogan_style": unified_slogan_style,
            "combo_key": _combo_key(unified_layout["id"], unified_bg["id"], unified_light["id"], deco["id"]),
            "is_fresh": False,
        }

    slogan = target_entry["slogan"]
    if args.new_slogan:
        slogans, _ = _generate_slogans(app_name, style_summary, count=1)
        slogan = slogans[0]

    prompt = _compose_listing_prompt(listing_base, new_assign, slogan, app_name)

    screenshot_path = session_dir / "input" / target_entry["screenshot_file"]
    if not screenshot_path.exists():
        print(f"❌ 截图丢失: {screenshot_path}")
        sys.exit(1)
    ref = ImageInput(image_bytes=screenshot_path.read_bytes(), media_type=_detect_mime(screenshot_path))

    gen = ImageGenerator()
    print(f"🔁 重新生成 {target_id_str}: layout={new_assign['layout']['id']}, slogan=\"{slogan[:40]}\"")
    t0 = time.time()
    api_size = _LISTING_SIZE_API
    # 机模参考图放末尾，与 prompt 中"最后一张是空白机框"的指代保持一致
    result = gen.generate(prompt, size=api_size, n=1, provider=provider, reference_images=[ref, _load_device_ref()])
    out_file = session_dir / f"{target_id_str}.png"

    # 缩放到目标尺寸
    final_bytes = _resize_image(result.image_bytes, _LISTING_SIZE)
    out_file.write_bytes(final_bytes)
    print(f"✅ {time.time()-t0:.1f}s → {out_file.name} (API: {api_size} → 最终: {_LISTING_SIZE})")

    target_entry.update({
        "layout_id": new_assign["layout"]["id"],
        "background_id": new_assign["background"]["id"],
        "light_id": new_assign["light"]["id"],
        "decoration_id": new_assign["decoration"]["id"],
        "slogan_style_id": new_assign["slogan_style"]["id"] if new_assign.get("slogan_style") else "",
        "combo_key": new_assign["combo_key"],
        "slogan": slogan,
        "prompt": prompt,
        "approved": False,
    })
    _save_json(meta_file, meta)

    if new_assign.get("is_fresh"):
        _save_used_combinations(app_name, [new_assign["combo_key"]])


# ── repair ───────────────────────────────────────────────────────────────────

def _find_screenshot_for_idx(input_dir: Path, idx: int) -> Path | None:
    """按 listing 编号定位对应截图（generate 里命名为 screenshot_{idx}.<ext>）。"""
    for ext in _SUPPORTED_IMAGE_EXTS:
        p = input_dir / f"screenshot_{idx}{ext}"
        if p.exists():
            return p
    return None


def _count_expected_listings(input_dir: Path) -> int:
    """本套应有的上架图张数 = input/ 下非 icon 的截图数。"""
    if not input_dir.is_dir():
        return 0
    return sum(
        1 for p in input_dir.iterdir()
        if p.is_file() and p.suffix.lower() in _SUPPORTED_IMAGE_EXTS and "icon" not in p.stem.lower()
    )


def _resolve_by_id(items: list[dict], item_id: str, fallback: dict | None) -> dict | None:
    """按 id 从变体列表取对象，取不到时退回 fallback。"""
    hit = next((x for x in items if x.get("id") == item_id), None)
    return hit if hit is not None else fallback


def _plan_listing_repair(
    *,
    session_dir: Path,
    meta: dict,
    idx: int,
    layouts: list[dict],
    visual_vars: dict,
    reserved_keys: set[str],
) -> dict | None:
    """串行预分配单张补图的组合 + slogan（无网络、无竞态）。返回任务描述 dict，或 None（截图缺失时跳过）。

    reserved_keys 会被就地更新，避免同一 session 内并发补的多张撞到同一 combo。
    """
    session_id = meta["session_id"]
    app_name = meta.get("app_name", "") or ""
    style_summary = meta.get("style_summary", "")
    target_id_str = f"listing_{idx:03d}"

    input_dir = session_dir / "input"
    screenshot_path = _find_screenshot_for_idx(input_dir, idx)
    if not screenshot_path:
        print(f"   ⏭️  [{session_id}] {target_id_str}: 找不到对应截图 screenshot_{idx}.*，跳过")
        return None

    # 从本套已有 listing 还原统一 layout/bg/light/slogan_style（保证成套感）
    listings = meta.get("listings", [])
    first = listings[0] if listings else {}
    slogan_styles = visual_vars.get("slogan_styles", [])
    unified_layout = _resolve_by_id(layouts, first.get("layout_id", ""), random.choice(layouts))
    unified_bg = _resolve_by_id(visual_vars["backgrounds"], first.get("background_id", ""), random.choice(visual_vars["backgrounds"]))
    unified_light = _resolve_by_id(visual_vars["lights"], first.get("light_id", ""), random.choice(visual_vars["lights"]))
    unified_slogan_style = (
        _resolve_by_id(slogan_styles, first.get("slogan_style_id", ""), random.choice(slogan_styles))
        if slogan_styles else None
    )

    # 复用共享基底；旧 session 无则临时重建
    listing_base = meta.get("listing_base_prompt") or ""
    if not listing_base:
        feedback_library = _load_feedback_library(_FEEDBACK_FILE)
        listing_base = _build_listing_base(
            app_name=app_name, style_summary=style_summary,
            bg=unified_bg, light=unified_light, feedback_library=feedback_library,
        )

    # 选一个不与本套其它图、已用组合、以及本轮已预留组合重复的 decoration
    used = _load_used_combinations(app_name)
    other_keys = {l.get("combo_key") for l in listings if l["id"] != target_id_str}
    blocked = used | other_keys | reserved_keys
    new_assign = None
    for _ in range(50):
        deco = random.choice(visual_vars["decorations"])
        key = _combo_key(unified_layout["id"], unified_bg["id"], unified_light["id"], deco["id"])
        if key not in blocked:
            new_assign = {
                "layout": unified_layout, "background": unified_bg, "light": unified_light,
                "decoration": deco, "slogan_style": unified_slogan_style,
                "combo_key": key, "is_fresh": True,
            }
            break
    if not new_assign:
        deco = random.choice(visual_vars["decorations"])
        new_assign = {
            "layout": unified_layout, "background": unified_bg, "light": unified_light,
            "decoration": deco, "slogan_style": unified_slogan_style,
            "combo_key": _combo_key(unified_layout["id"], unified_bg["id"], unified_light["id"], deco["id"]),
            "is_fresh": False,
        }
    reserved_keys.add(new_assign["combo_key"])

    # slogan：优先沿用该编号已有条目的文案；缺失则 LLM 现生成一条（失败降级静态）
    existing = next((l for l in listings if l["id"] == target_id_str), None)
    slogan = (existing or {}).get("slogan", "").strip() if existing else ""
    if not slogan:
        slogans, _ = _generate_slogans(app_name, style_summary, count=1)
        slogan = slogans[0]

    return {
        "idx": idx,
        "target_id_str": target_id_str,
        "screenshot_path": screenshot_path,
        "listing_base": listing_base,
        "assign": new_assign,
        "slogan": slogan,
        "note": (existing or {}).get("note", ""),
    }


def _run_listing_repair(
    *,
    session_dir: Path,
    meta: dict,
    task: dict,
    provider: str,
    app_name: str,
    gen: ImageGenerator,
    meta_lock: threading.Lock,
) -> bool:
    """执行一张预分配好的补图任务：生成 → 存图 → 加锁写回 meta。返回是否成功。"""
    session_id = meta["session_id"]
    target_id_str = task["target_id_str"]
    new_assign = task["assign"]
    slogan = task["slogan"]
    screenshot_path = task["screenshot_path"]

    # 稀疏聊天界面轻度增强（与 generate 保持一致）
    screenshot_bytes = screenshot_path.read_bytes()
    chat_enhancement: str | None = None
    if _detect_sparse_chat(screenshot_bytes):
        chat_enhancement = (
            "The reference screenshot shows a chat/messaging interface with very few messages. "
            "When rendering this screenshot on the device screen, subtly add 2-3 additional "
            "realistic chat bubbles in a natural conversational style to make the screen feel "
            "more lively and populated. The added messages should feel like a real social "
            "conversation between friends. Maintain the exact same UI style, bubble colors, "
            "fonts, and layout as the existing messages."
        )

    prompt = _compose_listing_prompt(task["listing_base"], new_assign, slogan, app_name, chat_enhancement=chat_enhancement)
    ref = ImageInput(image_bytes=screenshot_bytes, media_type=_detect_mime(screenshot_path))

    print(f"   🔁 [{session_id}] 补 {target_id_str}: layout={new_assign['layout']['id']}, slogan=\"{slogan[:40]}\"")
    t0 = time.time()
    result = gen.generate(
        prompt, size=_LISTING_SIZE_API, n=1, provider=provider,
        reference_images=[ref, _load_device_ref()],
    )
    out_file = session_dir / f"{target_id_str}.png"
    out_file.write_bytes(_resize_image_bytes(result.image_bytes, _LISTING_TARGET_SIZE))
    print(f"   ✅ [{session_id}] {time.time()-t0:.1f}s → {out_file.name}")

    entry = {
        "id": target_id_str,
        "file": out_file.name,
        "screenshot_file": screenshot_path.name,
        "layout_id": new_assign["layout"]["id"],
        "background_id": new_assign["background"]["id"],
        "light_id": new_assign["light"]["id"],
        "decoration_id": new_assign["decoration"]["id"],
        "slogan_style_id": new_assign["slogan_style"]["id"] if new_assign.get("slogan_style") else "",
        "combo_key": new_assign["combo_key"],
        "slogan": slogan,
        "prompt": prompt,
        "approved": False,
        "note": task["note"],
    }
    # 写回 meta + used_combinations 需串行化（多线程共享同一 meta / 同一文件）
    with meta_lock:
        listings = meta.get("listings", [])
        existing = next((l for l in listings if l["id"] == target_id_str), None)
        if existing:
            existing.update(entry)
        else:
            listings.append(entry)
        listings.sort(key=lambda l: l["id"])
        meta["listings"] = listings
        _save_json(session_dir / "session.json", meta)
        if new_assign.get("is_fresh"):
            _save_used_combinations(app_name, [new_assign["combo_key"]])
    return True


def _repair_feature(
    *,
    session_dir: Path,
    meta: dict,
    provider: str,
    visual_vars: dict,
    feature_layouts: list[dict],
    gen: ImageGenerator,
) -> bool:
    """补生成缺失的商店图（Feature Graphic）。沿用 meta 中记录的 feature 维度。返回是否成功。"""
    session_id = meta["session_id"]
    app_name = meta.get("app_name", "") or ""
    style_summary = meta.get("style_summary", "")
    headline = meta.get("headline", "") or _STATIC_FEATURE_HEADLINE

    input_dir = session_dir / "input"
    saved_icon = meta.get("app_icon_file", "") or ""
    # 参考图：icon?（首）+ 全部截图（中）+ 机模图（末）
    feature_refs: list[ImageInput] = []
    if saved_icon and (input_dir / saved_icon).exists():
        feature_refs.append(_load_image_input(input_dir / saved_icon))
    else:
        saved_icon = ""
    shots = sorted(
        p for p in input_dir.iterdir()
        if p.is_file() and p.suffix.lower() in _SUPPORTED_IMAGE_EXTS and "icon" not in p.stem.lower()
    ) if input_dir.is_dir() else []
    if not shots:
        print(f"   ⏭️  [{session_id}] 商店图: input/ 下无截图，跳过")
        return False
    for p in shots:
        feature_refs.append(_load_image_input(p))
    feature_refs.append(_load_device_ref())

    # 还原 feature 维度（meta 里已存 id）
    fg = meta.get("feature_graphic", {})
    layout = _resolve_by_id(feature_layouts, fg.get("feature_layout_id", ""), random.choice(feature_layouts))
    bg = _resolve_by_id(visual_vars["backgrounds"], fg.get("background_id", ""), random.choice(visual_vars["backgrounds"]))
    light = _resolve_by_id(visual_vars["lights"], fg.get("light_id", ""), random.choice(visual_vars["lights"]))
    assignment = {"layout": layout, "background": bg, "light": light}

    feature_feedback = _load_feedback_library(_FEATURE_FEEDBACK_FILE)
    feature_prompt = _build_feature_prompt(
        assignment=assignment, app_name=app_name, headline=headline,
        style_summary=style_summary, has_icon=bool(saved_icon),
        feedback_library=feature_feedback,
    )

    print(f"   🖼️  [{session_id}] 补商店图: layout={layout['id']}, headline=\"{headline[:40]}\"")
    t0 = time.time()
    gen_size = _align_size_to_16(_FEATURE_SIZE)
    result = gen.generate(feature_prompt, size=gen_size, n=1, provider=provider, reference_images=feature_refs)
    feature_file = session_dir / "feature_graphic.png"
    feature_file.write_bytes(_resize_image_bytes(result.image_bytes, _FEATURE_SIZE))
    print(f"   ✅ [{session_id}] {time.time()-t0:.1f}s → {feature_file.name}")

    fg["file"] = feature_file.name
    fg["prompt"] = feature_prompt
    fg["feature_layout_id"] = layout["id"]
    fg["background_id"] = bg["id"]
    fg["light_id"] = light["id"]
    meta["feature_graphic"] = fg
    _save_json(session_dir / "session.json", meta)
    return True


def cmd_repair(args: argparse.Namespace) -> None:
    """扫描 output 下所有 session，补齐缺失的上架图（小图）与商店图（大图）。"""
    setup_logger()

    if not _SESSIONS_DIR.is_dir():
        print(f"❌ session 根目录不存在: {_SESSIONS_DIR}")
        sys.exit(1)

    # 限定范围：--session 只修一个，否则扫全部
    if args.session:
        session_dirs = [_SESSIONS_DIR / args.session]
        if not session_dirs[0].is_dir():
            print(f"❌ session 不存在: {session_dirs[0]}")
            sys.exit(1)
    else:
        session_dirs = sorted(
            d for d in _SESSIONS_DIR.iterdir()
            if d.is_dir() and (d / "session.json").exists()
        )
    if not session_dirs:
        print("没有可扫描的 session")
        return

    layouts = _load_layouts()
    visual_vars = _load_visual_vars()
    feature_layouts = _load_feature_layouts()

    # 先扫描一遍，汇总缺口
    plan: list[tuple[Path, dict, list[int], bool]] = []  # (session_dir, meta, missing_listing_idxs, need_feature)
    total_missing_listings = 0
    total_missing_features = 0
    for session_dir in session_dirs:
        meta = _load_json(session_dir / "session.json", {})
        if not meta:
            print(f"   ⚠️  {session_dir.name}: session.json 读取失败，跳过")
            continue
        input_dir = session_dir / "input"
        expected = _count_expected_listings(input_dir)
        missing_idxs = [
            idx for idx in range(1, expected + 1)
            if not (session_dir / f"listing_{idx:03d}.png").exists()
        ]
        need_feature = not (session_dir / "feature_graphic.png").exists()
        if missing_idxs or need_feature:
            plan.append((session_dir, meta, missing_idxs, need_feature))
            total_missing_listings += len(missing_idxs)
            total_missing_features += 1 if need_feature else 0

    if not plan:
        print(f"✅ 扫描 {len(session_dirs)} 个 session，全部完整，无需修复")
        return

    print(f"🔍 扫描 {len(session_dirs)} 个 session，发现缺口：")
    for session_dir, meta, missing_idxs, need_feature in plan:
        parts = []
        if missing_idxs:
            parts.append(f"上架图 {missing_idxs}")
        if need_feature:
            parts.append("商店图")
        print(f"   • {session_dir.name}: {'，'.join(parts)}")
    print(f"合计：缺 {total_missing_listings} 张上架图 + {total_missing_features} 张商店图")

    if args.dry_run:
        print("\n（--dry-run，仅扫描不生成）")
        return

    gen = ImageGenerator()
    ok_listings = fail_listings = ok_features = fail_features = 0

    for session_dir, meta, missing_idxs, need_feature in plan:
        provider = args.provider or meta.get("provider") or settings.IMAGE_PROVIDER
        app_name = meta.get("app_name", "") or ""
        # 上架图：先串行预分配组合/slogan（无竞态），再并发生成
        if missing_idxs:
            reserved_keys: set[str] = set()
            tasks = []
            for idx in missing_idxs:
                task = _plan_listing_repair(
                    session_dir=session_dir, meta=meta, idx=idx,
                    layouts=layouts, visual_vars=visual_vars, reserved_keys=reserved_keys,
                )
                if task is None:
                    fail_listings += 1  # 截图缺失，计入失败/跳过
                else:
                    tasks.append(task)
            if tasks:
                meta_lock = threading.Lock()
                with ThreadPoolExecutor(max_workers=min(5, len(tasks))) as executor:
                    futures = {
                        executor.submit(
                            _run_listing_repair,
                            session_dir=session_dir, meta=meta, task=task, provider=provider,
                            app_name=app_name, gen=gen, meta_lock=meta_lock,
                        ): task["idx"]
                        for task in tasks
                    }
                    for future in as_completed(futures):
                        idx = futures[future]
                        try:
                            if future.result():
                                ok_listings += 1
                            else:
                                fail_listings += 1
                        except Exception as e:
                            fail_listings += 1
                            print(f"   ❌ [{session_dir.name}] listing_{idx:03d} 补生成失败: {e}")
        # 商店图串行补
        if need_feature:
            try:
                if _repair_feature(
                    session_dir=session_dir, meta=meta, provider=provider,
                    visual_vars=visual_vars, feature_layouts=feature_layouts, gen=gen,
                ):
                    ok_features += 1
                else:
                    fail_features += 1
            except Exception as e:
                fail_features += 1
                print(f"   ❌ [{session_dir.name}] 商店图补生成失败: {e}")

    print(f"\n✅ 修复完成：上架图 {ok_listings} 成功 / {fail_listings} 失败，"
          f"商店图 {ok_features} 成功 / {fail_features} 失败")
    if fail_listings or fail_features:
        print("提示：失败项可再次运行 repair 重试")


# ── variants ────────────────────────────────────────────────────────────────

_VARIANT_KIND_TO_FILE = {
    "layouts": _LAYOUTS_FILE,
    "feature_layouts": _FEATURE_LAYOUTS_FILE,
}


def cmd_variants(args: argparse.Namespace) -> None:
    sub = args.variants_cmd
    kind = args.kind

    if kind in ("backgrounds", "lights", "decorations"):
        data = _load_visual_vars()
        items = data.get(kind, [])
        if sub == "list":
            _print_variants(kind, items)
        elif sub == "add":
            if any(it["id"] == args.id for it in items):
                print(f"❌ {kind} 中已存在 id={args.id}")
                sys.exit(1)
            items.append({"id": args.id, "desc": args.desc})
            data[kind] = items
            _save_json(_VISUAL_VARS_FILE, data)
            print(f"✅ 已添加 {kind}: {args.id}")
        elif sub == "remove":
            new_items = [it for it in items if it["id"] != args.id]
            if len(new_items) == len(items):
                print(f"❌ 未找到 id={args.id}")
                sys.exit(1)
            data[kind] = new_items
            _save_json(_VISUAL_VARS_FILE, data)
            print(f"🗑️  已删除 {kind}: {args.id}")
        return

    if kind in _VARIANT_KIND_TO_FILE:
        path = _VARIANT_KIND_TO_FILE[kind]
        items = _load_json(path, [])
        if sub == "list":
            _print_variants(kind, items, key="rules")
        elif sub == "add":
            if any(it["id"] == args.id for it in items):
                print(f"❌ {kind} 中已存在 id={args.id}")
                sys.exit(1)
            items.append({
                "id": args.id, "name": args.name or args.id,
                "rules": args.desc, "distilled_hint": "",
            })
            _save_json(path, items)
            print(f"✅ 已添加 {kind}: {args.id}")
        elif sub == "remove":
            new_items = [it for it in items if it["id"] != args.id]
            if len(new_items) == len(items):
                print(f"❌ 未找到 id={args.id}")
                sys.exit(1)
            _save_json(path, new_items)
            print(f"🗑️  已删除 {kind}: {args.id}")
        return

    print(f"❌ 未知 kind: {kind}")
    sys.exit(1)


def _print_variants(kind: str, items: list[dict], key: str = "desc") -> None:
    if not items:
        print(f"（{kind} 为空）")
        return
    print(f"{'#':<4} {'ID':<28} {'NAME':<20} {key.upper()}")
    print("-" * 100)
    for i, it in enumerate(items, 1):
        text = (it.get(key, "") or "")[:60]
        print(f"{i:<4} {it.get('id', ''):<28} {it.get('name', ''):<20} {text}")


# ── 主入口 ──────────────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="store_listing_workflow",
        description="Google Play 上架图批量生成工作流",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_gen = sub.add_parser("generate", help="生成一套上架图 + 商店图")
    p_gen.add_argument("--screenshots", required=True, help="截图目录（≥1 张，按文件名排序，每张对应一张上架图）")
    p_gen.add_argument("--app-name", default=None, help="可选，APP 名称（缺省时不在画面渲染品牌名）")
    p_gen.add_argument("--app-icon", default=None, help="可选，APP 图标路径（缺省时商店图不渲染图标）")
    p_gen.add_argument("--provider", default="openai_images_edits", help="供应商，默认 openai_images_edits（须支持参考图）")
    p_gen.set_defaults(func=cmd_generate)

    p_app = sub.add_parser("approve", help="标记选中图，prompt 写入反馈词库")
    p_app.add_argument("--session", required=True, help="session_id")
    p_app.add_argument("--listing-ids", default="", help="如 1,3,4 标记上架图通过")
    p_app.add_argument("--feature-approved", action="store_true", help="标记商店图通过")
    p_app.set_defaults(func=cmd_approve)

    p_re = sub.add_parser("regenerate", help="重新生成单张上架图（换组合）")
    p_re.add_argument("--session", required=True, help="session_id")
    p_re.add_argument("--listing-id", type=int, required=True, help="上架图编号（1 起，从 session.json 看实际编号）")
    p_re.add_argument("--new-slogan", action="store_true", help="同时换 slogan")
    p_re.add_argument("--provider", default=None)
    p_re.set_defaults(func=cmd_regenerate)

    p_var = sub.add_parser("variants", help="维护变体库")
    p_var.add_argument("variants_cmd", choices=["list", "add", "remove"])
    p_var.add_argument("--kind", required=True,
                       choices=["layouts", "feature_layouts", "backgrounds", "lights", "decorations"])
    p_var.add_argument("--id", default=None)
    p_var.add_argument("--name", default=None)
    p_var.add_argument("--desc", default=None, help="add 时必填，layouts/feature_layouts 走 rules，其它走 desc")
    p_var.set_defaults(func=cmd_variants)

    p_rep = sub.add_parser("repair", help="扫描所有 session，补齐缺失的上架图 + 商店图")
    p_rep.add_argument("--session", default=None, help="可选，只修复指定 session（缺省扫描全部）")
    p_rep.add_argument("--provider", default=None, help="可选，覆盖各 session 记录的供应商")
    p_rep.add_argument("--dry-run", action="store_true", help="只扫描并打印缺口，不生成")
    p_rep.set_defaults(func=cmd_repair)

    p_batch = sub.add_parser("batch", help="批量生成：遍历根目录下每个子目录，目录名=App名")
    p_batch.add_argument("--root", required=True, help="根目录，其下每个子目录是一个 App 的截图文件夹（目录名=App名）")
    p_batch.add_argument("--no-app-name", action="store_true", help="不使用目录名作为 App 名（画面不渲染品牌名）")
    p_batch.add_argument("--provider", default="openai_images_edits", help="供应商，默认 openai_images_edits")
    p_batch.set_defaults(func=cmd_batch)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
