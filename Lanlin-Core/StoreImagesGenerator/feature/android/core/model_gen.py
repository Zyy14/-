"""模特工坊核心逻辑（纯函数，不依赖 Flask）。

- build_model_prompt：固定基底模板 + 用户主题拼接
- pick_size_for_ref：参考图比例 → gpt-image 支持尺寸的就近方向
- generate_for_ref：按所选后端（gemini/chatgpt_image）出最多 3 张透明 PNG + 透明兜底
- 结果文件名解析与排序：供画廊分组

生成后端由 core/model_backend.py 的命名维度决定，默认 chatgpt_image：
- "gemini"：Vertex/Gemini 原生图像生成，逐张调用拼成 n 张，白底交给抠图层去背景。
- "chatgpt_image"：OpenAI Images /edits，一次请求拿 n 张透明背景人像。
"""
from __future__ import annotations

import io
import json
import logging
import re
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from PIL import Image

from core.openai_image_client import _openai_generate_model_variants
from core.image_utils import (
    _has_meaningful_alpha, _remove_white_background, _matte_to_transparent,
)

logger = logging.getLogger(__name__)

_PROMPT_PATH = Path(__file__).resolve().parent / "model_gen_prompt.json"

# 全局共享的「单张图像生成」线程池：所有变体/参考图/项目最终都把单张生成任务投到这里，
# 由一个上限统一卡住总并发，避免多层各自开池导致并发数相乘、打爆 API 配额。
# 懒初始化（首次用时按 config.MODEL_GEN_CONCURRENCY 建池），便于测试期 monkeypatch 配置。
_GEN_POOL: ThreadPoolExecutor | None = None
_GEN_POOL_LOCK = threading.Lock()


def _gen_pool() -> ThreadPoolExecutor:
    """返回全局生成线程池（首次调用时按配置的并发上限创建）。"""
    global _GEN_POOL
    if _GEN_POOL is None:
        with _GEN_POOL_LOCK:
            if _GEN_POOL is None:
                import config
                _GEN_POOL = ThreadPoolExecutor(
                    max_workers=config.MODEL_GEN_CONCURRENCY,
                    thread_name_prefix="model-gen",
                )
    return _GEN_POOL


@lru_cache(maxsize=1)
def _load_base_prompt() -> str:
    data = json.loads(_PROMPT_PATH.read_text(encoding="utf-8"))
    return (data.get("base") or "").strip()


def get_base_prompt() -> str:
    """返回当前生效的基底模板（供前端编辑回显）。"""
    return _load_base_prompt()


