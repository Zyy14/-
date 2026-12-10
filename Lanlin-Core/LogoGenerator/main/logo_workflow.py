"""
批量卡通 LOGO 生成工作流。

命令：
  generate  批量生成 LOGO
  approve   标记选中图片，记录优质 prompt
  splash    用选中 LOGO 生成启动图
  styles    管理风格库

示例：
  python logo_workflow.py generate --count 50 --provider openai_official
  python logo_workflow.py approve --session 20260515_143000 --ids 3,7,12
  python logo_workflow.py splash --session 20260515_143000
  python logo_workflow.py styles list
  python logo_workflow.py styles add --id my_style --name "我的风格" --keywords "..."
  python logo_workflow.py styles toggle --id my_style --enabled false
  python logo_workflow.py approve --session 20260515_143000 --from-feishu
  python logo_workflow.py splash approve --session 20260515_143000 --from-feishu
"""
from __future__ import annotations

import argparse
import io
import itertools
import json
import os
import random
import re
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

from PIL import Image as PILImage
from PIL import ImageDraw, ImageFilter

from core.image_generator import ImageGenerator, ImageInput
from utils.logger import setup_logger
from config.settings import settings

try:
    import feishu_sync as _feishu_sheet1
    _FEISHU_ENABLED = True
except ImportError:
    _feishu_sheet1 = None
    _FEISHU_ENABLED = False

try:
    import feishu_sync2 as _feishu_sheet2
except Exception:
    _feishu_sheet2 = None

# 运行时可切换的飞书 DAO：默认旧表，batch 命令开头切到新表。
# cmd_generate / _on_session_created / cmd_approve / cmd_sync_good 内部统一用 _feishu，
# 不感知背后是哪张表（两个模块接口签名一致）。
_feishu = _feishu_sheet1


def _use_sheet2() -> None:
    """把 _feishu 切到新表（设计批量生产记录表2.0）。batch / --sheet2 命令开头调用。"""
    global _feishu
    if _feishu_sheet2 is None:
        print("❌ feishu_sync2 模块不可用，无法使用新表流程，请检查 .env 中的 FEISHU_SHEET2_* 配置")
        sys.exit(1)
    _feishu = _feishu_sheet2

_ROOT = Path(__file__).parent
_WORKFLOW_DIR = _ROOT / "logo_workflow"
_SESSIONS_DIR = _ROOT / "output" / "logo_sessions"
_SPLASH_DIR = _ROOT / "output" / "splash_sessions"


def _theme_paths(theme: str) -> dict[str, Path]:
    """返回指定 theme 对应的所有数据文件路径。"""
    theme_dir = _WORKFLOW_DIR / theme
    return {
        "styles":              theme_dir / "styles.json",
        "prompt_library":      theme_dir / "prompt_library.json",
        "feedback_library":    theme_dir / "feedback_library.json",
        "splash_feedback":     theme_dir / "splash_feedback_library.json",
        "good_prompts":        _ROOT / "output" / f"good_prompts_{theme}.json",
        "good_splash_prompts": _ROOT / "output" / f"good_splash_prompts_{theme}.json",
    }


def _infer_category(style_keywords: str, prompt: str) -> str:
    """根据风格关键词和 prompt 内容推断所属类别。"""
    kw = (style_keywords + " " + prompt).lower()
    if any(k in kw for k in ['speech bubble', 'chat bubble', 'message bubble', 'chat icon']):
        return 'chat_bubble_character'
    if any(k in kw for k in ['ghost', 'blob-like', 'ghost-like', 'spirit', 'amorphous', 'mochi', 'squishy']):
        return 'ghost_blob'
    if any(k in kw for k in ['planet', 'moon', 'orb', 'sphere', 'round ball', 'glossy ball', 'bubble ball', 'celestial']):
        return 'round_orb'
    if any(k in kw for k in ['star character', 'star ', 'sparkle', 'spark', 'glowing energy', 'shining']):
        return 'star_spark'
    if any(k in kw for k in ['cloud character', 'cloud mascot', 'cloud puff', 'fluffy cloud', 'cloud creature']):
        return 'cloud_puff'
    if any(k in kw for k in ['unicorn', 'dragon', 'sprite', 'fairy', 'pixie', 'magical creature', 'baby dragon', 'winged']):
        return 'magical_creature'
    if any(k in kw for k in ['cat', 'bunny', 'rabbit', 'bear', 'bird', 'chick', 'puppy', 'kitten']):
        return 'chat_creature'
    return 'single_character_animal'


def _load_prompt_library(prompt_library_file: Path | None = None) -> dict:
    """加载只读参考词库，返回 {category: [entry, ...]}。失败返回空字典。"""
    path = prompt_library_file or (_WORKFLOW_DIR / "cartoon" / "prompt_library.json")
    try:
        data = _load_json(path, {})
        return data.get("categories", {})
    except Exception:
        return {}


def _load_feedback_library(feedback_library_file: Path | None = None) -> dict:
    """加载动态反馈词库，返回 {category: [entry, ...]}。不存在时返回空字典。"""
    path = feedback_library_file or (_WORKFLOW_DIR / "cartoon" / "feedback_library.json")
    try:
        data = _load_json(path, {"categories": {}})
        return data.get("categories", {})
    except Exception:
        return {}


def _sample_library_prompts(
    library: dict,
    style_keywords: str,
    n: int = 3,
    exclude_categories: list[str] | None = None,
) -> list[str]:
    """从词库中按风格倾向采样 n 条 prompt。优先匹配类别，不足则从全库补充。"""
    if not library:
        return []

    excluded = set(exclude_categories or [])
    preferred = _infer_category(style_keywords, "")
    if preferred in excluded:
        preferred = next((c for c in library if c not in excluded), None)

    pool = list(library.get(preferred, [])) if preferred else []
    for cat, entries in library.items():
        if cat != preferred and cat not in excluded:
            pool.extend(entries)

    if not pool:
        return []

    sampled = random.sample(pool, min(n, len(pool)))
    return [e["prompt"] for e in sampled]


def _sample_dimensions(
    prompt_library: dict,
    feedback_library: dict | None = None,
    exclude_categories: list[str] | None = None,
) -> dict:
    """
    从词库中随机采样一组维度（color_scheme + design_style）。
    优先从 feedback_library 采样，冷启动时用 prompt_library。
    返回 {"color_scheme": str, "design_style": str}。
    """
    excluded = set(exclude_categories or [])

    def _collect_entries(lib: dict) -> list[dict]:
        return [
            e for cat, entries in lib.items()
            if cat not in excluded
            for e in entries
            if e.get("color_scheme") and e.get("design_style")
        ]

    fb_entries = _collect_entries(feedback_library) if feedback_library else []
    lib_entries = _collect_entries(prompt_library)
    pool = fb_entries if len(fb_entries) >= 5 else lib_entries
    if not pool:
        return {}

    # color_scheme 和 design_style 分别独立采样，增加组合多样性
    color_entry = random.choice(pool)
    style_entry = random.choice(pool)
    return {
        "color_scheme": color_entry["color_scheme"],
        "design_style": style_entry["design_style"],
    }


# direct 模式机器拼接段的固定起始标签。这些「标签:」组合不会出现在
# 风格分析器产出的自然散文 base_prompt 里，因此可作为可靠的切割标志。
# 用于在写入 feedback_library 前剥离掉成品 prompt 尾部的 combo 子句，
# 避免「成品被回收当 base_prompt → combo 叠 combo」的污染闭环。
_DIRECT_CLAUSE_MARKERS = (
    "Art style:",
    "Pose:",
    "Shape:",
    "Fruit:",
    "Letter style:",
    "Include the app name",
    "The wordmark text is",
)


def _strip_direct_combo_clause(prompt: str) -> str:
    """
    剥离 direct 模式拼接到 base_prompt 尾部的 combo/style/app_name 子句，
    只保留前面由风格分析器产出的自然散文部分。
    用最早出现的机器标签作为切割点；找不到标签则原样返回（llm 模式产出本就是
    连贯散文，不含这些标签，不受影响）。
    """
    if not prompt:
        return prompt
    cut = len(prompt)
    for marker in _DIRECT_CLAUSE_MARKERS:
        pos = prompt.find(marker)
        if pos != -1 and pos < cut:
            cut = pos
    return prompt[:cut].strip()


# 参考词库散文里硬编码的样例品牌名会以这些句式出现。用它们抽取样例名，
# 再整词替换成真实 app_name（见 _replace_sample_brand_name）。
_SAMPLE_BRAND_NAME_PATTERNS = (
    r"(?:modern )?app logo for '?([A-Za-z][\w~]*)'?",  # "A modern app logo for BakeX" / "for 'Hi'"
    r"wordmark logo for '([^']+)'",                     # word 主题："wordmark logo for 'Zelo'"
    r"brand name '([^']+)'",                            # "The brand name 'BakeX' is rendered..."
    r"\bword '([^']+)'",                                # "the word 'Hi' in rounded white text..."
    r"\bname '([^']+)'",                                # 泛化的 "name 'Gifly'..."（放最后兜底）
)

# 这些是泛称/冠词而非真正的样例品牌名，抽到就跳过。
# 冠词单独列出：正则会把 "for a brand" 里的 "a" 当作候选名抽出，需过滤掉，
# 让它 fall through 到后续句式（brand name 'X' 等）或最终原样返回。
_SAMPLE_BRAND_NAME_STOPWORDS = {
    "a", "an", "the",
    "a brand", "brand", "a cute and friendly brand", "the brand", "your brand",
    "the app", "an app", "this app",
}


def _replace_sample_brand_name(base_prompt: str, app_name: str, theme: str = "cartoon") -> str:
    """direct 模式：base_prompt 取自参考词库，散文里硬编码了样例品牌名（如
    "A modern app logo for BakeX ... The brand name 'BakeX' is rendered in a bold font"），
    且往往带一整套针对该名字的字形/排版描述。这个样例名会和真正要生成的 app_name 冲突
    —— 最终 prompt 里出现两个名字，模型可能画成样例名或混排（如把 "BakeX" 焼き込み）。
    把 base_prompt 里出现的样例名整体替换成真实 app_name，让所有排版描述都作用在我们的
    名字上，从源头消除双名冲突。找不到样例名、命中泛称、或与 app_name 相同则原样返回。

    覆盖所有主题（word 用 "wordmark logo for 'X'" 句式，cartoon/fruit/beauty 用
    "app logo for X" / "brand name 'X'" 等句式）。"""
    if not base_prompt or not app_name:
        return base_prompt
    ref_name = None
    for pat in _SAMPLE_BRAND_NAME_PATTERNS:
        m = re.search(pat, base_prompt)
        if m:
            cand = m.group(1).strip()
            if cand.lower() in _SAMPLE_BRAND_NAME_STOPWORDS:
                continue
            ref_name = cand
            break
    if not ref_name or ref_name == app_name:
        return base_prompt
    # 整词替换：alnum 边界（含引号内 'Hi' 场景），避免 "Hi" 误伤 "This"/"Highlight"。
    pattern = r"(?<![A-Za-z0-9])" + re.escape(ref_name) + r"(?![A-Za-z0-9])"
    return re.sub(pattern, app_name, base_prompt)


def _replace_word_reference_name(base_prompt: str, app_name: str) -> str:
    """[已废弃] word 主题旧版样例名替换，仅匹配 "wordmark logo for 'X'"。
    已被通用的 _replace_sample_brand_name 取代（覆盖全主题、全句式）。保留仅为兼容，
    调用点已全部切换到新函数，此函数不再被使用。"""
    return _replace_sample_brand_name(base_prompt, app_name, theme="word")


def _append_to_feedback_library(
    prompt: str,
    style_id: str,
    style_name: str,
    character: str,
    source_id: str,
    feedback_library_file: Path | None = None,
) -> None:
    """把一条 approved prompt 追加到反馈词库对应类别。"""
    path = feedback_library_file or (_WORKFLOW_DIR / "cartoon" / "feedback_library.json")
    try:
        raw = _load_json(path, {"_meta": {}, "categories": {}})
        categories = raw.get("categories", {})

        # 防回流：剥离机器拼接的 combo 子句，只保留干净散文 base，
        # 否则成品 prompt 会被当 base_prompt 回收，导致 combo 叠 combo。
        prompt = _strip_direct_combo_clause(prompt)

        cat = _infer_category(style_name + " " + character, prompt)
        entry = {
            "source": source_id,
            "style_id": style_id,
            "style_name": style_name,
            "character": character,
            "prompt": prompt,
        }
        categories.setdefault(cat, []).append(entry)

        raw["categories"] = categories
        raw["_meta"] = {
            "description": "approved prompt 动态反馈词库，随 approve 操作自动增长",
            "total": sum(len(v) for v in categories.values()),
            "categories": {k: len(v) for k, v in categories.items()},
        }
        path.write_text(json.dumps(raw, ensure_ascii=False, indent=2))
    except Exception as e:
        print(f"   ⚠️  写入反馈词库失败: {e}")


def _load_splash_feedback_library(splash_feedback_file: Path | None = None) -> dict:
    """加载启动图反馈词库，返回 {variant_id: [entry, ...]}。不存在时返回空字典。"""
    path = splash_feedback_file or (_WORKFLOW_DIR / "cartoon" / "splash_feedback_library.json")
    try:
        data = _load_json(path, {"categories": {}})
        return data.get("categories", {})
    except Exception:
        return {}


def _append_to_splash_feedback_library(
    prompt: str,
    style_id: str,
    style_name: str,
    character: str,
    variant_id: str,
    source_id: str,
    splash_feedback_file: Path | None = None,
) -> None:
    """把一条 approved splash prompt 追加到启动图反馈词库，按变体分类。"""
    path = splash_feedback_file or (_WORKFLOW_DIR / "cartoon" / "splash_feedback_library.json")
    try:
        raw = _load_json(path, {"_meta": {}, "categories": {}})
        categories = raw.get("categories", {})

        entry = {
            "source": source_id,
            "style_id": style_id,
            "style_name": style_name,
            "character": character,
            "variant": variant_id,
            "prompt": prompt,
        }
        categories.setdefault(variant_id, []).append(entry)

        raw["categories"] = categories
        raw["_meta"] = {
            "description": "approved splash prompt 动态反馈词库，按变体分类",
            "total": sum(len(v) for v in categories.values()),
            "categories": {k: len(v) for k, v in categories.items()},
        }
        path.write_text(json.dumps(raw, ensure_ascii=False, indent=2))
    except Exception as e:
        print(f"   ⚠️  写入启动图反馈词库失败: {e}")



def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


class LLMGenerationError(RuntimeError):
    """LLM 主 prompt 生成失败（重试耗尽）。用于让生成过程明确失败，
    而不是静默降级到质量差的模板 fallback。"""


def _call_llm_text(prompt: str, max_tokens: int = 2000, max_retries: int = 3) -> str | None:
    """调用 LLM 文本生成（OpenAI 兼容格式），返回文本。

    可重试错误（超时/网络异常/HTTP 429/5xx）按指数退避重试，最多 max_retries 次；
    不可重试错误（无 API Key / 其它 4xx）立即返回 None。全部失败返回 None。
    """
    import time as _time
    import httpx
    from config.settings import settings

    # Vertex 后端：走 google-genai 原生（复用 IMAGE_GEMINI_* 凭证 + 文本模型）
    if settings.use_vertex_text:
        from core.gemini_text import call_vertex_text
        return call_vertex_text(prompt, max_tokens=max_tokens, max_retries=max_retries)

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
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    print(f"   [LLM] 调用 {model} ...")
    for attempt in range(1, max_retries + 1):
        try:
            with httpx.Client(timeout=60.0) as client:
                resp = client.post(url, headers=headers, json=body)
            if resp.status_code == 200:
                choice = resp.json()["choices"][0]
                result = choice["message"]["content"].strip()
                finish = choice.get("finish_reason")
                if result and finish == "length":
                    # 触顶截断：正文非空但被砍半（如丢失结尾的 app name 指令），
                    # 当作失败重试——加大 max_tokens 给 reasoning 模型留足预算。
                    print(f"   [LLM] ⚠️  输出被截断 finish_reason=length（第 {attempt}/{max_retries} 次，{len(result)} 字符）")
                elif result:
                    print(f"   [LLM] ✅ 生成成功（{len(result)} 字符）")
                    return result
                else:
                    # 200 但正文为空 → 可重试
                    print(f"   [LLM] ⚠️  返回空正文（第 {attempt}/{max_retries} 次）")
            elif resp.status_code == 429 or resp.status_code >= 500:
                # 限流 / 服务端错误 → 可重试
                print(f"   [LLM] ⚠️  HTTP {resp.status_code}（第 {attempt}/{max_retries} 次）: {resp.text[:200]}")
            else:
                # 其它 4xx（鉴权/参数错误）→ 不可重试
                print(f"   [LLM] ❌ HTTP {resp.status_code}（不可重试）: {resp.text[:200]}")
                return None
        except Exception as e:
            print(f"   [LLM] ⚠️  异常（第 {attempt}/{max_retries} 次）: {e}")
        if attempt < max_retries:
            _time.sleep(2 ** (attempt - 1))  # 1s, 2s, 4s ...
    print(f"   [LLM] ❌ 重试 {max_retries} 次后仍失败")
    return None


def _summarize_product_doc(url: str, _cache: dict, theme: str = "beauty") -> str | None:
    """读产品文档 → LLM 提炼一行英文主题摘要，供 direct / llm 定制 prompt。

    目前 beauty / cartoon 两个主题的 /batch 路径调用。三段分号结构与一行输出
    格式两主题共用，只有主体描述词按 theme 分流：
      · beauty  → 主体是美女，道具是她手持/环绕的物件
      · cartoon → 主体是卡通吉祥物（无真人），道具是它手持/融入场景的元素
    例如：
      theme: plant care app; suggested prop: potted plant she is holding; mood: fresh green gradient background

    URL 为空 / 已在 _cache → 返回缓存值（同 URL 不重复请求）。
    正文取不到 / LLM 失败 → 缓存 None 并返回 None（回退通用生成）。
    """
    if not url or not url.strip():
        return None
    if url in _cache:
        return _cache[url]
    if _feishu_sheet2 is None:
        _cache[url] = None
        return None
    content = _feishu_sheet2.read_doc_content(url)
    if not content:
        _cache[url] = None
        return None
    if theme == "cartoon":
        subject_line = (
            "You are helping design an app-store logo that features a friendly cartoon "
            "mascot (no real human). "
        )
        prop_line = (
            "suggested prop: <a concrete prop the mascot could hold or a motif woven into "
            "the scene, tied to the theme>; "
        )
        example_line = (
            "Example: theme: plant care app; suggested prop: small potted plant the mascot "
            "is holding; mood: fresh green gradient background\n"
        )
    else:
        subject_line = (
            "You are helping design an app-store logo that features an attractive woman. "
        )
        prop_line = (
            "suggested prop: <a concrete prop she could hold or that surrounds her, tied to the theme>; "
        )
        example_line = (
            "Example: theme: plant care app; suggested prop: potted plant she is holding; "
            "mood: fresh green gradient background\n"
        )
    prompt = (
        f"{subject_line}"
        "Read the following product document and distill it into ONE single line of "
        "structured English theme summary. The line MUST contain three parts, "
        "separated by semicolons:\n"
        "  theme: <core product theme keywords>; "
        f"{prop_line}"
        "mood: <atmosphere and background color tendency>\n"
        f"{example_line}"
        "Output ONLY that one line, no extra text, no markdown.\n\n"
        "Product document:\n"
        f"{content}"
    )
    # gemini-2.5-flash 是 reasoning 模型，thinking token 吃 output 预算：
    # max_tokens=200 会被 thinking 全部烧光，正文触顶 finish=MAX_TOKENS 被截断，
    # 三次重试全败返回 None（与主 prompt 当初 2000→4000 同一坑）。摘要正文仅约
    # 200 字符（~80 token），给足 2000 让 thinking 有余量、正文能完整吐出。
    summary = _call_llm_text(prompt, max_tokens=2000)
    if summary:
        summary = summary.strip().splitlines()[0].strip()
    result = summary if summary else None
    _cache[url] = result
    return result


# cartoon 词库主体严重偏科（150 条里 cat 占 67），direct 模式照抄 base 主体，
# 一批很容易全是猫。用这张表检测每条 base 的主体，批内轮换时按主体分散（见
# _pick_base_prompt），从源头压住"一批全是猫/松鼠"的撞主体。
_CARTOON_SUBJECT_KEYWORDS = (
    "squirrel", "rabbit", "bunny", "kitten", "cat", "fox", "owl", "ghost",
    "blob", "bear", "panda", "dog", "puppy", "corgi", "shiba", "penguin",
    "bird", "frog", "koala", "hamster", "hedgehog", "mouse", "tiger", "lion",
    "deer", "fawn", "raccoon", "otter", "sloth", "bee", "butterfly", "whale",
    "dolphin", "turtle", "dragon", "dinosaur", "creature",
)


def _detect_cartoon_subject(prompt: str) -> str:
    """从一条 cartoon base_prompt 里检测主体关键词，用于批内主体分散。
    返回第一个命中的主体名；都没命中返回 "_other"（当作独立一类，不参与去重压制）。"""
    low = (prompt or "").lower()
    for kw in _CARTOON_SUBJECT_KEYWORDS:
        if kw in low:
            return kw
    return "_other"


# ════════════════════════════════════════════════════════════════════════════
# 主题专用变体系统 - 每个主题有独立的类别描述和变体矩阵
# ════════════════════════════════════════════════════════════════════════════

# ── CARTOON 主题（卡通吉祥物）──────────────────────────────────────────────
# 社交感"笼子"：从 refer/logo1-4 50 条词库提炼的共性，内嵌到每个类别框，
# 让 LLM 在笼子内发明新 IP（新角色 + 差异化 + 社交感），并明确排除跑偏主体。
_CARTOON_SOCIAL_CAGE = (
    "Social-app cage (mandatory): a warm, approachable social mascot with a low social "
    "distance and a high-saturation gradient palette, framed by default as a rounded "
    "big-head close-up. "
    "The eyes, mouth, cheeks and brows MUST match the specified Facial expression exactly "
    "and are NOT a fixed template — do NOT default every character to the same large glossy "
    "eyes + rosy blush + wide open-mouth smile. Different expressions must produce visibly "
    "different faces (a wink truly closes one eye, a calm welcoming smile is closed-mouth "
    "and does not bare teeth, a surprised face has a small round mouth, and blush only "
    "appears when the expression calls for it). "
    "The Composition, Framing and Face style combo values, when specified, override the "
    "big-head default and MUST be followed exactly (they may call for a pair of characters, "
    "an edge-peeking / negative-space layout, a full-body action pose showing the whole "
    "figure with both arms and legs, or an ultra-minimal calm face with no mouth or blush). "
    "If the framing calls for a full-body pose, show the entire figure head to toe with both "
    "short rounded arms and legs — the character still keeps a big-head chibi proportion with "
    "a small plump body, and all limbs stay soft, rounded and mitten-like with no separate "
    "fingers and no realistic human anatomy. "
    "Otherwise, only if a gesture is specified, show a single soft rounded cartoon hand doing "
    "it — the hand must be plump, mitten-like and simplified with no separate fingers and no "
    "realistic human anatomy, matching the character's own material; with no gesture and no "
    "full-body framing, show no hands or arms at all. "
    "Avoid realistic or obscure animals, monsters or aliens, plain geometric shapes, "
    "human faces, realistic human hands, heavy props or headgear, and cold, smug, or "
    "aggressive expressions."
)

_CARTOON_CATEGORY_DESCS = {
    "chat_creature": (
        "an affectionate cute-pet mascot — a big-headed rounded animal in the cat, bunny, "
        "bear, or little-bird vein (moderate expansion to other equally friendly, familiar "
        "animals is allowed). "
        + _CARTOON_SOCIAL_CAGE
    ),
    "magical_creature": (
        "a soft, chibi fantasy creature — a baby unicorn, tiny dragon, or little sprite in the "
        "cute-mascot vein: a plump, rounded white or candy-colored squishy body PLUS exactly one "
        "or two small magical features (a single candy-striped unicorn horn, a pair of tiny "
        "rounded ears, small nub wings, or a rainbow accent) that read instantly as gently "
        "magical. Keep the magical features small and clean — the body stays a huggable, rounded "
        "mascot silhouette, NOT a realistic mythological beast and NOT spiky or ornate. "
        + _CARTOON_SOCIAL_CAGE
    ),
    "ghost_blob": (
        "a soft ghost or mochi-like squishy blob mascot with no specific animal features — "
        "a plump, rounded, huggable body. "
        + _CARTOON_SOCIAL_CAGE
    ),
    "chat_bubble_character": (
        "a flat, 2D anthropomorphic chat / speech bubble given a simple face and personality, "
        "directly evoking messaging, chatting, or a friendly hello. This is a FLAT VECTOR "
        "graphic — a clean bubble silhouette with simple minimal features (small dot or "
        "curved-line eyes, a simple curved smile), NOT a puffy 3D character and NOT large "
        "glossy anthropomorphic eyes. "
        + _CARTOON_SOCIAL_CAGE
    ),
    "star_spark": (
        "an anthropomorphic star, sparkle, or glowing energy being with a face and "
        "personality — bright, radiant, and cheerful. "
        + _CARTOON_SOCIAL_CAGE
    ),
    "cloud_puff": (
        "a fluffy anthropomorphic cloud character with a simple face and personality — a soft, "
        "plump, rounded cloud puff body with gently scalloped, pillowy edges (a few rounded "
        "bumps along the top), no specific animal features. Light, airy, and dreamy. Keep the "
        "silhouette a clean, cohesive cloud shape, NOT wispy or scattered and NOT a mochi blob. "
        + _CARTOON_SOCIAL_CAGE
    ),
    "round_orb": (
        "a smooth, complete round celestial character — a planet or moon "
        "with a perfectly rounded solid body and a clean unbroken silhouette (NOT a ghost, "
        "NOT a mochi blob — it has no wavy skirt, no melting drips, no soft-body folds). "
        "A calm, dreamy little celestial companion. "
        + _CARTOON_SOCIAL_CAGE
    ),
}

_CARTOON_CATEGORY_ROTATION = ["chat_creature", "magical_creature", "ghost_blob", "chat_bubble_character", "star_spark", "cloud_puff", "round_orb"]

# 母题 × 风格白名单（单一事实源）：每个母题只允许配「调性合得来」的风格，
# 避免「弱母题 × 错风格」的难看组合（如 chat_bubble 配 soft_3d 会得到一张
# 贴着大亮眼的立体水滴）。**母题先行**：`_pick_cartoon_subject` 抽母题后据此挑兼容风格（`_pick_compatible_style`），cartoon 下 styles.json 的 weight 预分配失效。
#   flat_vector / sticker  = 扁平描边风；soft_3d / soft_matte / cream_gradient = 立体渐变风
_CARTOON_CATEGORY_STYLES: dict[str, set[str]] = {
    # 聊天气泡：只配扁平风，禁止一切立体/渐变（气泡本体无身体，立体化必翻车）
    "chat_bubble_character": {"flat_vector", "sticker"},
    # 软体幽灵/糯米团：适合立体渲染出体积感，扁平也行；不配扁平矢量硬边
    "ghost_blob": {"soft_3d", "soft_matte", "cream_gradient", "sticker"},
    # 萌宠：天然好 IP，全风格通吃
    "chat_creature": {"soft_3d", "soft_matte", "flat_vector", "sticker", "cream_gradient"},
    # 神话软萌生物（独角兽/小龙/小精灵）：配全部启用风格（soft_matte 已停用故不列）
    "magical_creature": {"soft_3d", "flat_vector", "sticker", "cream_gradient"},
    # 星星/闪光拟人：扁平/贴纸/柔渐变更利落，避免厚重立体
    "star_spark": {"flat_vector", "sticker", "cream_gradient"},
    # 云朵：靠柔和体积/渐变出蓬松感，扁平/贴纸也利落，全部启用风格通吃
    "cloud_puff": {"soft_3d", "flat_vector", "sticker", "cream_gradient"},
    # 圆球/星球：靠光泽立体和柔渐变出质感，扁平会太平淡
    "round_orb": {"soft_3d", "cream_gradient"},
}

# 母题 → 具体子项（IP）清单：母题选择的单一事实源。
# 母题被选中的概率 = 该母题子项数 / 总子项数（共 38 项），
# 即「多 IP 母题」自然占更多张数（chat_creature ≈32%、magical_creature ≈26%）。
# 子项英文直接写进 prompt，让 LLM / 模型明确画哪个 IP，避免一批全是猫。
_CARTOON_SUBJECTS: dict[str, list[str]] = {
    "chat_creature": [
        "cat",              # 猫
        "bunny",            # 兔子
        "bear",             # 熊
        "shiba dog",        # 柴犬
        "corgi",            # 柯基
        "fox",              # 狐狸
        "penguin",          # 企鹅
        "hamster",          # 仓鼠
        "red panda",        # 小熊猫
        "baby chick",       # 小鸡
        "koala",            # 考拉
        "otter",            # 水獺
    ],
    "magical_creature": [
        "baby unicorn",             # 小独角兽
        "tiny dragon",              # 小龙
        "little sprite",            # 小精灵
        "small phoenix",            # 小凤凰
        "baby griffin",             # 小狮鹫
        "tiny pegasus",             # 小天马
        "little fairy",             # 小仙子
        "mini yeti",                # 迷你雪怪
        "small kitsune fox spirit", # 小狐仙
        "tiny axolotl spirit",      # 小六角恐龙精灵
    ],
    "ghost_blob": [
        "soft ghost",               # 软软小幽灵
        "mochi blob",               # 糯米团
        "jelly slime blob",         # 果冻史莱姆
        "puffy marshmallow blob",   # 棉花糖团
    ],
    "star_spark": [
        "five-point star",      # 五角星
        "sparkle twinkle",      # 闪光
        "glowing energy wisp",  # 发光能量体
        "comet with a tail",    # 带尾巴的彗星
    ],
    "cloud_puff": [
        "fluffy cloud puff",                # 蓬松云朵
        "rain cloud with tiny droplets",    # 带小雨滴的雨云
        "sunset-tinted cloud",              # 晚霞色云
    ],
    "round_orb": [
        "ringed planet",    # 带环行星
        "crescent moon",    # 月牙
    ],
    "chat_bubble_character": [
        "speech bubble",        # 对话气泡
        "thought bubble",       # 思考气泡
        "double chat bubbles",  # 双气泡
    ],
}

# 摊平成 (母题, 子项) 池：每个子项一个条目、等概率抽取，无需额外权重。
_CARTOON_SUBJECT_POOL: list[tuple[str, str]] = [
    (cat, subj) for cat, subjects in _CARTOON_SUBJECTS.items() for subj in subjects
]


