"""
使用 Gemini 2.5 Flash 分析参考图，生成 prompt_library.json 和 styles.json。

用法：
    python scripts/analyze_logos.py                  # 分析 cartoon 主题
    python scripts/analyze_logos.py --theme beauty   # 分析 beauty 主题
    python scripts/analyze_logos.py --theme beauty --build-library  # 分析 + 生成词库

参考图目录规则：
    cartoon → refer/logo1/, refer/logo2/, refer/logo3/
    beauty  → refer/beauty_logo1/, refer/beauty_logo2/, refer/beauty_logo3/
    其他    → refer/{theme}_logo*/（自动发现）

中间产物：refer/{first_dir}/logo_prompts_{theme}.json（断点续传）
最终产物：logo_workflow/{theme}/prompt_library.json
          logo_workflow/{theme}/styles.json（仅 --build-library 时生成，已有则跳过）
"""
from __future__ import annotations

import argparse
import base64
import json
import time
from pathlib import Path
from typing import Any

import httpx

API_KEY = "sk-l2c3wimX8pNvz9HQ8EzAYHW9MdRtrqgHdkNgCVQZUnyhA50c"
API_BASE = "https://www.dmxapi.com"
MODEL = "gemini-2.5-flash"

_ROOT = Path(__file__).parent.parent

SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
MIME_MAP = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}

# ── 主题配置 ──────────────────────────────────────────────────────────────────