def set_base_prompt(text: str) -> str:
    """写回基底模板到 model_gen_prompt.json 并清缓存，返回保存后的文本。

    text 去首尾空白后不得为空（基底是出图的核心约束，置空会让所有产出失控）。
    """
    text = (text or "").strip()
    if not text:
        raise ValueError("基底模板不能为空")
    _PROMPT_PATH.write_text(
        json.dumps({"base": text}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _load_base_prompt.cache_clear()
    return text


def build_model_prompt(theme: str) -> str:
    """基底模板 + 用户主题。theme 为空/全空白时仅返回基底。"""
    base = _load_base_prompt()
    theme = (theme or "").strip()
    return f"{base} {theme}" if theme else base


def pick_size_for_ref(ref_path: str) -> str:
    """读参考图宽高比，就近映射到 gpt-image-1 支持的三档尺寸。

    读图失败回退方版，保证生成流程不因坏图中断。
    """
    try:
        with Image.open(ref_path) as im:
            w, h = im.size
    except Exception:  # noqa: BLE001 — 坏图/非图一律回退
        return "1024x1024"
    if w <= 0 or h <= 0:
        return "1024x1024"
    if h / w > 1.2:
        return "1024x1536"
    if w / h > 1.2:
        return "1536x1024"
    return "1024x1024"


def _flatten_to_transparent(png_bytes: bytes) -> "Image.Image":
    """字节 → 透明背景 RGBA。去背景逻辑与主线（_prepare_corner_model）共用单一真相源。

    委托到 core.image_utils._matte_to_transparent：有真 alpha 直接 preserve，白底按
    config.MATTING_BACKEND 走 rembg（软发丝边，失败回退 BFS）或纯 BFS 去白底。
    """
    img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    return _matte_to_transparent(img)


def _size_to_aspect_ratio(size: str) -> str:
    """把 gpt-image 的 WxH 尺寸映射到 Gemini 支持的就近宽高比。

    pick_size_for_ref 只产出三档，这里一一对应；未知一律回退 1:1。
    """
    return {
        "1024x1024": "1:1",
        "1024x1536": "2:3",   # 竖图
        "1536x1024": "3:2",   # 横图
    }.get(size, "1:1")


def _gemini_generate_model_variants(
    ref_path: str,
    prompt: str,
    size: str,
    n: int = 3,
    max_retries: int = 2,
    errors_out: list[str] | None = None,
) -> list[bytes]:
    """用 Gemini 原生图像生成 n 张主题模特图，返回图字节列表（PNG）。

    契约对齐 _openai_generate_model_variants：返回 bytes 列表，全失败返回 []，
    最后失败原因写入 errors_out。Gemini 单次只出 1 张，故逐张调用拼成 n 张；
    产出多为白底，由上游 _flatten_to_transparent 走抠图后端去背景。
    """
    def _note_err(msg: str) -> None:
        if errors_out is not None:
            errors_out.clear()
            errors_out.append(msg)

    import config

    if not config.GCP_PROJECT_ID:
        logger.warning("未配置 GCP_PROJECT_ID，Gemini 后端不可用")
        _note_err("未配置 GCP_PROJECT_ID")
        return []
    if not (ref_path and Path(ref_path).exists()):
        logger.warning("模特工坊缺少参考图，跳过")
        _note_err("缺少参考图")
        return []

    # 延迟导入：仅 gemini 路径需要 google.genai，避免无依赖环境下 import 报错。
    import random
    import time

    from google.genai import types

    from core.vertex_client import _extract_image, _diagnose_no_image
    from core.prompt_builder import _loosest_safety_settings

    client = config.get_client()
    model_id = config.resolve_model(None)
    person_gen = config.resolve_person_generation(model_id)

    try:
        with Image.open(ref_path) as im:
            ref_img = im.convert("RGB")
    except Exception as e:  # noqa: BLE001 — 坏图直接判失败
        logger.warning(f"Gemini 后端读取参考图失败：{type(e).__name__}: {e}")
        _note_err(f"参考图无法读取：{type(e).__name__}")
        return []

    portrait_cfg = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        temperature=0.85,
        image_config=types.ImageConfig(
            aspect_ratio=_size_to_aspect_ratio(size),
            person_generation=person_gen,
        ),
        safety_settings=_loosest_safety_settings(),
    )

    def _gen_one(v: int) -> tuple[bytes | None, str | None]:
        """生成第 v 张：成功返回 (bytes, None)，失败返回 (None, 最后错误原因)。

        每张独立带退避重试，不共享状态，可安全并发执行。
        """
        last_err: str | None = None
        for attempt in range(max_retries + 1):
            try:
                resp = client.models.generate_content(
                    model=model_id,
                    contents=[prompt, ref_img],
                    config=portrait_cfg,
                )
                data = _extract_image(resp)
                if data:
                    return data, None
                diag = _diagnose_no_image(resp)
                logger.warning(
                    f"[model_studio] Gemini 第 {v + 1} 张未返回图片 "
                    f"(attempt {attempt + 1}/{max_retries + 1}): {diag['error']}"
                )
                last_err = diag["error"]
                if diag["blocked"]:
                    # 安全拦截属确定性失败，重试无意义，放弃这一张
                    break
            except Exception as e:  # noqa: BLE001
                err = str(e)
                logger.warning(
                    f"[model_studio] Gemini 生成失败 "
                    f"(attempt {attempt + 1}/{max_retries + 1}): {type(e).__name__}: {e}"
                )
                last_err = err[:200]
                if "429" in err or "RESOURCE_EXHAUSTED" in err.upper() or "quota" in err.lower():
                    sleep_time = (2 ** attempt) * 3 + random.uniform(0.1, 1.0)
                    logger.info(f"频率限制，等待 {sleep_time:.1f}s 后重试...")
                    time.sleep(sleep_time)
        return None, last_err

    # n 张变体投到全局共享池并发执行（上限由 config.MODEL_GEN_CONCURRENCY 卡住）。
    # 保留提交顺序收集结果，使产出与变体序号一致、稳定可复现。
    out: list[bytes] = []
    pool = _gen_pool()
    for data, err in pool.map(_gen_one, range(n)):
        if data:
            out.append(data)
        elif err:
            _note_err(err)
    if out:
        # 有产出即视为成功，清掉中途记录的失败原因
        if errors_out is not None:
            errors_out.clear()
        logger.info(f"[model_studio] Gemini 成功生成 {len(out)}/{n} 张图")
    return out


def generate_for_ref(
    ref_path: str,
    theme: str,
    out_dir: str,
    pid: str,
    ref_index: int,
    batch_stamp: str,
    backend_id: str | None = None,
) -> list[dict]:
    """对单张参考图生成并落盘最多 3 张透明 PNG，返回逐张结果。

    backend_id 决定用哪个引擎生成（默认 chatgpt_image）：
    - "gemini"：Vertex/Gemini 原生，逐张调用；
    - "chatgpt_image"：OpenAI Images /edits，一次拿 3 张。
    两条路都产出原始图字节，统一交给 _flatten_to_transparent 去背景落盘。

    全失败时返回单条失败记录（variant 占位 1），便于上游计 fail_count。
    """
    from core.model_backend import get_model_backend

    backend = get_model_backend(backend_id)
    prompt = build_model_prompt(theme)
    size = pick_size_for_ref(ref_path)
    errors: list[str] = []
    if backend.kind == "chatgpt_image":
        imgs = _openai_generate_model_variants(ref_path, prompt, size, n=3, errors_out=errors)
    else:
        imgs = _gemini_generate_model_variants(ref_path, prompt, size, n=3, errors_out=errors)

    if not imgs:
        reason = errors[0] if errors else "上游未返回图片"
        return [{
            "ok": False, "ref_index": ref_index, "variant": 1,
            "rel_path": None, "error": f"生成失败：{reason}",
        }]

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []
    for i, raw in enumerate(imgs, start=1):
        fname = f"{pid}_r{ref_index}_v{i}_{batch_stamp}.png"
        try:
            img = _flatten_to_transparent(raw)
            img.save(out / fname)
            results.append({
                "ok": True, "ref_index": ref_index, "variant": i,
                "rel_path": f"{pid}/{fname}", "error": None,
            })
        except Exception as e:  # noqa: BLE001
            results.append({
                "ok": False, "ref_index": ref_index, "variant": i,
                "rel_path": None, "error": f"{type(e).__name__}: {e}",
            })
    return results


RESULT_FNAME_RE = re.compile(
    r"^(?P<pid>.+?)_r(?P<ref>\d+)_v(?P<variant>\d+)_(?P<stamp>\d{8}_\d{6,})\.png$"
)


def sort_gallery_items(items: list[dict]) -> list[dict]:
    """按批次倒序（新在前），组内按 (ref, variant) 升序。"""
    groups: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        groups[it.get("batch") or ""].append(it)
    for g in groups.values():
        g.sort(key=lambda x: ((x.get("ref") or 0), (x.get("variant") or 0)))
    ordered = sorted(groups.values(), key=lambda g: g[0].get("batch") or "", reverse=True)
    return [it for g in ordered for it in g]