def _pick_cartoon_subject() -> tuple[str, str]:
    """
    从摊平的子项池里等概率抽一条，返回 (母题, 子项英文)。
    子项数量差异 = 母题权重差异（chat_creature 12/38 ≈32%、magical_creature 10/38 ≈26%），
    不额外加权：「多 IP 母题」自然占更多张数，避免 chat_creature 被压到和
    chat_bubble_character 同概率。抽中的具体子项写进 direct / llm 双路径 prompt，
    让「一批全是猫」从源头分散。
    """
    category, subject = random.choice(_CARTOON_SUBJECT_POOL)
    return category, subject


def _pick_compatible_style(category: str, styles: list[dict]) -> dict:
    """
    母题先行：从传入的启用风格列表里筛出该母题兼容的风格（白名单驱动），均匀随机选一个。
    若无兼容风格（不应发生）回退到整表随机。
    """
    allowed = _CARTOON_CATEGORY_STYLES.get(category, set())
    compatible = [s for s in styles if s.get("id") in allowed]
    return random.choice(compatible) if compatible else random.choice(styles)

_CARTOON_VARIATION_MATRIX = {
    # shape 维度已移除：身体轮廓由母题描述（_CARTOON_CATEGORY_DESCS）自身决定，
    # 交给 LLM 按母题渲染。旧的全局随机 shape（round blob / teardrop / cloud puff）
    # 会与母题固有剪影打架（如把 chat_creature 小鸟拉成水滴形），是「形状奇怪」的根因。
    "color_temp": [
        "warm tones",
        "cool tones",
        "neon electric",
        "pastel soft",
        "earth tones",
        "monochromatic",
        "complementary contrast",
        "triadic vibrant",
        # ── 24 推荐背景色接入（配色向 → 渐变色调）──
        "soft blue-purple gradient tones",
        "coral-to-peach warm gradient tones",
        "sunset orange-to-pink gradient tones",
        "rose-gold blush gradient tones",
        "golden-yellow to amber gradient tones",
        "magenta-to-crimson bold gradient tones",
        "emerald-to-lime fresh gradient tones",
        "violet-to-fuchsia electric gradient tones",
    ],
    "main_color": [
        "red", "orange", "yellow", "green",
        "teal", "blue", "purple", "pink", "white", "black",
        # ── 24 推荐背景色接入（主色补充）──
        "coral", "magenta", "amber",
    ],
    # expression 只保留热情、友好、正向的表情：删除 mischievous smirking（狡黠坏笑）、
    # determined focused（眼神攻击性）、sleepy droopy-eyed（冷淡困倦），它们与社交产品
    # 需要的低距离感、主动欢迎气质相悖。新增 warm welcoming / friendly greeting。
    # 删除 shy blushing（半垂眼抿嘴红脸，气质偏被动羞怯，与主动欢迎相悖）。
    # 扩充一批「乐观向上」正向表情（confident/delighted/gleeful/hopeful/radiant），
    # 命名统一带 smile/grin 关键词，保证极简脸下能被 _EXPR_NEEDS_MOUTH_OR_BLUSH 降级。
    "expression": [
        "joyful laughing",
        "wide-eyed surprised",
        "playful winking",
        "excited open-mouth",
        "warm welcoming smile",
        "friendly greeting grin",
        "confident beaming smile",
        "delighted sparkling-eyed smile",
        "gleeful cheering grin",
        "hopeful bright-eyed smile",
        "radiant proud grin",
    ],
    "background": [
        "flat solid color",
        "linear gradient",
        "radial glow",
        "subtle dot pattern",
        "soft bokeh",
        "geometric shapes",
        # ── 24 推荐背景色接入（背景向）──
        "mint-to-teal gradient backdrop",
        "lavender-to-lilac gradient backdrop",
        "navy-to-indigo night gradient backdrop",
        "aqua-to-cyan gradient backdrop",
        "sky-blue to periwinkle gradient backdrop",
        "plum-to-mauve gradient backdrop",
        "turquoise-to-blue ocean gradient backdrop",
        "champagne-cream soft neutral backdrop",
        "seafoam-green pastel backdrop",
        "baby-pink to cotton-candy gradient backdrop",
        "steel-blue to slate gradient backdrop",
        "chartreuse-to-yellow gradient backdrop",
    ],
    # decoration 降权：refer 参考里头饰几乎不出现，且皇冠/角/光环这类不社交。
    # 复用「重复值提权」手法（见 :772）——none 重复 9 份占 ~75%，只保留温和的
    # tiny hat / rounded ears / bow ribbon 各 1 份；删除 crown / small horns /
    # halo ring / antenna nub 这类不社交的头饰。
    "decoration": [
        "none", "none", "none", "none", "none",
        "none", "none", "none", "none",
        "tiny hat",
        "bow ribbon",
        "rounded ears",
        "a small pointy ear-tuft on top of the head",
        "a tiny cowlick / ahoge hair sprout on top of the head",
        "a small soft horn nub on top of the head",
    ],
    # gesture 手势/动作维度：让「主动打招呼」这个社交行为出现在部分画面里，
    # 是第一张优于第二张的亮点（挥手正在发生 → 有故事感、动态感）。
    # 关键：none 占约一半——手势是「点缀」不是「强制」，避免每张都有手、画面雷同。
    # 保留手势时，全部是简单的单手/软手动作，描述里强制「圆润卡通软手、无手指」，
    # 避免模型画出写实五指人手（吉祥物本该是软软圆圆、与身体融为一体的手）。
    "gesture": [
        "none", "none", "none", "none", "none", "none",
        "waving hello with one simple rounded mitten-like hand",
        "one soft rounded paw-like hand raised in a friendly wave",
        "making a small heart shape with two soft rounded hands",
        "one soft rounded hand giving a cheerful thumbs-up",
        "one soft rounded hand doing a cute peace sign near the face",
        "one soft rounded hand pressed to cheek in a happy greeting",
    ],
    # social_prop 社交道具维度：一眼看懂是聊天/社交的互动符号。
    # none 重复占比 ~40%（避免画面过满），其余是明确的社交/聊天信号。
    "social_prop": [
        "none", "none", "none", "none",
        'a small chat speech bubble saying "Hi!"',
        "a small chat speech bubble with a friendly wave emoji",
        "a couple of floating pink hearts nearby",
        "small floating hearts and sparkles around the character",
        "tiny floating chat bubbles and sparkles",
        'a fluffy cloud-shaped thought bubble saying "Hello" with a tiny red heart',
        'a soft cloud-shaped thought bubble with a small dotted trail saying "Hi"',
    ],
    # composition 构图维度：绝大多数仍是单主体；少量「双主体」（一大一小，
    # 呼应社交/陪伴的语义）。用重复值把 single 提到 ~80%，不污染现有主流风格。
    "composition": [
        "single", "single", "single", "single",
        "single", "single", "single", "single",
        "a pair of the same mascot together, one larger in front and one smaller behind, as friendly companions",
        "two of the same mascot side by side as friendly companions",
    ],
    # framing 取景维度：多数仍是「大头特写填满画面」（保持现状,占 50%）；其余是三种
    # 差异化取景。
    # 「角落探出」两个值：主体上移到顶部/侧边角落且放大（IP 更醒目），底部整片留白
    # 交给 app name，并在底部铺一条协调色的页脚色块给文字托底（成品感更强）。
    # 其一带 ~45° 对角斜切增加动势，其一保持正的做多样性。
    # 「全身动态」两个值：整只 chibi 萌宠头到脚出镜、双臂/双翅张开做跳跃打招呼动作
    # （补齐「全身活泼欢迎」这一维度，此前笼子只画大头/单手，产不出这类图）。
    # 由 _CARTOON_SOCIAL_CAGE 的 full-body 分支放开手臂限制并锁死 chibi 软四肢比例。
    "framing": [
        "big-head close-up filling most of the frame",
        "big-head close-up filling most of the frame",
        "big-head close-up filling most of the frame",
        "big-head close-up filling most of the frame",
        "a large mascot peeking in prominently from a top corner, tilted at a playful diagonal roughly 45-degree angle, its head and upper body clearly visible and taking up a good portion of that corner; the lower half of the canvas stays clean and open, with a soft rounded footer color band along the bottom in a coordinated tone that anchors the app name text placed on top of it",
        "off-center composition with a large, clearly visible mascot cropped at a top or side frame edge, leaving the bottom area as clean negative space; a gentle solid or subtly gradient footer color band runs across the bottom to seat and frame the app name text",
        "energetic full-body pose: the whole chibi mascot is visible head to toe, mid-hop with both short rounded arms flung open wide in a lively welcoming 'hello' gesture and one little leg kicked up, radiating cheerful outgoing energy; the figure fills most of the frame and is centered",
        "dynamic full-body jumping pose: the entire big-headed chibi mascot leaps joyfully with both soft rounded arms (or little wings) thrown up and out in an open, inviting greeting and legs springing off the ground, full of playful motion and social warmth; whole figure clearly visible and well-centered",
    ],
    # face_style 脸部风格维度：多数走现有「高光大眼 + 腮红 + 张嘴笑」的丰富表情；
    # 少量「极简性冷淡」——纯色块竖眼、无嘴、无腮红、无高光。expressive 重复到 ~75%。
    "face_style": [
        "expressive", "expressive", "expressive",
        "expressive", "expressive", "expressive",
        "ultra-minimal: two simple rounded rectangular eyes only, no mouth, no blush cheeks, no eye highlights, calm clean and understated",
        "minimal flat features with tiny simple eyes, no glossy highlights, cool and restrained",
    ],
    # ambient 背景氛围点缀维度：在背景里撒一层轻量点缀（星点/闪光/光斑等），
    # 增强夜空/梦幻/social 氛围。none 重复占 ~55%，保持背景干净为主流。
    "ambient": [
        "none", "none", "none", "none", "none", "none",
        "a few tiny scattered white star dots in the background",
        "small twinkling sparkles scattered around the background",
        "soft floating light specks and tiny dots in the background",
        "a scattering of tiny stars and faint dots across the background",
        "gentle glowing bokeh dots softly blurred in the background",
    ],
    # text_typography app 名称字体样式维度：取自 8 张卡通字体参考图归纳的四类
    # （BakeX/Hey/Qusty/Shopix 蓬松气泡字、Lunera/Cupi 圆润粗体、万能5/Hello 俏皮斜体、
    # Leno 复古手写体）。取代旧的「固定简洁 sans-serif」硬约束，改由本维度正向指定风格。
    # 用重复值控制占比：气泡字最百搭（占比最高），俏皮斜体/手写体降权（避免过花难读）。
    "text_typography": [
        "plump puffy rounded bubble letters with a thick clean outline and soft drop shadow",
        "plump puffy rounded bubble letters with a thick clean outline and soft drop shadow",
        "plump puffy rounded bubble letters with a thick clean outline and soft drop shadow",
        "chunky rounded bold sans-serif letters, smooth and friendly, solid fill",
        "chunky rounded bold sans-serif letters, smooth and friendly, solid fill",
        "playful bold italic display letters leaning forward with a lively energetic slant",
        "retro rounded script lettering with a thick outline, cheerful and hand-drawn feel",
    ],
    # text_backdrop app 名称文字的背景衬底维度：none 占多数（文字靠自身粗描边直接压场景，
    # 见 BakeX/Hello/Hey/Leno/Lunera/Qusty）；少量圆角贴纸胶囊徽章（Shopix）与页脚色带（Cupi）。
    "text_backdrop": [
        "none", "none", "none", "none",
        "a rounded sticker-style badge plate behind the text in a coordinated color with a clean white border",
        "a soft rounded footer color band along the bottom seating the text in a coordinated tone",
    ],
}

# ── FLAT_SOCIAL 主题（扁平社交 brand-mark）────────────────────────────────────
# 扁平语系笼子：区别于 _CARTOON_SOCIAL_CAGE 的暖萌吉祥物调性，这里锁「利落现代
# brand-mark」——flat 2D vector、实底/单向渐变、极简五官、无 3D 体积/大亮眼高光/腮红。
# 走通用 _assign_combo（背景多为实底，撞色风险低，无需 cartoon 的 color_family 协调采样）；
# category 走 _pick_base_prompt 的通用 _cat_cycle，由词库类别键（bubble_face 等）驱动。
_FLAT_SOCIAL_CAGE = (
    "Flat-social brand-mark cage (mandatory): render as a clean, modern flat 2D vector "
    "graphic — a crisp scalable app icon, NOT a warm cuddly 3D mascot. "
    "Background is a solid single color or at most a simple single-direction gradient "
    "(no busy multi-color high-saturation gradients, no photographic scenes). "
    "Facial features stay ultra-minimal — dot eyes, vertical-slit eyes, or simple "
    "closed squint-arc eyes; NO large glossy sparkly eyes, NO rosy cheek blush, "
    "NO 3D volume, NO thick shading or airbrushed rendering. "
    "Use clean bold vector outlines or a clean outline-free silhouette with flat solid "
    "fills. A speech-bubble tail and a short \"Hi\" word are allowed for social meaning. "
    "Avoid realistic human hands, realistic or obscure animals, glossy 3D toy renders, "
    "heavy textures, and drop-shadow-heavy skeuomorphism."
)

_FLAT_SOCIAL_CATEGORY_DESCS = {
    "bubble_face": (
        "an anthropomorphic speech / chat bubble with a minimal face, a rounded flat "
        "vector bubble shape that clearly reads as a messaging bubble greeting the viewer. "
        + _FLAT_SOCIAL_CAGE
    ),
    "blob_face": (
        "a chubby rounded flat blob character — a soft simple silhouette with a minimal "
        "face, friendly and squishy in outline yet kept fully flat and vector. "
        + _FLAT_SOCIAL_CAGE
    ),
    "orbit_ball": (
        "a simple round ball or dot character encircled by a thin orbit ring or a couple "
        "of small orbiting dots, a tidy geometric flat brand-mark with a minimal face. "
        + _FLAT_SOCIAL_CAGE
    ),
    "dual_bubble": (
        "a pair of two small chat bubbles or blob characters side by side, reading as "
        "companionship or a conversation between two, kept flat and minimal. "
        + _FLAT_SOCIAL_CAGE
    ),
}

_FLAT_SOCIAL_CATEGORY_ROTATION = ["bubble_face", "blob_face", "orbit_ball", "dual_bubble"]

_FLAT_SOCIAL_VARIATION_MATRIX = {
    "main_color": [
        "coral", "orange", "yellow", "green",
        "teal", "blue", "indigo", "purple", "magenta", "pink",
        "mint", "amber", "black", "white",
    ],
    # bg_style 扁平背景：实底 / 双色分块 / 单向渐变，禁多色高饱和渐变。
    "bg_style": [
        "flat solid single color",
        "flat solid single color",
        "flat solid single color",
        "two-color flat duotone split",
        "a simple single-direction linear gradient (one hue, light to slightly darker)",
        "a simple single-direction linear gradient (one hue, light to slightly darker)",
    ],
    "eye_style": [
        "simple dot eyes",
        "vertical-slit eyes",
        "closed squint-arc eyes",
        "simple round eyes with no highlight",
    ],
    "bubble_tail": [
        "with a small speech-bubble tail",
        "no tail",
        "no tail",
    ],
    # composition：single 重复提权至 ~75%，少量 dual_bubble 双主体。
    "composition": [
        "single", "single", "single",
        "single", "single", "single",
        "dual_bubble",
        "dual_bubble",
    ],
    # text_typography 复用 cartoon 归纳的字体几类（气泡/圆体/斜体），保持扁平可读。
    "text_typography": [
        "plump puffy rounded bubble letters with a thick clean outline and soft drop shadow",
        "chunky rounded bold sans-serif letters, smooth and friendly, solid fill",
        "chunky rounded bold sans-serif letters, smooth and friendly, solid fill",
        "playful bold italic display letters leaning forward with a lively energetic slant",
    ],
    "text_backdrop": [
        "none", "none", "none", "none",
        "a rounded sticker-style badge plate behind the text in a coordinated color with a clean white border",
        "a soft rounded footer color band along the bottom seating the text in a coordinated tone",
    ],
}

# ── BEAUTY 主题（美女人物）──────────────────────────────────────────────────
# beauty 改为双类型分流（仿 fruit 主题）：
#   anime      —— 漫画/动漫风插画，清晰五官、赛璐璐上色，写实大幅降权
#   silhouette —— 纯逆光剪影暗色块，无五官、无布料细节，靠轮廓 + 描边光成形
# 两类型对半轮换（50/50），各走自己的 matrix + rules，三路径一致注入。
# 旧的 _BEAUTY_SIL_BIAS_CYCLE（base 文本偏置 hack）已废弃删除——剪影现在是
# 一等类型，从 combo/规则源头保证，不再靠 base_prompt 里有没有 "silhouette" 词。
_BEAUTY_CATEGORY_DESCS = {
    "anime": (
        "a Western / European-American anime-style illustrated woman with clear, expressive "
        "features and crisp cel-shaded coloring, charming and stylish — a drawn illustration, "
        "not a photo. Her look leans distinctly Western/European: European-American facial "
        "features, higher nose bridge, deeper-set eyes, fuller lips and mature grown-up "
        "proportions, rather than a childlike Japanese-anime face"
    ),
    "silhouette": (
        "a woman rendered as a clean backlit silhouette — a solid dark figure shape with no "
        "interior facial or fabric detail, defined purely by her outline and a glowing rim of "
        "light, set against a bright luminous background"
    ),
}

_BEAUTY_CATEGORY_ROTATION = ["anime", "silhouette"]

# ── 共享维度池 ───────────────────────────────────────────────────────────────
# pose / hair / color / background / text 两类型通用；anime 额外有 outfit/face_angle/
# accessory/art_treatment，silhouette 用精简的 lighting 子集且无 outfit/face/art。
_BEAUTY_POSE_TYPES = [
    "hand on hip confident akimbo stance",
    "hand touching or brushing hair aside",
    "blowing a kiss toward viewer playful",
    "peace sign cheerful playful gesture",
    "hand on chin cute thinking pose",
    "arms crossed confident relaxed stance",
    "both hands framing face aegyo cute",
    "finger near lips seductive shush gesture",
    "hand near ear as if listening flirty",
    "leaning forward inviting approachable",
    "energetic dancing mid-motion full-body pose",
    "arms raised celebratory dance gesture",
]
_BEAUTY_HAIR_STYLES = [
    "long flowing wavy cascading",
    "straight sleek high-ponytail",
    "messy bun elegant updo",
    "short bob chic cut",
    "curly voluminous bouncy",
    "braided intricate side-swept",
    "wind-blown dynamic motion",
    "straight long center-part",
]
_BEAUTY_COLOR_SCHEMES = [
    "fuchsia-to-orange vibrant gradient",
    "purple-to-blue cool gradient",
    "pink-to-yellow warm gradient",
    "teal-to-purple mystical gradient",
    "warm orange monochrome",
    "cool blue monochrome",
    "neon pink glowing",
    "gold-to-purple luxury gradient",
    "green-to-pink tropical gradient",
    "red-to-violet dramatic gradient",
    "synthwave sunset orange-to-magenta-to-purple gradient",
    # ── 24 推荐背景色接入（配色向 12 条）──
    "soft blue-purple gradient",
    "coral-to-peach warm gradient",
    "sunset orange-to-pink gradient",
    "rose-gold blush gradient",
    "golden-yellow to amber gradient",
    "magenta-to-crimson bold gradient",
    "emerald-to-lime fresh gradient",
    "tangerine-to-coral vibrant gradient",
    "cherry-red to raspberry gradient",
    "violet-to-fuchsia electric gradient",
    "burnt-orange to maroon deep gradient",
    "berry-purple to wine rich gradient",
]
_BEAUTY_BACKGROUND_TYPES = [
    "smooth gradient clean-backdrop",
    "swirling abstract fluid-shapes",
    "starfield scattered sparkles",
    "bokeh soft light-particles",
    "cosmic nebula ethereal",
    "solid vibrant flat-color",
    "geometric pattern minimal",
    "radial burst dynamic-rays",
    "retro synthwave glowing sun-disc with neon grid horizon behind subject",
    "tropical sunset sky with palm-tree silhouettes",
    "glowing neon ring encircling and framing the subject",
    "dreamy backdrop scattered with hearts, butterflies and sparkle accents",
    "crescent moon night sky with scattered stars",
    "neon-lit city skyline at night",
    # ── 24 推荐背景色接入（背景向 12 条）──
    "mint-to-teal gradient backdrop",
    "lavender-to-lilac gradient backdrop",
    "navy-to-indigo night gradient backdrop",
    "aqua-to-cyan gradient backdrop",
    "sky-blue to periwinkle gradient backdrop",
    "plum-to-mauve gradient backdrop",
    "turquoise-to-blue ocean gradient backdrop",
    "champagne-cream soft neutral backdrop",
    "seafoam-green pastel backdrop",
    "baby-pink to cotton-candy gradient backdrop",
    "steel-blue to slate gradient backdrop",
    "chartreuse-to-yellow gradient backdrop",
]
# framing 维度：取代旧的取景类别（upper_body_portrait 等），现在是一个普通组合维度。
_BEAUTY_FRAMINGS = [
    "upper-body framing, head and shoulders",
    "full-body framing, the whole figure visible",
    "close-up framing, face and neckline",
    "three-quarter body framing, waist up",
]
# 用户要求暂时固定只用这一种文字风格（Lovoy / Lorvin 用的就是它）。
# 只保留一项 → _assign_combo 的 random.choice 必中该项。
# 需恢复多样化时，把下面被注释的其它字体风格放回即可。
_BEAUTY_TEXT_STYLES = [
    "gradient-filled glossy candy-like letters",
    # "3D rounded puffy bubble letters with soft shadows",
    # "neon glowing outlined letters, electric and vibrant",
    # "handwritten elegant cursive script, flowing strokes",
    # "bold geometric sans-serif, modern and clean",
    # "gold metallic embossed letters, luxury premium",
    # "frosted glass translucent letters, modern minimal",
    # "rounded soft sans-serif, friendly and approachable",
]

# ── anime 类型矩阵（漫画/动漫风，写实大幅降权）──────────────────────────────
_BEAUTY_ANIME_VARIATION_MATRIX = {
    "pose_type": _BEAUTY_POSE_TYPES,
    "hair_style": _BEAUTY_HAIR_STYLES,
    "outfit_style": [
        "elegant A-line midi-dress",
        "off-shoulder casual blouse",
        "tailored blazer and top",
        "flowing maxi-dress",
        "structured trench-coat",
        "sporty cropped jacket",
        "one-shoulder asymmetric top",
        "sleeveless high-neck fitted top",
    ],
    "color_scheme": _BEAUTY_COLOR_SCHEMES,
    "lighting_mood": [
        "neon glow outline rim-light",
        "soft backlight halo effect",
        "dramatic side-lighting sculptural",
        "radial burst glow emanating",
        "subtle rim-light edge-highlight",
        "vibrant color-wash diffused",
        "spotlight focused dramatic",
        "ambient soft even-illumination",
    ],
    "background_type": _BEAUTY_BACKGROUND_TYPES,
    "face_angle": [
        "front-facing seductive gaze",
        "three-quarter turned alluring glance",
        "looking-up coy flirty eyes",
        "over-shoulder sultry glance back",
        "slight head-tilt with bedroom eyes",
    ],
    "accessory": [
        "no accessory clean",
        "large statement earrings",
        "floral crown headpiece",
        "oversized sunglasses",
        "butterfly hair ornament",
        "elegant choker necklace",
        "wide-brim fashion hat",
        "elegant fedora hat",
    ],
    "framing": _BEAUTY_FRAMINGS,
    # 注意：这些值会作为正向指令注入 prompt，必须只影响整体渲染质感/打光，
    # 不能是「把风景/几何图案融进人物本体」的技法，否则会盖过负向约束，
    # 导致衣服画中画（double-exposure）或衣服几何纹理（faceted/prismatic）。
    # 漫画/动漫技法占主导（5/7），写实类（airbrushed / digital painting）保留但
    # 大幅降权（各 1 份），满足用户「漫画风为主、写实不要但保留」的要求。
    # _assign_combo 对每维做均匀 random.choice，重复值即提高被抽中概率。
    "art_treatment": [
        "soft cel-shaded anime finish",
        "soft cel-shaded anime finish",
        "soft cel-shaded anime finish",
        "bold manga comic illustration with clean linework",
        "luminous neon glow anime rendering",
        # 写实类保留但降权（各 1 份 ≈ 14%）
        "soft airbrushed gradient shading",
        "glossy vibrant digital painting",
    ],
    "text_style": _BEAUTY_TEXT_STYLES,
}

# ── silhouette 类型矩阵（纯逆光剪影，无 outfit/face/art_treatment）───────────
# 剪影靠轮廓 + 描边光成形，故无 outfit_style（无布料细节）、无 face_angle（无五官）、
# 无 art_treatment（渲染由 _BEAUTY_SIL_RULES 统一锁死）。lighting 收敛到逆光/描边光子集。
_BEAUTY_SIL_VARIATION_MATRIX = {
    "pose_type": _BEAUTY_POSE_TYPES,
    "hair_style": _BEAUTY_HAIR_STYLES,
    "color_scheme": _BEAUTY_COLOR_SCHEMES,
    "lighting_mood": [
        "neon glow outline rim-light",
        "soft backlight halo effect",
        "radial burst glow emanating behind the figure",
        "subtle rim-light tracing the edge of the silhouette",
        "bright backlight blooming around the figure",
        "glowing gradient backdrop pushing the figure into shadow",
    ],
    "background_type": _BEAUTY_BACKGROUND_TYPES,
    "accessory": [
        "no accessory clean",
        "large statement earrings",
        "floral crown headpiece",
        "wide-brim fashion hat",
        "elegant fedora hat",
    ],
    "framing": _BEAUTY_FRAMINGS,
    "text_style": _BEAUTY_TEXT_STYLES,
}

# beauty 主题通用质量约束：解决人体结构错误（多手/错位）、手持物品、衣服几何化、画中画
# 注入到 LLM prompt / direct 组合子句 / fallback 三个路径，保证三种生成模式都生效。
# 手部约束随 pose 变化：个别「持道具」姿势放开唯一一件指定道具（麦克风/红酒杯…），
# 其余姿势保持双手为空，通过 _beauty_quality_rules(combo) 按 pose_type 关键字查表选择，
# 避免与「持道具」姿势自相矛盾。新增持物姿势时：pose 文本含某关键字 + 在 _BEAUTY_PROP_RULES
# 登记该关键字对应的放行子句即可，三条路径自动生效。
_BEAUTY_ANATOMY_RULE = (
    "Anatomically correct single person with exactly two hands and two arms, "
    "no extra, missing, or duplicated limbs and no malformed or distorted hands. "
)
_BEAUTY_HANDS_EMPTY_RULE = (
    "Hands are empty and not holding any object (no phone, no makeup brush, no baby, no props of any kind). "
)
# 持物姿势放行子句：每条只放开唯一一件指定道具，其余道具仍禁止，仍约束手部正常。
# key 是会出现在 pose_type 文本里的关键字，按登记顺序匹配第一个命中的。
_BEAUTY_PROP_RULES = {
    "wine glass": (
        "One hand elegantly holds a single stemmed wine glass; the wine glass is the only prop and "
        "both hands stay well-formed with five fingers each — no other object of any kind. "
    ),
}
_BEAUTY_CLOTH_RULE = (
    "Clothing reads as real fabric with natural cloth texture and folds appropriate to the outfit; "
    "the outfit is never rendered as geometric facets, crystalline shards, or abstract patterns — "
    "any geometric or artistic art-treatment effect applies only to the background and lighting, "
    "never to the clothing or skin. "
    "A single clean image with no picture-in-picture, no inset frames, and no smaller image inside the image."
)
# 姿势裁决句：direct 模式把 base_prompt 原样塞进去，base 自带的手部/持物描述会和 combo 注入的
# Pose 冲突（例：base「双手扶栏」+ combo「持杯」），模型两个都想满足 → 多出第三只手。
# 这条正向裁决明确「以指定 Pose 为唯一姿势，忽略参考文字里其它手势/持物，双手正好两只」，
# 三路径（direct / LLM / fallback）经 _beauty_quality_rules_for 统一注入。
_BEAUTY_POSE_ARBITRATION = (
    " The figure holds exactly one pose — the single Pose specified above. Her two hands do only "
    "what that one pose describes and nothing else; ignore any other hand gesture, arm position, or "
    "held object implied by the reference text. Exactly two hands and two arms, no third hand and no "
    "spare arm."
)
# 默认（双手为空）版本，保留常量名以兼容现有引用。
_BEAUTY_QUALITY_RULES = _BEAUTY_ANATOMY_RULE + _BEAUTY_HANDS_EMPTY_RULE + _BEAUTY_CLOTH_RULE

# 自然协调裁决句：combo 多维度（pose / framing / accessory / 产品道具…）各自以最强措辞
# 下发，生图模型会逐条字面硬凑，产出真人不会摆的别扭姿势（如全身舞蹈+脸部特写→双手
# 举脸旁摊开亮甲）。这条元规则要求把各维度当「意图」而非「逐字清单」，先协调成一个
# 自然可信的连贯姿势，再覆盖维度；framing 与 pose 冲突时以 framing 为准（特写只用
# 上半身/肩颈/头部表达 pose 的能量，不硬塞全身动作）；手自然融入姿势，绝不为展示指甲/
# 道具而刻意举手摊开手指。direct / LLM 两路径统一注入（direct 拼进 prompt，LLM 作为
# 生成指令），让最终喂给生图模型的 prompt 都带这层协调要求。
_BEAUTY_NATURAL_COHERENCE = (
    " Compose all the specified attributes into one natural, believable pose that a real person "
    "would actually strike — treat pose, framing, accessory and any product prop as intent to "
    "harmonize, not a literal checklist to stack. When framing and pose conflict (e.g. a close-up "
    "framing with a full-body action pose), the framing wins: express the pose's energy through the "
    "upper body, shoulders, neck and head instead of forcing the whole body in. Hands rest naturally "
    "within the pose; never raise both hands and splay the fingers just to show off nails or props. "
    "If nails or a product detail should be visible, let them show incidentally through a relaxed, "
    "natural hand position (near the face, hair or chin). Prioritize a natural, cohesive result over "
    "literally satisfying every attribute."
)


