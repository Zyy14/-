#!/usr/bin/env python3
"""参考图 → gemini 一次看图**直出** TextStyle 预设，自动落 templates/text_styles/NN-<id>.json。

分工（关键，别越界）：
    本脚本（gemini 视觉）：一次看图把数值系数都估了——字号、描边宽、倾斜角、各 *_frac、
    颜色、底卡/横条、发光，直接吐一份**预设级**结构化 JSON。Python 只做零成本拼装与校验
    （deserialize_style 读成 TextStyle + add_headline_im 试渲不崩），不再有「描述层报告」、
    不再让人逐图渲预览对参。

    Opus（Claude Code）：运行期**不介入**。只在你抽查 _preview/ 后点名某张不对时，才单独
    看那一张定点修。token 花在刀刃上，而非每张都对参。

    唯一保留的映射：font_character 仍给枚举（serif/rounded/...），由本脚本映射到系统字体
    路径——绝不让 gemini 编字体路径（会编出不存在的文件）。其余字段 gemini 直出数值。

复用线上同款结构，不另搭旁路：
    - config.get_client()：Vertex AI 模式 genai.Client（含 NO_PROXY IPv6 清理坑规避）。
    - core/product_profile.py：generate_content + response_mime_type=application/json +
      response_schema（dict 形式 OBJECT/ARRAY/STRING/enum）的结构化样板，schema 写法照抄。
    - core/photo_locator.py：types.Part.from_bytes(data=raw, mime_type=...) 喂图字节。
    - core/text_template.deserialize_style + text_overlay.add_headline_im：落盘前零 token 校验。

注意（实跑前必看）：缺省模型 gemini-3-pro-image 是生图系产品，是否支持
`response_schema` 结构化文本输出需**实跑验证**；若该模型不吃结构化输出，用
`--model gemini-3.5-flash` 回落到已验证可用的视觉文本模型。

用法（仓库根目录）：
    .venv/bin/python -m scripts.extract_text_style
    .venv/bin/python -m scripts.extract_text_style --images a.png b.jpg
    .venv/bin/python -m scripts.extract_text_style --model gemini-3.5-flash

缺省扫 inputImages/ 下所有 *.png/*.jpg/*.jpeg（排除 .DS_Store 与下划线开头的产物目录）。
每张图：gemini 直出 → 校验+试渲 → 落 templates/text_styles/NN-<id>.json + 原始输出存档
inputImages/_reports/<图名>.json + 缩略预览 _reports/_preview/<id>.png + 汇总 _manifest.json。
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import re
import sys
from pathlib import Path

from google.genai import types

import config

_REPO_ROOT = Path(__file__).resolve().parent.parent
_DEFAULT_INPUT_DIR = _REPO_ROOT / "inputImages"
_DEFAULT_OUT_DIR = _DEFAULT_INPUT_DIR / "_reports"
# 预设直接落进项目模板目录，list_text_styles() 自动收集、前端下拉立即可选。
_PRESETS_DIR = _REPO_ROOT / "templates" / "text_styles"
_DEFAULT_MODEL = "gemini-3-pro-image"

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}

# font_character 枚举 → 系统字体候选路径。绝不让 gemini 编路径（会编不存在的文件），
# 只让它给气质枚举，由这里映射到稳定可用的系统字体。空 = 用 TextStyle 默认圆体候选。
_FONT_CANDIDATES_BY_CHARACTER = {
    "serif": [
        "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
        "/System/Library/Fonts/Times.ttc",
    ],
    "handwritten": [
        "/System/Library/Fonts/Supplemental/Bradley Hand Bold.ttf",
        "/System/Library/Fonts/SFCompactRounded.ttf",
    ],
    "condensed": [
        "/System/Library/Fonts/Supplemental/Arial Narrow Bold.ttf",
        "/System/Library/Fonts/HelveticaNeue.ttc",
    ],
    # rounded / bold / other → 留空，落预设时省略 font_candidates，走 TextStyle 默认圆体。
}


# 子 schema：颜色 [R,G,B] / [R,G,B,A] 整数数组。
def _rgb_array():
    return dict(type="ARRAY", items=dict(type="INTEGER"))


# 子 schema：圆角卡 / 横条（对应 TextStyle.main_pill / pill 的 PillStyle）。
_PILL_SCHEMA = dict(
    type="OBJECT",
    properties=dict(
        enabled=dict(type="BOOLEAN"),
        fill_rgba=_rgb_array(),         # [R,G,B,A]
        radius_frac=dict(type="NUMBER"),
        pad_x_frac=dict(type="NUMBER"),
        pad_y_frac=dict(type="NUMBER"),
        shadow_blur=dict(type="INTEGER"),
        shadow_alpha=dict(type="INTEGER"),
    ),
    required=["enabled"],
)

# 预设级 schema：gemini 一次看图直出 TextStyle 的数值字段（dict 形式，照 product_profile
# 口径）。除 font_character 留枚举（脚本映射到字体路径）外，其余都是可直接写进
# templates/text_styles/NN-<id>.json 的值。required 只放每张图都该有的核心字段；可选视觉
# （pill / glow / 描边 / 斜体）取不到时给空数组 / null / 0，由 _report_to_preset 省略，
# 落到 TextStyle 默认（=关闭/旧行为）。
_RESPONSE_SCHEMA = dict(
    type="OBJECT",
    properties=dict(
        # —— 元信息 ——
        id=dict(type="STRING"),         # 英文 slug（kebab/snake），如 magenta_italic
        label=dict(type="STRING"),      # 中文短标签，如 "洋红斜体白描边"
        headline=dict(type="STRING"),   # 真实看到的主标题文案（存档/预览用，不编造）
        subtitle=dict(type="STRING"),   # 真实看到的副标题文案（可空）
        notes=dict(type="STRING"),      # 一句话补充
        # —— 主标题字号 / 强调 ——
        main_size_frac=dict(type="NUMBER"),   # 大首词字号相对画布宽，常见 0.13~0.16
        emphasis_n=dict(type="INTEGER"),      # 被放大强调的前几个词（无特别强调给 1）
        # —— 主标题填充（竖直渐变，纯色时上下给同一色）——
        main_fill_gradient=dict(
            type="ARRAY", items=_rgb_array(),  # [[top R,G,B],[bottom R,G,B]]
        ),
        # —— 主标题描边 ——
        main_stroke_frac=dict(type="NUMBER"),  # 描边宽相对字号，常见 0.03~0.06；无描边给 0
        main_stroke_rgba=_rgb_array(),         # [R,G,B,A]；无描边给空数组
        # —— 整块倾斜 / 单字斜切 ——
        block_rotate_deg=dict(type="NUMBER"),  # 整块旋转角，向左倾=正(+4~+10)，向右=负
        italic_shear=dict(type="NUMBER"),      # 单字斜体错切量，常见 0.15~0.25；不斜给 0
        # —— 投影 / 外发光 ——
        shadow_alpha=dict(type="INTEGER"),     # 文字投影黑色透明度，常见 90~160
        shadow_blur=dict(type="INTEGER"),      # 投影高斯模糊半径，常见 4~6
        main_glow_rgba=_rgb_array(),           # 外发光色 [R,G,B,A]；无发光给空数组
        main_glow_blur=dict(type="INTEGER"),   # 外发光模糊半径；无发光给 0
        # —— 副标题 ——
        sub_size_frac=dict(type="NUMBER"),     # 副标题字号相对画布宽，常见 0.05~0.06
        sub_color_rgb=_rgb_array(),            # 副标题文字色 [R,G,B]；默认白给空数组
        sub_stroke_rgba=_rgb_array(),          # 副标题描边色 [R,G,B,A]；无描边给空数组
        sub_stroke_frac=dict(type="NUMBER"),   # 副标题描边宽相对副标字号；无描边给 0
        # —— 底卡 / 横条 ——
        main_pill=_PILL_SCHEMA,   # 主标题底部圆角卡 / 胶囊（无给 enabled:false）
        pill=_PILL_SCHEMA,        # 副标题底部横条 / 胶囊（无给 enabled:false）
        # —— 字体气质（唯一保留枚举：脚本映射到系统字体路径）——
        font_character=dict(
            type="STRING",
            enum=["rounded", "bold", "condensed", "serif", "handwritten", "other"],
        ),
    ),
    required=[
        "id",
        "label",
        "headline",
        "main_size_frac",
        "emphasis_n",
        "main_fill_gradient",
        "main_stroke_frac",
        "block_rotate_deg",
        "sub_size_frac",
        "font_character",
    ],
)


_PROMPT = """你是上架图（App Store 截图）文字排版还原助手。下面这张图里有主标题（大字）
和可能存在的副标题。请一次看图把整套文字样式量化出来，**直接给可用的数值参数**，严格按
给定 JSON schema 输出，目标是让程序据此渲染出与图中文字尽量一致的样式。

