#!/usr/bin/env python3
"""一次性回填：把「当前已采用的每套」用到的库存模特计入采用计数（model_usage）。

背景：采用计数是新加的去重机制（某模特被确认选用 >= 3 次即不再抽取）。上线前，
目标机器上已经有一批「已确认选套」的历史项目，需要把它们各自用到的库存模特补进
计数文件，让阈值判定从真实存量出发，而不是从零开始。

在别的机器上跑要注意的两点，脚本都已处理：

1) 跨机器路径匹配。meta 里存的 model_ref 是「生成时那台机器」的绝对路径，本机
   库存池的绝对路径不同、直接比对必然对不上。故按「父目录名（female_models /
   male_models）定性别 + 文件名（basename）」在**本机现有池**里重新解析出当前绝对
   路径——存进计数的 key 与实时 confirm 端点写入的完全一致。父目录不是 *_models
   的（用户上传 / AI 现生成的角落模特）天然被排除，不计数。

2) 历史 meta 可能没有 model_ref。这个字段是采用计数功能才加进 meta 的；更早的
   代码生成的图，其 meta 里没有它，这些套无法回填。脚本会逐套统计并报告有多少
   套 / 图缺该字段，跑 dry-run 即可看到实际能回填多少。

语义：**重建**。脚本从所有「当前选套」统计出每个模特应有的采用次数，一次性写入
model_usage.json（保留已有的 __alert_state__ 防抖状态）。因此可重复安全跑，多次
结果一致，不会累加翻倍。注意：若本机 model_usage.json 已有实时累计的计数，重建会
以「当前选套快照」覆盖它——首次回填（文件尚不存在）时这正是期望行为。

用法：
    .venv/bin/python scripts/backfill_model_usage.py          # 预演（dry-run，不写盘）
    .venv/bin/python scripts/backfill_model_usage.py --apply  # 落盘（自动备份原文件）
"""
from __future__ import annotations

import argparse
import shutil
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import config
from core import model_usage as mu
from core.layers_store import load_meta
from core.project_store import list_selections
from core.prompt_builder import _model_refs

# 父目录名 → 性别：只有落在这两个库存目录里的 model_ref 才计数。
_DIR_TO_GENDER = {"female_models": "female", "male_models": "male"}


def build_stock_index() -> dict[str, dict[str, str]]:
    """本机库存池：{gender: {basename: 当前绝对路径}}。用于跨机器按文件名重解析。"""
    index: dict[str, dict[str, str]] = {}
    for gender in ("female", "male"):
        index[gender] = {Path(p).name: p for p in _model_refs(gender)}
    return index


def match_stock_ref(model_ref: str, index: dict[str, dict[str, str]]) -> str | None:
    """把源机器的 model_ref 解析到本机库存池的当前绝对路径。

    非库存（父目录不是 *_models）→ None（跳过，不计数）；
    是库存但本机池里已无同名文件（素材被删/改名）→ None（记入 unmatched 报告）。
    """
    if not model_ref:
        return None
    p = Path(model_ref)
    gender = _DIR_TO_GENDER.get(p.parent.name)
    if gender is None:
        return None  # 用户上传 / AI 现生成的角落模特，非库存池
    return index[gender].get(p.name)


def _set_pngs(pid: str, batch: str, variant) -> list[Path]:
    """某套（pid + batch + variant）在 outputs 下的产出图。variant 与文件名一致（1-based）。"""
    pdir = config.OUTPUT_DIR / pid
    if not pdir.is_dir():
        return []
    return sorted(pdir.glob(f"{pid}_p*_v{variant}_{batch}.png"))