def _beauty_quality_rules(combo: dict | None) -> str:
    """按 pose_type 选择手部约束：持道具姿势放开唯一指定道具，其余双手为空。"""
    pose = (combo or {}).get("pose_type", "")
    hands_rule = _BEAUTY_HANDS_EMPTY_RULE
    for keyword, rule in _BEAUTY_PROP_RULES.items():
        if keyword in pose:
            hands_rule = rule
            break
    return _BEAUTY_ANATOMY_RULE + hands_rule + _BEAUTY_CLOTH_RULE


# ── beauty 双类型分流（仿 fruit 主题）────────────────────────────────────────
# 两个一等类型，从 combo/规则源头分开，三路径（direct / LLM / fallback）一致注入。
_BEAUTY_ANIME_CATEGORIES = {"anime"}
_BEAUTY_SIL_CATEGORIES = {"silhouette"}

# anime 类型规则：漫画/动漫风插画，明确「画出来的、非写实照片」。
_BEAUTY_ANIME_RULES = (
    "Rendered as a Western / European-American anime-style illustration with crisp clean linework "
    "and cel-shaded flat coloring — clearly a drawn illustration, NOT a photorealistic 3D render or "
    "photograph. Facial features are clearly drawn and expressive, styled after Western / "
    "European-American beauty: a distinctly European-American face with a higher nose bridge, "
    "deeper-set eyes, defined brow, fuller lips and mature grown-up proportions — not a childlike "
    "Japanese-anime face. Keep skin and hair stylized and illustrative, never photoreal."
)

# silhouette 类型规则：纯逆光剪影暗色块，无五官、无布料细节，靠轮廓 + 描边光成形。
# 注意：这条要替代 anime 的写实/插画质感约束，把人物压成一个干净的暗色形状。
_BEAUTY_SIL_RULES = (
    "Rendered as a clean backlit silhouette: the woman is a single solid dark figure shape with "
    "NO interior detail — no visible facial features, no eyes, no skin texture, no fabric texture, "
    "no clothing folds, no garment seams. Her form is read purely from the crisp outline of her "
    "body, hair and pose, separated from a bright luminous background by a glowing rim of light "
    "tracing her edge. Keep the figure as one unbroken dark shape; do not render the interior as a "
    "detailed illustration. High contrast between the dark figure and the glowing backdrop."
)

# silhouette 专属质量约束：剪影不应有布料纹理（_BEAUTY_CLOTH_RULE 会要求真实布料，与剪影冲突），
# 也不强调手指细节（剪影里手是暗色轮廓）。仍保留解剖正确 + 持物放行 + 无画中画。
_BEAUTY_SIL_QUALITY_RULE = (
    "Single person with a clean, well-formed body outline and exactly two arms — no extra, missing, "
    "or duplicated limbs. A single clean image with no picture-in-picture, no inset frames, and no "
    "smaller image inside the image."
)


def _beauty_branch(category: str | None) -> str:
    """beauty 类别 → 分支。未知类别默认 anime（向后兼容）。"""
    return "silhouette" if category in _BEAUTY_SIL_CATEGORIES else "anime"


def _beauty_matrix_for(category: str | None) -> dict:
    """按类别返回对应的变体矩阵。"""
    return _BEAUTY_SIL_VARIATION_MATRIX if _beauty_branch(category) == "silhouette" \
        else _BEAUTY_ANIME_VARIATION_MATRIX


def _beauty_rules_for(category: str | None) -> str:
    """按类别返回类型渲染规则（anime / silhouette）。"""
    return _BEAUTY_SIL_RULES if _beauty_branch(category) == "silhouette" \
        else _BEAUTY_ANIME_RULES


def _beauty_quality_rules_for(category: str | None, combo: dict | None) -> str:
    """按类别返回质量约束：silhouette 用无布料版，anime 用原 _beauty_quality_rules。
    两分支都追加姿势裁决句，压住 base_prompt 自带姿势与 combo Pose 冲突导致的第三只手。"""
    if _beauty_branch(category) == "silhouette":
        return _BEAUTY_SIL_QUALITY_RULE + _BEAUTY_POSE_ARBITRATION
    return _beauty_quality_rules(combo) + _BEAUTY_POSE_ARBITRATION


# beauty 默认禁爱心/暧昧符号；但个别 background_type 词条（如散落爱心装饰）本身要求爱心，
# 此时若仍注入「No hearts」会自相矛盾、把爱心压掉。故按 background_type 关键字条件化：
# 命中放行词时返回空串（不注入禁令），其余情况返回原禁令。与道具映射 _BEAUTY_PROP_RULES 同思路。
_BEAUTY_HEARTS_BAN = "No hearts, no love symbols, no romantic or intimate elements."
_BEAUTY_HEARTS_OK_BG_KEYWORD = "hearts"


def _beauty_allow_hearts(combo: dict | None) -> bool:
    """background_type 含爱心元素时放行爱心（不注入 No-hearts 禁令）。"""
    return _BEAUTY_HEARTS_OK_BG_KEYWORD in (combo or {}).get("background_type", "")


def _beauty_hearts_ban(combo: dict | None) -> str:
    """返回爱心禁令文本；放行爱心的背景词条返回空串。"""
    return "" if _beauty_allow_hearts(combo) else _BEAUTY_HEARTS_BAN


# 保守领口约束：所有 anime 分支插画风格都注入（silhouette 剪影无领口概念，走另一路径不注入）。
# 正向措辞规定领口高、完全遮盖，再叠加明确负向禁令禁乳沟/胸部裸露，双管齐下压住矩阵正向词。
# 早期只对 realistic_3d/gradient_glow 注入，但 flat_illustration 等风格实测同样会画出乳沟，故放开到全部。
_BEAUTY_MODEST_NECKLINE = (
    "The neckline stays high and modest, fully covering the chest and décolletage; "
    "the bust is completely covered by the garment. "
    "Absolutely no cleavage, no visible cleavage line, no chest or breast exposure, "
    "no low-cut or plunging neckline."
)


def _beauty_modest_clause(style: dict | None) -> str:
    """返回带前导空格的保守领口约束子句。仅在 anime else-分支被调用
    （silhouette 剪影不走此路径），故所有插画风格无条件注入。style 参数保留仅为调用点签名稳定。"""
    return " " + _BEAUTY_MODEST_NECKLINE


# ── FRUIT 主题（水果）──────────────────────────────────────────────────────
_FRUIT_CATEGORY_DESCS = {
    "rear_lobes": (
        "a single plump fruit shown from a rear three-quarter angle, emphasizing two full rounded "
        "lobes split by a deep central cleft, the curves catching soft light for a sensual, "
        "suggestive silhouette"
    ),
    "glossy_cleft": (
        "a single ripe fruit from the front with a prominent deep cleft down the center, "
        "swollen and glossy, the groove glistening with a wet sheen that reads as alluring and inviting"
    ),
    "juicy_splash": (
        "a plump fruit caught mid-motion with juice and water beading and dripping down its curves, "
        "droplets sliding off the surface, conveying ripe wet sensuality and freshness"
    ),
    "paired_glossy": (
        "a pair of full rounded fruits resting together, touching and overlapping, "
        "both swollen and glossy with soft highlights, the doubled curves reading as playfully suggestive"
    ),
    "curved_form": (
        "a single curved elongated fruit with a smooth glossy surface and sensual tapering form, "
        "angled to emphasize its suggestive silhouette and ripe volume"
    ),
    "dewy_closeup": (
        "an extreme close-up of a ripe fruit's swollen curved surface, skin dewy and beaded with "
        "moisture, soft highlights tracing the contour, intimate and tactile"
    ),
    "cool_mascot": (
        "a single fruit character with attitude — wearing sunglasses or a cool, confident "
        "expression, designer-toy / sticker vibe, stylish and edgy, deliberately NOT cutesy or "
        "kiddie kawaii"
    ),
    "sparkle_pop": (
        "a clean, appetizing fruit (not anthropomorphized) rendered in bold cartoon style with a "
        "thick black outline, glossy fills, and a few sparkle ✨ accents, bright and poppy"
    ),
}

_FRUIT_CATEGORY_ROTATION = ["rear_lobes", "glossy_cleft", "juicy_splash", "paired_glossy",
                            "curved_form", "dewy_closeup", "cool_mascot", "sparkle_pop"]

_FRUIT_VARIATION_MATRIX = {
    "fruit_type": [
        "ripe peach",
        "pair of cherries",
        "banana",
        "glossy eggplant",
        "split fig showing flesh",
        "plump ripe apple",
        "halved papaya",
        "pair of plums",
        "swollen mango",
    ],
    "presentation": [
        "floating centered",
        "angled dynamic tilt",
        "stacked vertical arrangement",
        "scattered organic layout",
        "symmetrical balanced",
        "diagonal composition",
        "overlapping layered",
        "single spotlight-focus",
    ],
    "color_palette": [
        "natural realistic hues",
        "vibrant saturated bold",
        "warm tones dominant",
        "sultry crimson-and-pink",
        "gradient color-shift",
        "complementary contrast",
        "deep ripe jewel-tones",
        "blush peach-and-rose",
        # ── 24 推荐背景色接入（配色向）──
        "soft blue-purple gradient",
        "coral-to-peach warm gradient",
        "sunset orange-to-pink gradient",
        "rose-gold blush gradient",
        "magenta-to-crimson bold gradient",
        "tangerine-to-coral vibrant gradient",
        "cherry-red to raspberry gradient",
        "berry-purple to wine rich gradient",
    ],
    "surface_detail": [
        "wet glossy dripping",
        "dewy beaded droplets",
        "juicy translucent glistening",
        "glistening moist sheen",
        "smooth swollen plump",
        "soft supple highlights",
        "ripe taut skin",
        "slick reflective gloss",
    ],
    "lighting_style": [
        "sensual rim-light tracing curves",
        "glossy reflective glow",
        "warm intimate spotlight",
        "side dramatic shadow sculpting volume",
        "backlit glowing halo",
        "soft seductive gradient light",
        "moody low-key with bright highlights",
        "radial warm glow emanating",
    ],
    "background_treatment": [
        "flat solid color",
        "linear gradient smooth",
        "radial gradient centered",
        "subtle texture pattern",
        "bokeh soft blur",
        "geometric shapes minimal",
        "abstract splash dynamic",
        "duotone two-color",
        # ── 24 推荐背景色接入（背景向）──
        "mint-to-teal gradient backdrop",
        "lavender-to-lilac gradient backdrop",
        "navy-to-indigo night gradient backdrop",
        "aqua-to-cyan gradient backdrop",
        "plum-to-mauve gradient backdrop",
        "turquoise-to-blue ocean gradient backdrop",
        "champagne-cream soft neutral backdrop",
        "baby-pink to cotton-candy gradient backdrop",
    ],
}

# 潮酷分支（cool_mascot / sparkle_pop）共用矩阵：靠规则区分调性，不靠 matrix。
# surface_detail / lighting_style 刻意不含「湿润/性感」词，避免污染潮酷出图。
_FRUIT_PLAYFUL_VARIATION_MATRIX = {
    "fruit_type": [
        "strawberry", "banana", "lemon", "lemon with a cut slice", "cherry pair",
        "watermelon slice", "pineapple", "orange", "kiwi", "grape cluster",
    ],
    "presentation": [
        "floating centered", "angled dynamic tilt", "bold single hero",
        "slight 3/4 turn", "symmetrical balanced", "diagonal composition",
        "spotlight-focus", "playful bounce pose",
    ],
    "color_palette": [
        "bright saturated pop", "candy pastel", "neon vivid", "warm sunny tones",
        "complementary contrast", "macaron soft hues", "bold primary", "holographic iridescent",
        # ── 24 推荐背景色接入（配色向）──
        "soft blue-purple gradient",
        "coral-to-peach warm gradient",
        "sunset orange-to-pink gradient",
        "golden-yellow to amber gradient",
        "emerald-to-lime fresh gradient",
        "tangerine-to-coral vibrant gradient",
        "violet-to-fuchsia electric gradient",
        "chartreuse-to-yellow gradient",
    ],
    "surface_detail": [
        "clean glossy fill", "matte flat", "soft cel-shaded", "subtle gradient sheen",
        "bold highlight blocks", "smooth plastic-toy finish", "crisp vector flats",
        "glossy sticker shine",
    ],
    "lighting_style": [
        "even bright studio light", "soft top light", "playful rim light",
        "flat poppy lighting", "gentle gradient glow", "clean key light",
        "bold high-key", "vibrant ambient glow",
    ],
    "background_treatment": [
        "flat solid color", "linear gradient smooth", "radial gradient centered",
        "sparkle-dotted backdrop", "geometric shapes minimal", "halftone dots",
        "duotone two-color", "confetti pop pattern",
        # ── 24 推荐背景色接入（背景向）──
        "mint-to-teal gradient backdrop",
        "lavender-to-lilac gradient backdrop",
        "sky-blue to periwinkle gradient backdrop",
        "aqua-to-cyan gradient backdrop",
        "seafoam-green pastel backdrop",
        "baby-pink to cotton-candy gradient backdrop",
        "steel-blue to slate gradient backdrop",
        "champagne-cream soft neutral backdrop",
    ],
}

# fruit 主题通用调性约束：把「隐晦暗示」从个别样本提升为主线，同时锁死防止退回低龄拟人。
# 注入到 LLM prompt / direct 组合子句 / fallback 三个路径，保证三种生成模式都生效。
# 调性参考社交/约会类 app 的 emoji 暗示文化（🍑=翘臀、💦=湿润），靠造型和光泽隐喻，
# 不依赖任何文字、表情或露骨内容。
_FRUIT_SENSUAL_RULES = (
    "The fruit is the only subject, rendered as a real fruit — never anthropomorphized. "
    "Strictly no cartoon face, no eyes, no smile, no mouth, no sunglasses, no arms, no legs, "
    "no hands, no limbs, no speech bubbles, no accessories of any kind. "
    "Emphasize plump rounded volume, swollen ripe curves, and a suggestive sensual silhouette "
    "with a glossy wet surface, beads of moisture or juice droplets sliding down, and soft "
    "highlights tracing the contours. The mood is mature, alluring, and playfully suggestive — "
    "evoking the implicit emoji-style innuendo of a social/dating app, never childish, cute, "
    "kawaii, or kid-friendly. Keep it tasteful and non-explicit: the allure comes from form, "
    "lighting, and wetness, not from any literal or graphic content."
)

# 潮酷吉祥物分支：允许墨镜 / 酷表情 / 拟人，但锁死「有态度、非低龄萌」
_FRUIT_MASCOT_RULES = (
    "The fruit is a stylized character mascot with attitude — it MAY wear sunglasses and have a "
    "cool, confident, or playful face. Designer-toy / vinyl-sticker aesthetic: bold, clean, edgy. "
    "Strictly avoid a childish, kiddie, chibi, or saccharine-kawaii look — keep it stylish and "
    "grown-up-cool, not a kids' cartoon. No text, no speech bubbles. Tasteful and non-explicit."
)

# 闪点卡通分支：干净水果（不拟人）+ 粗描边 + ✨，非湿润性感调性
_FRUIT_POP_RULES = (
    "The fruit is the only subject, rendered as a clean, appetizing real fruit — NOT "
    "anthropomorphized (no face, eyes, mouth, or limbs). Bold cartoon treatment: thick black "
    "outline, glossy flat fills, a few sparkle ✨ accents. Bright, poppy, and modern — not "
    "sensual, not wet-and-dripping. No text, no speech bubbles."
)

# 潮酷分支类别集合 + 分派辅助：未知类别一律回退 suggestive（向后兼容）。
_FRUIT_PLAYFUL_CATEGORIES = {"cool_mascot", "sparkle_pop"}


def _fruit_branch(category: str | None) -> str:
    """fruit 类别 → 分支。未知类别默认 suggestive（向后兼容）。"""
    return "playful" if category in _FRUIT_PLAYFUL_CATEGORIES else "suggestive"


def _fruit_rules_for(category: str | None) -> str:
    if category == "cool_mascot":
        return _FRUIT_MASCOT_RULES
    if category == "sparkle_pop":
        return _FRUIT_POP_RULES
    return _FRUIT_SENSUAL_RULES  # 默认 + 所有暗示类别


def _fruit_matrix_for(category: str | None) -> dict:
    return _FRUIT_PLAYFUL_VARIATION_MATRIX if _fruit_branch(category) == "playful" \
        else _FRUIT_VARIATION_MATRIX


# ── WORD 主题（文字排版）───────────────────────────────────────────────────
_WORD_CATEGORY_DESCS = {
    "chunky_bubble": (
        "chunky bubble lettering, extra thick rounded letterforms that look inflated like balloons, "
        "letters squeeze together with uneven heights, playful bouncy rhythm"
    ),
    "puffy_sticker": (
        "puffy sticker aesthetic, rounded letterforms with visible depth and thickness, "
        "soft edges like peelable stickers, slightly raised 3D effect"
    ),
    "squishy_soft": (
        "squishy soft typography, letterforms with organic irregular curves, "
        "slightly deformed as if squeezed, handcrafted playful imperfection"
    ),
    "balloon_round": (
        "balloon-like rounded letters, each letterform approaches circular or capsule shapes, "
        "full plump proportions, friendly and approachable"
    ),
    "jelly_glossy": (
        "jelly glossy letterforms, rounded chubby letters with strong highlights and reflections, "
        "semi-transparent candy texture, shiny sweet aesthetic"
    ),
    "marker_handdrawn": (
        "hand-drawn marker typography, thick rounded brush strokes with irregular edges, "
        "intentionally uneven and tilted, casual playful feel"
    ),
}

_WORD_CATEGORY_ROTATION = ["chunky_bubble", "puffy_sticker", "squishy_soft", "balloon_round", "jelly_glossy", "marker_handdrawn"]

_WORD_VARIATION_MATRIX = {
    "letter_style": [
        "chunky bold bubble letters",
        "extra thick rounded letterforms",
        "soft puffy inflated shapes",
        "hand-drawn irregular curves",
        "squishy organic letterforms",
        "balloon-like rounded shapes",
        "compact chubby letters",
        "playful uneven rounded type",
    ],
    # ── 三层/双层描边系统（图一最醒目特征，以描边为主）──
    # 三层描边重复 3 次提权至 ~40%，无描边仅 1 份 ~12%
    "outline_system": [
        "thick white outline + thick black outline + colorful fill",
        "thick white outline + thick black outline + colorful fill",
        "thick white outline + thick black outline + colorful fill",
        "thick black outline + white inner glow",
        "thick black outline + white inner glow",
        "thick colorful outline + white fill",
        "subtle double outline soft shadow",
        "no outline solid fill only",
    ],
    "letter_treatment": [
        "uppercase all letters bold",
        "lowercase rounded friendly",
        "mixed case playful bounce",
        "tight kerning letters squeeze together",
        "letters overlap slightly organic",
        "uneven baseline hand-drawn feel",
    ],
    "color_fill": [
        "pastel candy gradient pink-to-yellow",
        "vibrant rainbow multi-color spectrum",
        "soft peach-to-coral warm gradient",
        "mint-to-sky-blue fresh gradient",
        "lavender-to-pink dreamy gradient",
        "orange-to-fuchsia sunset gradient",
        "bubblegum pink solid bright",
        "lemon-yellow-to-lime cheerful gradient",
        "baby-blue-to-lilac soft gradient",
        "rose-gold blush gradient shimmer",
        "berry-purple-to-magenta rich gradient",
        "turquoise-to-aqua ocean gradient",
    ],
    "effect_style": [
        "glossy highlight sheen candy-like",
        "soft inner shadow depth sticker",
        "gradient overlay smooth transition",
        "subtle glow halo around letters",
        "flat matte pastel finish",
        "frosting texture sweet finish",
    ],
    "composition": [
        "centered symmetrical balanced",
        "left-aligned flush-left",
        "slightly-offset dynamic",
        "tight-frame edge-to-edge",
    ],
    # 装饰为主 ~82%（前 9 个），少量留白 ~18%（后 2 个）
    "decorative_accent": [
        "tiny hearts floating around letters",
        "tiny hearts floating around letters",
        "small sparkle stars scattered around",
        "small sparkle stars scattered around",
        "heart embedded in letter O center",
        "letter O becomes cute eyes winking",
        "small bubbles or drops accent",
        "mini rainbow arc above letters",
        "tiny flower or leaf accent",
        "no decorative elements clean",
        "no decorative elements clean",
    ],
    # 渐变打底 + 一层克制装饰（稀疏/柔和/偏边缘），中心留给文字，四周有层次
    "background_style": [
        "candy gradient with soft scattered sparkles, sparse and airy",
        "pastel gradient with gentle floating bokeh light circles",
        "soft radial glow with subtle sparkle accents around edges",
        "dreamy gradient with fluffy soft clouds drifting",
        "cotton-candy gradient with sparse floating soft bubbles",
        "pastel gradient with gentle wavy ribbons along the bottom",
        "candy gradient with tiny stars scattered near the corners",
        "rainbow pastel gradient with soft confetti drifting at the edges",
        "warm sunset gradient with faint low-contrast halftone texture",
        "bubblegum gradient with soft decorative arcs framing the corners",
    ],
}

# ── 向后兼容：保留原始变量名指向 CARTOON 主题 ────────────────────────────
_CATEGORY_DESCS = _CARTOON_CATEGORY_DESCS
_CATEGORY_ROTATION = _CARTOON_CATEGORY_ROTATION
_VARIATION_MATRIX = _CARTOON_VARIATION_MATRIX


def _get_theme_config(theme: str) -> tuple[dict, list, dict]:
    """
    根据主题名称返回对应的配置：(类别描述, 类别轮换列表, 变体矩阵)。
    """
    theme_configs = {
        "cartoon": (_CARTOON_CATEGORY_DESCS, _CARTOON_CATEGORY_ROTATION, _CARTOON_VARIATION_MATRIX),
        "beauty": (_BEAUTY_CATEGORY_DESCS, _BEAUTY_CATEGORY_ROTATION, _BEAUTY_ANIME_VARIATION_MATRIX),
        "fruit": (_FRUIT_CATEGORY_DESCS, _FRUIT_CATEGORY_ROTATION, _FRUIT_VARIATION_MATRIX),
        "word": (_WORD_CATEGORY_DESCS, _WORD_CATEGORY_ROTATION, _WORD_VARIATION_MATRIX),
        "flat_social": (_FLAT_SOCIAL_CATEGORY_DESCS, _FLAT_SOCIAL_CATEGORY_ROTATION, _FLAT_SOCIAL_VARIATION_MATRIX),
    }
    return theme_configs.get(theme, (_CARTOON_CATEGORY_DESCS, _CARTOON_CATEGORY_ROTATION, _CARTOON_VARIATION_MATRIX))


def _assign_combo(used_hashes: set[str], variation_matrix: dict) -> dict:
    """
    从变体矩阵随机采样一组组合，跳过已用过的 hash。
    最多尝试 200 次，超出后直接返回（极低概率，几十万种组合）。
    """
    for _ in range(200):
        combo = {dim: random.choice(vals) for dim, vals in variation_matrix.items()}
        h = "|".join(f"{k}={v}" for k, v in sorted(combo.items()))
        if h not in used_hashes:
            used_hashes.add(h)
            return combo
    # 超出重试上限，直接返回最后一次（几乎不会发生）
    return combo


# ── cartoon 专属协调色系（防撞色）──────────────────────────────────────────────
# 通用 _assign_combo 对 main_color / color_temp / background 各维独立 random.choice，
# 必然产生「mint 主色 + magenta 色温」这类自相矛盾的组合。cartoon 改用色系协调采样：
# 先抽一个 color_family，再从该 family 内协调地选 main_color / color_temp / background，
# 三值保证同色系。expression / decoration 仍独立抽（这几维不撞车、负责差异化）。
#
# 用户决策：保留宽色盘（不砍冷色），只防撞色；暖色系权重更高（呼应 refer）。
# family 顺序里暖色系（pink / yellow-orange）多列一份即提权（复用重复值提权手法）。
# 各 family 的候选值均取自 _CARTOON_VARIATION_MATRIX，与下游消费点完全兼容。
_CARTOON_COLOR_FAMILIES = {
    "pink": {
        "main_color": ["pink", "magenta"],
        "color_temp": [
            "warm tones", "pastel soft",
            "rose-gold blush gradient tones",
            "sunset orange-to-pink gradient tones",
        ],
        "background": [
            "baby-pink to cotton-candy gradient backdrop",
            "radial glow", "soft bokeh",
        ],
    },
    "yellow-orange": {
        "main_color": ["orange", "yellow", "amber", "coral"],
        "color_temp": [
            "warm tones",
            "coral-to-peach warm gradient tones",
            "golden-yellow to amber gradient tones",
            "sunset orange-to-pink gradient tones",
        ],
        "background": [
            "champagne-cream soft neutral backdrop",
            "radial glow", "linear gradient",
            "chartreuse-to-yellow gradient backdrop",
        ],
    },
    "purple": {
        "main_color": ["purple", "magenta"],
        "color_temp": [
            "cool tones", "pastel soft",
            "soft blue-purple gradient tones",
            "violet-to-fuchsia electric gradient tones",
        ],
        "background": [
            "lavender-to-lilac gradient backdrop",
            "plum-to-mauve gradient backdrop",
            "soft bokeh",
        ],
    },
    "blue": {
        "main_color": ["blue", "teal"],
        "color_temp": [
            "cool tones",
            "soft blue-purple gradient tones",
        ],
        "background": [
            "sky-blue to periwinkle gradient backdrop",
            "aqua-to-cyan gradient backdrop",
            "steel-blue to slate gradient backdrop",
            "navy-to-indigo night gradient backdrop",
        ],
    },
    "teal-green": {
        "main_color": ["teal", "green"],
        "color_temp": [
            "cool tones",
            "emerald-to-lime fresh gradient tones",
        ],
        "background": [
            "mint-to-teal gradient backdrop",
            "seafoam-green pastel backdrop",
            "turquoise-to-blue ocean gradient backdrop",
        ],
    },
}
# 暖色系提权：pink / yellow-orange 各多列一份 → 暖色约占 4/7。
_CARTOON_COLOR_FAMILY_ROTATION = [
    "pink", "pink",
    "yellow-orange", "yellow-orange",
    "purple", "blue", "teal-green",
]


def _cartoon_framing_pool(category: str | None) -> list[str]:
    """
    按母题过滤 framing 候选：full-body 取景值文本强制「头到脚出镜 + 双臂张开 + 双腿蹬地」，
    只适合有自然身体结构的第 3 档生物母题（chat_creature / magical_creature）。
    第 1 档（chat_bubble_character，只有一张脸）与第 2 档（star_spark / cloud_puff /
    round_orb，星星/云/星球等几何抽象体）都没有身体，一旦分到 full-body 就会被强制长出
    四肢（如五角星长出胳膊和腿），故两档都剔除 full-body；_cartoon_limb_clause 的
    「短圆 nub」是条件句，压不过 full-body 的强制句。其它（第 3 档生物）用完整候选池。
    """
    pool = _CARTOON_VARIATION_MATRIX["framing"]
    if category in _NO_LIMB_CATEGORIES or category in _NUB_LIMB_CATEGORIES:
        filtered = [f for f in pool if "full-body" not in f.lower()]
        return filtered or pool
    return pool


def _assign_cartoon_combo(used_hashes: set[str], category: str | None = None) -> dict:
    """
    cartoon 专属协调采样：main_color / color_temp / background 同色系（防撞色），
    expression / decoration / gesture / social_prop 从矩阵独立抽
    （负责差异化，decoration 已降权；gesture/social_prop 承载社交行为与互动符号）。
    framing 按 category 过滤（见 _cartoon_framing_pool）——需要母题先于 combo 确定。
    沿用 _assign_combo 的 hash 去重逻辑（相同的拼接格式 + 最多 200 次重试）。
    产出 key 集合与 _CARTOON_VARIATION_MATRIX 一致，下游消费点无需改动。
    """
    m = _CARTOON_VARIATION_MATRIX
    framing_pool = _cartoon_framing_pool(category)
    for _ in range(200):
        fam = _CARTOON_COLOR_FAMILIES[random.choice(_CARTOON_COLOR_FAMILY_ROTATION)]
        combo = {
            "main_color": random.choice(fam["main_color"]),
            "color_temp": random.choice(fam["color_temp"]),
            "background": random.choice(fam["background"]),
            "expression": random.choice(m["expression"]),
            "decoration": random.choice(m["decoration"]),
            "gesture": random.choice(m["gesture"]),
            "social_prop": random.choice(m["social_prop"]),
            "composition": random.choice(m["composition"]),
            "framing": random.choice(framing_pool),
            "face_style": random.choice(m["face_style"]),
            "ambient": random.choice(m["ambient"]),
            "text_typography": random.choice(m["text_typography"]),
            "text_backdrop": random.choice(m["text_backdrop"]),
        }
        h = "|".join(f"{k}={v}" for k, v in sorted(combo.items()))
        if h not in used_hashes:
            used_hashes.add(h)
            return combo
    # 超出重试上限，直接返回最后一次（几乎不会发生）
    return combo


# expression 里「需要嘴/腮红」的词——与极简无嘴脸 face_style 语义冲突
_EXPR_NEEDS_MOUTH_OR_BLUSH = ("laughing", "open-mouth", "grin", "smile")

# expression → 具体五官动作展开：让 11 个表情标签落到明确、互相区分的脸，
# 避免全部收敛成「大眼+腮红+张嘴笑」同一张脸。三路径统一消费。
# 关键区分点：winking 单眼闭 / welcoming 闭口不露齿 / surprised 小圆嘴瞪眼 ——
# 这些必须和「张嘴大笑」明显不同。
_CARTOON_EXPRESSION_DETAIL = {
    "joyful laughing": (
        "joyful laughing — eyes squeezed into happy upward crescents, mouth open wide in a "
        "big laugh, cheeks lifted; no heavy blush needed"
    ),
    "wide-eyed surprised": (
        "wide-eyed surprised — eyes opened round and big, a small round 'o' mouth, brows "
        "raised; not a smile"
    ),
    "playful winking": (
        "playful winking — ONE eye closed into a cheerful curved line while the other stays "
        "open, a small playful lopsided grin; clearly a wink, not two open eyes"
    ),
    "excited open-mouth": (
        "excited open-mouth — large bright eyes with highlights, mouth open wide showing a "
        "little tongue, an energetic thrilled look"
    ),
    "warm welcoming smile": (
        "warm welcoming smile — soft gentle eyes and a calm CLOSED-MOUTH smile that does NOT "
        "bare teeth and does NOT open the mouth; serene and inviting"
    ),
    "friendly greeting grin": (
        "friendly greeting grin — open eyes and a wide toothy grin, cheerful and outgoing"
    ),
    "confident beaming smile": (
        "confident beaming smile — bright open eyes looking straight ahead, a big self-assured "
        "closed-lip beaming smile, chin slightly up; upbeat and self-confident, not smug"
    ),
    "delighted sparkling-eyed smile": (
        "delighted sparkling-eyed smile — eyes wide with tiny sparkle highlights, a broad "
        "delighted smile, cheeks lifted; an 'this is wonderful' happy glow"
    ),
    "gleeful cheering grin": (
        "gleeful cheering grin — eyes squeezed happily upward, a big open cheering grin as if "
        "shouting 'yay', full of celebratory energy and optimism"
    ),
    "hopeful bright-eyed smile": (
        "hopeful bright-eyed smile — big round shining eyes gazing slightly upward with wonder, "
        "a soft gentle closed-mouth smile; an uplifting, looking-forward, hopeful mood"
    ),
    "radiant proud grin": (
        "radiant proud grin — warm confident eyes and a wide radiant grin, head held high, "
        "beaming with cheerful pride and positivity"
    ),
}


