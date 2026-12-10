#!/usr/bin/env python3
"""一次性迁移：把 model_blacklist.json / model_usage.json 里「绝对路径当 key」的
历史记录，合并到 core.asset_ref 的可移植相对路径 key 格式下。

背景：这两个文件历史上直接拿参考图的绝对路径当 key，记录里混着不同机器/不同
checkout 目录的路径（如 /Users/hql/... 、/Users/sdad005/...、..._dev/... 三种）。
代码已改成落盘用「相对 assets/ 的相对路径」（见 core/asset_ref.py），旧记录需要
一次性合并迁移——否则已知有问题的模特图会因为 key 格式变了、旧记录对不上新格式，
在迁移后又"复活"重新进入可抽池，白白多打一次生成 API。

解析规则：key 的直接父目录名是 female_models / male_models 才认作库存模特路径，
按「父目录名 + 文件名（basename）」算出目标相对 key（"{gender}_models/{basename}"）；
同一目标 key 若因历史多条绝对路径记录出现多次，count 相加合并，last 取字符串较大
（较新）的时间戳（ISO 格式可直接字符串比较），黑名单条目的 reason 跟随较新记录。
父目录不是 *_models 的（用户上传/AI 现生成的角落模特、或其它非库存路径）无法安全
判定去重目标，直接丢弃并在报告里列出（不阻断迁移，也不误伤其它条目）。已经是
相对路径格式的 key（幂等场景，脚本可重复跑）原样保留。

用法：
    .venv/bin/python scripts/migrate_model_ref_paths.py           # 预演（dry-run，不写盘）
    .venv/bin/python scripts/migrate_model_ref_paths.py --apply   # 落盘（自动备份原文件）
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import core.model_blacklist as bl
import core.model_usage as mu

_STOCK_DIRS = {"female_models", "male_models"}


def _stock_key(raw_key: str) -> str | None:
    """把历史 key（任意机器的绝对路径，也可能已是相对路径）解析成目标存储 key
    （"{gender}_models/{basename}"）；父目录不是库存目录时返回 None（无法识别）。
    """
    p = Path(raw_key)
    parent_name = p.parent.name
    if parent_name in _STOCK_DIRS:
        return f"{parent_name}/{p.name}"
    return None


def migrate_file(path: Path, reserved_keys: set[str] = frozenset()) -> tuple[dict, dict]:
    """迁移单个 JSON 文件的内容（只在内存里算，不落盘）。

    返回 (新数据, 报告)。报告在文件缺失/损坏时用 "skipped"/"error" 说明，
    调用方据此决定要不要落盘（缺失/损坏时绝不覆盖原文件）。
    """
    if not path.exists():
        return {}, {"skipped": "文件不存在"}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        return {}, {"error": f"{type(e).__name__}: {e}"}
    if not isinstance(raw, dict):
        return {}, {"error": "非 dict 结构"}

    new_data: dict = {}
    dropped: list[str] = []
    merge_sources: dict[str, list[str]] = {}

    for key, entry in raw.items():
        if key in reserved_keys:
            new_data[key] = entry
            continue
        if not isinstance(entry, dict):
            dropped.append(key)
            continue
        target = _stock_key(key)
        if target is None:
            dropped.append(key)
            continue
        merge_sources.setdefault(target, []).append(key)
        existing = new_data.get(target)
        if existing is None:
            new_data[target] = dict(entry)
        else:
            existing["count"] = int(existing.get("count", 0) or 0) + int(entry.get("count", 0) or 0)
            if str(entry.get("last", "")) >= str(existing.get("last", "")):
                existing["last"] = entry.get("last")
                if "reason" in entry:
                    existing["reason"] = entry["reason"]

    merged = [(target, sources) for target, sources in merge_sources.items() if len(sources) > 1]

    report = {
        "total_in": len(raw),
        "total_out": len(new_data),
        "dropped": dropped,
        "merged": merged,
    }
    return new_data, report


def _apply(path: Path, new_data: dict) -> None:
    if path.exists():
        bak = path.with_suffix(path.suffix + f".bak.{int(time.time())}")
        shutil.copy2(path, bak)
        print(f"已备份原文件 → {bak}")
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(new_data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    print(f"已写入 {len(new_data)} 条 → {path}")


def _print_report(name: str, report: dict) -> None:
    print("=" * 64)
    print(f"[{name}]")
    if "skipped" in report:
        print(f"  {report['skipped']}，跳过。")
        return
    if "error" in report:
        print(f"  读取失败：{report['error']}，跳过（不动原文件）。")
        return
    print(f"  原有 {report['total_in']} 条 → 迁移后 {report['total_out']} 条")
    if report["merged"]:
        print("  合并（多条历史绝对路径归并到同一相对 key）：")
        for target, sources in report["merged"]:
            print(f"    {target} ← {len(sources)} 条历史记录")
    if report["dropped"]:
        print(f"  无法识别为库存模特路径，丢弃 {len(report['dropped'])} 条：")
        for k in report["dropped"]:
            print(f"    - {k}")


def main() -> None:
    ap = argparse.ArgumentParser(description="迁移模特黑名单/采用计数到可移植的相对路径 key")
    ap.add_argument("--apply", action="store_true", help="落盘（默认仅预演不写盘）")
    args = ap.parse_args()

    bl_path = bl._path()
    mu_path = mu._path()

    bl_data, bl_report = migrate_file(bl_path)
    mu_data, mu_report = migrate_file(mu_path, reserved_keys={mu._ALERT_KEY})

    _print_report("model_blacklist.json", bl_report)
    _print_report("model_usage.json", mu_report)
    print("=" * 64)

    if args.apply:
        if "error" not in bl_report and "skipped" not in bl_report:
            _apply(bl_path, bl_data)
        if "error" not in mu_report and "skipped" not in mu_report:
            _apply(mu_path, mu_data)
    else:
        print("（预演结束，未写盘。确认无误后加 --apply 落盘。）")


if __name__ == "__main__":
    main()