_THEME_CONFIG: dict[str, dict] = {
    "cartoon": {
        "refer_prefix": "",
        "analysis_prompt": """You are a professional brand visual designer specializing in cartoon/mascot app logos. Analyze this logo image carefully and provide a detailed analysis. Then generate an AI image generation prompt.

Respond ONLY with valid JSON, no markdown fences, no extra text:
{
  "brand_name": "inferred brand name from the logo",
  "category": "one of: single_character_animal | ghost_blob | dual_character | anthropomorphic_object | gradient_energy",
  "design_style": "primary render style, e.g. soft_3d | flat_vector | clay_render | watercolor | neon_glow | minimal_line",
  "analysis": {
    "graphic_elements": "main graphic type, character features, pose, expression",
    "color_scheme": "primary color with hex, secondary colors, gradient direction, color mood",
    "typography": "font weight, style, letter spacing, or no text",
    "social_feel": "how it conveys personality/emotion/brand character",
    "composition": "icon-to-text ratio, whitespace, visual center of gravity"
  },
  "prompt": "A modern app logo for BrandName, featuring ... (80-120 words describing visual elements, colors, style, composition). Square canvas, no rounded corners, no circular crop. No text. No app name."
}""",
        "categories": [
            "single_character_animal",
            "ghost_blob",
            "dual_character",
            "anthropomorphic_object",
            "gradient_energy",
        ],
        "default_styles": [
            {"id": "soft_3d", "name": "软3D泡泡", "keywords": "soft 3D render style, smooth gradient shading, glossy candy-like highlights, rounded bubbly forms, volumetric lighting, plush toy aesthetic"},
            {"id": "flat_vector", "name": "扁平矢量", "keywords": "flat vector illustration, bold black outlines, solid color fills, minimal shading, geometric shapes, clean graphic design"},
            {"id": "clay_render", "name": "黏土质感", "keywords": "clay render style, plasticine texture, matte surface, chunky proportions, handcrafted feel, warm pastel palette"},
            {"id": "watercolor", "name": "水彩手绘", "keywords": "watercolor illustration, hand-drawn painterly style, soft color bleeds, visible brush texture, organic edges"},
            {"id": "neon_glow", "name": "霓虹发光", "keywords": "neon glow effects, luminous outlines, dark background, vibrant saturated colors, cyberpunk aesthetic"},
            {"id": "minimal_line", "name": "极简线条", "keywords": "minimal line art, clean single-weight outlines, monochrome or duotone, negative space composition"},
        ],
    },
    "beauty": {
        "refer_prefix": "beauty_",
        "analysis_prompt": """You are a professional brand visual designer specializing in beauty/fashion app logos featuring stylized female characters. Analyze this logo image carefully and provide a detailed analysis. Then generate an AI image generation prompt.

Respond ONLY with valid JSON, no markdown fences, no extra text:
{
  "brand_name": "inferred brand name from the logo",
  "category": "one of: illustrated_character | silhouette_minimal",
  "design_style": "primary render style, e.g. realistic_3d | flat_illustration | line_art | watercolor | gradient_glow | geometric",
  "analysis": {
    "graphic_elements": "character features, pose, expression, accessories, hair style",
    "color_scheme": "primary color with hex, secondary colors, gradient direction, color mood",
    "typography": "font weight, style, letter spacing, or no text",
    "social_feel": "how it conveys beauty/elegance/femininity/brand character",
    "composition": "icon-to-text ratio, whitespace, visual center of gravity"
  },
  "prompt": "A modern beauty app logo for BrandName, featuring a stylized female character ... (80-120 words describing visual elements, colors, style, composition). Square canvas, no rounded corners, no circular crop. No text. No app name."
}""",
        "categories": [
            "illustrated_character",
            "silhouette_minimal",
        ],
        "default_styles": [
            {"id": "realistic_3d", "name": "写实3D", "keywords": "realistic 3D render, photorealistic female character, smooth skin texture, volumetric lighting, high-fidelity details"},
            {"id": "flat_illustration", "name": "扁平插画", "keywords": "flat illustration style, bold outlines, solid color fills, stylized female figure, modern graphic design"},
            {"id": "line_art_beauty", "name": "线条美女", "keywords": "elegant line art, minimal strokes, graceful female silhouette, fine detail hair and features, monochrome or duotone"},
            {"id": "watercolor_beauty", "name": "水彩美女", "keywords": "watercolor illustration, soft painterly washes, delicate female portrait, pastel tones, hand-drawn texture"},
            {"id": "gradient_glow", "name": "渐变发光", "keywords": "gradient glow style, luminous skin highlights, vibrant color transitions, glamorous aesthetic, smooth blending"},
            {"id": "geometric_fashion", "name": "几何时尚", "keywords": "geometric shapes, abstract female form, bold color blocks, fashion-forward minimal design, sharp angles"},
        ],
    },
    "fruit": {
        "refer_prefix": "fruit_",
        "analysis_prompt": """You are a professional brand visual designer specializing in fruit-themed app logos. Analyze this logo image carefully and provide a detailed analysis. Then generate an AI image generation prompt.

Respond ONLY with valid JSON, no markdown fences, no extra text:
{
  "brand_name": "inferred brand name from the logo",
  "category": "one of: cartoon_fruit | anthropomorphic_fruit",
  "design_style": "primary render style, e.g. soft_3d | flat_vector | watercolor | neon_glow | minimal_line | clay_render",
  "analysis": {
    "graphic_elements": "fruit type, shape features, texture, accessories or decorative elements",
    "color_scheme": "primary color with hex, secondary colors, gradient direction, color mood",
    "typography": "font weight, style, letter spacing, or no text",
    "social_feel": "how it conveys freshness/vitality/playfulness/brand character",
    "composition": "icon-to-text ratio, whitespace, visual center of gravity"
  },
  "prompt": "A modern app logo for BrandName, featuring a stylized fruit ... (80-120 words describing visual elements, colors, style, composition). Square canvas, no rounded corners, no circular crop. No text. No app name."
}""",
        "categories": [
            "cartoon_fruit",
            "anthropomorphic_fruit",
        ],
        "default_styles": [
            {"id": "soft_3d", "name": "软3D水果", "keywords": "soft 3D render style, smooth gradient shading, glossy candy-like highlights, juicy fruit texture, volumetric lighting, vibrant saturated colors"},
            {"id": "flat_vector", "name": "扁平矢量", "keywords": "flat vector illustration, bold outlines, solid color fills, minimal shading, geometric fruit shapes, clean graphic design"},
            {"id": "watercolor_fruit", "name": "水彩手绘", "keywords": "watercolor illustration, hand-painted fruit, soft color bleeds, visible brush texture, organic edges, fresh pastel tones"},
            {"id": "clay_render", "name": "黏土质感", "keywords": "clay render style, plasticine texture, matte surface, chunky fruit proportions, handcrafted feel, warm cheerful palette"},
            {"id": "neon_glow", "name": "霓虹发光", "keywords": "neon glow effects, luminous fruit outlines, dark background, vibrant saturated colors, futuristic aesthetic"},
            {"id": "minimal_line", "name": "极简线条", "keywords": "minimal line art, clean single-weight outlines, monochrome or duotone, negative space composition, elegant simplicity"},
        ],
    },
    "word": {
        "refer_prefix": "word_",
        "analysis_prompt": """You are a professional brand visual designer specializing in kawaii wordmark/typography-based app logos. Analyze this logo image carefully and provide a detailed analysis. Then generate an AI image generation prompt.

Respond ONLY with valid JSON, no markdown fences, no extra text:
{
  "brand_name": "inferred brand name from the logo",
  "category": "one of: chunky_bubble | puffy_sticker | squishy_soft | balloon_round | jelly_glossy | marker_handdrawn",
  "design_style": "primary render style, e.g. candy_gloss | jelly_soft | sticker_pop | pastel_dream | frosting_sweet | neon_candy",
  "analysis": {
    "graphic_elements": "typography style, letter forms, spacing, rounded edges, decorative elements (hearts/stars/sparkles)",
    "color_scheme": "primary color with hex, secondary colors, gradient direction, candy/pastel mood",
    "typography": "font weight (chunky/bold), rounded style, letter spacing, case (uppercase/lowercase/mixed), bubble/sticker aesthetic",
    "social_feel": "how it conveys brand personality through typography (playful/cute/friendly/kawaii)",
    "composition": "text layout, alignment, visual balance, decorative accents placement"
  },
  "prompt": "A kawaii wordmark logo for BrandName, featuring chunky rounded bubble lettering ... (80-120 words describing letterforms, outline system, colors, decorative elements, background). Square canvas, no rounded corners. Playful typography-focused design."
}""",
        "categories": [
            "chunky_bubble",
            "puffy_sticker",
            "squishy_soft",
            "balloon_round",
            "jelly_glossy",
            "marker_handdrawn",
        ],
        "default_styles": [
            {"id": "candy_gloss", "name": "糖果光泽", "keywords": "candy glossy finish, vibrant gradient fill, sweet pastel colors, sticker sheen, playful highlights"},
            {"id": "jelly_soft", "name": "果冻软塑", "keywords": "soft jelly texture, semi-transparent letterforms, gentle inner shadow, squishy plastic feel, cute rounded"},
            {"id": "sticker_pop", "name": "贴纸鼓包", "keywords": "thick layered outline, subtle drop shadow, peel-off sticker effect, bold colorful, playful pop aesthetic"},
            {"id": "pastel_dream", "name": "马卡龙粉彩", "keywords": "soft pastel candy colors, low saturation dreamy hues, gentle glow, sweet macaroon aesthetic, friendly"},
            {"id": "frosting_sweet", "name": "糖霜甜点", "keywords": "frosting texture, creamy dessert colors, subtle highlights like icing, sweet soft finish, bakery aesthetic"},
            {"id": "neon_candy", "name": "霓虹糖色", "keywords": "vibrant neon candy colors, high saturation playful hues, energetic bright aesthetic, cheerful bold, kawaii pop"},
        ],
    },
}