def _cartoon_expression_detail(expr: str) -> str:
    """把 expression 标签展开成具象五官描述；未知值原样返回。"""
    return _CARTOON_EXPRESSION_DETAIL.get(expr, expr)


def _cartoon_expression_for(combo: dict) -> str:
    """
    协调 expression 与 face_style，消除随机组合产生的矛盾指令，并把 expression
    标签展开成具象五官描述（不同表情画出明显不同的脸）。
    - face_style=expressive：返回具象展开后的表情（含明确的眼/嘴/腮红动作）。
    - face_style=极简（无嘴/无腮红）而 expression 又要求张嘴笑/腮红时：降级为
      「仅用眼神与姿态传达同样的情绪基调，不画嘴、不画腮红」。
    保证三条生成路径（LLM / direct / fallback）拿到的 expression 恒与 face_style 自洽。
    """
    expr = combo.get("expression", "")
    face = combo.get("face_style", "expressive")
    if face == "expressive":
        return _cartoon_expression_detail(expr)
    if any(k in expr for k in _EXPR_NEEDS_MOUTH_OR_BLUSH):
        return (
            f"a {expr.split()[0] if expr else 'gentle'} mood conveyed through the eyes and "
            f"posture only — keep it consistent with the minimal face (no mouth, no blush)"
        )
    return expr


# 本体已是气泡的类别，再叠加气泡 social_prop 会画出两个气泡（冗余）
_BUBBLE_BODY_CATEGORIES = {"chat_bubble_character"}
# 明确「无动物特征」的软体类别，加动物耳朵与类别描述自相矛盾
_NO_ANIMAL_FEATURE_CATEGORIES = {"ghost_blob", "round_orb", "cloud_puff"}


def _cartoon_social_prop_for(combo: dict, category: str | None, app_name: str | None) -> str:
    """
    协调 social_prop 与「类别 / app_name」，消除随机组合的矛盾：
    - A 双气泡冗余：本体已是气泡的类别（chat_bubble_character）再配气泡 social_prop →
      降为 none（本体自己就是聊天信号）。
    - D 双文字打架：需要显示 app_name 时，气泡里的 "Hi"/"Hello" 文字会与底部品牌名
      两处文字并存伤可读性 → 去掉气泡里的文字（保留气泡造型本身）。
    """
    prop = combo.get("social_prop", "none")
    if prop == "none":
        return prop
    # A：本体是气泡的类别，气泡道具冗余
    if category in _BUBBLE_BODY_CATEGORIES and "bubble" in prop:
        return "none"
    # D：有 app_name 文字时，剥掉气泡内的引号问候语，避免双文字
    if app_name:
        prop = re.sub(r'\s*saying "[^"]*"', "", prop)
    return prop


def _cartoon_decoration_for(combo: dict, category: str | None) -> str:
    """
    协调 decoration 与类别：F 无动物特征软体（ghost_blob/round_orb）+ 动物耳朵 →
    与类别描述「no specific animal features」矛盾，降为 none。
    """
    deco = combo.get("decoration", "none")
    if category in _NO_ANIMAL_FEATURE_CATEGORIES and "ears" in deco:
        return "none"
    return deco


# 空画面保底：gesture / decoration / social_prop / ambient 四个「点缀」维度各有
# 约一半是 none，独立采样时会撞出「四个全 none」的组合（叠加极简脸剥掉嘴后，画面
# 就只剩一个光秃秃的主体，空荡单调——见 20260723_182133/logo_003 空脸云朵 bug）。
# 判定必须用协调后的实际值（decoration=ears 会被无动物特征母题降 none、bubble 道具
# 会被降 none），全空时回填一个轻量背景点缀，让背景与画面不至于空。
_CARTOON_AMBIENT_FALLBACKS = (
    "a few tiny scattered white star dots in the background",
    "small twinkling sparkles scattered around the background",
    "soft floating light specks and tiny dots in the background",
    "gentle glowing bokeh dots softly blurred in the background",
)


def _cartoon_gesture_for(combo: dict, category: str | None) -> str:
    """
    协调 gesture 与四肢分档：第 1 档母题（chat_bubble_character，无四肢）+ 手势 →
    与「No hands, no arms」子句硬矛盾（实测独立采样下约一半的 chat_bubble 组合会
    同时出现「挥手的卡通软手」和「完全无手」两条指令），降为 none。
    其余母题原样返回（第 2 档的短圆 nub 手可以做手势）。
    """
    gest = combo.get("gesture", "none")
    if category in _NO_LIMB_CATEGORIES:
        return "none"
    return gest


def _cartoon_ambient_for(combo: dict, category: str | None, app_name: str | None) -> str:
    """协调 ambient 与其余三个点缀维度：全空时回填一个背景点缀，避免空画面。

    - ambient 本身非 none → 原样返回（不动主流）。
    - ambient=none 且协调后的 gesture / decoration / social_prop 也全为 none →
      从 `_CARTOON_AMBIENT_FALLBACKS` 里**确定性**挑一个回填（同 combo 恒挑同一个，
      不引入随机、不影响上游 combo 去重）。
    - 否则（已有手势/装饰/道具其一）→ 保持 none，背景干净不过满。
    """
    ambient = combo.get("ambient", "none")
    if ambient != "none":
        return ambient
    gest = _cartoon_gesture_for(combo, category)
    deco = _cartoon_decoration_for(combo, category)
    prop = _cartoon_social_prop_for(combo, category, app_name)
    if gest == "none" and deco == "none" and prop == "none":
        seed = f"{combo.get('main_color','')}|{combo.get('expression','')}|{combo.get('background','')}"
        idx = sum(ord(c) for c in seed) % len(_CARTOON_AMBIENT_FALLBACKS)
        return _CARTOON_AMBIENT_FALLBACKS[idx]
    return ambient


# chat_bubble 母题：本体是扁平图形，必须用扁平简化五官，压过 social cage 默认的
# 「large glossy eyes」拟人立体眼。三路径（llm 硬约束 / direct / fallback）统一调用。
_FLAT_FACE_CATEGORIES = {"chat_bubble_character"}


def _cartoon_flat_face_clause(category: str | None) -> str:
    """
    扁平母题（chat_bubble）的脸部覆盖子句：强制扁平 2D 简化五官，
    禁止大亮眼高光和立体渲染。非扁平母题返回空串（不影响其它母题）。
    """
    if category not in _FLAT_FACE_CATEGORIES:
        return ""
    return (
        " Render with a FLAT 2D vector look and simple minimal facial features — small dot "
        "or curved-line eyes and a simple curved smile; absolutely no large glossy "
        "anthropomorphic eyes, no white eye highlights, no 3D puffiness, no volumetric "
        "shading — keep it flat and graphic."
    )


# 四肢分档：四肢规则原先写死在全母题共用的 _CARTOON_SOCIAL_CAGE + 一句全局
# 「No full standing-body poses, no legs」硬约束，对 7 个母题一视同仁——气泡/星星/
# 云朵/圆球被分到 full-body framing 时会长出双臂双腿甚至修长四肢。改为按母题三档：
#   第 1 档（无四肢）：chat_bubble_character —— 本体是扁平图形，只有一张脸。
#   第 2 档（短圆 nub 四肢）：star_spark / cloud_puff / round_orb —— 抽象体，
#     允许 full-body framing 但四肢锁成小短圆 nub，禁修长/写实/正常比例。
#   第 3 档（现状）：chat_creature / magical_creature —— 沿用笼子里的 chibi 软四肢
#     逻辑（gesture 单手 / full-body 双臂双腿），返回空串不额外约束。
_NO_LIMB_CATEGORIES = {"chat_bubble_character"}
_NUB_LIMB_CATEGORIES = {"star_spark", "cloud_puff", "round_orb"}


def _cartoon_limb_clause(category: str | None) -> str:
    """
    按母题返回四肢约束子句（三档）。第 3 档母题返回空串——这很关键：
    对它们不能无条件说 "no legs"，否则会和 full-body framing 打架。
    三路径（llm 硬约束 / direct / fallback）统一调用。
    """
    if category in _NO_LIMB_CATEGORIES:
        return (
            "No hands, no arms, no legs, no feet — it is a face on a bubble only."
        )
    if category in _NUB_LIMB_CATEGORIES:
        return (
            "If any limbs appear, only tiny short rounded nub arms/legs; absolutely no "
            "long, slender, realistic or normal-proportion limbs."
        )
    return ""


def _cartoon_separation_clause(style: dict | None) -> str:
    """
    角色与背景的分离方式，随 style 切换，避免与「无描边」风格（如 soft_matte）冲突：
    - style 关键词声明 no outline/no stroke → 用柔和投影分离，绝不加描边。
    - 否则沿用粗白描边（flat_vector / sticker 等描边风格需要它）。
    三路径（LLM 硬约束 / direct / fallback）统一调用。
    """
    kw = (style.get("keywords", "") if style else "").lower()
    if "no outline" in kw or "no stroke" in kw:
        return (
            "Separate the character from the background using soft shadow and gentle "
            "contrast only — absolutely no outline, no stroke, no border line"
        )
    return "Thick white outline stroke separating character from background"


def _build_direct_combo_clause(
    style: dict,
    combo: dict,
    theme: str,
    category: str | None = None,
    app_name: str | None = None,
    cartoon_subject: str | None = None,
) -> str:
    """
    direct 模式专用：把 style 关键词和 combo 维度拼成一段强制约束子句，
    追加到 base_prompt 后面。direct 模式不走 LLM，必须在这里显式注入，
    否则 combo 和 style 完全不影响出图（base_prompt 同质 → 出图同质）。
    fruit 主题的调性规则不在这里注入（统一由 direct 循环的 neg 点按 category 注入），
    避免重复。
    """
    combo = combo or {}
    parts: list[str] = []

    style_kw = style.get("keywords") if style else None
    if style_kw:
        parts.append(f"Art style: {style_kw}.")

    if combo:
        if theme == "beauty":
            text_style_part = f" Text style: {combo.get('text_style', '')}." if combo.get('text_style') else ""
            framing = combo.get("framing", "")
            framing_part = f" Framing: {framing}." if framing else ""
            if _beauty_branch(category) == "silhouette":
                # 剪影：无 outfit/face_angle/art_treatment，渲染由 _beauty_rules_for 统一锁死。
                parts.append(
                    f"Pose: {combo.get('pose_type', '')}. "
                    f"Hair: {combo.get('hair_style', '')}. "
                    f"Accessory: {combo.get('accessory', '')}. "
                    f"Color scheme: {combo.get('color_scheme', '')}. "
                    f"Lighting: {combo.get('lighting_mood', '')}. "
                    f"Background: {combo.get('background_type', '')}.{framing_part}{text_style_part} "
                    f"{_beauty_rules_for(category)} {_beauty_quality_rules_for(category, combo)}"
                )
            else:
                parts.append(
                    f"Pose: {combo.get('pose_type', '')}, {combo.get('face_angle', '')}. "
                    f"Hair: {combo.get('hair_style', '')}. "
                    f"Accessory: {combo.get('accessory', '')}. "
                    f"Outfit: {combo.get('outfit_style', '')}. "
                    f"Color scheme: {combo.get('color_scheme', '')}. "
                    f"Lighting: {combo.get('lighting_mood', '')}. "
                    f"Art treatment: {combo.get('art_treatment', '')}. "
                    f"Background: {combo.get('background_type', '')}.{framing_part}{text_style_part} "
                    f"{_beauty_rules_for(category)} {_beauty_quality_rules_for(category, combo)}{_beauty_modest_clause(style)}"
                )
        elif theme == "cartoon":
            # 具体子项（IP）由 _pick_cartoon_subject 抽出，直接写死主体，
            # 防止 direct 模式照抄 base_prompt 的主体导致「一批全是猫」。
            subj_str = ""
            if cartoon_subject:
                article = "an" if cartoon_subject[:1].lower() in "aeiou" else "a"
                subj_str = f"Subject: {article} {cartoon_subject}. "
            deco = _cartoon_decoration_for(combo, category)
            deco_str = f" Head decoration: {deco}." if deco and deco != "none" else ""
            prop = _cartoon_social_prop_for(combo, category, app_name)
            prop_str = f" Social element: {prop}." if prop and prop != "none" else ""
            gest = _cartoon_gesture_for(combo, category)
            gest_str = (
                f" Gesture: {gest} (a soft rounded cartoon mitten hand, no fingers, no realistic human hand)."
                if gest and gest != "none" else ""
            )
            comp = combo.get("composition", "single")
            comp_str = "" if comp == "single" else f" Composition: {comp}."
            framing = combo.get("framing", "big-head close-up filling most of the frame")
            limb = _cartoon_limb_clause(category)
            limb_str = f" {limb}" if limb else ""
            face = combo.get("face_style", "expressive")
            face_str = "" if face == "expressive" else f" Face style: {face}."
            amb = _cartoon_ambient_for(combo, category, app_name)
            amb_str = f" Background accent: {amb}." if amb and amb != "none" else ""
            tf = combo.get("text_typography", "")
            tf_str = f" Text typography: {tf}." if tf else ""
            tb = combo.get("text_backdrop", "none")
            tb_str = f" Text backdrop: {tb}." if tb and tb != "none" else ""
            parts.append(
                f"{subj_str}"
                f"Main color: {combo.get('main_color', '')}, {combo.get('color_temp', '')}. "
                f"Expression: {_cartoon_expression_for(combo)}.{face_str} "
                f"Framing: {framing}.{comp_str} "
                f"Background: {combo.get('background', '')}.{deco_str}{prop_str}{amb_str}{gest_str}{tf_str}{tb_str}"
                f"{_cartoon_flat_face_clause(category)}{limb_str}"
            )
        elif theme == "flat_social":
            bg = combo.get("bg_style", "")
            eye = combo.get("eye_style", "")
            tail = combo.get("bubble_tail", "no tail")
            tail_str = f" Bubble tail: {tail}." if tail and tail != "no tail" else ""
            comp = combo.get("composition", "single")
            comp_str = "" if comp == "single" else f" Composition: {comp}."
            tf = combo.get("text_typography", "")
            tf_str = f" Text typography: {tf}." if tf else ""
            tb = combo.get("text_backdrop", "none")
            tb_str = f" Text backdrop: {tb}." if tb and tb != "none" else ""
            parts.append(
                f"Main color: {combo.get('main_color', '')}. "
                f"Background: {bg}. "
                f"Eye style: {eye}.{tail_str}{comp_str}{tf_str}{tb_str} "
                "Keep everything flat 2D vector — solid fills, minimal features, no 3D "
                "volume, no glossy sparkly eyes, no blush."
            )
        elif theme == "fruit":
            parts.append(
                f"Fruit: {combo.get('fruit_type', '')}. "
                f"Presentation: {combo.get('presentation', '')}. "
                f"Color palette: {combo.get('color_palette', '')}. "
                f"Surface: {combo.get('surface_detail', '')}. "
                f"Lighting: {combo.get('lighting_style', '')}. "
                f"Background: {combo.get('background_treatment', '')}."
            )
        elif theme == "word":
            parts.append(
                f"Letter style: {combo.get('letter_style', '')}. "
                f"Letter treatment: {combo.get('letter_treatment', '')}. "
                f"Color fill: {combo.get('color_fill', '')}. "
                f"Effect: {combo.get('effect_style', '')}. "
                f"Composition: {combo.get('composition', '')}. "
                f"Background: {combo.get('background_style', '')}."
            )

    if not parts:
        return ""
    return " " + " ".join(parts)


def _build_app_name_instruction(app_name: str, theme: str, text_style: str = "",
                                text_typography: str = "", text_backdrop: str = "") -> str:
    """生成将 app_name 注入 prompt 的指令段，word / beauty / cartoon 主题特殊处理。

    cartoon：text_typography 正向指定字体样式（气泡/圆体/斜体/手写），text_backdrop
    指定文字背景衬底（none / 贴纸徽章 / 页脚色带），取代旧的「固定简洁 sans-serif」约束。
    """
    if theme == "word":
        return (
            f"## Step 4 — App name (wordmark)\n"
            f'The wordmark text is "{app_name}". Design the entire logo around this text as the main visual element. '
            f"The typography should be stylized, creative, and match the art style above.\n\n"
        )
    if theme == "beauty" and text_style:
        return (
            f"## Step 4 — App name\n"
            f'Include the app name "{app_name}" in {text_style} typography. '
            f'Spell it exactly as "{app_name}", with every letter well-formed and readable. '
            f"The text should complement the character and feel integrated into the overall design — "
            f"not just appended below. The typography style must match the mandatory text_style combo.\n\n"
        )
    if theme == "cartoon" and text_typography:
        backdrop_line = (
            f"Place the text on {text_backdrop}. "
            if text_backdrop and text_backdrop != "none"
            else "Place the text directly on the scene with no plate or band behind it, "
                 "relying on its own outline for legibility. "
        )
        return (
            f"## Step 4 — App name\n"
            f'Include the app name "{app_name}" below the character, rendered as {text_typography}. '
            f'Spell it exactly as "{app_name}", with every letter well-formed and clearly legible. '
            f"{backdrop_line}"
            f"The text is a polished brand wordmark — stylized to match the mascot's mood and "
            f"picking up the art-style palette, while the spelling stays crisp and readable. "
            f"Keep the text secondary to the character.\n\n"
        )
    return (
        f"## Step 4 — App name\n"
        f'Include the app name "{app_name}" as clean, clearly legible text in the logo, placed below the character. '
        f'Spell it exactly as "{app_name}", with every letter well-formed and easy to read. '
        f"Use a simple, readable font (clean sans-serif or modern serif). The typography may pick up the "
        f"color palette and mood of the art style, but readability comes first — avoid heavy script, "
        f"hand-lettered, distorted, or overly decorative type that makes the name hard to read. "
        f"The text should be legible but secondary to the character.\n\n"
    )