坐标 / 系数口径（务必按这个估）：
- *_frac 都是「相对画布宽或字号的比例」，不是像素。给浮点数。
- main_size_frac：大首词字号 ÷ 画布宽。视觉参考区间 0.13~0.16，特别大可到 0.18。
- main_stroke_frac：主标题描边宽 ÷ 字号。无描边给 0；细 0.03、中 0.045、粗 0.06。
- main_stroke_rgba：描边色 [R,G,B,A]（A 一般 255）。无描边给空数组 []。
- main_fill_gradient：主标题填充。纯色就上下给**同一个** [R,G,B]（即 [[r,g,b],[r,g,b]]）；
  上下渐变给 [[顶色],[底色]]。颜色取你看到的实际填充色。
- block_rotate_deg：整块文字倾斜角（度）。向左倾（逆时针）给**正**值 +4~+10，向右倾给负值，
  不倾给 0。这是整块旋转，不是单字斜体。
- italic_shear：单字斜体错切量。明显斜体字形给 0.15~0.25，正体给 0。
- shadow_alpha / shadow_blur：文字投影黑色透明度（90~160）与模糊半径（4~6）。看不出投影给
  默认 alpha 120、blur 5。
- main_glow_rgba / main_glow_blur：外发光（霓虹光晕）色与模糊半径。无发光时 rgba 给 []、blur 给 0；
  柔光 blur~14、强光 blur~24。