def _get_theme_config(theme: str) -> dict:
    if theme in _THEME_CONFIG:
        return _THEME_CONFIG[theme]
    # 未知主题：用通用配置，refer 目录前缀为 {theme}_
    return {
        "refer_prefix": f"{theme}_",
        "analysis_prompt": _THEME_CONFIG["cartoon"]["analysis_prompt"],
        "categories": ["style_a", "style_b", "style_c", "style_d", "style_e"],
        "default_styles": [],
    }


def _find_refer_dirs(theme: str) -> list[Path]:
    """自动发现 refer/{prefix}logo*/ 目录，按名称排序。"""
    cfg = _get_theme_config(theme)
    prefix = cfg["refer_prefix"]
    refer_root = _ROOT / "refer"
    dirs = sorted([
        d for d in refer_root.iterdir()
        if d.is_dir() and d.name.startswith(f"{prefix}logo")
    ])
    return dirs


# ── Gemini API ────────────────────────────────────────────────────────────────

def _analyze_image(image_path: Path, analysis_prompt: str) -> dict:
    image_bytes = image_path.read_bytes()
    b64 = base64.b64encode(image_bytes).decode("ascii")
    ext = image_path.suffix.lower()
    mime_type = MIME_MAP.get(ext, "image/png")

    url = f"{API_BASE}/v1beta/models/{MODEL}:generateContent"
    body = {
        "contents": [
            {
                "parts": [
                    {"inline_data": {"mime_type": mime_type, "data": b64}},
                    {"text": analysis_prompt},
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 4096,
            "thinkingConfig": {"thinkingBudget": 0},
        },
    }

    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    params = {"key": API_KEY}

    with httpx.Client(timeout=httpx.Timeout(90.0)) as client:
        resp = client.post(url, headers=headers, params=params, json=body)

    if resp.status_code != 200:
        raise RuntimeError(f"API 错误 (HTTP {resp.status_code}): {resp.text[:500]}")

    data = resp.json()
    text = _extract_text(data)
    if not text:
        raise RuntimeError(f"响应中无文本: {str(data)[:300]}")

    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        start = 1
        end = len(lines) - 1 if lines[-1].strip() == "```" else len(lines)
        text = "\n".join(lines[start:end])

    return json.loads(text)


def _extract_text(data: dict) -> str:
    try:
        parts = data["candidates"][0]["content"]["parts"]
        for part in parts:
            if isinstance(part, dict) and "text" in part:
                t = part["text"]
                if isinstance(t, str) and t.strip():
                    return t.strip()
    except (KeyError, IndexError, TypeError):
        pass
    return ""


# ── 分析阶段 ──────────────────────────────────────────────────────────────────

def run_analyze(theme: str) -> Path:
    """分析所有参考图，结果写入中间 JSON，返回中间文件路径。"""
    cfg = _get_theme_config(theme)
    refer_dirs = _find_refer_dirs(theme)

    if not refer_dirs:
        print(f"❌ 未找到 refer/{cfg['refer_prefix']}logo*/ 目录")
        raise SystemExit(1)

    print(f"主题: {theme}")
    print(f"参考图目录: {[d.name for d in refer_dirs]}")

    # 中间产物放在第一个 refer 目录旁
    output_file = refer_dirs[0].parent / f"logo_prompts_{theme}.json"

    # 收集所有图片
    image_files: list[Path] = []
    for d in refer_dirs:
        image_files.extend(sorted([
            f for f in d.iterdir()
            if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS
        ]))
    print(f"找到 {len(image_files)} 张图片")

    # 断点续传
    results: list[dict] = []
    processed_files: set[str] = set()
    if output_file.exists():
        existing = json.loads(output_file.read_text(encoding="utf-8"))
        results = [r for r in existing.get("logos", []) if r.get("prompt")]
        processed_files = {r["filename"] for r in results}
        print(f"已有 {len(processed_files)} 张处理完毕，继续剩余...")

    for i, img_path in enumerate(image_files):
        filename = img_path.name
        if filename in processed_files:
            print(f"[{i+1}/{len(image_files)}] 跳过（已处理）: {filename}")
            continue

        print(f"[{i+1}/{len(image_files)}] 分析中: {filename} ...", end=" ", flush=True)
        try:
            data = _analyze_image(img_path, cfg["analysis_prompt"])
            entry = {
                "filename": filename,
                "source_dir": img_path.parent.name,
                "brand_name": data.get("brand_name", ""),
                "category": data.get("category", ""),
                "design_style": data.get("design_style", ""),
                "analysis": data.get("analysis", {}),
                "prompt": data.get("prompt", ""),
            }
            results.append(entry)
            processed_files.add(filename)
            print("OK")
        except json.JSONDecodeError as e:
            print(f"FAIL (JSON parse): {e}")
            results.append({"filename": filename, "source_dir": img_path.parent.name,
                            "brand_name": "", "category": "", "design_style": "",
                            "analysis": {"error": str(e)}, "prompt": ""})
            processed_files.add(filename)
        except Exception as e:
            print(f"FAIL: {e}")
            results.append({"filename": filename, "source_dir": img_path.parent.name,
                            "brand_name": "", "category": "", "design_style": "",
                            "analysis": {"error": str(e)}, "prompt": ""})
            processed_files.add(filename)

        output_file.write_text(
            json.dumps({"logos": results}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        time.sleep(0.5)

    success = sum(1 for r in results if r.get("prompt"))
    print(f"\n完成！成功分析: {success}/{len(results)} 张")
    print(f"中间产物: {output_file}")
    return output_file


# ── 构建词库阶段 ──────────────────────────────────────────────────────────────

def run_build_library(theme: str, prompts_file: Path) -> None:
    """把分析结果整理成 prompt_library.json 和 styles.json。"""
    cfg = _get_theme_config(theme)
    theme_dir = _ROOT / "logo_workflow" / theme
    theme_dir.mkdir(parents=True, exist_ok=True)

    library_file = theme_dir / "prompt_library.json"
    styles_file = theme_dir / "styles.json"

    data = json.loads(prompts_file.read_text(encoding="utf-8"))
    logos = [r for r in data.get("logos", []) if r.get("prompt")]

    # 按 category 分组
    valid_cats = set(cfg["categories"])
    categories: dict[str, list] = {c: [] for c in cfg["categories"]}
    uncategorized: list[dict] = []

    for logo in logos:
        cat = logo.get("category", "").strip()
        # 模糊匹配：取第一个包含关键词的类别
        matched = None
        for valid_cat in valid_cats:
            if valid_cat in cat or cat in valid_cat:
                matched = valid_cat
                break
        if matched:
            categories[matched].append({
                "source": logo["filename"],
                "brand_name": logo.get("brand_name", ""),
                "prompt": logo["prompt"],
                "design_style": logo.get("design_style", ""),
                "color_scheme": logo.get("analysis", {}).get("color_scheme", ""),
            })
        else:
            # 放到第一个类别兜底
            fallback = cfg["categories"][0]
            categories[fallback].append({
                "source": logo["filename"],
                "brand_name": logo.get("brand_name", ""),
                "prompt": logo["prompt"],
                "design_style": logo.get("design_style", ""),
                "color_scheme": logo.get("analysis", {}).get("color_scheme", ""),
            })
            uncategorized.append(logo["filename"])

    library = {
        "_meta": {
            "theme": theme,
            "total": sum(len(v) for v in categories.values()),
            "categories": {c: len(v) for c, v in categories.items()},
        },
        "categories": categories,
    }
    library_file.write_text(json.dumps(library, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✅ prompt_library.json 写入: {library_file}")
    for cat, entries in categories.items():
        print(f"   {cat}: {len(entries)} 条")
    if uncategorized:
        print(f"   ⚠️  {len(uncategorized)} 张未能分类，已放入 {cfg['categories'][0]}")

    # styles.json：已有则跳过，避免覆盖人工编辑的内容
    if styles_file.exists() and json.loads(styles_file.read_text(encoding="utf-8")):
        print(f"ℹ️  styles.json 已存在且非空，跳过（不覆盖）")
    else:
        styles = [{"id": s["id"], "name": s["name"], "keywords": s["keywords"], "enabled": True}
                  for s in cfg["default_styles"]]
        styles_file.write_text(json.dumps(styles, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"✅ styles.json 写入: {styles_file}（{len(styles)} 个风格）")


# ── CLI ───────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="分析参考图，生成主题词库")
    parser.add_argument("--theme", default="cartoon", help="主题名称（默认 cartoon）")
    parser.add_argument("--build-library", action="store_true",
                        help="分析完成后自动生成 prompt_library.json 和 styles.json")
    parser.add_argument("--only-build", action="store_true",
                        help="跳过分析，直接从已有中间文件生成词库")
    args = parser.parse_args()

    theme = args.theme

    if args.only_build:
        cfg = _get_theme_config(theme)
        refer_dirs = _find_refer_dirs(theme)
        if not refer_dirs:
            print(f"❌ 未找到参考图目录")
            raise SystemExit(1)
        prompts_file = refer_dirs[0].parent / f"logo_prompts_{theme}.json"
        if not prompts_file.exists():
            print(f"❌ 中间文件不存在: {prompts_file}")
            print(f"   请先运行不带 --only-build 的命令完成分析")
            raise SystemExit(1)
        run_build_library(theme, prompts_file)
    else:
        prompts_file = run_analyze(theme)
        if args.build_library:
            run_build_library(theme, prompts_file)
        else:
            print(f"\n下一步：生成词库")
            print(f"  python scripts/analyze_logos.py --theme {theme} --only-build")


if __name__ == "__main__":
    main()