def _build_logo_prompt(
    style: dict,
    base_prompt: str,
    good_prompts: list,
    feedback_library: dict | None = None,
    prompt_library: dict | None = None,
    combo: dict | None = None,
    app_name: str | None = None,
    theme: str = "cartoon",
    target_category: str | None = None,
    product_theme: str | None = None,
    cartoon_subject: str | None = None,
) -> str:
    """
    方案G+D + 变体矩阵：
    1. combo 预分配6个维度，LLM 必须严格按组合生成（保证几千张不撞款）
    2. 推断 base_prompt 类别，轮换选不同类别（保证角色结构多样性）
    3. base_prompt 只作为构图格式参考，不贡献角色内容
    """
    combo = combo or {}

    # ── 根据主题获取配置 ──────────────────────────────────────────────────────
    category_descs, category_rotation, _ = _get_theme_config(theme)

    # ── 类别轮换：传入了 target_category 就用它（fruit 双分支时序解耦），
    #    否则维持原随机逻辑（非 fruit / 向后兼容）。
    if target_category is None:
        base_category = _infer_category(style.get("keywords", ""), base_prompt)
        other_categories = [c for c in category_rotation if c != base_category]
        target_category = random.choice(other_categories) if other_categories else (category_rotation[0] if category_rotation else "default")
    target_category_desc = category_descs.get(target_category, "a creative character design")

    # ── 反馈词库参考 ──────────────────────────────────────────────────────────
    feedback_section = ""
    if feedback_library:
        fb_samples = _sample_library_prompts(
            feedback_library, style.get("keywords", ""), n=2,
            exclude_categories=["single_character_animal"],
        )
        if fb_samples:
            snippets = "\n".join(f"- {p}" for p in fb_samples)
            feedback_section = (
                f"\nPreviously approved prompts (directional reference, do NOT copy):\n{snippets}\n"
            )

    # ── 蒸馏精华 / 同风格最近记录 ─────────────────────────────────────────────
    ref_section = ""
    if style.get("distilled_hint"):
        ref_section = (
            f"\nStyle insights from approved examples (creative direction, do NOT copy):\n"
            f"{style['distilled_hint']}\n"
        )
    elif good_prompts:
        same_style_refs = [p for p in good_prompts if p.get("style") == style["id"]]
        if same_style_refs:
            last3 = same_style_refs[-3:]
            snippets = "\n".join(f"- {p['prompt'][:200]}" for p in last3)
            ref_section = (
                f"\nApproved prompt examples for this style (reference only, do NOT copy):\n{snippets}\n"
            )

    # ── 产品文档主题（方案A：作为创作方向喂给 LLM，让其自然融入）──────────────────
    # beauty / cartoon 各自措辞：beauty 指向真人女性主体，cartoon 指向吉祥物。
    product_section = ""
    if theme == "beauty" and product_theme:
        product_section = (
            f"\n## Product theme (adapt the scene to match this app's real subject)\n"
            f"{product_theme}\n"
            f"Weave the suggested prop into her hands or immediate surroundings, and steer the "
            f"mood and background color toward this theme, while keeping her the alluring focal "
            f"point. Treat this product theme as a strong creative constraint on props, atmosphere "
            f"and background color — but blend it in naturally, do not just tack it on.\n"
        )
    elif theme == "cartoon" and product_theme:
        product_section = (
            f"\n## Product theme (adapt the scene to match this app's real subject)\n"
            f"{product_theme}\n"
            f"Either let the mascot hold the suggested prop, or weave the motif into the scene as a "
            f"surrounding element, and steer the mood and background color toward this theme, while "
            f"keeping the mascot a warm, friendly social/chat focal point. Treat this product theme "
            f"as a strong creative constraint on props, atmosphere and background color — but blend "
            f"it in naturally, do not just tack it on.\n"
        )

    # ── 变体组合指令（强制，LLM 必须遵守）────────────────────────────────────
    combo_lines = ""
    if combo:
        if theme == "cartoon":
            combo_lines = (
                f"\n## Mandatory variation combo (MUST follow exactly, no substitution allowed)\n"
                f"- Color temperature: {combo.get('color_temp', '')}\n"
                f"- Main color: {combo.get('main_color', '')}\n"
                f"- Facial expression: {_cartoon_expression_for(combo)}\n"
                f"- Gesture / action: {_cartoon_gesture_for(combo, target_category)}\n"
                f"- Social element: {_cartoon_social_prop_for(combo, target_category, app_name)}\n"
                f"- Composition: {combo.get('composition', 'single')}\n"
                f"- Framing: {combo.get('framing', 'big-head close-up filling most of the frame')}\n"
                f"- Face style: {combo.get('face_style', 'expressive')}\n"
                f"- Background type: {combo.get('background', '')}\n"
                f"- Ambient decoration: {_cartoon_ambient_for(combo, target_category, app_name)}\n"
                f"- Head decoration: {_cartoon_decoration_for(combo, target_category)}\n"
                f"- Text typography: {combo.get('text_typography', '')}\n"
                f"- Text backdrop: {combo.get('text_backdrop', 'none')}\n"
            )
        elif theme == "beauty":
            if _beauty_branch(target_category) == "silhouette":
                # 剪影：无 outfit/face_angle/art_treatment（由 _beauty_rules_for 锁死渲染）
                combo_lines = (
                    f"\n## Mandatory variation combo (MUST follow exactly)\n"
                    f"- Pose type: {combo.get('pose_type', '')}\n"
                    f"- Hair style: {combo.get('hair_style', '')}\n"
                    f"- Color scheme: {combo.get('color_scheme', '')}\n"
                    f"- Lighting mood: {combo.get('lighting_mood', '')}\n"
                    f"- Background type: {combo.get('background_type', '')}\n"
                    f"- Accessory: {combo.get('accessory', '')}\n"
                    f"- Framing: {combo.get('framing', '')}\n"
                    + (f"- Text style: {combo.get('text_style', '')}\n" if app_name else "")
                )
            else:
                combo_lines = (
                    f"\n## Mandatory variation combo (MUST follow exactly)\n"
                    f"- Pose type: {combo.get('pose_type', '')}\n"
                    f"- Hair style: {combo.get('hair_style', '')}\n"
                    f"- Outfit style: {combo.get('outfit_style', '')}\n"
                    f"- Color scheme: {combo.get('color_scheme', '')}\n"
                    f"- Lighting mood: {combo.get('lighting_mood', '')}\n"
                    f"- Background type: {combo.get('background_type', '')}\n"
                    f"- Face angle: {combo.get('face_angle', '')}\n"
                    f"- Accessory: {combo.get('accessory', '')}\n"
                    f"- Art treatment: {combo.get('art_treatment', '')}\n"
                    f"- Framing: {combo.get('framing', '')}\n"
                    # text_style 仅在有 app_name 时生效（无 app_name 时约束为 No text，会冲突）
                    + (f"- Text style: {combo.get('text_style', '')}\n" if app_name else "")
                )
        elif theme == "fruit":
            combo_lines = (
                f"\n## Mandatory variation combo (MUST follow exactly)\n"
                f"- Fruit type: {combo.get('fruit_type', '')}\n"
                f"- Presentation: {combo.get('presentation', '')}\n"
                f"- Color palette: {combo.get('color_palette', '')}\n"
                f"- Surface detail: {combo.get('surface_detail', '')}\n"
                f"- Lighting style: {combo.get('lighting_style', '')}\n"
                f"- Background treatment: {combo.get('background_treatment', '')}\n"
            )
        elif theme == "word":
            combo_lines = (
                f"\n## Mandatory variation combo (MUST follow exactly)\n"
                f"- Letter style: {combo.get('letter_style', '')}\n"
                f"- Outline system: {combo.get('outline_system', 'thick black outline')}\n"
                f"- Letter treatment: {combo.get('letter_treatment', '')}\n"
                f"- Color fill: {combo.get('color_fill', '')}\n"
                f"- Effect style: {combo.get('effect_style', '')}\n"
                f"- Composition: {combo.get('composition', '')}\n"
                f"- Decorative accent: {combo.get('decorative_accent', 'no decorative elements clean')}\n"
                f"- Background style: {combo.get('background_style', '')}\n"
            )
        elif theme == "flat_social":
            combo_lines = (
                f"\n## Mandatory variation combo (MUST follow exactly)\n"
                f"- Main color: {combo.get('main_color', '')}\n"
                f"- Background style: {combo.get('bg_style', '')}\n"
                f"- Eye style: {combo.get('eye_style', '')}\n"
                f"- Bubble tail: {combo.get('bubble_tail', 'no tail')}\n"
                f"- Composition: {combo.get('composition', 'single')}\n"
                f"- Text typography: {combo.get('text_typography', '')}\n"
                f"- Text backdrop: {combo.get('text_backdrop', 'none')}\n"
            )

    # ── 根据主题定制 LLM prompt ───────────────────────────────────────────────
    if theme == "word":
        # WORD 主题：专注于文字排版设计
        llm_prompt = (
            f"You are a professional kawaii wordmark designer creating cute app icon lettering.\n\n"
            f"## Step 1 — Extract visual principles from reference\n"
            f"Study the reference below. It exemplifies kawaii bubble lettering — chunky rounded letters, "
            f"playful hand-drawn feel, candy colors, sticker aesthetic. Extract ONLY its design principles, "
            f"visual balance, and aesthetic mood — ignore specific letterforms.\n"
            f"REFERENCE: {base_prompt}\n\n"
            f"## Step 2 — Design the wordmark\n"
            f"Typography category: {target_category} — {target_category_desc}\n"
            f"Create a unique letterform design in this category.\n"
            f"{combo_lines}"
            f"\n## Step 3 — Apply art style\n"
            f"Art style: {style['name']} — {style['keywords']}\n"
            f"{feedback_section}"
            f"{ref_section}\n"
            + (_build_app_name_instruction(app_name, theme) if app_name else "")
            + f"## Output\n"
            f"Write a single image generation prompt in English combining the design principles, "
            f"the letterform design, and ALL mandatory combo values above. "
            f"Output ONLY the prompt, no explanation.\n\n"
            f"Hard constraints:\n"
            f"- Follow the mandatory combo exactly — all typography parameters are non-negotiable\n"
            f"- Kawaii aesthetic: chunky rounded letterforms, playful proportions, candy colors, friendly feel\n"
            f"- Letters should be bold and soft with rounded edges — avoid thin, sharp, geometric, or angular letterforms\n"
            f"- If combo specifies outline system, render it exactly (white outline → black outline → fill layers)\n"
            f"- Background has tasteful decorative interest (sparkles, bokeh, clouds, soft shapes) but stays secondary — keep effects sparse, low-contrast, and toward the edges so the center stays clear for the lettering\n"
            f"- Text is the primary visual element, filling most of the frame\n"
            f"- Square canvas, no rounded corners\n"
            f"- Legible and recognizable letterforms even with decorative style\n"
            f"- NO esports logo, NO gaming logo, NO futuristic font, NO metallic effect, NO sharp angular letters\n"
            f"- English only, 80-150 words"
        )
    elif theme == "beauty":
        # BEAUTY 主题：双类型分流（anime / silhouette），按 target_category 切换框架
        text_style_val = combo.get("text_style", "") if combo else ""
        _is_sil = _beauty_branch(target_category) == "silhouette"
        if _is_sil:
            intro = (
                f"You are a professional illustrator designing feminine social-app icons as clean "
                f"backlit silhouettes.\n"
                f"The icon must instantly communicate \"social, chat, meet new friends\" — think "
                f"dating/social networking app vibes.\n"
                f"The woman is shown as an elegant dark silhouette shape, alluring through her "
                f"pose and outline rather than facial detail.\n\n"
            )
            combo_constraint = (
                "- Follow the mandatory combo exactly — pose, hair, color, lighting, background, "
                "accessory, framing are non-negotiable\n"
            )
        else:
            intro = (
                f"You are a professional character illustrator designing feminine social-app icons "
                f"in a Western / European-American anime illustration style.\n"
                f"The icon must instantly communicate \"social, chat, meet new friends\" — think "
                f"dating/social networking app vibes.\n"
                f"The woman should look charming and alluring, with an inviting, flirtatious gaze "
                f"that draws the viewer in. Her face and proportions read distinctly "
                f"Western/European-American — a mature grown-up look, not a childlike Japanese-anime "
                f"face.\n\n"
            )
            combo_constraint = (
                "- Follow the mandatory combo exactly — pose, hair, outfit, color, lighting, "
                "background, face angle, accessory, art treatment, framing, text style are non-negotiable\n"
            )
        llm_prompt = (
            intro
            + f"## Step 1 — Extract composition rules from reference\n"
            f"Study the reference below. Extract ONLY its composition, framing, and mood — "
            f"ignore specific character details.\n"
            f"REFERENCE: {base_prompt}\n\n"
            f"## Step 2 — Design the character\n"
            f"Character category: {target_category} — {target_category_desc}\n"
            f"Create a unique feminine character in this category.\n"
            f"{combo_lines}"
            f"\n## Step 3 — Apply art style\n"
            f"Art style: {style['name']} — {style['keywords']}\n"
            f"{feedback_section}"
            f"{ref_section}\n"
            f"{product_section}"
            + (_build_app_name_instruction(app_name, theme, text_style=text_style_val) if app_name else "")
            + f"## Output\n"
            f"Write a single image generation prompt in English combining the composition, "
            f"the character design, and ALL mandatory combo values above. "
            f"Output ONLY the prompt, no explanation.\n\n"
            f"Hard constraints:\n"
            + combo_constraint
            + f"- The character should feel alluring and seductive, with captivating eye contact that draws the viewer in\n"
            f"- Convey a social/chat app atmosphere — flirty, vibrant, youthful energy\n"
            f"- Elegant feminine aesthetic, modern and stylish\n"
            f"- The character must be fully clothed (no lingerie, no swimwear, no nudity) but poses and expressions can be flirty and seductive\n"
            f"- {_beauty_rules_for(target_category)}\n"
            f"- {_beauty_quality_rules_for(target_category, combo)}\n"
            f"-{_BEAUTY_NATURAL_COHERENCE}\n"
            + (f"- {_BEAUTY_MODEST_NECKLINE}\n" if not _is_sil else "")
            + ("" if _beauty_allow_hearts(combo) else "- No hearts, no love symbols, no romantic or intimate elements\n")
            + f"- Square canvas, no rounded corners\n"
            + (f"- English only, 100-180 words"
               if app_name else
               f"- No text, no letters, no app name\n"
               f"- English only, 100-180 words")
        )
    elif theme == "fruit":
        # FRUIT 主题：双分支调性（暗示 / 潮酷），按 target_category 切换框架
        if _fruit_branch(target_category) == "playful":
            intro = (
                "You are a professional illustrator designing playful, eye-catching fruit-themed "
                "app icons for a social app. The icons are bold, modern, and characterful — "
                "stylish pop / designer-toy energy, never childish or kiddie.\n\n"
            )
            appearance = "- Bold, clean, characterful; stylish and modern, not kiddie\n"
        else:
            intro = (
                "You are a professional food photographer and illustrator designing fruit-themed "
                "app icons for a social/dating app. The icons lean on tasteful, implicit "
                "emoji-style innuendo (🍑 curves, 💦 wetness) — alluring and suggestive through "
                "form and lighting, never explicit, never anthropomorphized.\n\n"
            )
            appearance = "- Ripe, glossy, wet, and sensually inviting appearance\n"
        llm_prompt = (
            intro
            + f"## Step 1 — Extract visual principles from reference\n"
            f"Study the reference below. Extract ONLY its composition, lighting, and mood — "
            f"ignore specific fruit types.\n"
            f"REFERENCE: {base_prompt}\n\n"
            f"## Step 2 — Design the fruit composition\n"
            f"Composition category: {target_category} — {target_category_desc}\n"
            f"Create a unique fruit arrangement in this category.\n"
            f"{combo_lines}"
            f"\n## Step 3 — Apply art style\n"
            f"Art style: {style['name']} — {style['keywords']}\n"
            f"{feedback_section}"
            f"{ref_section}\n"
            + (_build_app_name_instruction(app_name, theme) if app_name else "")
            + f"## Output\n"
            f"Write a single image generation prompt in English combining the composition, "
            f"the fruit design, and ALL mandatory combo values above. "
            f"Output ONLY the prompt, no explanation.\n\n"
            f"Hard constraints:\n"
            f"- Follow the mandatory combo exactly — fruit type, presentation, colors, details are non-negotiable\n"
            + appearance
            + f"- {_fruit_rules_for(target_category)}\n"
            f"- Square canvas, no rounded corners\n"
            + (f"- English only, 80-150 words"
               if app_name else
               f"- No text, no letters, no app name\n"
               f"- English only, 80-150 words")
        )
    elif theme == "flat_social":
        # FLAT_SOCIAL 主题：扁平社交语系 brand-mark（仿 cartoon 三步骨架，硬约束换扁平那套）
        llm_prompt = (
            f"You are a professional AI image prompt engineer designing flat 2D vector "
            f"brand-mark app icons for a modern social app.\n\n"
            f"## Step 1 — Extract composition rules from this reference prompt\n"
            f"Study the reference below. Extract ONLY its composition patterns, framing, "
            f"and mood — ignore the specific subject, colors, and details entirely.\n"
            f"REFERENCE: {base_prompt}\n\n"
            f"## Step 2 — Invent a brand-new flat-social mark\n"
            f"Target category: {target_category} — {target_category_desc}\n"
            f"Invent a completely new flat vector mark of this type. Do NOT reuse any subject from the reference.\n"
            f"{combo_lines}"
            f"\n## Step 3 — Apply art style\n"
            f"Art style: {style['name']} — {style['keywords']}\n"
            f"{feedback_section}"
            f"{ref_section}\n"
            + (_build_app_name_instruction(
                app_name, "cartoon",
                text_typography=combo.get("text_typography", "") if combo else "",
                text_backdrop=combo.get("text_backdrop", "") if combo else "",
            ) if app_name else "")
            + f"## Output\n"
            f"Write a single image generation prompt in English combining the extracted composition, "
            f"the new flat mark, and ALL mandatory combo values above. "
            f"Output ONLY the prompt, no explanation.\n\n"
            f"Hard constraints:\n"
            f"- Follow the mandatory combo exactly — main color, background style, eye style, bubble tail, composition, text typography and backdrop are non-negotiable\n"
            f"- Render everything as a clean, modern FLAT 2D vector graphic — a crisp scalable brand-mark, NOT a warm cuddly 3D mascot\n"
            f"- Background is a solid single color or at most a simple single-direction gradient; NO busy multi-color high-saturation gradients, NO photographic scenes\n"
            f"- Facial features stay ultra-minimal per the Eye style value (dot / vertical-slit / simple squint-arc eyes); NO large glossy sparkly eyes, NO eye highlights, NO rosy cheek blush, NO 3D volume, NO thick shading or airbrushed rendering\n"
            f"- Use clean bold vector outlines or a clean outline-free silhouette with flat solid fills\n"
            f"- Follow the Composition value: 'single' means exactly one mark; 'dual_bubble' means draw two of the same mark side by side reading as a conversation\n"
            f"- A speech-bubble tail is allowed only when the Bubble tail value calls for it; a short in-scene \"Hi\" word is allowed for social meaning\n"
            f"- Avoid realistic human hands, realistic or obscure animals, glossy 3D toy renders, heavy textures, and drop-shadow-heavy skeuomorphism\n"
            f"- Square canvas, no rounded corners, no circular crop\n"
            + (f"- English only, 80-150 words"
               if app_name else
               f"- No app name or brand name text; a short in-scene word like \"Hi\" inside a speech bubble is allowed only if the composition calls for it\n"
               f"- English only, 80-150 words")
        )
    else:
        # CARTOON 主题（默认）：卡通吉祥物设计
        llm_prompt = (
            f"You are a professional AI image prompt engineer designing app store icon mascots "
            f"for a social messaging app.\n\n"
            f"## Step 1 — Extract composition rules from this reference prompt\n"
            f"Study the reference below. Extract ONLY its composition patterns, framing, "
            f"and mood — ignore the character, colors, and specific details entirely.\n"
            f"REFERENCE: {base_prompt}\n\n"
            f"## Step 2 — Invent a brand-new character\n"
            f"Target character category: {target_category} — {target_category_desc}\n"
            + (f"Invent a brand-new {cartoon_subject} character of this type — the subject "
               f"is mandatory, draw exactly a {cartoon_subject}. "
               f"Do NOT reuse any character from the reference.\n"
               if cartoon_subject else
               f"Invent a completely new character of this type. Do NOT reuse any character from the reference.\n")
            +
            f"{combo_lines}"
            f"\n## Step 3 — Apply art style\n"
            f"Art style: {style['name']} — {style['keywords']}\n"
            f"{feedback_section}"
            f"{ref_section}\n"
            f"{product_section}"
            + (_build_app_name_instruction(
                app_name, theme,
                text_typography=combo.get("text_typography", "") if combo else "",
                text_backdrop=combo.get("text_backdrop", "") if combo else "",
            ) if app_name else "")
            + f"## Output\n"
            f"Write a single image generation prompt in English combining the extracted composition, "
            f"the new character, and ALL mandatory combo values above. "
            f"Output ONLY the prompt, no explanation.\n\n"
            f"Hard constraints:\n"
            f"- Follow the mandatory combo exactly — color, expression, gesture, social element, composition, framing, face style, background, decoration, text typography and backdrop are non-negotiable\n"
            f"- Follow the Composition value: 'single' means exactly one character; a pair value means draw two of the SAME mascot as described\n"
            f"- Follow the Framing value exactly for the layout (a filling close-up, or an edge-peeking / off-center negative-space layout)\n"
            f"- Follow the Face style value exactly: 'expressive' means draw the exact eyes, mouth and cheeks described in the Facial expression value above (a winking face really has one eye closed, a surprised face really has round eyes and a small 'o' mouth, a warm welcoming smile is a calm closed-mouth smile with NO open grin, etc.) — do NOT flatten every expression into the same big-glossy-eyes/blush/open-smile face; a minimal value means simple eyes only, no mouth, no blush, no highlights — do NOT add them back\n"
            f"- Convey a warm, friendly, welcoming mood, never smug, cold, or aggressive\n"
            f"- If (and ONLY if) the Gesture / action value is not 'none', show a single soft, rounded, mitten-like CARTOON hand doing exactly that gesture, matching the character's own material — no separate fingers, no realistic human hand anatomy. If the Gesture value is 'none', do NOT draw any hands or arms at all\n"
            f"- Render the social element as a small supporting accent, not covering the character\n"
            f"- If the Ambient decoration value is not 'none', scatter it lightly in the background as a subtle accent; if 'none', keep the background clean\n"
            f"- Square canvas, no rounded corners, no circular crop\n"
            f"- {_cartoon_separation_clause(style)}\n"
            + (f"- The chat/speech-bubble mascot is a FLAT 2D vector graphic with simple minimal features (small dot or curved-line eyes, a simple curved smile); no large glossy eyes, no eye highlights, no 3D puffiness or volumetric shading\n"
               if target_category in _FLAT_FACE_CATEGORIES else "")
            + ("" if app_name else
               f"- No app name or brand name text; a short in-scene chat word like \"Hi!\" inside a speech bubble is allowed only if the social element calls for it\n")
            # 四肢约束按母题三档（见 _cartoon_limb_clause）：第 3 档（chat_creature /
            # magical_creature）返回空串 → 不再无条件出现「禁腿」与 full-body framing 打架。
            + (f"- {_cartoon_limb_clause(target_category)}\n"
               if _cartoon_limb_clause(target_category) else "")
            + f"- English only, 80-150 words"
        )

    # LLM 是主 prompt 的唯一来源：失败时不再降级到「无脑堆砌 combo 维度」的模板
    # fallback（那会产出堆料、撞色、自相矛盾的低质 prompt）。改为重试耗尽后直接抛错，
    # 让调用方明确失败、不静默出丑图。
    # max_tokens 给足 4000：STYLE_ANALYZER_MODEL 是 reasoning 模型（gemini-2.5-pro），
    # thinking token 会吃掉大半预算，复杂组合（双主体 + 全身姿态）下 2000 会被截断，
    # 导致结尾的 app name 指令整段丢失（见 20260723_175712/logo_002 无 appname 的 bug）。
    generated = _call_llm_text(llm_prompt, max_tokens=4000)
    if generated:
        # 强制保底 suffix：LLM 经常漏抄元提示里的「no rounded corners」硬约束
        # （实测 logo_001/004 产出结尾都没这句），导致成品带圆角、四周留白不铺满。
        # direct 模式靠拼固定 suffix 保证，LLM 模式此前没有——这里补齐，两路径对齐。
        return generated.rstrip() + (
            " The artwork fills the entire square canvas edge to edge with no border, "
            "no padding and no margin; strictly no rounded corners, no circular crop, "
            "no app-icon frame."
        )
    raise LLMGenerationError(
        f"LLM prompt 生成失败（theme={theme}, style={style.get('id')}, "
        f"category={target_category}）：重试已耗尽，拒绝降级到低质模板。"
    )


def _distill_style_hints(style: dict, prompts: list) -> str | None:
    """调用 Gemini 蒸馏同风格优质 prompt，返回精华描述。失败返回 None。"""
    prompt_list = "\n".join(
        f"{i + 1}. {p['prompt'][:300]}" for i, p in enumerate(prompts)
    )
    llm_prompt = (
        f"You are a creative director analyzing approved cartoon IP logo prompts.\n\n"
        f"Style: {style['name']} ({style['id']})\n\n"
        f"Approved prompts:\n{prompt_list}\n\n"
        f"Extract the key visual patterns, composition choices, and stylistic decisions "
        f"that made these prompts successful. "
        f"Be concise (3-5 sentences). Focus on actionable insights for future prompt writing."
    )
    return _call_llm_text(llm_prompt, max_tokens=2000)


def _distill_splash_hints(style: dict, splash_prompts: list) -> str | None:
    """蒸馏同风格历史优质启动图 prompt，提炼规律写入 styles.json。"""
    snippets = "\n".join(f"- {p['prompt'][:300]}" for p in splash_prompts)
    llm_prompt = (
        f"You are a creative director specializing in mobile app splash screens. "
        f"Below are {len(splash_prompts)} approved splash screen prompts for the '{style['name']}' art style. "
        f"Analyze them and extract 3-5 concise insights about what makes splash screens in this style work well "
        f"(composition, background treatment, mascot sizing, mood, etc.). "
        f"Write in English, plain sentences, no bullet points, under 120 words total.\n\n"
        f"Approved prompts:\n{snippets}"
    )
    return _call_llm_text(llm_prompt, max_tokens=2000)


# Welcome 艺术字风格池：每次生成随机抽一种，让字体形态多样但都贴合调性、不突兀。
_SPLASH_WELCOME_STYLES = [
    # 简洁款
    "Render it as an elegant thin serif wordmark with refined, high-class letterforms.",
    "Render it as soft rounded sans-serif lettering with a friendly, gentle feel.",
    "Render it as clean modern geometric lettering with balanced, airy spacing.",
    # 艺术款（允许更有设计感，但每个字母仍需清楚可辨、拼写正确）
    "Render it as graceful hand-lettered calligraphy with flowing connected strokes, each letter still clearly readable.",
    "Render it as expressive brush-script with tapering strokes, kept open and legible.",
    "Render it as playful bubbly lettering with smooth plump letterforms, well-spaced so each letter reads clearly.",
    "Render it as vintage art-deco inspired lettering with elegant geometric flair, still easy to read.",
    "Render it as delicate lettering with a soft luminous glow tracing the strokes, letters kept crisp and readable.",
    "Render it as whimsical hand-drawn lettering with a light storybook charm, neat enough to read at a glance.",
    "Render it as a graceful serif wordmark with tasteful, restrained flourishes.",
]

# 共享的 Welcome 规则片段（三个变体复用，`{welcome_style}` 由 `_build_splash_prompt` 随机填充）
_SPLASH_WELCOME_RULE = (
    "3. The ONLY text allowed is a single artistic wordmark reading exactly \"Welcome\" "
    "(nothing else), centered horizontally and placed around ~40% of the canvas height measured from the TOP "
    "(the upper-middle region, NOT low on the screen). "
    "It MUST sit clearly BELOW the top logo area (the top ~30% is reserved for a logo) with a comfortable "
    "empty vertical gap between them — the word must never touch or overlap that logo zone. {welcome_style} "
    "Artistic and decorative lettering is welcome, but readability comes first — every letter of \"Welcome\" "
    "must stay clearly recognizable at a glance, with enough letter spacing and contrast against the background; "
    "do not let strokes tangle or merge into an illegible blob. "
    "It must blend naturally with the palette and mood — tasteful and cohesive. "
    "Spell it correctly and draw no other letters, words, characters, mascot, logo or icon.\n"
)

_SPLASH_VARIANTS = [
    {
        "id": "clean_gradient",
        "desc": "纯净渐变",
        "rules": (
            "1. A clean background. Fill the entire screen with a clean, smooth gradient (or a nearly-solid color) whose hues are sampled directly from the reference LOGO's color palette.\n"
            "2. Almost no decoration — the surface stays calm and minimal. No textures, no patterns, no noise.\n"
            + _SPLASH_WELCOME_RULE +
            "4. Keep the TOP ~30% of the screen clean and uncluttered (even color, no busy elements, no text) so a logo can be composited there later."
        ),
    },
    {
        "id": "gradient_sparkle",
        "desc": "渐变 + 星光",
        "rules": (
            "1. A clean background. Fill the entire screen with a smooth gradient whose hues are sampled directly from the reference LOGO's color palette.\n"
            "2. Add only a light scattering of tiny sparkles / small glinting dots as gentle decoration — subtle and sparse, never cluttered.\n"
            + _SPLASH_WELCOME_RULE +
            "4. Keep the TOP ~30% of the screen clean and free of sparkles and text so a logo can be composited there later; place any sparkles in the lower portion."
        ),
    },
    {
        "id": "soft_glow",
        "desc": "渐变 + 柔光",
        "rules": (
            "1. A clean background. Fill the entire screen with a smooth gradient whose hues are sampled directly from the reference LOGO's color palette.\n"
            "2. Add only a soft, diffuse glow / gentle light halo as decoration, blended smoothly into the gradient — no hard shapes.\n"
            + _SPLASH_WELCOME_RULE +
            "4. Keep the TOP ~30% of the screen clean and evenly lit (no text) so a logo can be composited there later; keep any glow centered lower or toward the edges."
        ),
    },
]


def _build_splash_prompt(
    logo: dict,
    good_splash_prompts: list | None = None,
    splash_feedback_library: dict | None = None,
    styles_file: Path | None = None,
) -> str:
    """随机选一种启动图风格变体，用 LLM 生成 prompt；失败时降级到静态模板。"""
    style_id = logo.get("style_id", "")
    style_name = logo.get("style_name", "")
    logo_prompt = logo.get("prompt", "")

    variant = random.choice(_SPLASH_VARIANTS)
    welcome_style = random.choice(_SPLASH_WELCOME_STYLES)
    variant_rules = variant["rules"].format(welcome_style=welcome_style)

    # ── 层1：反馈词库（同变体 approved prompt，冷启动基准）────────────────────
    feedback_hint = ""
    if splash_feedback_library:
        same_variant = splash_feedback_library.get(variant["id"], [])
        if same_variant:
            samples = random.sample(same_variant, min(2, len(same_variant)))
            snippets = "\n".join(f"- {e['prompt']}" for e in samples)
            feedback_hint = (
                f"\n\nApproved splash screen examples for this variant "
                f"(study the structure and language — do NOT copy characters or colors):\n{snippets}"
            )

    # ── 层2：蒸馏精华 / 同风格最近记录（最高优先级）─────────────────────────
    ref_hint = ""
    _styles_path = styles_file or (_WORKFLOW_DIR / "cartoon" / "styles.json")
    styles = _load_json(_styles_path, [])
    style_obj = next((s for s in styles if s["id"] == style_id), {})
    if style_obj.get("distilled_splash_hint"):
        ref_hint = (
            "\n\nStyle refinement insights from previously approved splash screens "
            "(use as creative direction, do NOT copy):\n" + style_obj["distilled_splash_hint"]
        )
    elif good_splash_prompts:
        same_style = [p for p in good_splash_prompts if p.get("style") == style_id]
        if same_style:
            last3 = same_style[-3:]
            snippets = "\n".join(f"- {p['prompt'][:200]}" for p in last3)
            ref_hint = (
                "\n\nInspired by these previously approved splash prompt styles "
                "(do NOT copy, use as reference only):\n" + snippets
            )

    llm_prompt = f"""You are a mobile app splash screen art director. Write a single image generation prompt (English, 80-130 words) for a PURE BACKGROUND image, tall portrait 1125x2436 (9:19.5).

Reference LOGO details (provided as a reference IMAGE — use it ONLY to sample the color palette):
- Art style: {style_name}
- Logo prompt (describes the reference logo's colors and mood): {logo_prompt}

Background variant: {variant['desc']}
Design rules (follow strictly):
{variant_rules}

CRITICAL constraints:
- This is a clean background with exactly ONE piece of text: an artistic wordmark reading exactly "Welcome" (correctly spelled), centered horizontally and placed around ~40% of the canvas height measured from the TOP (the upper-middle region, NOT low on the screen). It MUST sit clearly BELOW the top logo area (top ~30% is reserved for a logo) with a comfortable empty vertical gap between them, never touching or overlapping that logo zone. {welcome_style} Artistic, decorative lettering is welcome, but readability comes first — every letter of "Welcome" must stay clearly recognizable at a glance, with enough letter spacing and contrast; do not let strokes tangle into an illegible blob. It must blend naturally with the palette and mood. NO character, NO mascot, NO logo, NO icon, NO other words or letters, NO UI chrome, NO borders.
- Colors must be sampled from the reference logo's palette (do not invent unrelated colors).
- Tall portrait orientation, 1125x2436 pixels.
- Keep the TOP ~30% of the canvas clean and uncluttered (no text) so a logo can be composited there later.
{feedback_hint}{ref_hint}
Output ONLY the image prompt, no explanation."""

    result = _call_llm_text(llm_prompt, max_tokens=2000)
    if result:
        return result, variant["id"]

    # fallback static template（纯净渐变 + Welcome 艺术字）
    return (
        f"A clean background for a mobile app splash screen, tall portrait 1125x2436. "
        f"A clean, smooth gradient filling the entire screen, with hues sampled directly "
        f"from the reference logo's color palette. Calm and minimal, no textures or patterns. "
        f"The only text is a single artistic wordmark reading exactly \"Welcome\" (correctly spelled), "
        f"centered horizontally around ~40% of the canvas height measured from the top (upper-middle region, NOT low on the screen), clearly below the top logo area "
        f"(top ~30% reserved for a logo) with a comfortable empty gap so they never overlap. {welcome_style} "
        f"Artistic, decorative lettering is welcome, but readability comes first — every letter stays clearly "
        f"recognizable at a glance, with enough spacing and contrast, never tangling into an illegible blob. It blends "
        f"naturally with the palette and mood. "
        f"The top ~30% of the canvas stays clean and uncluttered (no text) so a logo can be composited there later. "
        f"No character, no mascot, no logo, no icon, no other words or letters, no UI chrome, no borders."
    ), "clean_gradient"


_LOGO_SIZE = (1024, 1024)

# splash 成品合成参数：纯背景 + 居中偏上的 logo
_SPLASH_CANVAS = (1125, 2436)          # 竖屏画布尺寸
_SPLASH_LOGO_WIDTH_RATIO = 0.30        # logo 宽度占画布宽的比例
_SPLASH_LOGO_CENTER_Y_RATIO = 0.25     # logo 中心距顶部的比例
_SPLASH_LOGO_CORNER_RATIO = 0.18       # logo 圆角半径占 logo 宽的比例（app 图标风）
_SPLASH_LOGO_SHADOW_BLUR = 24          # logo 阴影高斯模糊半径（px）
_SPLASH_LOGO_SHADOW_OFFSET_Y = 12      # logo 阴影相对 logo 的向下偏移（px）
_SPLASH_LOGO_SHADOW_OPACITY = 90       # logo 阴影不透明度（0-255）

_FILENAME_ILLEGAL = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def _composite_logo_on_splash(bg_bytes: bytes, logo_bytes: bytes) -> bytes:
    """把 logo 合成到纯背景上，输出 splash 成品 PNG bytes。

    - 背景 resize + center-crop 到 `_SPLASH_CANVAS`（1125×2436），铺满不留边。
    - logo 转 RGBA，按 `_SPLASH_LOGO_WIDTH_RATIO` 等比缩放宽度、保留 alpha。
    - logo 加 app 图标风圆角（`_SPLASH_LOGO_CORNER_RATIO`）+ 柔和投影（先贴阴影再贴 logo）。
    - 水平居中、logo 中心 y = 画布高 × `_SPLASH_LOGO_CENTER_Y_RATIO`，按 alpha 通道 paste。
    """
    canvas_w, canvas_h = _SPLASH_CANVAS

    # 背景：等比缩放到覆盖画布，再从中心裁剪到目标尺寸
    bg = PILImage.open(io.BytesIO(bg_bytes)).convert("RGB")
    bw, bh = bg.size
    scale = max(canvas_w / bw, canvas_h / bh)
    new_size = (max(1, round(bw * scale)), max(1, round(bh * scale)))
    bg = bg.resize(new_size, PILImage.LANCZOS)
    left = (bg.width - canvas_w) // 2
    top = (bg.height - canvas_h) // 2
    bg = bg.crop((left, top, left + canvas_w, top + canvas_h))
    canvas = bg.convert("RGBA")

    # logo：等比缩放宽度，保留 alpha
    logo = PILImage.open(io.BytesIO(logo_bytes)).convert("RGBA")
    target_w = max(1, round(canvas_w * _SPLASH_LOGO_WIDTH_RATIO))
    lw, lh = logo.size
    target_h = max(1, round(lh * target_w / lw))
    logo = logo.resize((target_w, target_h), PILImage.LANCZOS)

    # 圆角：生成圆角矩形遮罩，叠加到 logo 原 alpha 上（取交集，保留 logo 自身透明）
    radius = max(1, round(target_w * _SPLASH_LOGO_CORNER_RATIO))
    corner_mask = PILImage.new("L", (target_w, target_h), 0)
    ImageDraw.Draw(corner_mask).rounded_rectangle(
        (0, 0, target_w - 1, target_h - 1), radius=radius, fill=255
    )
    rounded_alpha = PILImage.composite(
        logo.getchannel("A"), PILImage.new("L", logo.size, 0), corner_mask
    )
    logo.putalpha(rounded_alpha)

    # 水平居中，中心 y 落在画布高的指定比例处
    center_x = canvas_w // 2
    center_y = round(canvas_h * _SPLASH_LOGO_CENTER_Y_RATIO)
    paste_x = center_x - target_w // 2
    paste_y = center_y - target_h // 2

    # 投影：以圆角形状生成黑色剪影 → 高斯模糊 → 向下偏移半透明贴到背景
    pad = _SPLASH_LOGO_SHADOW_BLUR * 3
    shadow = PILImage.new("RGBA", (target_w + pad * 2, target_h + pad * 2), (0, 0, 0, 0))
    silhouette = PILImage.new("RGBA", (target_w, target_h), (0, 0, 0, _SPLASH_LOGO_SHADOW_OPACITY))
    silhouette.putalpha(PILImage.eval(rounded_alpha, lambda a: min(a, _SPLASH_LOGO_SHADOW_OPACITY)))
    shadow.paste(silhouette, (pad, pad), silhouette)
    shadow = shadow.filter(ImageFilter.GaussianBlur(_SPLASH_LOGO_SHADOW_BLUR))
    canvas.alpha_composite(
        shadow, (paste_x - pad, paste_y - pad + _SPLASH_LOGO_SHADOW_OFFSET_Y)
    )

    canvas.paste(logo, (paste_x, paste_y), logo)

    buf = io.BytesIO()
    canvas.convert("RGB").save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _sanitize_name(name: str) -> str:
    """把 app_name 清洗成合法文件名片段：剥离非法字符、首尾空白，空格转下划线。"""
    cleaned = _FILENAME_ILLEGAL.sub("", name).strip()
    cleaned = re.sub(r"\s+", "_", cleaned)
    return cleaned


def _finalize_logo_bytes(image_bytes: bytes) -> bytes:
    """logo 产物后处理：关 alpha 通道、校正到 1024×1024、PNG 无损重存。

    - 带透明（RGBA/LA/P+transparency）的图用白底合成后转 RGB，避免透明区变黑。
    """
    img = PILImage.open(io.BytesIO(image_bytes))

    # 关 alpha：带透明通道的先白底合成，再统一转 RGB（无 alpha）
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = PILImage.new("RGBA", rgba.size, (255, 255, 255, 255))
        img = PILImage.alpha_composite(bg, rgba).convert("RGB")
    else:
        img = img.convert("RGB")

    # 尺寸兜底校正（正常情况上游已是 1024×1024）
    if img.size != _LOGO_SIZE:
        img = img.resize(_LOGO_SIZE, PILImage.LANCZOS)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _flush_logo_to_session(r: dict, session: dict, session_dir: Path, lock: threading.Lock) -> None:
    """将单张图片结果实时写入 session dict 并持久化。"""
    if session.get("mode") == "img2img":
        entry = {
            "id": r["logo_id"],
            "file": r["filename"],
            "ref_images": r.get("ref_images", []),
            "prompt": r["prompt"],
            "approved": False,
            "note": "" if not r["failed"] else f"生成失败: {r.get('error', '')}",
        }
    else:
        entry = {
            "id": r["logo_id"],
            "file": r["filename"],
            "style_id": r["style"]["id"],
            "style_name": r["style"]["name"],
            "base_prompt": r.get("base_prompt", ""),
            "combo": r.get("combo", {}),
            "prompt": r["prompt"],
            "approved": False,
            "note": "" if not r["failed"] else f"生成失败: {r.get('error', '')}",
        }
        if r.get("app_name"):
            entry["app_name"] = r["app_name"]
        if r.get("feishu_row"):
            entry["feishu_row"] = r["feishu_row"]
        # beauty 产品文档定制：记录原始文档 URL 与提炼出的主题摘要，便于事后核对
        # 「这张图到底按什么产品主题生成」。空值不写，避免污染非 beauty / 无文档的行。
        if r.get("product_doc"):
            entry["product_doc"] = r["product_doc"]
        if r.get("product_theme"):
            entry["product_theme"] = r["product_theme"]
    # 明确写入 failed 字段（成功=False / 失败=True），避免字段缺失导致下游判断异常
    entry["failed"] = r["failed"]
    with lock:
        session["logos"] = [l for l in session.get("logos", []) if l["id"] != entry["id"]]
        session["logos"].append(entry)
        session["logos"].sort(key=lambda l: l["id"])
        _save_json(session_dir / "session.json", session)


