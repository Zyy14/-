#!/usr/bin/env python3
"""一次性迁移：把旧格式去重台账 + 老项目 meta 接入结构化飞书键。

背景：去重台账早期是「纯字符串数组」（每项 record_id="表token:行号"），只有行号、
无稳定键；老项目 meta 也没记飞书来源。改用「doc_token→包名→名字」稳定键去重 / 反删
后，需把这两批老数据补全，才能让「删项目→删对应台账记录」对存量也生效。

本脚本做两件事（默认 dry-run 只打印，加 --apply 才落盘）：
  1. 升级台账：拉一次飞书表建「行号→行」索引，把旧字符串记录按行号补全成
     {record_id, doc_token, package_name, name}。行已从表删除的记为孤儿，保留
     record_id 不丢。已是新格式的记录原样保留（幂等）。
  2. 回填老项目 meta：遍历 uploads/*/meta.json，对还没有 meta["feishu"] 的项目，
     按 包名 → 英文名 在飞书行里找对应行，命中则写入 meta["feishu"]；找不到列进
     报告的「未匹配」清单，不动该项目。

安全：落盘前把 imported_records.json 备份成 .bak.<时间戳>；可重复运行。
用法：
    .venv/bin/python scripts/migrate_feishu_ledger.py            # 预演
    .venv/bin/python scripts/migrate_feishu_ledger.py --apply    # 落盘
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

# 加载 .env（简单解析，不依赖服务已配环境变量）。
_ENV = _REPO_ROOT / ".env"
if _ENV.exists():
    import os
    for _line in _ENV.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if not _line or _line.startswith("#") or "=" not in _line:
            continue
        _k, _v = _line.split("=", 1)
        os.environ.setdefault(_k.strip(), _v.strip())

import config  # noqa: E402
from core.feishu_import import ledger  # noqa: E402
from core.feishu_import.ledger import dedup_key, _normalize  # noqa: E402
from scripts.feishu_import import list_rows_from_sheet, _row_key  # noqa: E402


def _build_indexes(rows: list[dict]):
    """从飞书行建三张索引：行号 record_id / 包名 / 英文名(小写)。"""
    by_rid = {r["record_id"]: r for r in rows}
    by_pkg = {r["package_name"]: r for r in rows if r.get("package_name")}
    by_name = {}
    for r in rows:
        nm = (r.get("name_hint") or "").strip().lower()
        if nm:
            by_name.setdefault(nm, r)  # 重名保留首个，冲突在报告里提示
    return by_rid, by_pkg, by_name


def _row_to_feishu(row: dict) -> dict:
    """把飞书行映射成 meta / 台账用的 feishu 键 dict（只留非空字段）。"""
    d = {
        "record_id": row.get("record_id", ""),
        "doc_token": row.get("doc_token", ""),
        "package_name": row.get("package_name", ""),
        "name": row.get("name_hint", ""),
    }
    return {k: str(v).strip() for k, v in d.items() if v and str(v).strip()}


def migrate_ledger(rows: list[dict], by_rid: dict) -> tuple[list[dict], list[str]]:
    """升级台账记录列表；返回 (新记录列表, 日志行)。不写盘。"""
    logs: list[str] = []
    records = ledger.load_records()  # 已兼容读新旧格式
    out: list[dict] = []
    for rec in records:
        rid = rec.get("record_id", "")
        # 已带稳定键（doc_token/包名/名字任一非空）→ 视为新格式，原样保留。
        if rec.get("doc_token") or rec.get("package_name") or rec.get("name"):
            out.append(rec)
            logs.append(f"  [保留] {rid} 已是新格式")
            continue
        hit = by_rid.get(rid)
        if hit:
            merged = _normalize({**rec, **_row_to_feishu(hit)})
            out.append(merged)
            logs.append(f"  [补全] {rid} -> name={hit.get('name_hint')!r} "
                        f"doc_token={hit.get('doc_token')!r} "
                        f"pkg={hit.get('package_name')!r}")
        else:
            out.append(rec)  # 孤儿：行已从表删除，保留 record_id 不丢
            logs.append(f"  [孤儿] {rid} 当前表已无此行，保留原样")
    return out, logs


def backfill_projects(by_pkg: dict, by_name: dict, *, apply: bool):
    """回填老项目 meta；返回 (命中数, 未匹配 pid 列表, 日志行)。"""
    logs: list[str] = []
    matched = 0
    unmatched: list[str] = []
    up = config.UPLOADS_DIR
    if not up.exists():
        return 0, [], ["  (uploads 目录不存在)"]
    for d in sorted(up.iterdir()):
        meta_path = d / "meta.json"
        if not meta_path.exists():
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            logs.append(f"  [跳过] {d.name} meta 读失败")
            continue
        if isinstance(meta.get("feishu"), dict) and meta["feishu"]:
            logs.append(f"  [已有] {d.name} 已有 feishu 键，跳过")
            continue
        pk = (meta.get("package_name") or "").strip()
        nm = (meta.get("name") or "").strip().lower()
        hit = (by_pkg.get(pk) if pk else None) or (by_name.get(nm) if nm else None)
        how = "包名" if (pk and by_pkg.get(pk)) else ("英文名" if hit else "—")
        if not hit:
            unmatched.append(d.name)
            logs.append(f"  [未匹配] {d.name} name={meta.get('name')!r} pkg={pk!r}")
            continue
        matched += 1
        feishu = _row_to_feishu(hit)
        logs.append(f"  [回填] {d.name} via {how} -> {feishu}")
        if apply:
            meta["feishu"] = feishu
            meta["updated"] = time.time()
            meta_path.write_text(
                json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return matched, unmatched, logs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="迁移飞书去重台账 + 回填老项目 meta。")
    ap.add_argument("--apply", action="store_true", help="真正落盘（默认只预演）")
    args = ap.parse_args(argv)
    apply = args.apply

    print("拉飞书表建索引...")
    rows = list_rows_from_sheet()
    by_rid, by_pkg, by_name = _build_indexes(rows)
    print(f"飞书表 {len(rows)} 行；包名索引 {len(by_pkg)} 条，英文名索引 {len(by_name)} 条\n")

    print("=== 台账迁移 ===")
    new_records, ledger_logs = migrate_ledger(rows, by_rid)
    for line in ledger_logs:
        print(line)

    print("\n=== 老项目 meta 回填 ===")
    matched, unmatched, proj_logs = backfill_projects(by_pkg, by_name, apply=apply)
    for line in proj_logs:
        print(line)

    print("\n" + "=" * 48)
    print(f"台账：{len(new_records)} 条")
    print(f"项目回填：命中 {matched}，未匹配 {len(unmatched)}")
    if unmatched:
        print(f"未匹配项目：{', '.join(unmatched)}")

    if apply:
        # 备份后写台账。
        lp = ledger.IMPORTED_LEDGER
        if lp.exists():
            bak = lp.with_suffix(f".json.bak.{time.strftime('%Y%m%d_%H%M%S')}")
            shutil.copy2(lp, bak)
            print(f"已备份台账 -> {bak.name}")
        ledger._write(new_records)
        print("✅ 已落盘（台账 + 命中项目 meta）")
    else:
        print("（预演，未写盘。加 --apply 落盘）")
    print("=" * 48)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