def collect_adoptions(index: dict[str, dict[str, str]]) -> tuple[dict[str, int], dict]:
    """遍历当前所有选套，统计每个库存模特应有的采用次数（套内去重、各 +1）。

    返回 (counts: {本机绝对路径: 次数}, report)。report 汇总用于打印。
    """
    counts: dict[str, int] = defaultdict(int)
    report = {
        "selections": 0,          # 扫到的选套总数
        "sets_no_png": [],        # 找不到任何产出图的选套（pid/batch/variant）
        "sets_no_stock": [],      # 一张库存模特都没匹配到的选套
        "missing_model_ref": 0,   # meta 缺 model_ref 的图张数（历史数据）
        "unmatched_names": defaultdict(int),  # 是库存路径但本机池无同名文件：{basename: 次数}
        "per_project": [],        # 每套命中的库存模特（本机绝对路径列表）
    }

    for sel in list_selections():
        report["selections"] += 1
        pid = sel.get("product_id") or ""
        batch = str(sel.get("batch") or "")
        variant = sel.get("variant")
        pngs = _set_pngs(pid, batch, variant)
        if not pngs:
            report["sets_no_png"].append(f"{pid} v{variant} {batch}")
            continue

        set_refs: set[str] = set()  # 本套命中的本机绝对路径（套内去重）
        for png in pngs:
            meta = load_meta(pid, png.name[:-4]) or {}
            mr = meta.get("model_ref")
            if not mr:
                report["missing_model_ref"] += 1
                continue
            resolved = match_stock_ref(mr, index)
            if resolved:
                set_refs.add(resolved)
            elif _DIR_TO_GENDER.get(Path(mr).parent.name):
                # 是库存路径但本机没这张（被删/改名）
                report["unmatched_names"][Path(mr).name] += 1

        for r in set_refs:
            counts[r] += 1
        if set_refs:
            report["per_project"].append((f"{pid} v{variant} {batch}", sorted(set_refs)))
        else:
            report["sets_no_stock"].append(f"{pid} v{variant} {batch}")

    return dict(counts), report


def print_report(counts: dict[str, int], report: dict) -> None:
    print("=" * 64)
    print(f"当前选套总数：{report['selections']}")
    print(f"缺 model_ref 的产出图（历史数据，无法回填）：{report['missing_model_ref']} 张")
    if report["sets_no_png"]:
        print(f"找不到产出图的选套：{len(report['sets_no_png'])} 套")
        for s in report["sets_no_png"]:
            print(f"    - {s}")
    if report["sets_no_stock"]:
        print(f"未匹配到任何库存模特的选套：{len(report['sets_no_stock'])} 套")
        for s in report["sets_no_stock"]:
            print(f"    - {s}")
    if report["unmatched_names"]:
        print("是库存路径但本机池无同名文件（被删/改名，未计数）：")
        for name, n in sorted(report["unmatched_names"].items()):
            print(f"    - {name} ×{n}")
    print("-" * 64)
    print(f"命中库存模特（去重后）：{len(counts)} 张，将写入采用次数：")
    for ref, cnt in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        flag = "  ← 达阈值(>=3)，回填后将不再抽取" if cnt >= mu._THRESHOLD else ""
        print(f"    {cnt}  {Path(ref).name}{flag}")
    print("=" * 64)


def apply_counts(counts: dict[str, int]) -> None:
    """重建 model_usage.json：保留 __alert_state__，落盘前备份原文件。"""
    path = mu._path()
    old = mu._load(path)
    if path.exists():
        bak = path.with_suffix(path.suffix + f".bak.{int(time.time())}")
        shutil.copy2(path, bak)
        print(f"已备份原计数文件 → {bak}")

    now = datetime.now().isoformat(timespec="seconds")
    data: dict = {}
    if isinstance(old.get(mu._ALERT_KEY), dict):
        data[mu._ALERT_KEY] = old[mu._ALERT_KEY]  # 保留告警防抖状态
    for ref, cnt in counts.items():
        data[ref] = {"count": cnt, "last": now}
    mu._save(path, data)
    print(f"已写入 {len(counts)} 条采用计数 → {path}")


def main() -> None:
    ap = argparse.ArgumentParser(description="回填当前已采用项目的模特采用计数")
    ap.add_argument("--apply", action="store_true", help="落盘（默认仅预演不写盘）")
    args = ap.parse_args()

    index = build_stock_index()
    total_stock = sum(len(v) for v in index.values())
    print(f"本机库存池：female {len(index['female'])} 张 + male {len(index['male'])} 张 = {total_stock} 张")
    if total_stock == 0:
        print("警告：本机库存池为空，无法解析任何 model_ref。请确认 assets/*_models 目录与 ASSETS_DIR。")

    counts, report = collect_adoptions(index)
    print_report(counts, report)

    if args.apply:
        apply_counts(counts)
    else:
        print("（预演结束，未写盘。确认无误后加 --apply 落盘。）")


if __name__ == "__main__":
    main()