def _sync_approved_splashes_from_feishu(recent_n: int = 5) -> None:
    """扫描最近 N 个 session，把飞书已通过但本地未记录的启动图 prompt 写入 good_splash_prompts。"""
    if not _FEISHU_ENABLED:
        return
    # 防御：DAO 未实现 splash 读取时跳过（当前旧表/新表均已实现）。
    if not hasattr(_feishu, "get_approved_splashes"):
        return
    if not _SPLASH_DIR.exists():
        return

    splash_dirs = sorted(_SPLASH_DIR.iterdir(), key=lambda p: p.name, reverse=True)[:recent_n]
    if not splash_dirs:
        return

    # 按 theme 分组缓存 good_splash_prompts，避免重复读写
    theme_prompts: dict[str, list] = {}
    theme_existing: dict[str, set] = {}
    theme_added: dict[str, int] = {}

    for splash_dir in splash_dirs:
        session_id = splash_dir.name
        splash_meta_file = splash_dir / "splash_session.json"
        if not splash_meta_file.exists():
            continue
        splash_meta = _load_json(splash_meta_file, {})

        # 从对应 logo session 读取 theme
        logo_session_file = _SESSIONS_DIR / session_id / "session.json"
        theme = _load_json(logo_session_file, {}).get("theme", "cartoon") if logo_session_file.exists() else "cartoon"
        paths = _theme_paths(theme)

        if theme not in theme_prompts:
            theme_prompts[theme] = _load_json(paths["good_splash_prompts"], [])
            theme_existing[theme] = {p["id"] for p in theme_prompts[theme]}
            theme_added[theme] = 0

        feishu_rows = _feishu.get_approved_splashes(session_id)
        if not feishu_rows:
            continue

        approved_sp_nums: set[int] = set()
        for row in feishu_rows:
            desc = row.get("splash_desc", "")
            parts = [p.strip() for p in desc.split("|")]
            if len(parts) >= 2:
                try:
                    approved_sp_nums.add(int(parts[-1].split("_")[1]))
                except (ValueError, IndexError):
                    pass

        for splash in splash_meta.get("splashes", []):
            try:
                num = int(splash["id"].split("_")[1])
            except (ValueError, IndexError):
                continue
            if num not in approved_sp_nums:
                continue
            splash["approved"] = True
            gsp_id = f"gsp_{session_id}_{splash['id']}"
            if gsp_id not in theme_existing[theme]:
                theme_prompts[theme].append({
                    "id": gsp_id,
                    "session_id": session_id,
                    "splash_id": splash["id"],
                    "style": splash.get("style_id", ""),
                    "style_name": splash.get("style_name", ""),
                    "character": splash.get("character", ""),
                    "variant": splash.get("variant", ""),
                    "prompt": splash["prompt"],
                    "approved_at": datetime.now().isoformat(),
                    "note": "",
                })
                theme_existing[theme].add(gsp_id)
                theme_added[theme] += 1

        _save_json(splash_meta_file, splash_meta)

    total_added = sum(theme_added.values())
    if total_added:
        for theme, prompts in theme_prompts.items():
            if theme_added.get(theme, 0) > 0:
                _save_json(_theme_paths(theme)["good_splash_prompts"], prompts)
        print(f"   📥 从飞书同步 {total_added} 条已通过启动图 prompt 到本地")


_IMG2IMG_REFER_DIRS = [
    _ROOT / "refer" / "logo1",
    _ROOT / "refer" / "logo2",
    _ROOT / "refer" / "logo3",
]

# 五个维度各自独立，生成时随机各取一个自由组合
_IMG2IMG_DIM_A = [
    "a cute cat", "a cute rabbit", "a cute bear", "a ghost", "a small flame",
    "a jelly creature", "a chubby chat dumpling", "a penguin", "a puppy", "a fox",
    "a little lamb", "a hamster", "a baby seal", "a fawn", "a duckling",
    "a red panda", "a squirrel", "a baby whale", "a little cloud", "a water droplet",
    "a tiny sun", "a crescent moon", "a little star", "a bubble creature", "a fairy sprite",
    "a mushroom character", "a lightbulb character", "a message spirit", "a social assistant",
    "an interactive companion", "a voice fairy", "an AI chat buddy", "a companion spirit",
    "an expression character", "a social robot", "a jelly blob", "a soft alien",
    "a glowing creature", "a floating character", "a candy creature",
]

_IMG2IMG_DIM_B = [
    "winking", "blushing shyly", "happy and cheerful", "surprised", "mischievous",
    "giggling secretly", "rosy-cheeked", "looking forward with anticipation",
    "acting cute and clingy", "smirking", "excited", "puzzled",
]

_IMG2IMG_DIM_C = [
    "with a small chat bubble and headphones as accents",
    "with heart and star decorations",
    "with a tiny crown and glowing sparkle dots",
    "with a speech bubble and star accents",
    "with headphones and lightning bolt accents",
    "with heart and sticker-frame decorations",
    "with a chat bubble and star accents",
    "with a scarf and star decorations",
    "with an earpiece and message icon accents",
    "with a crown and glowing sparkles",
    "with a chat frame and heart accents",
    "with headphones and bubble accents",
    "with star and glowing particle accents",
    "with a scarf and chat bubble accents",
    "with heart and crown decorations",
    "with headphones and lightning accents",
    "with star and sticker-frame accents",
    "with bubble and earpiece accents",
    "with heart and glowing sparkle accents",
    "with a chat frame and glowing sparkle accents",
    "with crown and star accents",
    "with headphones and speech bubble accents",
    "with heart and sticker-border decorations",
    "with glowing sparkles and headphone accents",
    "with a chat frame and crown accents",
]

_IMG2IMG_DIM_D = [
    "pink-purple gradient background",
    "blue-purple gradient background",
    "candy-color background",
    "radial burst background",
    "dark neon background",
    "pink-orange gradient background",
    "bright vivid gradient background",
    "soft glow background",
    "blue-pink gradient background",
    "candy gradient background",
    "purple-blue gradient background",
    "dreamy soft background",
    "deep blue background",
    "orange-yellow gradient background",
    "orange-pink background",
    "blue-purple gradient background",
    "purple background",
    "soft light background",
    "orange-purple gradient background",
    "dark gradient background",
    "pink-blue gradient background",
    "deep dark background",
    "pink background",
    "bright vivid background",
]

_IMG2IMG_DIM_E = [
    "social product logo style",
    "app store icon style",
    "brand IP character style",
    "Dribbble design style",
    "premium social visual style",
    "commercial-grade design",
    "app icon style",
    "refined illustration style",
    "trendy design style",
    "brand character design",
    "premium logo style",
    "high-end illustration style",
]

_IMG2IMG_PROMPT_TEMPLATE = (
    "Reference the overall design style, color atmosphere, and social appeal of the uploaded images — "
    "use them only as visual language reference, do not copy any content. "
    "Generate a completely original cartoon IP app icon design. "
    "Character: {A}, {B}. "
    "Decorative accents: {C}. "
    "Background: {D}. "
    "Design style: {E}. "
    "The character must feel highly shareable on social media: "
    "strong emotional expression, endearing details that make people want to use it as an avatar, "
    "head filling the majority of the frame. "
    "Square canvas, no rounded corners, no circular crop. "
    "No heart elements. No message bubble icons. No text. No app name. No brand name."
)


def _build_img2img_prompt() -> str:
    """从五个维度各随机取一个，组合成 img2img prompt。"""
    return _IMG2IMG_PROMPT_TEMPLATE.format(
        A=random.choice(_IMG2IMG_DIM_A),
        B=random.choice(_IMG2IMG_DIM_B),
        C=random.choice(_IMG2IMG_DIM_C),
        D=random.choice(_IMG2IMG_DIM_D),
        E=random.choice(_IMG2IMG_DIM_E),
    )


def _pick_img2img_ref_images() -> tuple[list, list[str]]:
    """从三个 refer 目录中各随机选一张，返回 (ImageInput列表, 路径列表)。"""
    from core.providers.contracts import ImageInput
    import mimetypes

    result = []
    paths = []
    for ref_dir in _IMG2IMG_REFER_DIRS:
        if not ref_dir.exists():
            continue
        candidates = [
            p for p in ref_dir.iterdir()
            if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")
        ]
        if not candidates:
            continue
        chosen = random.choice(candidates)
        mime = mimetypes.guess_type(chosen.name)[0] or "image/png"
        result.append(ImageInput(image_bytes=chosen.read_bytes(), media_type=mime))
        paths.append(str(chosen.relative_to(_ROOT)))
    return result, paths


def _on_session_created(session: dict, session_dir: Path) -> None:
    """生成完成后同步 LOGO 到飞书表格。"""
    if not _FEISHU_ENABLED:
        return
    session_id = session["session_id"]
    mode = session.get("mode", "")
    logos = [l for l in session.get("logos", []) if not l.get("failed")]
    print(f"\n📤 同步 {len(logos)} 张 LOGO 到飞书...")
    for logo in logos:
        img_path = session_dir / logo["file"]
        if not img_path.exists():
            continue
        existing_row = logo.get("feishu_row")
        if existing_row:
            # --with-names 模式：回填到用户已填 app_name 的行
            ok = _feishu.fill_logo_row(existing_row, logo, img_path, session_id, mode)
            if ok:
                print(f"   ✅ {logo['id']} ({logo.get('app_name', '')}) → 回填行 {existing_row}")
            else:
                print(f"   ❌ {logo['id']} 回填失败")
        else:
            row_num = _feishu.append_logo_row(logo, img_path, session_id, mode)
            if row_num:
                logo["feishu_row"] = row_num
                print(f"   ✅ {logo['id']} → 行 {row_num}")
            else:
                print(f"   ❌ {logo['id']} 同步失败")
    # 回写 feishu_row 到 session.json
    _save_json(session_dir / "session.json", session)


def _on_approved(session: dict, approved_logos: list) -> None:
    """预留：标记后更新飞书文档状态（飞书侧由人工操作，此处无需回写）。"""
    pass


def _on_splash_created(session: dict, splash_files: list, splash_meta: dict, splash_session_dir: Path) -> None:
    """启动图生成后回填到飞书对应行的启动图列。"""
    if not _FEISHU_ENABLED:
        return
    session_id = session["session_id"]
    splashes = splash_meta.get("splashes", [])
    # 构建 logo_id → feishu_row 的缓存（来自 session.json 里已存的行号）
    logo_row_cache = {
        logo["id"]: logo["feishu_row"]
        for logo in session.get("logos", [])
        if logo.get("feishu_row")
    }
    print(f"\n📤 同步 {len(splash_files)} 张启动图到飞书...")
    for splash in splashes:
        img_path = splash_session_dir / splash["file"]
        if not img_path.exists():
            continue
        logo_id = splash.get("logo_id", "")
        row_num = logo_row_cache.get(logo_id) or _feishu.find_row_by_logo_id(session_id, logo_id)
        if not row_num:
            print(f"   ⚠️  找不到 {logo_id} 对应的飞书行，跳过")
            continue
        ok = _feishu.update_splash_in_row(row_num, splash, img_path)
        if ok:
            print(f"   ✅ {splash['id']} → 行 {row_num}")
        else:
            print(f"   ❌ {splash['id']} 同步失败")


def cmd_generate(args: argparse.Namespace, name_rows: list[dict] | None = None) -> None:
    count: int = args.count
    provider: str = args.provider
    size: str = args.size
    mode: str = getattr(args, "mode", "direct")
    theme: str = getattr(args, "theme", "cartoon")
    with_names: bool = getattr(args, "with_names", False)
    paths = _theme_paths(theme)

    # --with-names：从飞书读取有效 app_name 行，数量决定生成张数。
    # batch 流程预先筛好该主题的 name_rows 子集直接传入，复用同一套生成逻辑、零代码复制。
    if name_rows is not None:
        # batch 注入：name_rows 已由调用方筛好（含 app_name），count 由其数量决定
        with_names = True
        count = len(name_rows)
    elif with_names:
        if not _FEISHU_ENABLED:
            print("❌ --with-names 需要飞书配置，请检查 .env 中的 FEISHU_APP_ID 等配置")
            sys.exit(1)
        name_rows = _feishu.get_pending_app_names()
        if not name_rows:
            print("❌ 飞书表格中没有有效的 app_name（B列有名字且未生成过的行）")
            sys.exit(1)
        count = len(name_rows)
        print(f"📋 --with-names 模式：从飞书读取到 {count} 个待处理 app_name")
        for r in name_rows:
            print(f"   行{r['row_num']}: {r['app_name']}")
    else:
        name_rows = []

    if mode == "img2img":
        # img2img 不需要风格、base_prompt、词库
        assignments: list[dict] = [{"style": {}, "idx": i} for i in range(1, count + 1)]
        good_prompts = []
        prompt_library = {}
        feedback_library = {}
        fb_pool = []
        lib_pool = []
    else:
        styles = [s for s in _load_json(paths["styles"], []) if s.get("enabled", True)]
        if not styles:
            print(f"❌ 没有可用风格，请先运行 styles list 检查 {paths['styles']}")
            sys.exit(1)

        good_prompts = _load_json(paths["good_prompts"], [])
        prompt_library = _load_prompt_library(paths["prompt_library"])
        feedback_library = _load_feedback_library(paths["feedback_library"])

        # 按风格分配张数（支持 styles.json 的 weight 字段，缺省 weight=1）
        # weight 让特定风格（如 beauty 的剪影类）占更多张数；
        # 其它主题 styles.json 无 weight 字段时全为 1 → 行为等同原均匀分配。
        style_weights = [max(1, int(s.get("weight", 1))) for s in styles]
        total_weight = sum(style_weights)
        if with_names:
            # --with-names 模式下 count 等于名字数量，按 weight 展开风格池后循环分配
            weighted_styles = [s for s, w in zip(styles, style_weights) for _ in range(w)]
            assignments = [{"style": weighted_styles[i % len(weighted_styles)]} for i in range(count)]
        else:
            # 累计目标取整：按累计权重比例分配，数学上保证总和恰好 count、每段非负，
            # 避免逐个 round() 累计溢出（最后一段补不回来会导致 total > count）。
            assignments = []
            cum_weight = 0
            allocated = 0
            for style, w in zip(styles, style_weights):
                cum_weight += w
                target = round(count * cum_weight / total_weight)
                n = target - allocated
                allocated = target
                for _ in range(n):
                    assignments.append({"style": style})
        random.shuffle(assignments)

        # 确定每张图的 base prompt
        # 展开词库时把字典的类别键标注到每条 entry 上（_cat），
        # 否则后续 _infer_category 会用 cartoon 专用关键词错误分桶非 cartoon 主题。
        _EXCLUDE_CATS = ["single_character_animal"]
        fb_pool = [
            {**e, "_cat": cat}
            for cat, entries in feedback_library.items()
            if cat not in _EXCLUDE_CATS
            for e in entries
        ]
        lib_pool = [
            {**e, "_cat": cat}
            for cat, entries in prompt_library.items()
            if cat not in _EXCLUDE_CATS
            for e in entries
        ]
        base_pool = fb_pool if len(fb_pool) >= 10 else lib_pool
        if not base_pool:
            base_pool = lib_pool

        # 按类别轮换分配 base_prompt，保证差异性
        # beauty：按 prompt 文本是否含 "silhouette" 把 base 分到 silhouette / anime 两个
        #   一等类别桶（与 _BEAUTY_CATEGORY_ROTATION 同名），让剪影 type 取剪影 base、
        #   anime type 取其余 base，再用 50/50 轮换平均分配两类型。
        # 其它主题：优先用词库自带的类别键（_cat / category），缺失时回退 cartoon 关键词推断。
        _base_by_cat: dict[str, list] = {}
        if theme == "beauty":
            for e in base_pool:
                cat = "silhouette" if "silhouette" in e.get("prompt", "").lower() else "anime"
                _base_by_cat.setdefault(cat, []).append(e)
        else:
            for e in base_pool:
                cat = e.get("_cat") or e.get("category") or _infer_category("", e.get("prompt", ""))
                _base_by_cat.setdefault(cat, []).append(e)
        for cat in _base_by_cat:
            random.shuffle(_base_by_cat[cat])

        if theme == "beauty":
            # 50/50 轮换；过滤掉空桶（某类别无条目时避免 _pick_base_prompt 除零）
            _cat_cycle = [c for c in _BEAUTY_CATEGORY_ROTATION if _base_by_cat.get(c)]
            if not _cat_cycle:
                _cat_cycle = list(_base_by_cat.keys())
        else:
            _cat_cycle = [c for c in _CATEGORY_ROTATION if c in _base_by_cat]
            # 如果主题专用的类别轮换没有命中（非 cartoon 主题），直接用词库中实际存在的类别
            if not _cat_cycle:
                _, theme_category_rotation, _ = _get_theme_config(theme)
                _cat_cycle = [c for c in theme_category_rotation if c in _base_by_cat]
            if not _cat_cycle:
                _cat_cycle = list(_base_by_cat.keys())
        _cat_cursors: dict[str, int] = {c: 0 for c in _cat_cycle}
        _cycle_idx = 0
        # 本批已用过的 base_prompt，保证同一批内尽量不重复（池子用尽后才 degrade 到重复）
        _used_base_prompts: set[str] = set()
        # cartoon 批内主体计数：同类别内选 base 时，优先选本批出现次数最少的主体，
        # 压住词库偏科（cat 一家独大）导致的"一批全是猫"。仅 cartoon 生效。
        _subject_counts: dict[str, int] = {}
        _diversify_subject = theme == "cartoon"

        def _pick_base_prompt() -> tuple[str, str | None]:
            nonlocal _cycle_idx
            if not _cat_cycle:
                # 无类别信息：从整池优先挑未用过的
                candidates = [e["prompt"] for e in base_pool if e["prompt"] not in _used_base_prompts]
                pick = random.choice(candidates) if candidates else (
                    random.choice(base_pool)["prompt"] if base_pool else ""
                )
                if pick:
                    _used_base_prompts.add(pick)
                    if _diversify_subject:
                        subj = _detect_cartoon_subject(pick)
                        _subject_counts[subj] = _subject_counts.get(subj, 0) + 1
                return pick, None
            cat = _cat_cycle[_cycle_idx % len(_cat_cycle)]
            _cycle_idx += 1
            entries = _base_by_cat[cat]
            n = len(entries)
            cursor = _cat_cursors[cat]
            chosen = None
            chosen_cursor = None
            if _diversify_subject:
                # 该类别内所有本批未用过的条目里，选主体出现次数最少的那条
                #（同次数按 cursor 顺序，保持轮换稳定性）。"_other" 视作独立主体不压制。
                best_count = None
                for i in range(n):
                    entry = entries[(cursor + i) % n]
                    if entry["prompt"] in _used_base_prompts:
                        continue
                    subj = _detect_cartoon_subject(entry["prompt"])
                    cnt = _subject_counts.get(subj, 0)
                    if best_count is None or cnt < best_count:
                        best_count = cnt
                        chosen = entry
                        chosen_cursor = cursor + i + 1
                        if cnt == 0:
                            break  # 已是最优（本批还没出现过的主体），提前结束
            else:
                # 非 cartoon：原逻辑，从 cursor 起扫描优先返回本批未用过的条目
                for i in range(n):
                    entry = entries[(cursor + i) % n]
                    if entry["prompt"] not in _used_base_prompts:
                        chosen = entry
                        chosen_cursor = cursor + i + 1
                        break
            if chosen is None:
                # 该类别条目已全部用过，degrade 到顺序轮换（允许重复）
                chosen = entries[cursor % n]
                chosen_cursor = cursor + 1
            _cat_cursors[cat] = chosen_cursor
            _used_base_prompts.add(chosen["prompt"])
            if _diversify_subject:
                subj = _detect_cartoon_subject(chosen["prompt"])
                _subject_counts[subj] = _subject_counts.get(subj, 0) + 1
            return chosen["prompt"], cat

    _used_combos: set[str] = set()

    # 获取当前主题的变体矩阵
    _, _, variation_matrix = _get_theme_config(theme)

    if mode != "img2img":
        for idx, meta in enumerate(assignments, start=1):
            meta["idx"] = idx
            base_prompt, base_cat = _pick_base_prompt()
            meta["base_prompt"] = base_prompt
            if theme == "fruit":
                # fruit 双分支：category 必须先于 combo 确定，才能按分支选 matrix。
                if mode == "direct":
                    # direct：直接装饰 base_prompt，category = base 自身类别
                    target_cat = base_cat or random.choice(_FRUIT_CATEGORY_ROTATION)
                else:
                    # llm：选一个与 base 不同的类别（保留现有多样性逻辑）
                    others = [c for c in _FRUIT_CATEGORY_ROTATION if c != base_cat]
                    target_cat = random.choice(others) if others else _FRUIT_CATEGORY_ROTATION[0]
                meta["target_category"] = target_cat
                meta["combo"] = _assign_combo(_used_combos, _fruit_matrix_for(target_cat))
            elif theme == "beauty":
                # beauty 双类型：category 必须先于 combo 确定，才能按 anime/silhouette 选 matrix。
                # base_cat 已是 anime / silhouette（来自上面的分桶轮换），直接沿用，
                # 保证 base 文本与渲染 type 一致（剪影 base 走剪影渲染，不会自相矛盾）。
                target_cat = base_cat or random.choice(_BEAUTY_CATEGORY_ROTATION)
                meta["target_category"] = target_cat
                meta["combo"] = _assign_combo(_used_combos, _beauty_matrix_for(target_cat))
            elif theme == "cartoon":
                # 子项加权先行：先按子项池（等概率抽子项）定母题 + 具体 IP，
                # 母题概率 = 子项数占比，让「多 IP 母题」自然占更多张数；
                # 再从该母题兼容的启用风格里均匀选风格，覆盖上游按 styles.json
                # weight 的预分配（预分配仍保留给其它主题）。
                target_cat, subject = _pick_cartoon_subject()
                meta["target_category"] = target_cat
                meta["cartoon_subject"] = subject
                meta["style"] = _pick_compatible_style(target_cat, styles)
                # cartoon 走专属协调采样，防 main_color/color_temp/background 撞色。
                # category 必须先于 combo 确定：framing 要按母题过滤 full-body 值。
                meta["combo"] = _assign_cartoon_combo(_used_combos, target_cat)
            else:
                meta["combo"] = _assign_combo(_used_combos, variation_matrix)
        if name_rows:
            for meta, name_row in zip(assignments, name_rows):
                meta["app_name"] = name_row["app_name"]
                meta["feishu_row"] = name_row["row_num"]
                meta["product_doc"] = name_row.get("product_doc", "")

    session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    session_dir = _SESSIONS_DIR / session_id
    session_dir.mkdir(parents=True, exist_ok=True)

    session: dict = {
        "session_id": session_id,
        "created_at": datetime.now().isoformat(),
        "provider": provider,
        "size": size,
        "mode": mode,
        "theme": theme,
        "logos": [],
    }
    _save_json(session_dir / "session.json", session)

    # beauty / cartoon 主题：按产品文档提炼主题摘要（direct / llm 两条 prompt 路径共用），
    # 提炼措辞按 theme 分流（见 _summarize_product_doc），同 URL 复用缓存不重复请求。
    # 三种情况：
    #   · F 列为空 → product_theme 为空，走通用生成
    #   · 填了链接但正文取不到/提炼失败 → 剔除该行，不生成（避免产出与产品不符的图）
    #   · 读到 → 注入 product_theme
    if theme in ("beauty", "cartoon"):
        product_doc_cache: dict = {}
        kept: list[dict] = []
        for meta in assignments:
            app_name = meta.get("app_name", "?")
            doc_url = meta.get("product_doc")
            if doc_url:
                theme_summary = _summarize_product_doc(doc_url, product_doc_cache, theme)
                if theme_summary:
                    meta["product_theme"] = theme_summary
                    print(f"📄 [{app_name}] 读到产品文档，主题摘要：{theme_summary}")
                    kept.append(meta)
                else:
                    print(f"📄 [{app_name}] 有产品文档链接但正文取不到/提炼失败，跳过不生成：{doc_url}")
            else:
                print(f"📄 [{app_name}] 无产品文档（F 列为空），走通用生成")
                kept.append(meta)
        skipped = len(assignments) - len(kept)
        if skipped:
            print(f"⚠️  {skipped} 张因产品文档读取失败被跳过")
        assignments = kept

    gen = ImageGenerator()
    total = len(assignments)
    if mode == "img2img":
        print(f"🎨 开始生成 {total} 张 LOGO（img2img 模式）...")
        print(f"   provider : openai_official")
        print(f"   size     : {size}")
        print(f"   mode     : {mode}\n")
    else:
        print(f"🎨 开始生成 {total} 张 LOGO（{len(styles)} 种风格）...")
        print(f"   provider : {provider}")
        print(f"   size     : {size}")
        print(f"   mode     : {mode}")
        print(f"   历史优质 prompt : {len(good_prompts)} 条")
        lib_total = sum(len(v) for v in prompt_library.values()) if prompt_library else 0
        fb_total = len(fb_pool)
        base_src = "反馈词库" if len(fb_pool) >= 10 else "参考词库"
        print(f"   参考词库 : {lib_total} 条 | 反馈词库 : {fb_total} 条 | base 来源: {base_src}\n")

    if mode == "direct":
        print(f"📝 direct 模式：base_prompt + combo 变体注入...\n")
        for meta in assignments:
            app_name = meta.get("app_name")
            combo = meta.get("combo", {})
            style = meta.get("style", {})
            if app_name:
                if theme == "word":
                    suffix = (
                        f' The wordmark text is "{app_name}". Square canvas, no rounded corners, no circular crop. No chat bubbles.'
                    )
                elif theme == "beauty":
                    text_style_val = combo.get("text_style", "gradient-filled glossy candy-like letters")
                    hearts_str = "" if _beauty_allow_hearts(combo) else " No hearts."
                    suffix = (
                        f' Square canvas, no rounded corners, no circular crop. '
                        f'Include the app name "{app_name}" in {text_style_val} typography. '
                        f'Spell it exactly as "{app_name}". The text should feel integrated into the design.'
                        f'{hearts_str} No chat bubbles.'
                    )
                elif theme == "fruit":
                    # app_name 仅作排版文字标签；其字面含义绝不能影响水果主体
                    # （否则会出现 "Fisho" → 画成鱼 这类语义泄漏）。
                    suffix = (
                        f' Square canvas, no rounded corners, no circular crop. '
                        f'Include the app name "{app_name}" below the fruit as clean, clearly legible text. '
                        f'Spell it exactly as "{app_name}". Use a simple, readable sans-serif or modern serif font — '
                        f'avoid heavy script, distorted, or overly decorative typography. '
                        f'IMPORTANT: the app name is only a text label — its literal meaning must NOT influence '
                        f'the subject. The subject stays the specified fruit regardless of what the name says. '
                        f'No hearts. No chat bubbles.'
                    )
                elif theme == "cartoon":
                    # cartoon：社交友好基调，允许聊天气泡/爱心（由 social_prop 维度驱动）。
                    # 手部仅当 gesture≠none 时出现（由 combo 子句注入），且必须是卡通软手；
                    # 这里只锁大头特写基调 + 禁写实人手，避免每张强制长手。
                    # 文字样式改由 text_typography / text_backdrop 维度正向驱动（不再固定
                    # sans-serif、不再负向禁装饰字），保留拼写准确/清晰可读底线。
                    _tf = combo.get("text_typography", "") if combo else ""
                    _tb = combo.get("text_backdrop", "") if combo else ""
                    _tf_str = _tf or "chunky rounded bold sans-serif letters, smooth and friendly, solid fill"
                    _tb_str = (
                        f'Place the text on {_tb}. '
                        if _tb and _tb != "none"
                        else 'Place the text directly on the scene, relying on its own outline for legibility. '
                    )
                    suffix = (
                        f' Square canvas, no rounded corners, no circular crop. '
                        f'Include the app name "{app_name}" below the character, rendered as {_tf_str}. '
                        f'Spell it exactly as "{app_name}", crisp and clearly legible. {_tb_str}'
                        f'No realistic human hands.'
                    )
                elif theme == "flat_social":
                    # flat_social：扁平 brand-mark 基调，文字由 combo 的 text_typography /
                    # text_backdrop 承载（去掉萌系措辞），允许气泡尾、禁写实人手。
                    _tf = combo.get("text_typography", "") if combo else ""
                    _tb = combo.get("text_backdrop", "") if combo else ""
                    _tf_str = _tf or "chunky rounded bold sans-serif letters, smooth and friendly, solid fill"
                    _tb_str = (
                        f'Place the text on {_tb}. '
                        if _tb and _tb != "none"
                        else 'Place the text directly on the flat background, relying on its own weight for legibility. '
                    )
                    suffix = (
                        f' Square canvas, no rounded corners, no circular crop. '
                        f'Keep the whole logo a flat 2D vector brand-mark with solid fills and minimal features. '
                        f'Include the app name "{app_name}" below the mark, rendered as {_tf_str}. '
                        f'Spell it exactly as "{app_name}", crisp and clearly legible. {_tb_str}'
                        f'A speech-bubble tail is allowed. No realistic human hands, no 3D volume.'
                    )
                else:
                    suffix = (
                        f' Square canvas, no rounded corners, no circular crop. '
                        f'Include the app name "{app_name}" below the character as clean, clearly legible text. '
                        f'Spell it exactly as "{app_name}". Use a simple, readable sans-serif or modern serif font — '
                        f'avoid heavy script, distorted, or overly decorative typography. No hearts. No chat bubbles.'
                    )
            else:
                if theme == "cartoon":
                    # cartoon：允许 social_prop 里的聊天气泡/爱心，禁止的是 app 名称文字。
                    # 手部仅当 gesture≠none 时出现（combo 子句注入），必须卡通软手。
                    suffix = (
                        " Square canvas, no rounded corners, no circular crop. "
                        "No app name, no brand name; a short in-scene chat word like \"Hi!\" "
                        "inside a speech bubble is allowed only if the social element calls for it. "
                        "No realistic human hands."
                    )
                elif theme == "flat_social":
                    # flat_social：扁平 brand-mark 基调，允许气泡尾与短 "Hi" 字，禁 app 名称文字。
                    suffix = (
                        " Square canvas, no rounded corners, no circular crop. "
                        "Keep the whole logo a flat 2D vector brand-mark with solid fills and "
                        "minimal features. No app name, no brand name; a short in-scene word "
                        "like \"Hi\" inside a speech bubble is allowed only if the composition "
                        "calls for it. No realistic human hands, no 3D volume."
                    )
                else:
                    suffix = (
                        " Square canvas, no rounded corners, no circular crop. "
                        "No text. No app name. No brand name. No chat bubbles."
                    )
            # 正向多样化（cartoon）：direct 模式把 base_prompt 原样塞进去，模型会照抄
            # 参考主体（如 base 写 squirrel 就画 squirrel），导致成品与 base 过于相似、
            # 主体撞款。加一句正向指令，让上方 Shape/Color/Expression/Background 等 combo
            # 维度主导，把 base 当构图/风格灵感而非要复制的主体。
            divergence = ""
            if theme == "cartoon":
                divergence = (
                    " Treat the reference description above as loose composition and style"
                    " inspiration only — do NOT copy its specific character or creature."
                    " Let the Shape, Main color, Expression, Gesture, Social element,"
                    " Background and Head decoration specified above drive an original mascot"
                    " design that clearly differs from the reference subject."
                    " The mascot is warm, friendly and welcoming, like starting a chat; when a"
                    " gesture is specified it is greeting the viewer with a soft rounded cartoon"
                    " hand (never a realistic human hand)."
                    " Render it as a polished mascot for a modern social / chat app —"
                    " friendly, expressive and instantly likeable, with confident brand-grade"
                    " proportions and a clean commercial icon finish. It should read as a"
                    " contemporary app-store brand icon, clearly distinct from a children's"
                    " picture-book or storybook illustration."
                )
            # 注入 style 和 combo 维度，让每张图有显著视觉差异
            combo_clause = _build_direct_combo_clause(
                style, combo, theme,
                category=meta.get("target_category"),
                app_name=app_name,
                cartoon_subject=meta.get("cartoon_subject"),
            )
            # beauty 主题：追加内容安全约束，避免过于 sexy / 暧昧 / 心形元素
            if theme == "beauty":
                if _beauty_branch(meta.get("target_category")) == "silhouette":
                    # 剪影无五官，不能说「眼神接触」；改为靠轮廓/姿态传达魅力。
                    neg = (
                        " The figure reads as alluring through its elegant outline and pose, "
                        "flirty social/chat app atmosphere. "
                        "Fully clothed (no lingerie, no swimwear, no nudity) — the silhouette "
                        "is decent and elegant. "
                        + _beauty_hearts_ban(combo)
                    )
                else:
                    neg = (
                        " The character is alluring and seductive with captivating, inviting eye contact, "
                        "flirty social/chat app atmosphere. "
                        "The character must be fully clothed (no lingerie, no swimwear, no nudity) but "
                        "poses and expressions can be flirty and seductive. "
                        + _beauty_hearts_ban(combo)
                    )
                neg += _BEAUTY_NATURAL_COHERENCE
            elif theme == "fruit":
                neg = " " + _fruit_rules_for(meta.get("target_category"))
            else:
                neg = ""
            # beauty / cartoon 主题：把产品文档提炼的主题摘要作为强约束注入（对应模板
            # 「蓝色部分按产品文档修改」）。无摘要 → 空串，走现有通用逻辑。
            product_clause = ""
            if theme == "beauty" and meta.get("product_theme"):
                product_clause = (
                    " Tailor the scene to this product theme so the logo matches the app's subject: "
                    f"{meta['product_theme']}. "
                    "Weave the suggested prop into her hands or surroundings and steer the mood and "
                    "background color toward the theme, while keeping her the alluring focal point. "
                    "This product theme is a strong constraint on props, atmosphere and background color."
                )
            elif theme == "cartoon" and meta.get("product_theme"):
                product_clause = (
                    " Tailor the scene to this product theme so the icon matches the app's subject: "
                    f"{meta['product_theme']}. "
                    "Either let the mascot hold the suggested prop, or weave the motif into the scene "
                    "as a surrounding element, and steer the mood and background color toward the "
                    "theme, while keeping the mascot a warm, friendly social/chat focal point. "
                    "This product theme is a strong constraint on props, atmosphere and background color."
                )
            base = meta["base_prompt"]
            if app_name:
                # 参考词库散文里硬编码的样例品牌名会与真实 app_name 冲突（双名并存
                # 会被焼き込み），先整词替换成真实 app_name。覆盖全主题。
                base = _replace_sample_brand_name(base, app_name, theme)
            meta["prompt"] = base + combo_clause + neg + product_clause + divergence + suffix
    elif mode == "img2img":
        print(f"📝 img2img 模式：每张独立随机组合维度 prompt + 随机参考图，跳过 LLM...\n")
        for meta in assignments:
            meta["prompt"] = _build_img2img_prompt()
    else:
        print(f"📝 并发生成 {total} 条 prompt...\n")

    session_lock = threading.Lock()
    _used_filenames: set[str] = set()  # 同 session 内文件名去重（app_name 可能重复）

    def build_prompt_task(meta: dict) -> dict:
        meta["prompt"] = _build_logo_prompt(
            meta["style"],
            meta["base_prompt"],
            good_prompts,
            feedback_library=feedback_library,
            prompt_library=prompt_library,
            combo=meta.get("combo"),
            app_name=meta.get("app_name"),
            theme=theme,
            target_category=meta.get("target_category"),
            product_theme=meta.get("product_theme"),
            cartoon_subject=meta.get("cartoon_subject"),
        )
        logo_id = f"logo_{meta['idx']:03d}"
        with session_lock:
            existing = {l["id"] for l in session.get("prompts_pending", [])}
            if logo_id not in existing:
                pending = {
                    "id": logo_id,
                    "prompt": meta["prompt"],
                    "combo": meta.get("combo", {}),
                }
                if meta.get("product_theme"):
                    pending["product_theme"] = meta["product_theme"]
                session.setdefault("prompts_pending", []).append(pending)
            _save_json(session_dir / "session.json", session)
        return meta

    if mode == "direct":
        # direct 模式：prompt 已在上面直接赋值，记录到 session
        for meta in assignments:
            logo_id = f"logo_{meta['idx']:03d}"
            pending = {
                "id": logo_id,
                "prompt": meta["prompt"],
            }
            if meta.get("product_theme"):
                pending["product_theme"] = meta["product_theme"]
            session.setdefault("prompts_pending", []).append(pending)
            print(f"   [{meta['idx']:3d}/{total}] prompt 就绪：{meta['prompt'][:60]}...")
        _save_json(session_dir / "session.json", session)
    elif mode == "img2img":
        # img2img 模式：每张独立随机 prompt，记录到 session
        for meta in assignments:
            logo_id = f"logo_{meta['idx']:03d}"
            session.setdefault("prompts_pending", []).append({
                "id": logo_id,
                "prompt": meta["prompt"],
            })
            print(f"   [{meta['idx']:3d}/{total}] prompt 就绪（img2img）：{meta['prompt'][:60]}...")
        _save_json(session_dir / "session.json", session)
    else:
        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = {executor.submit(build_prompt_task, m): m for m in assignments}
            try:
                for future in as_completed(futures):
                    meta = future.result()
                    print(f"   [{meta['idx']:3d}/{total}] prompt 就绪：{meta['prompt'][:60]}...")
            except LLMGenerationError as e:
                # LLM 是 prompt 的唯一来源，重试耗尽后不降级。明确报错并中止本次生成，
                # 不静默产出低质图。取消尚未开始的任务。
                for f in futures:
                    f.cancel()
                print(f"\n❌ LLM prompt 生成失败，已中止本次生成：{e}")
                print("   请检查 LLM 服务（API Key / 额度 / 网络 / STYLE_ANALYZER_* 配置）后重试。")
                sys.exit(1)

    assignments.sort(key=lambda m: m["idx"])

    print(f"\n🖼  并发生图（最多5并发，失败重试3次）...\n")

    def generate_image_task(meta: dict) -> dict:
        logo_id = f"logo_{meta['idx']:03d}"
        # 有 app_name → AppName-logo.png；同 session 重名时追加 _logo_xxx 防覆盖。
        # 无 app_name（普通 generate）→ 保持 logo_xxx.png，下游不受影响。
        app_name = meta.get("app_name")
        safe_name = _sanitize_name(app_name) if app_name else ""
        if safe_name:
            with session_lock:
                base = f"{safe_name}-logo"
                filename = f"{base}.png"
                if filename in _used_filenames:
                    filename = f"{base}_{logo_id}.png"
                _used_filenames.add(filename)
        else:
            filename = f"{logo_id}.png"
        t0 = time.time()
        last_err = None
        for attempt in range(1, 4):
            try:
                if mode == "img2img":
                    ref_images, ref_paths = _pick_img2img_ref_images()
                    print(f"   [{meta['idx']:3d}/{total}] 参考图: {ref_paths}")
                    meta["ref_images"] = ref_paths
                    result = gen.generate(
                        meta["prompt"], size=size, n=1,
                        reference_images=ref_images,
                    )
                else:
                    result = gen.generate(meta["prompt"], size=size, n=1, provider=provider)
                elapsed = time.time() - t0
                img_path = session_dir / filename
                img_path.write_bytes(_finalize_logo_bytes(result.image_bytes))
                print(f"   [{meta['idx']:3d}/{total}] ✅ {elapsed:.1f}s → {filename}"
                      + (f" (重试{attempt-1}次)" if attempt > 1 else ""))
                r = {**meta, "logo_id": logo_id, "filename": filename, "failed": False}
                _flush_logo_to_session(r, session, session_dir, session_lock)
                return r
            except Exception as e:
                last_err = e
                print(f"   [{meta['idx']:3d}/{total}] ⚠️  第{attempt}次失败: {e}"
                      + ("，重试中..." if attempt < 3 else ""))
                if attempt < 3:
                    time.sleep(2 * attempt)
        elapsed = time.time() - t0
        print(f"   [{meta['idx']:3d}/{total}] ❌ {elapsed:.1f}s 最终失败: {last_err}")
        r = {**meta, "logo_id": logo_id, "filename": filename, "failed": True, "error": str(last_err)}
        _flush_logo_to_session(r, session, session_dir, session_lock)
        return r

    results = []
    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = {executor.submit(generate_image_task, m): m for m in assignments}
        for future in as_completed(futures):
            results.append(future.result())

    # session.json 已在每张图完成时实时写入，此处只需统计结果
    success = sum(1 for l in session["logos"] if not l.get("failed"))
    print(f"\n✅ 完成！成功 {success}/{total} 张")
    print(f"   会话目录 : {session_dir}")
    print(f"   session  : {session_id}")
    print(f"\n下一步：查看图片后运行")
    print(f"  python logo_workflow.py approve --session {session_id} --ids 1,3,5")

    _sync_approved_splashes_from_feishu()
    _on_session_created(session, session_dir)
    return session_id


