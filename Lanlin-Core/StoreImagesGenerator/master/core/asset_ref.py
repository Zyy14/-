"""模特参考图 ref 标识的可移植性工具：绝对路径 ⇄ 相对 assets/ 的相对路径。

背景：`model_blacklist.json` / `model_usage.json` 历史上直接拿文件的**绝对路径**
当 key，换机器 / 换 checkout 目录后同一张图的绝对路径不同，历史记录全部失效
（历史数据里已混着 `/Users/hql/...`、`/Users/sdad005/...`、`..._dev/...` 三种
不同机器/目录名）。

这里把「相对 `assets/` 的相对路径」（如 `"female_models/xxx.jpg"`）作为落盘用的
可移植 key：写入前用 `to_storage_key` 归一，读出后用 `to_display_ref` 按*当前*
`config.ASSETS_DIR` 还原成本机可用的绝对路径。对调用方（`record_moderation_hit`
的入参、`blacklisted_refs` 的返回值等）完全透明——入参出参仍是调用方熟悉的绝对
路径，只是落盘的 JSON key 换成了跨机器一致的相对路径。

只对「确实落在 `config.ASSETS_DIR` 下的绝对路径」做转换；测试常用的虚构路径
（如 `"/m/a.png"`）、不在 `ASSETS_DIR` 下的路径原样直通，不报错、不改变现有行为
（详见 `docs/superpowers/specs/2026-09-17-仓库资源治理-design.md`）。
"""
from __future__ import annotations

from pathlib import Path

import config


def to_storage_key(ref_path: str | None) -> str | None:
    """把 ref_path 归一成落盘用的存储 key。

    能解析成 `config.ASSETS_DIR` 下的相对路径就转（POSIX 分隔符，跨平台一致）；
    已经是相对路径（幂等，供迁移脚本重复跑）、空值、或不在 ASSETS_DIR 下的路径
    原样返回。
    """
    if not ref_path:
        return ref_path
    try:
        p = Path(ref_path)
        if p.is_absolute():
            rel = p.resolve().relative_to(config.ASSETS_DIR.resolve())
            return rel.as_posix()
    except (ValueError, OSError, RuntimeError):
        pass
    return ref_path


def to_display_ref(storage_key: str | None) -> str | None:
    """把存储 key 还原成调用方可用的路径。

    相对路径 → 按*当前*机器的 `config.ASSETS_DIR` 重建绝对路径；已是绝对路径
    （历史遗留 / 无法解析的旧数据）或空值原样返回。
    """
    if not storage_key:
        return storage_key
    p = Path(storage_key)
    if p.is_absolute():
        return storage_key
    return str(config.ASSETS_DIR / p)
