#!/usr/bin/env python3
"""定向验收布局序列：走真实出图内核，把每条序列锁死到一个 4 页项目逐页命中，真调 AI 出图。

背景：批量端点 /api/batch_generate 的布局套/序列由调度器从 32 元候选池随机挑，命中某条
序列概率 ≈ 1/32，无法定向验收新增序列。本脚本绕开随机抽取，直接调用批量真实出图内核
app._generate_product_images，把 layout_id_by_page 锁成目标序列的 4 页顺序 → 100% 命中。
除布局固定外，其余管线（AI 背景 / 模特 / 合成 / 落盘）与批量路径完全一致，真烧 Vertex 配额。

不改任何配置文件；序列清单从 core/scheduler_config.json 现读。

用法（仓库根目录）：
    # 先干跑：只打印「哪条序列 → 哪个项目 → 逐页布局」，不出图、不烧配额
    .venv/bin/python -m scripts.generate_layout_sequences --dry-run

    # 真实出图：6 条序列各配一个 4 页项目，逐页命中（默认全部序列）
    .venv/bin/python -m scripts.generate_layout_sequences

    # 只测部分序列 / 指定项目
    .venv/bin/python -m scripts.generate_layout_sequences --sequences live_mingle_bottom_extend_3
    .venv/bin/python -m scripts.generate_layout_sequences --projects ceda3d9377,dd7e046378
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_CONFIG = _ROOT / "core" / "scheduler_config.json"


def _load_sequences() -> list[dict]:
    """从调度器配置读出 [{id, members}]（现读，避免与代码里的常量漂移）。"""
    cfg = json.loads(_CONFIG.read_text(encoding="utf-8"))
    return cfg.get("layout_sequences", []) or []


def _pick_4page_projects(app, n: int, explicit: list[str] | None) -> list[str]:
    """挑 n 个恰好 4 页的可加载项目。explicit 非空则原样校验后用。"""
    if explicit:
        good: list[str] = []
        for pid in explicit:
            meta = app._load_project(pid)
            if not meta:
                print(f"  [跳过] 项目 {pid} 无法加载")
                continue
            if len(meta.get("pages", [])) != 4:
                print(f"  [跳过] 项目 {pid} 不是 4 页（{len(meta.get('pages', []))} 页）")
                continue
            good.append(pid)
        return good

    found: list[str] = []
    for entry in app._list_projects():
        pid = entry.get("id") if isinstance(entry, dict) else entry
        meta = app._load_project(pid)
        if meta and len(meta.get("pages", [])) == 4:
            found.append(pid)
        if len(found) >= n:
            break
    return found


def main() -> int:
    ap = argparse.ArgumentParser(description="定向真实出图验收布局序列")
    ap.add_argument("--sequences", default="",
                    help="逗号分隔的序列 id，缺省=配置里全部 layout_sequences")
    ap.add_argument("--projects", default="",
                    help="逗号分隔的项目 id（各配一条序列，须为 4 页）。缺省=自动挑够数")
    ap.add_argument("--dry-run", action="store_true",
                    help="只打印「序列→项目→逐页布局」映射，不出图、不烧配额")
    args = ap.parse_args()

    sys.argv = [sys.argv[0]]  # 让 app 内任何 argv 读取拿到干净参数
    import app

    all_seqs = _load_sequences()
    want = [s.strip() for s in args.sequences.split(",") if s.strip()]
    seqs = [s for s in all_seqs if s["id"] in want] if want else all_seqs
    if not seqs:
        print("没有匹配的序列，可用：", [s["id"] for s in all_seqs])
        return 1

    explicit_projects = [p.strip() for p in args.projects.split(",") if p.strip()]
    projects = _pick_4page_projects(app, len(seqs), explicit_projects or None)
    if len(projects) < len(seqs):
        print(f"可用 4 页项目不足：需要 {len(seqs)} 个，只找到 {len(projects)} 个 {projects}")
        return 1

    # 序列 ↔ 项目一一配对
    plan = list(zip(seqs, projects))
    print(f"\n{'=' * 68}")
    print(f"计划：{len(plan)} 条序列，各配 1 个 4 页项目，逐页锁定布局")
    print(f"{'=' * 68}")
    for seq, pid in plan:
        meta = app._load_project(pid)
        page_idx = [p["index"] for p in meta["pages"]]
        members = seq["members"]
        mapping = {idx: members[i % len(members)] for i, idx in enumerate(page_idx)}
        print(f"\n序列 {seq['id']}  →  项目 {pid}（{meta.get('name', pid)}）")
        for idx in page_idx:
            print(f"    图{idx}: {mapping[idx]}")

    if args.dry_run:
        print(f"\n[dry-run] 未出图。去掉 --dry-run 即真实生成。")
        return 0

    print(f"\n{'=' * 68}\n开始真实出图（真调 AI，逐项目串行）…\n{'=' * 68}")
    ok_total = fail_total = 0
    for seq, pid in plan:
        meta = app._load_project(pid)
        product = app._project_to_product(meta)
        page_idx = [p["index"] for p in product["pages"]]
        members = seq["members"]
        layout_by_page = {idx: members[i % len(members)] for i, idx in enumerate(page_idx)}
        batch_stamp = datetime.now().strftime("%Y%m%d_%H%M%S%f")

        print(f"\n>>> 序列 {seq['id']} / 项目 {pid} / stamp {batch_stamp}")
        background_source = "upload" if product.get("background_global") else "ai"

        def _on(res):
            tag = "OK " if res.get("ok") else "FAIL"
            print(f"      [{tag}] 图{res.get('page_index')} v{res.get('variant')}"
                  f"  {res.get('error') or res.get('path') or ''}")

        try:
            results = app._generate_product_images(
                product,
                variants=1,
                page_indexes=page_idx,
                batch_stamp=batch_stamp,
                background_source=background_source,
                layout_id=members[0],           # 缺映射页的回落（本例全命中，用不到）
                layout_id_by_page=layout_by_page,
                on_result=_on,
            )
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            print(f"    序列 {seq['id']} 整体失败：{type(exc).__name__}: {exc}")
            fail_total += len(page_idx)
            continue

        n_ok = sum(1 for r in results if r.get("ok"))
        ok_total += n_ok
        fail_total += len(results) - n_ok
        print(f"    序列 {seq['id']} 完成：{n_ok}/{len(results)} 成功")

    print(f"\n{'=' * 68}\n全部完成：成功 {ok_total} 张，失败 {fail_total} 张")
    print(f"产物在 outputs/ 下按项目/批次归档。\n{'=' * 68}")
    return 0 if fail_total == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