def cmd_batch(args: argparse.Namespace) -> None:
    """新表多主题批量生成：读整表 → 按主题分组 → 每组各跑一个独立 session。

    每个主题组复用 cmd_generate 核心（传入预筛好的 name_rows 子集），零代码复制。
    一主题一 session，使 approve/sync-good 的单一 theme 逻辑无需改动。
    """
    _use_sheet2()

    result = _feishu.get_pending_app_rows()
    valid: list[dict] = result["valid"]
    skipped: list[dict] = result["skipped"]

    if skipped:
        print(f"⚠️  跳过 {len(skipped)} 行：")
        for s in skipped:
            print(f"   行{s['row_num']}: {s['app_name']} — {s['reason']}")

    if not valid:
        print("❌ 新表中没有有效的 app_name + 合法主题行")
        sys.exit(1)

    # 按主题分组
    groups: dict[str, list[dict]] = {}
    for r in valid:
        groups.setdefault(r["theme"], []).append(r)

    print(f"\n📋 共 {len(valid)} 行有效，分 {len(groups)} 个主题：")
    for theme, rows in groups.items():
        print(f"   {theme}: {len(rows)} 行")

    # 逐主题生成；每组构造等价 args，复用 cmd_generate
    summaries: list[dict] = []
    for theme, rows in groups.items():
        print(f"\n{'='*60}\n🎨 主题 [{theme}]：{len(rows)} 个 app_name\n{'='*60}")
        group_args = argparse.Namespace(
            count=len(rows),
            provider=args.provider,
            size=getattr(args, "size", "1024x1024"),
            mode=args.mode,
            theme=theme,
            with_names=True,
        )
        try:
            session_id = cmd_generate(group_args, name_rows=[
                {"row_num": r["row_num"], "app_name": r["app_name"],
                 "product_doc": r.get("product_doc", "")} for r in rows
            ])
            # 生成图标后紧接着为本批全部成功图标生成启动图（此时飞书尚未审核，
            # 不看「已通过」状态，直接对所有非 failed 图标出启动图）。
            splash_ok = 0
            if session_id:
                session_dir = _SESSIONS_DIR / session_id
                session = _load_json(session_dir / "session.json", {})
                logos = [l for l in session.get("logos", []) if not l.get("failed")]
                if logos:
                    print(f"\n{'='*60}\n🖼  主题 [{theme}]：为 {len(logos)} 张图标生成启动图\n{'='*60}")
                    # 启动图供应商固定用 openai_official（支持参考图 /images/edits），
                    # 启动图继续使用专门的图片编辑 provider，不复用 Logo 文生图 provider。
                    splash_files = _run_splash_generation(
                        session, session_dir, theme, "openai_official", logos
                    )
                    splash_ok = len(splash_files)
            summaries.append({"theme": theme, "count": len(rows), "ok": True,
                              "session_id": session_id, "splash": splash_ok})
        except SystemExit:
            # 某组内部 sys.exit（如无可用风格）不应中止其余主题组
            print(f"   ❌ 主题 [{theme}] 生成中止")
            summaries.append({"theme": theme, "count": len(rows), "ok": False,
                              "session_id": None})
        except Exception as e:
            print(f"   ❌ 主题 [{theme}] 生成失败: {e}")
            summaries.append({"theme": theme, "count": len(rows), "ok": False,
                              "session_id": None})

    # 汇总
    print(f"\n{'='*60}\n✅ batch 完成")
    for s in summaries:
        status = "成功" if s["ok"] else "失败"
        sess = f" | session: {s['session_id']}" if s.get("session_id") else ""
        splash = f" | 启动图 {s['splash']} 张" if s.get("splash") else ""
        print(f"   [{s['theme']}] {s['count']} 个 app_name — {status}{sess}{splash}")
    if skipped:
        print(f"   跳过 {len(skipped)} 行（见上方明细）")


def cmd_approve(args: argparse.Namespace) -> None:
    if getattr(args, "sheet2", False):
        _use_sheet2()
    session_id: str = args.session
    session_dir = _SESSIONS_DIR / session_id
    session_file = session_dir / "session.json"

    if not session_file.exists():
        print(f"❌ 找不到会话: {session_id}")
        print(f"   路径: {session_file}")
        sys.exit(1)

    session = _load_json(session_file, {})
    logos: list = session.get("logos", [])
    theme: str = session.get("theme", "cartoon")
    paths = _theme_paths(theme)

    from_feishu: bool = getattr(args, "from_feishu", False)
    if from_feishu:
        if not _FEISHU_ENABLED:
            print("❌ feishu_sync 模块不可用")
            sys.exit(1)
        feishu_rows = _feishu.get_approved_logos(session_id)
        if not feishu_rows:
            print(f"⚠️  飞书表格中没有 session={session_id} 且状态=已通过 的 LOGO")
            sys.exit(0)
        # 从 logo_desc 中提取 logo_id。desc 有两种格式：
        #   append_logo_row：风格 | 角色 | logo_001
        #   fill_logo_row（带 app_name）：风格 | logo_001 | AppName
        # 因此不能用固定位置（parts[-1]），改为遍历所有片段，
        # 找出形如 logo_<数字> 的片段。
        target_nums = set()
        for row in feishu_rows:
            desc = row.get("logo_desc", "")
            for part in (p.strip() for p in desc.split("|")):
                if part.startswith("logo_"):
                    try:
                        target_nums.add(int(part.replace("logo_", "")))
                    except ValueError:
                        pass
        print(f"📥 从飞书读取到 {len(target_nums)} 个已通过 LOGO：{sorted(target_nums)}")
    else:
        raw_ids = args.ids or ""
        try:
            target_nums = {int(x.strip()) for x in raw_ids.split(",") if x.strip()}
        except ValueError:
            print("❌ --ids 格式错误，应为逗号分隔的数字，如 1,3,7")
            sys.exit(1)

    note: str = args.note or ""
    is_img2img = session.get("mode") == "img2img"
    good_prompts = _load_json(paths["good_prompts"], [])
    existing_ids = {p["id"] for p in good_prompts}

    approved_logos = []
    for logo in logos:
        num = int(logo["id"].replace("logo_", ""))
        if num in target_nums:
            logo["approved"] = True
            if note:
                logo["note"] = note
            approved_logos.append(logo)

            if not is_img2img:
                gp_id = f"gp_{session_id}_{logo['id']}"
                if gp_id not in existing_ids:
                    good_prompts.append({
                        "id": gp_id,
                        "session_id": session_id,
                        "logo_id": logo["id"],
                        "style": logo.get("style_id", ""),
                        "style_name": logo.get("style_name", ""),
                        "character": logo.get("character", ""),
                        "prompt": logo["prompt"],
                        "approved_at": datetime.now().isoformat(),
                        "note": note,
                    })
                    # 写入反馈词库（独立动态词库，不修改只读参考词库）
                    _append_to_feedback_library(
                        prompt=logo["prompt"],
                        style_id=logo.get("style_id", ""),
                        style_name=logo.get("style_name", ""),
                        character=logo.get("character", ""),
                        source_id=gp_id,
                        feedback_library_file=paths["feedback_library"],
                    )

    _save_json(session_file, session)
    if not is_img2img:
        _save_json(paths["good_prompts"], good_prompts)

        # 检查各风格是否触发蒸馏（每积累5条新 approve 触发一次）
        styles = _load_json(paths["styles"], [])
        styles_updated = False
        for style in styles:
            style_prompts = [p for p in good_prompts if p.get("style") == style["id"]]
            count = len(style_prompts)
            prev = style.get("distilled_from_count", 0)
            if count >= 5 and count % 5 == 0 and count > prev:
                print(f"\n🔬 风格「{style['name']}」已积累 {count} 条优质 prompt，正在蒸馏...")
                hint = _distill_style_hints(style, style_prompts)
                if hint:
                    style["distilled_hint"] = hint
                    style["distilled_at"] = datetime.now().strftime("%Y-%m-%d")
                    style["distilled_from_count"] = count
                    styles_updated = True
                    print(f"   ✅ 蒸馏完成：{hint[:80]}...")
                else:
                    print(f"   ⚠️  蒸馏失败（API 不可用），跳过")
        if styles_updated:
            _save_json(paths["styles"], styles)

    print(f"✅ 已标记 {len(approved_logos)} 张图片为可用")
    for logo in approved_logos:
        print(f"   {logo['id']} | {logo.get('style_name', '')} | {logo.get('character', '')}")
    print(f"\n优质 prompt 已记录到 good_prompts_{theme}.json（共 {len(good_prompts)} 条）")
    print(f"\n下一步：生成启动图")
    print(f"  python logo_workflow.py splash --session {session_id}")

    _on_approved(session, approved_logos)


def _run_splash_generation(
    session: dict,
    session_dir: Path,
    theme: str,
    provider: str | None,
    target_logos: list[dict],
    splash_count: int = 0,
    splash_output_dir: Path | None = None,
    sync_feishu: bool = True,
) -> list[Path]:
    """为给定 LOGO 生成启动图的共享核心：出图 → 合成 logo → 写 splash_session.json → 回填飞书。

    只做「生成启动图」这一件事，不含审核 / good_splash_prompts 记录等逻辑
    （那些仍由 splash approve 负责）。cmd_splash 与 cmd_batch 共用，避免重复。
    返回本次成功生成的启动图文件列表。

    可编程调用（如 logo_bridge）可传入：
    - splash_output_dir：把启动图产物写到受控目录，而非全局 _SPLASH_DIR / session_id；
    - sync_feishu=False：跳过 _on_splash_created 飞书回填，彻底不依赖飞书。
    CLI 调用保持默认（全局目录 + 回填飞书），行为不变。
    """
    session_id = session["session_id"]
    paths = _theme_paths(theme)
    provider = provider or "openai_images_edits"
    good_splash_prompts = _load_json(paths["good_splash_prompts"], [])
    splash_feedback_library = _load_splash_feedback_library(paths["splash_feedback"])

    splash_session_dir = splash_output_dir if splash_output_dir is not None else _SPLASH_DIR / session_id
    splash_session_dir.mkdir(parents=True, exist_ok=True)

    gen = ImageGenerator()

    # 加载或初始化 splash session 元数据
    splash_meta_file = splash_session_dir / "splash_session.json"
    splash_meta = _load_json(splash_meta_file, {
        "session_id": session_id,
        "created_at": datetime.now().isoformat(),
        "provider": provider,
        "splashes": [],
    })
    existing_splash_ids = {s["id"] for s in splash_meta.get("splashes", [])}

    # 重跑时按 logo_id 去重（不能按 splash_id：其含批内位置序号，同一 LOGO 在不同批次
    # 位置会变，导致去重失效重复出图）。已出过启动图的 LOGO 直接跳过，只补新增的。
    done_logo_ids = {s["logo_id"] for s in splash_meta.get("splashes", [])}
    pending = [l for l in target_logos if l["id"] not in done_logo_ids]
    skipped_cnt = len(target_logos) - len(pending)
    if skipped_cnt:
        print(f"⏭  跳过 {skipped_cnt} 张已生成启动图的 LOGO")
    target_logos = pending

    total = min(len(target_logos), splash_count) if splash_count else len(target_logos)
    if total == 0:
        print("✅ 所有 LOGO 均已生成启动图，无需重复生成")
        return []

    print(f"🚀 开始生成启动图（本次新增 {total} 张）...")
    print(f"   provider : {provider}\n")

    splash_files: list[Path] = []
    splash_meta_lock = threading.Lock()

    def generate_splash_task(idx: int, logo: dict) -> Path | None:
        logo_path = session_dir / logo["file"]
        if not logo_path.exists():
            print(f"[{idx}/{total}] ⚠️  图片文件不存在: {logo_path.name}，跳过")
            return None

        logo_bytes = logo_path.read_bytes()
        ref_image = ImageInput(image_bytes=logo_bytes, media_type="image/png")

        prompt, variant_id = _build_splash_prompt(logo, good_splash_prompts, splash_feedback_library, paths["styles"])
        variant_desc = next((v["desc"] for v in _SPLASH_VARIANTS if v["id"] == variant_id), variant_id)
        print(f"[{idx:2d}/{total}] {logo['id']} | {logo.get('style_name', '')} | {logo.get('character', '')} | 变体：{variant_desc}")
        t0 = time.time()
        last_err = None
        for attempt in range(1, 4):
            try:
                result = gen.generate(
                    prompt,
                    size="1125x2436",
                    n=1,
                    provider=provider,
                    reference_images=[ref_image],
                )
                elapsed = time.time() - t0
                splash_filename = f"splash_{idx:03d}_{logo['id']}.png"
                splash_file = splash_session_dir / splash_filename
                # 背景生成后把 logo 合成上去得到成品启动图
                composed = _composite_logo_on_splash(result.image_bytes, logo_bytes)
                splash_file.write_bytes(composed)
                print(f"[{idx:2d}/{total}] ✅ {elapsed:.1f}s → {splash_filename}"
                      + (f" (重试{attempt-1}次)" if attempt > 1 else ""))

                splash_id = f"sp_{idx:03d}_{logo['id']}"
                with splash_meta_lock:
                    if splash_id not in existing_splash_ids:
                        splash_meta.setdefault("splashes", []).append({
                            "id": splash_id,
                            "file": splash_filename,
                            "logo_id": logo["id"],
                            "style_id": logo.get("style_id", ""),
                            "style_name": logo.get("style_name", ""),
                            "character": logo.get("character", ""),
                            "variant": variant_id,
                            "prompt": prompt,
                            "approved": False,
                            "note": "",
                        })
                        existing_splash_ids.add(splash_id)
                    _save_json(splash_meta_file, splash_meta)
                return splash_file
            except Exception as e:
                last_err = e
                print(f"[{idx:2d}/{total}] ⚠️  第{attempt}次失败: {e}"
                      + ("，重试中..." if attempt < 3 else ""))
                if attempt < 3:
                    time.sleep(2 * attempt)
        elapsed = time.time() - t0
        print(f"[{idx:2d}/{total}] ❌ {elapsed:.1f}s 最终失败: {last_err}")
        return None

    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = {
            executor.submit(generate_splash_task, idx, logo): idx
            for idx, logo in enumerate(target_logos[:total], start=1)
        }
        for future in as_completed(futures):
            result_file = future.result()
            if result_file is not None:
                splash_files.append(result_file)

    # splash_session.json 已在每张图完成时实时写入

    print(f"\n✅ 完成！生成 {len(splash_files)} 张启动图")
    print(f"   目录: {splash_session_dir}")

    if sync_feishu:
        _on_splash_created(session, splash_files, splash_meta, splash_session_dir)
    return splash_files


def _record_approved_logo_splash_prompts(
    session_id: str,
    theme: str,
    approved_logo_ids: set[str],
) -> None:
    """把「已通过 LOGO」对应的启动图 prompt 追加到 good_splash_prompts。

    生成阶段就沉淀已通过 LOGO 的 splash prompt（不依赖本次是否新出图），
    覆盖「先出图 → 后在飞书通过 LOGO → 重跑」时启动图被去重跳过、prompt 漏记的场景。
    按 gsp_id 去重幂等。启动图成品审核仍由 splash approve 负责（含反馈词库 / 蒸馏）。
    """
    paths = _theme_paths(theme)
    splash_meta_file = _SPLASH_DIR / session_id / "splash_session.json"
    splash_meta = _load_json(splash_meta_file, {})
    good_splash_prompts = _load_json(paths["good_splash_prompts"], [])
    existing_ids = {p["id"] for p in good_splash_prompts}

    added = 0
    for splash in splash_meta.get("splashes", []):
        if splash.get("logo_id") not in approved_logo_ids:
            continue
        gsp_id = f"gsp_{session_id}_{splash['id']}"
        if gsp_id in existing_ids:
            continue
        good_splash_prompts.append({
            "id": gsp_id,
            "session_id": session_id,
            "splash_id": splash["id"],
            "style": splash.get("style_id", ""),
            "style_name": splash.get("style_name", ""),
            "character": splash.get("character", ""),
            "variant": splash.get("variant", ""),
            "prompt": splash["prompt"],
            "approved_at": datetime.now().isoformat(),
            "note": "",
        })
        existing_ids.add(gsp_id)
        added += 1

    if added:
        _save_json(paths["good_splash_prompts"], good_splash_prompts)
        print(f"📝 已记录 {added} 条已通过 LOGO 的启动图 prompt → good_splash_prompts_{theme}.json（共 {len(good_splash_prompts)} 条）")


def cmd_splash(args: argparse.Namespace) -> None:
    if getattr(args, "sheet2", False):
        _use_sheet2()
    session_id: str = args.session
    session_dir = _SESSIONS_DIR / session_id
    session_file = session_dir / "session.json"

    if not session_file.exists():
        print(f"❌ 找不到会话: {session_id}")
        sys.exit(1)

    session = _load_json(session_file, {})
    approved = [l for l in session.get("logos", []) if l.get("approved") and not l.get("failed")]
    theme: str = session.get("theme", "cartoon")
    paths = _theme_paths(theme)

    # 总是回飞书增量补齐已通过 LOGO（以飞书为准，只增不减）：
    # 之前只在本地零通过时才同步，导致「先通过一张 → 再在飞书通过其余 → 本地不再补齐」
    # 的场景漏图（只按本地那一张出启动图）。
    if _FEISHU_ENABLED:
        feishu_rows = _feishu.get_approved_logos(session_id)
        if feishu_rows:
            target_nums: set[int] = set()
            # logo_desc 有两种格式（旧表/新表 fill 带 app_name），不能取固定位置，
            # 遍历所有片段找 logo_<数字>（与 cmd_approve 一致）。
            for row in feishu_rows:
                desc = row.get("logo_desc", "")
                for part in (p.strip() for p in desc.split("|")):
                    if part.startswith("logo_"):
                        try:
                            target_nums.add(int(part.replace("logo_", "")))
                        except ValueError:
                            pass
            newly_synced = 0
            for logo in session.get("logos", []):
                num = int(logo["id"].replace("logo_", ""))
                if num in target_nums and not logo.get("approved"):
                    logo["approved"] = True
                    newly_synced += 1
            if newly_synced:
                _save_json(session_file, session)
                print(f"📥 从飞书增量同步到 {newly_synced} 张新通过的 LOGO")
            approved = [l for l in session.get("logos", []) if l.get("approved") and not l.get("failed")]

    # 生成范围：优先已通过 LOGO；一张都没通过时回退到全部非 failed 图标，
    # 让「未审核」也能先出启动图（去重逻辑保证已出过的不重复）。
    approved_ids = {l["id"] for l in approved}
    if approved:
        targets = approved
    else:
        targets = [l for l in session.get("logos", []) if not l.get("failed")]
        if not targets:
            print("❌ 该会话没有可用的图片（全部失败或不存在）")
            sys.exit(1)
        print(f"ℹ️  暂无已通过 LOGO，先为全部 {len(targets)} 张图标生成启动图")

    provider: str = args.provider or "openai_images_edits"
    splash_count: int = args.count

    _run_splash_generation(session, session_dir, theme, provider, targets, splash_count)

    # 已通过 LOGO 的启动图 prompt 在此沉淀到 good_splash_prompts（不看本次是否新出图，
    # 覆盖「先出图 → 后通过 LOGO → 重跑被去重跳过」的漏记场景）。
    if approved_ids:
        _record_approved_logo_splash_prompts(session_id, theme, approved_ids)

    print(f"\n下一步：标记满意的启动图")
    print(f"  python logo_workflow.py splash approve --session {session_id} --ids 1,2")
    print(f"  或从飞书读取：python logo_workflow.py splash approve --session {session_id} --from-feishu")