- sub_size_frac：副标题字号 ÷ 画布宽，常见 0.05~0.06。无副标题也给个 0.055 兜底。
- sub_color_rgb：副标题文字色 [R,G,B]。纯白可直接给空数组 []（程序默认白）。
- sub_stroke_rgba / sub_stroke_frac：副标题描边色与宽（白底深字时常需要）。无描边给 [] 和 0。
- main_pill：主标题下面若有圆角卡 / 胶囊底，给 {enabled:true, fill_rgba:[R,G,B,A],
  radius_frac, pad_x_frac, pad_y_frac, shadow_blur, shadow_alpha}；没有就 {enabled:false}。
- pill：副标题下面若有横条 / 胶囊底，同上结构；没有就 {enabled:false}。
- font_character：字体气质枚举（圆润 rounded / 粗黑 bold / 窄体 condensed / 衬线 serif /
  手写 handwritten / 其它 other）。**只给枚举**，不要给字体名或路径。
- id：给这套样式起个英文 slug（小写、下划线或连字符，如 magenta_italic）。
- label：给个 6~10 字中文短标签，概括观感（如 "洋红斜体白描边"）。
- headline / subtitle：抄你**真实看到**的文字；看不清或没有就给空串，**不要编造**。
- emphasis_n：主标题里被明显放大强调的前几个词的个数（没有特别强调给 1）。
- notes：一句话补充任何对还原有用、但上面没覆盖的细节（中文）。

