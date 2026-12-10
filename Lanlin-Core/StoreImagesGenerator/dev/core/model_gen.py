"""模特工坊核心逻辑（纯函数，不依赖 Flask）。

- build_model_prompt：固定基底模板 + 用户主题拼接
- pick_size_for_ref：参考图比例 → gpt-image 支持尺寸的就近方向
- generate_for_ref：按所选后端（gemini/chatgpt_image）出最多 3 张透明 PNG + 透明兜底
- 结果文件名解析与排序：供画廊分组

生成后端由 core/model_backend.py 的命名维度决定，默认 chatgpt_image。两条路都经
core/ai_providers 统一入口（凭据轮换/重试/跨供应商退化都在 provider 层完成）：
- "gemini"：首选 gemini_image、全站失败退化 openai_image，逐张调用拼成 n 张，
  白底交给抠图层去背景。
- "chatgpt_image"：openai_image 统一入口（1K/HD 池路由），一次请求拿 n 张。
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

from core.ai_providers import openai_image
from core.ai_providers.errors import AIClientError
from core.ai_providers.fallback import generate_image_with_fallback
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


def _size_to_wh(size: str) -> tuple[int, int]:
    """把 pick_size_for_ref 产出的 "WxH" 三档字符串解析成 (w, h) 像素元组。

    未知格式一律回退 (1024, 1024)（与 pick_size_for_ref 的默认档一致）。
    """
    try:
        w, h = size.lower().split("x")
        return int(w), int(h)
    except (AttributeError, ValueError):
        return 1024, 1024


def _gemini_generate_model_variants(
    ref_path: str,
    prompt: str,
    size: str,
    n: int = 3,
    max_retries: int = 2,
    errors_out: list[str] | None = None,
) -> list[bytes]:
    """用统一入口（首选 gemini，全站失败退化 openai）生成 n 张主题模特图，返回图字节列表。

    契约对齐 _openai_generate_model_variants：返回 bytes 列表，全失败返回 []，
    最后失败原因写入 errors_out。单次调用只出 1 张，故逐张并发调用拼成 n 张；
    产出多为白底，由上游 _flatten_to_transparent 走抠图后端去背景。

    189 迁移：底层生成改走 core.ai_providers.fallback.generate_image_with_fallback，
    凭据轮换/重试/429 退避都在 provider 层完成，本函数只负责「读参考图 → 按全局池
    并发 n 次 → 聚合结果」。`max_retries` 因此变为死参数（保留签名不做瘦身，控制
    改动面）；`config.GCP_PROJECT_ID`（官方 Vertex 专属前提）随官方直连一起移除，
    不再作为 Gemini 后端可用性的判据。
    """
    def _note_err(msg: str) -> None:
        if errors_out is not None:
            errors_out.clear()
            errors_out.append(msg)

    if not (ref_path and Path(ref_path).exists()):
        logger.warning("模特工坊缺少参考图，跳过")
        _note_err("缺少参考图")
        return []

    try:
        with Image.open(ref_path) as im:
            ref_img = im.convert("RGB")
    except Exception as e:  # noqa: BLE001 — 坏图直接判失败
        logger.warning(f"Gemini 后端读取参考图失败：{type(e).__name__}: {e}")
        _note_err(f"参考图无法读取：{type(e).__name__}")
        return []

    target_wh = _size_to_wh(size)

    def _gen_one(_v: int) -> tuple[bytes | None, str | None]:
        """生成第 v 张：成功返回 (bytes, None)，失败返回 (None, 失败原因)。"""
        try:
            data = generate_image_with_fallback(
                prompt, target_wh, ref_images=[ref_img], temperature=0.85, prefer="openai",
            )[0]
            return data, None
        except AIClientError as e:
            logger.warning(f"[model_studio] Gemini 生成失败：{type(e).__name__}: {e}")
            return None, str(e)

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


def _openai_generate_model_variants(
    ref_path: str,
    prompt: str,
    size: str,
    n: int = 3,
    max_retries: int = 2,
    errors_out: list[str] | None = None,
) -> list[bytes]:
    """用统一入口（core.ai_providers.openai_image，180 的 1K/HD 池路由）生成 n 张主题
    模特图，返回图字节列表（PNG）。

    契约对齐 _gemini_generate_model_variants：返回 bytes 列表，全失败返回 []，
    最后失败原因写入 errors_out。

    189 迁移：本函数取代原 core/openai_image_client.py::_openai_generate_model_variants
    （已删除，其凭据轮换/重试/响应解析逻辑已被 180 的 openai_image 统一入口取代）。
    `max_retries` 变为死参数（RelayPool 有自己的重试口径），保留签名不做瘦身。
    """
    def _note_err(msg: str) -> None:
        if errors_out is not None:
            errors_out.clear()
            errors_out.append(msg)

    if not (ref_path and Path(ref_path).exists()):
        logger.warning("模特工坊缺少参考图，跳过")
        _note_err("缺少参考图")
        return []

    try:
        with Image.open(ref_path) as im:
            ref_img = im.convert("RGB")
    except Exception as e:  # noqa: BLE001 — 坏图直接判失败
        logger.warning(f"OpenAI 后端读取参考图失败：{type(e).__name__}: {e}")
        _note_err(f"参考图无法读取：{type(e).__name__}")
        return []

    try:
        imgs = openai_image.generate_many(
            prompt, _size_to_wh(size), ref_images=[ref_img], n=n,
        )
    except AIClientError as e:
        logger.warning(f"[model_studio] OpenAI 生成失败：{type(e).__name__}: {e}")
        _note_err(str(e))
        return []
    logger.info(f"[model_studio] OpenAI 成功生成 {len(imgs)}/{n} 张图")
    return imgs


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

    backend_id 决定用哪个引擎生成（默认 chatgpt_image），两条路都经
    core/ai_providers 统一入口（凭据轮换/重试/退化均在 provider 层完成）：
    - "gemini"：首选 gemini_image，全站失败退化 openai_image，逐张调用；
    - "chatgpt_image"：openai_image 统一入口（180 的 1K/HD 池路由），一次拿 3 张。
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