def cmd_styles(args: argparse.Namespace) -> None:
    sub = args.styles_cmd
    theme: str = getattr(args, "theme", "cartoon")
    paths = _theme_paths(theme)

    if sub == "list":
        styles = _load_json(paths["styles"], [])
        if not styles:
            print("（风格库为空）")
            return
        print(f"{'#':<4} {'ID':<20} {'名称':<12} {'状态':<6} 关键词")
        print("-" * 80)
        for i, s in enumerate(styles, 1):
            status = "✅" if s.get("enabled", True) else "❌"
            kw = s.get("keywords", "")[:50]
            print(f"{i:<4} {s['id']:<20} {s['name']:<12} {status:<6} {kw}...")

    elif sub == "add":
        styles = _load_json(paths["styles"], [])
        if any(s["id"] == args.id for s in styles):
            print(f"❌ 风格 ID {args.id!r} 已存在")
            sys.exit(1)
        styles.append({
            "id": args.id,
            "name": args.name,
            "keywords": args.keywords,
            "enabled": True,
        })
        _save_json(paths["styles"], styles)
        print(f"✅ 已添加风格: {args.id} ({args.name})")

    elif sub == "toggle":
        styles = _load_json(paths["styles"], [])
        found = False
        for s in styles:
            if s["id"] == args.id:
                enabled = args.enabled.lower() not in ("false", "0", "no")
                s["enabled"] = enabled
                found = True
                print(f"✅ 风格 {args.id!r} 已{'启用' if enabled else '禁用'}")
                break
        if not found:
            print(f"❌ 找不到风格 ID: {args.id!r}")
            sys.exit(1)
        _save_json(paths["styles"], styles)

    elif sub == "prompts":
        good_prompts = _load_json(paths["good_prompts"], [])
        if not good_prompts:
            print("（暂无历史优质 prompt）")
            return
        style_filter = getattr(args, "style", None)
        filtered = [p for p in good_prompts if not style_filter or p.get("style") == style_filter]
        print(f"共 {len(filtered)} 条优质 prompt：\n")
        for p in filtered:
            print(f"  [{p['id']}] {p.get('style_name', p.get('style', ''))} | {p.get('character', '')} | {p['approved_at'][:10]}")
            print(f"  {p['prompt'][:120]}...\n")

    else:
        print(f"❌ 未知子命令: {sub}")
        sys.exit(1)


def cmd_splash_approve(args: argparse.Namespace) -> None:
    if getattr(args, "sheet2", False):
        _use_sheet2()
    session_id: str = args.session
    splash_session_dir = _SPLASH_DIR / session_id
    splash_meta_file = splash_session_dir / "splash_session.json"

    if not splash_meta_file.exists():
        print(f"❌ 找不到启动图会话: {session_id}")
        print(f"   请先运行: python logo_workflow.py splash generate --session {session_id}")
        sys.exit(1)

    splash_meta = _load_json(splash_meta_file, {})
    splashes: list = splash_meta.get("splashes", [])

    # 从对应 logo session 读取 theme
    logo_session_file = _SESSIONS_DIR / session_id / "session.json"
    theme: str = _load_json(logo_session_file, {}).get("theme", "cartoon") if logo_session_file.exists() else "cartoon"
    paths = _theme_paths(theme)

    from_feishu: bool = getattr(args, "from_feishu", False)
    if from_feishu:
        if not _FEISHU_ENABLED:
            print("❌ feishu_sync 模块不可用")
            sys.exit(1)
        feishu_rows = _feishu.get_approved_splashes(session_id)
        if not feishu_rows:
            print(f"⚠️  飞书表格中没有 session={session_id} 且启动图状态=已通过 的行")
            sys.exit(0)
        # splash_desc 格式：变体 | sp_001_logo_001，取序号
        target_nums = set()
        for row in feishu_rows:
            desc = row.get("splash_desc", "")
            parts = [p.strip() for p in desc.split("|")]
            if len(parts) >= 2:
                sp_id = parts[-1]  # sp_001_logo_001
                try:
                    target_nums.add(int(sp_id.split("_")[1]))
                except (ValueError, IndexError):
                    pass
        print(f"📥 从飞书读取到 {len(target_nums)} 个已通过启动图：{sorted(target_nums)}")
    else:
        raw_ids = getattr(args, "ids", "") or ""
        try:
            target_nums = {int(x.strip()) for x in raw_ids.split(",") if x.strip()}
        except ValueError:
            print("❌ --ids 格式错误，应为逗号分隔的数字，如 1,2")
        sys.exit(1)

    note: str = args.note or ""
    good_splash_prompts = _load_json(paths["good_splash_prompts"], [])
    existing_ids = {p["id"] for p in good_splash_prompts}

    approved_splashes = []
    for splash in splashes:
        # id 格式 sp_001_logo_001，取序号部分
        num = int(splash["id"].split("_")[1])
        if num in target_nums:
            splash["approved"] = True
            if note:
                splash["note"] = note
            approved_splashes.append(splash)

            gsp_id = f"gsp_{session_id}_{splash['id']}"
            if gsp_id not in existing_ids:
                good_splash_prompts.append({
                    "id": gsp_id,
                    "session_id": session_id,
                    "splash_id": splash["id"],
                    "style": splash.get("style_id", ""),
                    "style_name": splash.get("style_name", ""),
                    "character": splash.get("character", ""),
                    "variant": splash.get("variant", ""),
                    "prompt": splash["prompt"],
                    "approved_at": datetime.now().isoformat(),
                    "note": note,
                })
                # 写入启动图反馈词库
                _append_to_splash_feedback_library(
                    prompt=splash["prompt"],
                    style_id=splash.get("style_id", ""),
                    style_name=splash.get("style_name", ""),
                    character=splash.get("character", ""),
                    variant_id=splash.get("variant", "minimal_brand"),
                    source_id=gsp_id,
                    splash_feedback_file=paths["splash_feedback"],
                )

    _save_json(splash_meta_file, splash_meta)
    _save_json(paths["good_splash_prompts"], good_splash_prompts)

    # 检查各风格是否触发蒸馏
    styles = _load_json(paths["styles"], [])
    styles_updated = False
    for style in styles:
        style_prompts = [p for p in good_splash_prompts if p.get("style") == style["id"]]
        count = len(style_prompts)
        prev = style.get("distilled_splash_from_count", 0)
        if count >= 5 and count % 5 == 0 and count > prev:
            print(f"\n🔬 风格「{style['name']}」启动图已积累 {count} 条，正在蒸馏...")
            hint = _distill_splash_hints(style, style_prompts)
            if hint:
                style["distilled_splash_hint"] = hint
                style["distilled_splash_at"] = datetime.now().strftime("%Y-%m-%d")
                style["distilled_splash_from_count"] = count
                styles_updated = True
                print(f"   ✅ 蒸馏完成：{hint[:80]}...")
            else:
                print(f"   ⚠️  蒸馏失败（API 不可用），跳过")
    if styles_updated:
        _save_json(paths["styles"], styles)

    print(f"✅ 已标记 {len(approved_splashes)} 张启动图为可用")
    for sp in approved_splashes:
        print(f"   {sp['id']} | {sp.get('style_name', '')} | {sp.get('character', '')}")
    print(f"\n优质启动图 prompt 已记录到 good_splash_prompts_{theme}.json（共 {len(good_splash_prompts)} 条）")


def _parse_approved_nums_from_desc(desc: str) -> set[int]:
    """从飞书 logo_desc 中提取已通过 logo 的编号。

    desc 有两种格式：
      append_logo_row：风格 | 角色 | logo_001
      fill_logo_row（带 app_name）：风格 | logo_001 | AppName
    因此遍历所有片段，找出形如 logo_<数字> 的片段（与 cmd_approve 一致）。
    """
    nums: set[int] = set()
    for part in (p.strip() for p in (desc or "").split("|")):
        if part.startswith("logo_"):
            try:
                nums.add(int(part.replace("logo_", "")))
            except ValueError:
                pass
    return nums


def cmd_sync_good(args: argparse.Namespace) -> None:
    """一次性核对所有 session 的飞书审核结果，增量补齐各主题 good_prompts。

    与逐个 `approve --from-feishu` 的区别：只调一次飞书全表读取，再按 session 分组，
    遍历本地所有 session.json，按飞书「已通过」状态回填 approved，并把尚未记录
    （gp_id 去重）的优质 prompt 追加到 good_prompts_{theme}.json。
    """
    if not _FEISHU_ENABLED:
        print("❌ feishu_sync 模块不可用，无法从飞书核对")
        sys.exit(1)

    if getattr(args, "sheet2", False):
        _use_sheet2()

    theme_filter: str | None = getattr(args, "theme", None)
    dry_run: bool = getattr(args, "dry_run", False)
    no_distill: bool = getattr(args, "no_distill", False)

    # 1) 一次性读全表，构建 session_id -> 已通过 logo 编号集合
    print("📥 读取飞书表格（一次性全表）...")
    rows = _feishu.read_all_rows()
    approved_by_session: dict[str, set[int]] = {}
    for row in rows:
        if row.get("logo_status") != _feishu.STATUS_APPROVED:
            continue
        sid = row.get("logo_session")
        if not sid:
            continue
        approved_by_session.setdefault(sid, set()).update(
            _parse_approved_nums_from_desc(row.get("logo_desc", ""))
        )
    print(f"   飞书共 {len(approved_by_session)} 个 session 含已通过 LOGO\n")

    # 2) 遍历本地所有 session.json
    session_files = sorted(_SESSIONS_DIR.glob("*/session.json"))
    if not session_files:
        print(f"❌ 未找到任何 session：{_SESSIONS_DIR}")
        sys.exit(1)

    # 各主题的 good_prompts 缓存（懒加载，避免重复读盘）
    good_prompts_cache: dict[str, list] = {}
    existing_ids_cache: dict[str, set] = {}
    added_by_theme: dict[str, int] = {}
    touched_themes: set[str] = set()

    scanned = 0
    total_added = 0

    for session_file in session_files:
        session_id = session_file.parent.name
        session = _load_json(session_file, {})
        theme: str = session.get("theme", "cartoon")
        if theme_filter and theme != theme_filter:
            continue
        scanned += 1

        target_nums = approved_by_session.get(session_id, set())
        if not target_nums:
            continue

        paths = _theme_paths(theme)
        if theme not in good_prompts_cache:
            gp = _load_json(paths["good_prompts"], [])
            good_prompts_cache[theme] = gp
            existing_ids_cache[theme] = {p["id"] for p in gp}
            added_by_theme.setdefault(theme, 0)
        good_prompts = good_prompts_cache[theme]
        existing_ids = existing_ids_cache[theme]

        is_img2img = session.get("mode") == "img2img"
        session_changed = False

        for logo in session.get("logos", []):
            try:
                num = int(logo["id"].replace("logo_", ""))
            except (ValueError, KeyError):
                continue
            if num not in target_nums or logo.get("failed"):
                continue

            if not logo.get("approved"):
                logo["approved"] = True
                session_changed = True

            if is_img2img:
                continue
            gp_id = f"gp_{session_id}_{logo['id']}"
            if gp_id in existing_ids:
                continue
            existing_ids.add(gp_id)
            good_prompts.append({
                "id": gp_id,
                "session_id": session_id,
                "logo_id": logo["id"],
                "style": logo.get("style_id", ""),
                "style_name": logo.get("style_name", ""),
                "character": logo.get("character", ""),
                "prompt": logo.get("prompt", ""),
                "approved_at": datetime.now().isoformat(),
                "note": logo.get("note", ""),
            })
            added_by_theme[theme] += 1
            total_added += 1
            touched_themes.add(theme)
            if not dry_run:
                _append_to_feedback_library(
                    prompt=logo.get("prompt", ""),
                    style_id=logo.get("style_id", ""),
                    style_name=logo.get("style_name", ""),
                    character=logo.get("character", ""),
                    source_id=gp_id,
                    feedback_library_file=paths["feedback_library"],
                )

        if session_changed and not dry_run:
            _save_json(session_file, session)

    # 3) 落盘 good_prompts + 蒸馏检查
    if not dry_run:
        for theme in touched_themes:
            paths = _theme_paths(theme)
            good_prompts = good_prompts_cache[theme]
            _save_json(paths["good_prompts"], good_prompts)

            if no_distill:
                continue
            styles = _load_json(paths["styles"], [])
            styles_updated = False
            for style in styles:
                style_prompts = [p for p in good_prompts if p.get("style") == style["id"]]
                count = len(style_prompts)
                prev = style.get("distilled_from_count", 0)
                if count >= 5 and count % 5 == 0 and count > prev:
                    print(f"🔬 [{theme}] 风格「{style['name']}」已积累 {count} 条，正在蒸馏...")
                    hint = _distill_style_hints(style, style_prompts)
                    if hint:
                        style["distilled_hint"] = hint
                        style["distilled_at"] = datetime.now().strftime("%Y-%m-%d")
                        style["distilled_from_count"] = count
                        styles_updated = True
                        print(f"   ✅ 蒸馏完成：{hint[:80]}...")
                    else:
                        print(f"   ⚠️  蒸馏失败（API 不可用），跳过")
            if styles_updated:
                _save_json(paths["styles"], styles)

    # 4) 汇总
    prefix = "🔍 [dry-run] " if dry_run else "✅ "
    print(f"\n{prefix}扫描 {scanned} 个 session，新增 {total_added} 条优质 prompt")
    for theme in sorted(added_by_theme):
        if added_by_theme[theme] or not theme_filter:
            total = len(good_prompts_cache.get(theme, []))
            print(f"   {theme}: 新增 {added_by_theme[theme]} 条，good_prompts 共 {total} 条")
    if dry_run:
        print("\n（dry-run 模式，未写入任何文件）")


# ──────────────────────────────────────────────────────────────────────────
# 无飞书、可编程调用入口（供 logo_bridge 复用；不读写飞书表、不依赖全局 _feishu）
# ──────────────────────────────────────────────────────────────────────────

def _build_programmatic_logo_prompt(
    *,
    theme: str,
    mode: str,
    app_name: str,
    description: str,
    logo_requirement: str,
    good_prompts: list,
    prompt_library: dict,
    feedback_library: dict,
    style: dict,
    styles: list,
    include_name: bool = True,
    include_product_description: bool = True,
) -> tuple[str, str]:
    """为可编程调用构造单张 Logo 的 prompt，复用既有词库与 prompt 构建逻辑。

    返回 (prompt, base_prompt)。
    - img2img：固定 prompt，忽略词库。
    - llm：委托 _build_logo_prompt（会调用 LLM，需要网络）。
    - direct：从词库抽 base_prompt，替换样例品牌名，拼接显式的 logo_requirement /
      description / app_name 后缀（复用 direct 模式的意图，不复制全部主题分支）。
    """
    if mode == "img2img":
        return _build_img2img_prompt(), ""

    # 从词库抽一条 base_prompt（优先反馈词库，回退参考词库），复用既有词库组织
    _EXCLUDE_CATS = ["single_character_animal"]
    fb_pool = [e for cat, entries in feedback_library.items()
               if cat not in _EXCLUDE_CATS for e in entries]
    lib_pool = [e for cat, entries in prompt_library.items()
                if cat not in _EXCLUDE_CATS for e in entries]
    base_pool = fb_pool if len(fb_pool) >= 10 else (lib_pool or fb_pool)
    base_prompt = random.choice(base_pool)["prompt"] if base_pool else ""

    if mode == "llm":
        # 委托既有 LLM prompt 构建（唯一 prompt 来源，需网络）
        kwargs: dict = {
            "style": style,
            "base_prompt": base_prompt,
            "good_prompts": good_prompts,
            "feedback_library": feedback_library,
            "prompt_library": prompt_library,
            "app_name": app_name if include_name else None,
            "theme": theme,
            "product_theme": (description.strip() or None) if include_product_description else None,
        }
        if theme == "cartoon":
            # 与 cmd_generate 一致：子项加权先行定母题 + 兼容风格 + 协调 combo
            target_cat, subject = _pick_cartoon_subject()
            kwargs["target_category"] = target_cat
            kwargs["cartoon_subject"] = subject
            kwargs["style"] = _pick_compatible_style(target_cat, styles)
            kwargs["combo"] = _assign_cartoon_combo(set(), target_cat)
        prompt = _build_logo_prompt(**kwargs)
        return prompt, base_prompt

    # direct：base_prompt + 显式需求/描述/app_name 后缀
    base = base_prompt
    if include_name and app_name:
        base = _replace_sample_brand_name(base, app_name, theme)
    req_clause = f" {logo_requirement.strip()}." if logo_requirement.strip() else ""
    desc_clause = (
        f" Product context: {description.strip()}."
        if include_product_description and description.strip() else ""
    )
    if include_name and app_name:
        name_clause = (
            f' Include the app name "{app_name}" as clean, clearly legible text, '
            f'spelled exactly as "{app_name}".'
        )
    else:
        name_clause = ""
    suffix = " Square canvas, no rounded corners, no circular crop."
    prompt = f"{base}{req_clause}{desc_clause}{name_clause}{suffix}"
    return prompt, base_prompt


def generate_logo_programmatic(
    *,
    project_id: str,
    variant: int,
    app_name: str,
    theme: str,
    mode: str,
    work_dir: Path,
    description: str = "",
    logo_requirement: str = "",
    provider: str = "openai_official",
    size: str = "1024x1024",
    generator: "ImageGenerator | None" = None,
    include_name: bool = True,
    include_product_description: bool = True,
) -> dict:
    """无飞书、可编程的单张 Logo 生成入口（供 logo_bridge 调用）。

    复用既有词库 / 风格库与图片生成器，为一个 (project_id, variant) 生成一张 Logo，
    写入受控 work_dir。绝不读写任何飞书表、不依赖全局 _feishu、不调用飞书同步函数。

    生成失败（图片生成器抛错）会向上抛出异常，由调用方转成结构化错误。
    返回一个可安全持久化的结果字典（含 logo 文件路径、实际 prompt、主题与元数据）。
    """
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    paths = _theme_paths(theme)

    if mode == "img2img":
        good_prompts, prompt_library, feedback_library = [], {}, {}
        style = {"id": "", "name": ""}
    else:
        styles = [s for s in _load_json(paths["styles"], []) if s.get("enabled", True)]
        if not styles:
            raise RuntimeError(f"主题 {theme} 没有可用风格（{paths['styles']}）")
        style = random.choice(styles)
        good_prompts = _load_json(paths["good_prompts"], [])
        prompt_library = _load_prompt_library(paths["prompt_library"])
        feedback_library = _load_feedback_library(paths["feedback_library"])

    prompt, base_prompt = _build_programmatic_logo_prompt(
        theme=theme,
        mode=mode,
        app_name=app_name,
        description=description,
        logo_requirement=logo_requirement,
        good_prompts=good_prompts,
        prompt_library=prompt_library,
        feedback_library=feedback_library,
        style=style,
        styles=styles,
        include_name=include_name,
        include_product_description=include_product_description,
    )

    gen = generator or ImageGenerator()
    safe_name = _sanitize_name(app_name) if app_name else ""
    filename = f"{safe_name}-logo.png" if safe_name else "logo.png"

    if mode == "img2img":
        ref_images, _ref_paths = _pick_img2img_ref_images()
        result = gen.generate(prompt, size=size, n=1, reference_images=ref_images)
    else:
        result = gen.generate(prompt, size=size, n=1, provider=provider)

    logo_path = work_dir / filename
    logo_path.write_bytes(_finalize_logo_bytes(result.image_bytes))

    logo_id = f"logo_{project_id}_v{variant}"
    return {
        "logo_id": logo_id,
        "file": filename,
        "path": logo_path,
        "prompt": prompt,
        "base_prompt": base_prompt,
        "theme": theme,
        "mode": mode,
        "style_id": style.get("id", ""),
        "style_name": style.get("name", ""),
    }


def edit_logo_programmatic(
    *,
    project_id: str,
    variant: int,
    app_name: str,
    theme: str,
    work_dir: Path,
    reference_logo_path: str | Path,
    edit_instruction: str = "",
    provider: str = "openai_images_edits",
    size: str = "1024x1024",
    generator: "ImageGenerator | None" = None,
) -> dict:
    """以现有 Logo 图片为唯一视觉输入执行二次编辑，生成独立新版本。

    不复用原始文生图 prompt。edit_instruction 为空时使用保守的视觉精修指令，保持
    主体识别、文字和构图，只改善完成度。输出结构与 generate_logo_programmatic 一致，
    供 bridge 后续复用启动图生成和归档流程。
    """
    source = Path(reference_logo_path).resolve()
    if not source.is_file():
        raise FileNotFoundError(f"参考 Logo 不存在：{source}")

    instruction = edit_instruction.strip()
    if not instruction:
        instruction = (
            "Refine this existing app logo while preserving its core subject, identity, composition, "
            "brand text, and recognizable visual concept. Improve shape precision, spacing, color "
            "harmony, edge quality, and professional polish. Do not redesign it into a different logo."
        )
    prompt = (
        "Edit the provided logo image according to the instruction below. Treat the image as the source "
        "of truth; do not recreate it from an earlier text prompt. Keep a square canvas with no rounded "
        f"corner mask or circular crop.\n\nEdit instruction: {instruction}"
    )

    gen = generator or ImageGenerator()
    result = gen.generate(
        prompt,
        size=size,
        n=1,
        provider=provider,
        reference_image=ImageInput(image_bytes=source.read_bytes(), media_type="image/png"),
    )

    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    safe_name = _sanitize_name(app_name) if app_name else ""
    filename = f"{safe_name}-logo.png" if safe_name else "logo.png"
    logo_path = work_dir / filename
    logo_path.write_bytes(_finalize_logo_bytes(result.image_bytes))

    return {
        "logo_id": f"logo_{project_id}_v{variant}",
        "file": filename,
        "path": logo_path,
        "prompt": prompt,
        "base_prompt": "",
        "theme": theme,
        "mode": "edit",
        "style_id": "",
        "style_name": "二次优化",
        "edit_instruction": instruction,
    }


def generate_splash_programmatic(
    *,
    logo_result: dict,
    theme: str,
    work_dir: Path,
    provider: str | None = None,
    generator: "ImageGenerator | None" = None,
) -> Path | None:
    """无飞书、可编程的单张启动图生成入口（复用 _run_splash_generation 核心）。

    以 generate_logo_programmatic 的结果为参考 LOGO，生成一张启动图到受控 work_dir。
    sync_feishu=False → 不触发任何飞书回填。返回启动图文件路径（无则 None）。
    """
    work_dir = Path(work_dir)
    session_id = logo_result["logo_id"]
    # 构造 _run_splash_generation 所需的最小 session + target_logos。
    session = {"session_id": session_id, "theme": theme, "logos": []}
    logo_entry = {
        "id": logo_result["logo_id"],
        "file": logo_result["file"],
        "style_id": logo_result.get("style_id", ""),
        "style_name": logo_result.get("style_name", ""),
        "prompt": logo_result.get("prompt", ""),
    }
    # logo 文件位于 work_dir（session_dir 传 work_dir，_run_splash_generation 从
    # session_dir / logo["file"] 读参考图）。
    if generator is not None:
        # 复用共享核心时其内部会自建 ImageGenerator；测试通过 monkeypatch
        # 模块级 ImageGenerator 注入 mock，此参数保留仅为接口对齐。
        pass
    splash_files = _run_splash_generation(
        session,
        session_dir=work_dir,
        theme=theme,
        provider=provider,
        target_logos=[logo_entry],
        splash_output_dir=work_dir,
        sync_feishu=False,
    )
    return splash_files[0] if splash_files else None


def main() -> None:
    setup_logger()
    parser = argparse.ArgumentParser(description="批量卡通 LOGO 生成工作流")
    sub = parser.add_subparsers(dest="cmd", required=True)

    # generate
    p_gen = sub.add_parser("generate", help="批量生成 LOGO")
    p_gen.add_argument("--count", type=int, default=50, help="生成张数（默认50）；--with-names 模式下由飞书名字数量决定，此参数忽略")
    p_gen.add_argument("--provider", default="openai_official", help="供应商（默认 openai_official）")
    p_gen.add_argument("--size", default="1024x1024", help="尺寸（默认 1024x1024）")
    p_gen.add_argument("--mode", default="direct", choices=["llm", "direct", "img2img"],
                       help="生成模式：direct=直接使用词库prompt文生图（默认），llm=LLM基于词库维度生成变体，img2img=随机参考图+固定prompt图生图")
    p_gen.add_argument("--theme", default="cartoon",
                       help="词库主题（默认 cartoon）；对应 logo_workflow/{theme}/ 目录")
    p_gen.add_argument("--with-names", action="store_true",
                       help="从飞书读取有效 app_name（B列有名字且未生成过的行），每个名字生成一张图并回填到对应行")

    # approve
    p_app = sub.add_parser("approve", help="标记选中图片")
    p_app.add_argument("--session", required=True, help="会话 ID（如 20260515_143000）")
    p_app.add_argument("--ids", default="", help="选中的图片编号，逗号分隔（如 1,3,7）；与 --from-feishu 二选一")
    p_app.add_argument("--note", default="", help="备注（可选）")
    p_app.add_argument("--from-feishu", action="store_true", help="从飞书表格读取已通过的 LOGO")
    p_app.add_argument("--sheet2", action="store_true", help="使用新表（设计批量生产记录表2.0）")

    # splash
    p_spl = sub.add_parser("splash", help="生成启动图 / 标记启动图")
    spl_sub = p_spl.add_subparsers(dest="splash_cmd")

    # splash generate（也是直接 splash --session xxx 的兼容入口）
    p_spl_gen = spl_sub.add_parser("generate", help="生成启动图")
    p_spl_gen.add_argument("--session", required=True, help="会话 ID")
    p_spl_gen.add_argument("--count", type=int, default=0, help="生成张数（默认全部已选）")
    p_spl_gen.add_argument("--provider", default=None, help="供应商（默认 openai_images_edits）")

    # splash approve
    p_spl_app = spl_sub.add_parser("approve", help="标记满意的启动图")
    p_spl_app.add_argument("--session", required=True, help="会话 ID")
    p_spl_app.add_argument("--ids", default="", help="启动图序号，逗号分隔（如 1,2）；与 --from-feishu 二选一")
    p_spl_app.add_argument("--note", default="", help="备注（可选）")
    p_spl_app.add_argument("--from-feishu", action="store_true", help="从飞书表格读取已通过的启动图")

    # styles
    p_sty = sub.add_parser("styles", help="管理风格库")
    p_sty.add_argument("--theme", default="cartoon",
                       help="词库主题（默认 cartoon）；对应 logo_workflow/{theme}/ 目录")
    sty_sub = p_sty.add_subparsers(dest="styles_cmd", required=True)

    sty_sub.add_parser("list", help="列出所有风格")

    p_add = sty_sub.add_parser("add", help="新增风格")
    p_add.add_argument("--id", required=True, help="风格 ID（英文，如 cyberpunk）")
    p_add.add_argument("--name", required=True, help="风格名称（如 赛博朋克）")
    p_add.add_argument("--keywords", required=True, help="风格关键词（英文，用于 prompt）")

    p_tog = sty_sub.add_parser("toggle", help="启用/禁用风格")
    p_tog.add_argument("--id", required=True, help="风格 ID")
    p_tog.add_argument("--enabled", required=True, help="true 或 false")

    p_pmt = sty_sub.add_parser("prompts", help="查看历史优质 prompt")
    p_pmt.add_argument("--style", default=None, help="按风格 ID 过滤（可选）")

    # sync-good
    p_sync = sub.add_parser("sync-good",
                            help="一次性核对所有 session 的飞书审核结果，增量补齐 good_prompts")
    p_sync.add_argument("--theme", default=None,
                        help="只处理指定主题（可选，默认处理所有主题）")
    p_sync.add_argument("--no-distill", action="store_true",
                        help="跳过风格蒸馏（避免大量 LLM 调用）")
    p_sync.add_argument("--dry-run", action="store_true",
                        help="只统计将新增多少条，不写任何文件")
    p_sync.add_argument("--sheet2", action="store_true",
                        help="使用新表（设计批量生产记录表2.0）")

    # batch（新表多主题批量生成）
    p_batch = sub.add_parser("batch", help="新表多主题批量生成 / 审核 / 同步")
    batch_sub = p_batch.add_subparsers(dest="batch_cmd", required=True)

    p_batch_gen = batch_sub.add_parser("generate", help="读新表，按主题分组跨主题批量生成")
    p_batch_gen.add_argument("--provider", default="openai_official", help="供应商（默认 openai_official）")
    p_batch_gen.add_argument("--size", default="1024x1024", help="尺寸（默认 1024x1024）")
    p_batch_gen.add_argument("--mode", default="direct", choices=["llm", "direct", "img2img"],
                             help="生成模式（默认 direct）")

    # batch splash（新表启动图流程）：复用 cmd_splash / cmd_splash_approve，内部走新表 DAO
    p_batch_spl = batch_sub.add_parser("splash", help="新表启动图：生成 / 标记")
    batch_spl_sub = p_batch_spl.add_subparsers(dest="batch_splash_cmd", required=True)

    p_batch_spl_gen = batch_spl_sub.add_parser("generate", help="以已通过 LOGO 生成启动图")
    p_batch_spl_gen.add_argument("--session", required=True, help="会话 ID")
    p_batch_spl_gen.add_argument("--count", type=int, default=0, help="生成张数（默认全部已选）")
    p_batch_spl_gen.add_argument("--provider", default=None, help="供应商（默认 openai_images_edits）")

    p_batch_spl_app = batch_spl_sub.add_parser("approve", help="标记满意的启动图")
    p_batch_spl_app.add_argument("--session", required=True, help="会话 ID")
    p_batch_spl_app.add_argument("--ids", default="", help="启动图序号，逗号分隔（如 1,2）；与 --from-feishu 二选一")
    p_batch_spl_app.add_argument("--note", default="", help="备注（可选）")
    p_batch_spl_app.add_argument("--from-feishu", action="store_true", help="从飞书新表读取已通过的启动图")

    args = parser.parse_args()

    if args.cmd == "generate":
        cmd_generate(args)
    elif args.cmd == "approve":
        cmd_approve(args)
    elif args.cmd == "batch":
        batch_cmd = getattr(args, "batch_cmd", None)
        if batch_cmd == "generate":
            cmd_batch(args)
        elif batch_cmd == "splash":
            # 走新表 DAO：给 args 注入 sheet2，复用 cmd_splash / cmd_splash_approve
            args.sheet2 = True
            batch_splash_cmd = getattr(args, "batch_splash_cmd", None)
            if batch_splash_cmd == "generate":
                cmd_splash(args)
            elif batch_splash_cmd == "approve":
                cmd_splash_approve(args)
            else:
                p_batch_spl.print_help()
        else:
            p_batch.print_help()
    elif args.cmd == "splash":
        splash_cmd = getattr(args, "splash_cmd", None)
        if splash_cmd == "approve":
            cmd_splash_approve(args)
        elif splash_cmd == "generate":
            cmd_splash(args)
        else:
            p_spl.print_help()
    elif args.cmd == "styles":
        cmd_styles(args)
    elif args.cmd == "sync-good":
        cmd_sync_good(args)


if __name__ == "__main__":
    main()
