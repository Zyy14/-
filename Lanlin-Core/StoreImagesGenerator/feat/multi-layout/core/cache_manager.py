import logging
from pathlib import Path
import config

logger = logging.getLogger(__name__)


def get_bg_cache(
    product_id: str,
    batch_stamp: str | None,
    variant: int,
    tag: str | None,
    layout_id: str | None = None,
) -> tuple[Path | None, bytes | None]:
    """获取背景缓存路径以及缓存数据（如有）。

    布局影响背景提示词（background_hint），因此 layout_id 进入缓存键。默认布局
    （centered_top / None）沿用历史文件名，避免让既有缓存全部失效。
    """
    stamp = batch_stamp or ""
    if not stamp or tag:
        return None, None

    cache_dir = config.OUTPUT_DIR / product_id / "_bg_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    lid = (layout_id or "").strip()
    if lid and lid != "centered_top":
        cache_file = cache_dir / f"bg_{stamp}_v{variant + 1}_{lid}.png"
    else:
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