只返回符合 schema 的 JSON，不要 markdown、不要多余解释。"""


def _discover_images(input_dir: Path) -> list[Path]:
    """扫 input_dir 下的图片：*.png/*.jpg/*.jpeg，排除 .DS_Store 与下划线开头的产物目录。"""
    if not input_dir.exists():
        return []
    out: list[Path] = []
    for p in sorted(input_dir.iterdir()):
        if p.is_dir():
            continue  # 产物目录（如 _reports）天然跳过
        if p.name.startswith("_") or p.name == ".DS_Store":
            continue
        if p.suffix.lower() in _IMAGE_SUFFIXES:
            out.append(p)
    return out


def _mime_of(path: Path) -> str:
    """图片 MIME；猜不出回落 image/png。"""
    guessed, _ = mimetypes.guess_type(str(path))
    return guessed or "image/png"


def _summarize(preset: dict) -> dict:
    """预设摘要，便于在 manifest 里一眼扫一批。"""
    return {
        "main_size_frac": preset.get("main_size_frac"),
        "block_rotate_deg": preset.get("block_rotate_deg", 0.0),
        "italic_shear": preset.get("italic_shear", 0.0),
        "has_main_pill": "main_pill" in preset,
        "has_pill": "pill" in preset,
        "has_glow": "main_glow_blur" in preset,
    }


# —— report → preset 拼装（纯 Python，零 token）——

def _font_candidates_for(character) -> list | None:
    """font_character 枚举 → 系统字体候选；rounded/bold/other → None（走 TextStyle 默认圆体）。"""
    return _FONT_CANDIDATES_BY_CHARACTER.get((character or "").strip().lower())


def _nonempty_rgb(v) -> bool:
    """颜色数组是否有效（非空、至少 3 个分量）。"""
    return isinstance(v, list) and len(v) >= 3


def _clean_pill(p) -> dict | None:
    """PillStyle 子 dict：enabled 为真才保留，否则 None（省略 → TextStyle 默认关闭）。"""
    if not isinstance(p, dict) or not p.get("enabled"):
        return None
    out: dict = {"enabled": True}
    for k in ("fill_rgba", "radius_frac", "pad_x_frac", "pad_y_frac",
              "shadow_blur", "shadow_alpha"):
        if k in p and p[k] not in (None, []):
            out[k] = p[k]
    return out


def _report_to_preset(report: dict) -> dict:
    """gemini 直出 report → 可落盘的 TextStyle 预设 dict（纯拼装，零 token）。

    只搬 TextStyle 认得的字段；可选视觉（描边 / 发光 / 斜体 / 底卡）取不到时**省略**，
    落到 TextStyle 默认（=关闭 / 旧行为）。headline / subtitle / notes / font_character
    等非 TextStyle 字段不进预设（它们存档在原始 report 里，避免 deserialize_style 刷 warning）。
    id / label 由调用方分配后回填，这里先用 report 自带值兜底。
    """
    preset: dict = {
        "id": report.get("id", "style"),
        "label": report.get("label") or report.get("id", "style"),
        "emphasis_n": int(report.get("emphasis_n", 1) or 1),
        "main_size_frac": report["main_size_frac"],
        "main_fill_gradient": report["main_fill_gradient"],
        "sub_size_frac": report["sub_size_frac"],
    }
    # 主标题描边：有色 + 宽>0 才写
    if report.get("main_stroke_frac") and _nonempty_rgb(report.get("main_stroke_rgba")):
        preset["main_stroke_frac"] = report["main_stroke_frac"]
        preset["main_stroke_rgba"] = report["main_stroke_rgba"]
    # 投影
    for k in ("shadow_alpha", "shadow_blur"):
        if report.get(k):
            preset[k] = report[k]
    # 整块倾斜 / 单字斜体（为 0 省略）
    if report.get("block_rotate_deg"):
        preset["block_rotate_deg"] = report["block_rotate_deg"]
    if report.get("italic_shear"):
        preset["italic_shear"] = report["italic_shear"]
    # 外发光：色 + 模糊>0 才写
    if report.get("main_glow_blur") and _nonempty_rgb(report.get("main_glow_rgba")):
        preset["main_glow_rgba"] = report["main_glow_rgba"]
        preset["main_glow_blur"] = report["main_glow_blur"]
    # 副标题色 / 描边
    if _nonempty_rgb(report.get("sub_color_rgb")):
        preset["sub_color_rgb"] = report["sub_color_rgb"]
    if report.get("sub_stroke_frac") and _nonempty_rgb(report.get("sub_stroke_rgba")):
        preset["sub_stroke_rgba"] = report["sub_stroke_rgba"]
        preset["sub_stroke_frac"] = report["sub_stroke_frac"]
    # 底卡 / 横条
    main_pill = _clean_pill(report.get("main_pill"))
    if main_pill:
        preset["main_pill"] = main_pill
    pill = _clean_pill(report.get("pill"))
    if pill:
        preset["pill"] = pill
    # 字体气质 → 候选路径（命中映射才写，否则省略走默认圆体）
    fonts = _font_candidates_for(report.get("font_character"))
    if fonts:
        preset["font_candidates"] = fonts
    return preset


# —— NN / id 分配（同一批内累积去重，跨批扫现有文件）——

def _slugify(raw) -> str:
    """英文 slug：小写、非字母数字压成下划线、去首尾下划线。空 → 'style'。"""
    s = re.sub(r"[^a-z0-9]+", "_", (raw or "").strip().lower()).strip("_")
    return s or "style"


def _existing_indices(presets_dir: Path) -> set[int]:
    """已存在的 NN 编号集合（从 NN-xxx.json 文件名解析）。"""
    out: set[int] = set()
    if not presets_dir.exists():
        return out
    for p in presets_dir.glob("*.json"):
        m = re.match(r"(\d+)-", p.name)
        if m:
            out.add(int(m.group(1)))
    return out


def _existing_ids(presets_dir: Path) -> set[str]:
    """已存在的预设 id（NN-<id>.json 去 NN 前缀与扩展名）。"""
    out: set[str] = set()
    if not presets_dir.exists():
        return out
    for p in presets_dir.glob("*.json"):
        m = re.match(r"\d+-(.+)", p.stem)
        if m:
            out.add(m.group(1))
    return out


def _alloc_id(slug: str, taken: set[str]) -> str:
    """id 去重：撞名加 _2/_3… 后缀。"""
    if slug not in taken:
        return slug
    i = 2
    while f"{slug}_{i}" in taken:
        i += 1
    return f"{slug}_{i}"


# —— 零 token 校验 + 缩略预览 ——

_PREVIEW_CANVAS = (1080, 1920)
_PREVIEW_APP_SIZE = (1179, 2556)
_PREVIEW_BG = (60, 30, 90)
_PREVIEW_ACCENT = (255, 238, 88)


def _validate_and_preview(preset: dict, preview_path: Path, title: str) -> None:
    """零 token 校验：deserialize_style 读成 TextStyle + add_headline_im 试渲一张缩略预览存盘。

    读不进 / 渲崩 → 抛异常，由 main 标红跳过（不落预设）。预览给人抽查 _preview/ 用。
    """
    from PIL import Image

    import text_overlay
    from core.text_template import deserialize_style

    style = deserialize_style(preset, preset.get("id", "?"))
    base = Image.new("RGBA", _PREVIEW_CANVAS, _PREVIEW_BG + (255,))
    produced = text_overlay.add_headline_im(
        base, title or "Sample Title", accent_rgb=_PREVIEW_ACCENT,
        app_size=_PREVIEW_APP_SIZE, style=style,
    )
    preview_path.parent.mkdir(parents=True, exist_ok=True)
    produced.convert("RGBA").save(preview_path)


def _analyze_one(path: Path, client, model_id: str) -> dict:
    """单图 → 结构化报告 dict。任何失败都向上抛，由 main 逐图 try/except 吞掉。"""
    raw = path.read_bytes()
    resp = client.models.generate_content(
        model=model_id,
        contents=[
            types.Part.from_bytes(data=raw, mime_type=_mime_of(path)),
            _PROMPT,
        ],
        config=types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(thinking_level="low"),
            response_mime_type="application/json",
            response_schema=_RESPONSE_SCHEMA,
        ),
    )
    return json.loads(resp.text)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="参考图 → gemini 直出 TextStyle 预设，自动落 templates/text_styles/NN-<id>.json",
    )
    ap.add_argument(
        "--images", type=Path, nargs="+", default=None,
        help="一个或多个图片路径；缺省扫 inputImages/ 下所有 *.png/*.jpg/*.jpeg",
    )
    ap.add_argument(
        "--out", type=Path, default=_DEFAULT_OUT_DIR,
        help="原始输出 / 预览 / manifest 落盘目录，缺省 inputImages/_reports/",
    )
    ap.add_argument(
        "--presets-dir", type=Path, default=_PRESETS_DIR,
        help=f"预设落盘目录，缺省 {_PRESETS_DIR}",
    )
    ap.add_argument(
        "--model", default=_DEFAULT_MODEL,
        help=f"视觉模型 ID，缺省 {_DEFAULT_MODEL}",
    )
    args = ap.parse_args()

    if args.images:
        images = [Path(p) for p in args.images]
    else:
        images = _discover_images(_DEFAULT_INPUT_DIR)
    if not images:
        print(f"❌ 没找到可分析的图片（看看 {_DEFAULT_INPUT_DIR} 或用 --images 指定）")
        return 1

    try:
        client = config.get_client()
    except Exception as e:  # noqa: BLE001
        print(f"❌ 初始化 GenAI 客户端失败（检查 .env）：{type(e).__name__}: {e}")
        return 1

    out_dir: Path = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    preview_dir = out_dir / "_preview"
    presets_dir: Path = args.presets_dir
    presets_dir.mkdir(parents=True, exist_ok=True)

    # 跨批 / 同批累积分配 NN 与 id，避免撞号撞名。
    used_indices = _existing_indices(presets_dir)
    used_ids = _existing_ids(presets_dir)
    next_index = (max(used_indices) + 1) if used_indices else 1

    print(f"模型     = {args.model}")
    print(f"图片数量 = {len(images)}")
    print(f"预设目录 = {presets_dir}")
    print(f"产物目录 = {out_dir}")
    print("=" * 60)

    manifest: list[dict] = []
    ok_count = 0
    fail_count = 0

    for idx, img in enumerate(images, 1):
        print(f"\n[{idx}/{len(images)}] {img.name}")
        entry = {"source": str(img), "ok": False}
        if not img.exists():
            print(f"    ❌ 文件不存在，跳过：{img}")
            entry["error"] = "file not found"
            fail_count += 1
            manifest.append(entry)
            continue

        # 1) gemini 直出
        try:
            report = _analyze_one(img, client, args.model)
        except Exception as e:  # noqa: BLE001 — 单图失败打印 + 跳过，不中断整批
            print(f"    ❌ 分析失败：{type(e).__name__}: {e}")
            entry["error"] = f"{type(e).__name__}: {e}"
            fail_count += 1
            manifest.append(entry)
            continue

        # 原始输出存档（可追溯，含 headline/notes 等非预设字段）
        (out_dir / f"{img.stem}.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8",
        )

        # 2) 纯 Python 拼装 + 分配 NN/id
        try:
            preset = _report_to_preset(report)
        except Exception as e:  # noqa: BLE001 — 字段缺失等拼装错误，标红跳过
            print(f"    ❌ 拼装预设失败：{type(e).__name__}: {e}")
            entry["error"] = f"assemble: {type(e).__name__}: {e}"
            fail_count += 1
            manifest.append(entry)
            continue

        slug = _slugify(preset.get("id"))
        pid = _alloc_id(slug, used_ids)
        used_ids.add(pid)
        nn = next_index
        next_index += 1
        preset["id"] = pid
        preset_name = f"{nn:02d}-{pid}.json"

        # 3) 零 token 校验 + 缩略预览
        preview_path = preview_dir / f"{nn:02d}-{pid}.png"
        try:
            _validate_and_preview(preset, preview_path, report.get("headline", ""))
        except Exception as e:  # noqa: BLE001 — 渲不出 / 反序列化失败，标红不落预设
            print(f"    ❌ 校验/试渲失败（不落预设）：{type(e).__name__}: {e}")
            entry["error"] = f"validate: {type(e).__name__}: {e}"
            entry["report"] = f"{img.stem}.json"
            fail_count += 1
            manifest.append(entry)
            continue

        # 4) 落预设
        (presets_dir / preset_name).write_text(
            json.dumps(preset, ensure_ascii=False, indent=2), encoding="utf-8",
        )
        entry["ok"] = True
        entry["report"] = f"{img.stem}.json"
        entry["preset"] = preset_name
        entry["preset_id"] = pid
        entry["label"] = preset.get("label")
        entry["preview"] = f"_preview/{preview_path.name}"
        entry["summary"] = _summarize(preset)
        ok_count += 1
        print(f"    ✅ {preset_name}（{preset.get('label')}）→ 预览 {preview_path.name}")
        manifest.append(entry)

    (out_dir / "_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8",
    )

    print("\n" + "=" * 60)
    print(f"完成：成功 {ok_count} 张，失败 {fail_count} 张")
    print(f"预设目录：{presets_dir}（list_text_styles() 自动收集，前端下拉立即可选）")
    print(f"预览目录：{preview_dir}")
    print(f"清单：{out_dir / '_manifest.json'}")
    print("下一步：抽查 _preview/ 缩略图。某张不满意时，再点名让 Claude Code 单独看那张微调。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
