import sys

from loguru import logger as _logger


def setup_logger() -> None:
    """配置 loguru 日志格式，供全局使用。"""
    _logger.remove()
    _logger.add(
        sys.stderr,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
            "<level>{level: <7}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
            "<level>{message}</level>"
        ),
        level="DEBUG",
        colorize=True,
        backtrace=True,
        diagnose=True,
    )
    _logger.add(
        "logs/bot_{time:YYYY-MM-DD}.log",
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <7} | {name}:{function}:{line} | {message}",
        level="INFO",
        rotation="1 day",
        retention="30 days",
        compression="gz",
    )


# 全局日志单例
logger = _logger
