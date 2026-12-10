import hashlib
import json
import logging
from pathlib import Path
import config

logger = logging.getLogger(__name__)

_LOCATE_CACHE_DIRNAME = "_vlm_locate_cache"


def get_bg_cache(
    product_id: str,
    batch_stamp: str | None,
    variant: int,
    tag: str | None,
    layout_id: str | None = None,
) -> tuple[Path | None, bytes | None]:
    """获取背景缓存路径以及缓存数据（如有）。

    一套图共用一张背景：缓存键只认 batch_stamp + variant，与 layout_id、page、
    是否带模特无关——同一批次同一方案的全部页无条件命中同一张背景，保证整套统一。
    layout_id 入参保留仅为调用点兼容（不再进键）。
    """
    stamp = batch_stamp or ""
    if not stamp or tag:
        return None, None

    cache_dir = config.OUTPUT_DIR / product_id / "_bg_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / f"bg_{stamp}_v{variant + 1}.png"

    cached_data = None
    if cache_file.exists():
        try:
            cached_data = cache_file.read_bytes()
            logger.info(f"重用已缓存的背景图（批次: {stamp}, 方案: {variant + 1}）: {cache_file.name}")
        except Exception as e:
            logger.warning(f"读取背景图缓存失败: {e}")
    return cache_file, cached_data


def save_bg_cache(cache_file: Path | None, data: bytes) -> None:
    """保存背景数据到缓存文件。"""
    if not cache_file or not data:
        return
    try:
        cache_file.write_bytes(data)
        logger.info(f"已缓存背景图: {cache_file.name}")
    except Exception as e:
        logger.warning(f"保存背景图缓存失败: {e}")


def _shot_content_key(shot_path: str | Path) -> str | None:
    """按截图**内容**算缓存键（sha256）。

    键只认字节内容：同一张上架图内容不变则命中；图一改哈希即变、旧缓存自动失效
    重探。与文件名、产品、路径都无关，故同一张图跨产品复用也安全。
    """
    try:
        raw = Path(shot_path).read_bytes()
    except OSError:
        return None
    return hashlib.sha256(raw).hexdigest()


def get_locate_cache(shot_path: str | Path) -> tuple[bool, dict | None]:
    """读 VLM 内嵌定位缓存。

    返回 (hit, value)：
    - hit=False：未命中（从未算过 / 读失败），调用方须真正调 VLM。
    - hit=True, value=dict：命中「找到框」的确定结果，直接复用。
    - hit=True, value=None：命中「确认无框」的确定结果，直接当无框，不必再调 VLM。

    关键：只有**确定性结果**才会被 save_locate_cache 落盘（见其文档）；限流 / 异常等
    瞬时失败绝不入缓存，故此处命中的一定是可信结论，不会把偶发 429 固化成「无框」。
    """
    key = _shot_content_key(shot_path)
    if not key:
        return False, None
    cache_file = config.OUTPUT_DIR / _LOCATE_CACHE_DIRNAME / f"{key}.json"
    if not cache_file.exists():
        return False, None
    try:
        obj = json.loads(cache_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError) as e:
        logger.warning(f"读取 VLM 定位缓存失败: {e}")
        return False, None
    if not isinstance(obj, dict):
        return False, None
    if not obj.get("found"):
        logger.info(f"命中 VLM 定位缓存（确认无框）: {key[:12]}")
        return True, None
    loc = obj.get("loc")
    if not isinstance(loc, dict) or "box_px" not in loc:
        return False, None
    # JSON 把 box_px 存成 list，还原成 tuple 与在线路径一致。
    loc = dict(loc)
    loc["box_px"] = tuple(loc["box_px"])
    logger.info(f"命中 VLM 定位缓存（有框）: {key[:12]} box={loc['box_px']}")
    return True, loc


def save_locate_cache(shot_path: str | Path, loc: dict | None) -> None:
    """写 VLM 内嵌定位缓存。**仅对确定性结果调用。**

    - loc 为 dict：模型确定找到框 → 存 {"found": true, "loc": {...}}。
    - loc 为 None：模型确定「没有内嵌实景照」→ 存 {"found": false}。

    切记：限流（429）、网络异常、解析失败等**瞬时/不确定失败绝不能调本函数**，否则
    会把「这次没探成」错误固化成「这图无框」，让整套图长期静默降级——正是本次
    要修的根因。调用点须在区分「确定无框」与「调用失败」之后才落盘。
    """
    key = _shot_content_key(shot_path)
    if not key:
        return
    cache_dir = config.OUTPUT_DIR / _LOCATE_CACHE_DIRNAME
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        if loc is None:
            payload = {"found": False}
        else:
            payload = {"found": True, "loc": {**loc, "box_px": list(loc["box_px"])}}
        (cache_dir / f"{key}.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )
        logger.info(f"已缓存 VLM 定位结果（{'有框' if loc else '无框'}）: {key[:12]}")
    except Exception as e:
        logger.warning(f"保存 VLM 定位缓存失败: {e}")
