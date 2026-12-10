#!/usr/bin/env python3
"""
单方法横向多样性探针：sandbox 内单文件多轮 agent 重构，评估 combo/peer 避让效果。

默认 **不依赖 iOS 工程** — 探针文件在 experiments/horizontal-probe/ 可直接打开查看。

用法:
  python3 ai-refactor/scripts/horizontal-probe.py --runs 3
  python3 ai-refactor/scripts/horizontal-probe.py --runs 2 --dry-run
  python3 ai-refactor/scripts/horizontal-probe.py --report-only

  # 可选：从 iOS 工程重新提取
  python3 ai-refactor/scripts/horizontal-probe.py -p /path/to/ios \\
    --method ko_postResolveUrl --extract-only
"""

from __future__ import annotations

import argparse
import json
import itertools
import re
import statistics
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

TOOL_DIR = Path(__file__).resolve().parents[1]
SANDBOX_DIR = TOOL_DIR / "experiments" / "horizontal-probe"
sys.path.insert(0, str(TOOL_DIR))

from compliance_autofix import apply_autofix_source  # noqa: E402
from horizontal_diversity import (  # noqa: E402
    HorizontalDiversityConfig,
    build_method_horizontal_avoid_hint,
    git_show_file,
    infer_structure_family,
    skeleton_similarity,
)
from method_refactor import (  # noqa: E402
    build_combo_select_prompt,
    build_single_method_refactor_prompt,
    scan_single_method,
)
from run import (  # noqa: E402
    DEFAULT_CONFIG,
    ToolConfig,
    find_repo_root,
    path_for_prompt,
    repo_layout,
    resolve_project_root,
    run_agent_prompt,
)
from skill_validate import (  # noqa: E402
    SkillViolation,
    _extract_ko_method_bodies,
    _local_binding_names,
)
from strategy_combo import (  # noqa: E402
    COMBO_SELECT_MAX_DISTANCE_RETRIES,
    COMBO_SELECT_MAX_ROUNDS,
    ComboSelectGateState,
    bd_pair,
    build_method_combo_avoidance_block,
    collect_peer_combos,
    collect_combos_from_source,
    extract_raw_ko_method_bodies,
    parse_combo_from_body,
    load_combo_locked_registry,
    peer_combo_entries_for_method,
    record_combo_locked,
    resolve_combo_select_from_draft,
)

PROBE_FILENAME = "KoHorizontalProbe.swift"
DEFAULT_METHOD = "ko_baseHeadersAttrib"
DEFAULT_SOURCE = "KoBusiness.swift"

# 探针候选（默认 ko_baseHeadersAttrib：双分支 + inout，单轮最快且 CFG 空间大）
SUGGESTED_METHODS = {
    "ko_baseHeadersAttrib": "★ 默认 · 双 if + inout + ko_get（~12 行）",
    "ko_postResolveUrl": "嵌套 if + tuple + 多 ko_get（~14 行）",
    "ko_getConfigPrepareKeys": "guard 链 + 可选返回 + crypto 调用",
    "ko_toJsonDict": "可选链 + 字典构建",
    "ko_manualLoginParameters": "嵌套 if let + 多 ko_ 调用（稍慢）",
}


@dataclass(frozen=True)
class ProbeContext:
    git_root: Path
    skill: Path
    sandbox_dir: Path
    probe_path: Path
    probe_rel: str
    log_dir: Path
    h_cfg: HorizontalDiversityConfig
    method_name: str


def _find_matching_brace(source: str, open_idx: int) -> int:
    depth = 0
    for i in range(open_idx, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    return -1


def extract_method_declaration(source: str, method_name: str) -> str | None:
    pat = re.compile(rf"^\s*func\s+{re.escape(method_name)}\s*\(", re.MULTILINE)
    m = pat.search(source)
    if not m:
        return None
    brace = source.find("{", m.end() - 1)
    if brace < 0:
        return None
    close = _find_matching_brace(source, brace)
    if close < 0:
        return None
    return source[m.start() : close + 1].rstrip()


def detect_imports(method_src: str) -> list[str]:
    imports = ["Foundation"]
    if "UIKit" in method_src or "UIDevice" in method_src:
        imports.insert(0, "UIKit")
    return sorted(set(imports), key=lambda x: (x != "Foundation", x))


def build_probe_swift(method_name: str, method_decl: str, *, note: str = "") -> str:
    header = [
        "// horizontal-probe · 单方法探针（baseline 未重构）",
        f"// 方法: {method_name}",
    ]
    if note:
        header.append(f"// {note}")
    header.append("")
    lines = header + ["import Foundation", "", "extension KoKernel {", ""]
    for ln in method_decl.splitlines():
        lines.append("    " + ln if ln.strip() else "")
    lines.extend(["", "}", ""])
    return "\n".join(lines)


def default_out_dir(method_name: str) -> Path:
    return TOOL_DIR / "logs" / "horizontal-probe" / method_name


def make_sandbox_context(method_name: str, *, out_dir: Path | None = None) -> ProbeContext:
    git_root = find_repo_root(TOOL_DIR)
    cfg = ToolConfig.load(DEFAULT_CONFIG)
    sandbox = SANDBOX_DIR.resolve()
    probe_path = sandbox / PROBE_FILENAME
    if not probe_path.is_file():
        raise SystemExit(
            f"缺少探针文件 {probe_path}\n"
            f"请运行 --extract-only（需 -p）或检查 experiments/horizontal-probe/"
        )
    return ProbeContext(
        git_root=git_root,
        skill=(TOOL_DIR / "skill").resolve(),
        sandbox_dir=sandbox,
        probe_path=probe_path,
        probe_rel=path_for_prompt(probe_path, git_root),
        log_dir=out_dir or default_out_dir(method_name),
        h_cfg=cfg.horizontal_diversity,
        method_name=method_name,
    )


def load_baseline_from_ios(
    project_root: Path,
    source_file: str,
    method_name: str,
    *,
    baseline_ref: str | None,
    baseline_file: Path | None,
) -> str:
    layout = repo_layout(project_root, DEFAULT_CONFIG)
    if baseline_file and baseline_file.is_file():
        src = baseline_file.read_text(encoding="utf-8")
    else:
        core_rel = path_for_prompt(layout.core / source_file, layout.git_root)
        ref = baseline_ref or "HEAD"
        src = git_show_file(layout.git_root, ref, core_rel)
        if not src:
            path = layout.core / source_file
            if path.is_file():
                print(f"    ⚠ git show {ref}:{core_rel} 失败，回退读磁盘")
                src = path.read_text(encoding="utf-8")
            else:
                raise SystemExit(f"无法加载 baseline：{ref}:{core_rel}")
    method_decl = extract_method_declaration(src, method_name)
    if not method_decl:
        raise SystemExit(
            f"在 {source_file} 中未找到 `{method_name}`。"
            f"候选：{', '.join(SUGGESTED_METHODS)}"
        )
    note = f"来源 {source_file} @ {baseline_ref or 'HEAD'}"
    return build_probe_swift(method_name, method_decl, note=note)


def sync_baseline_artifacts(ctx: ProbeContext, baseline_text: str, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    baseline_path = out_dir / "baseline.swift"
    baseline_path.write_text(baseline_text, encoding="utf-8")
    ctx.probe_path.write_text(baseline_text, encoding="utf-8")
    print(f"==> 探针 baseline → {ctx.probe_path}")
    print(f"==> 快照副本     → {baseline_path}")
    return baseline_path


def load_peer_sources(
    out_dir: Path,
    before_r: int,
    *,
    peer_dir: Path | None = None,
) -> list[tuple[str, str]]:
    peers: list[tuple[str, str]] = []
    seen: set[str] = set()

    def _add(label: str, path: Path) -> None:
        if label in seen or not path.is_file():
            return
        peers.append((label, path.read_text(encoding="utf-8")))
        seen.add(label)

    if peer_dir and peer_dir.is_dir():
        ext_tag = peer_dir.name
        for path in sorted(peer_dir.glob("r*.swift"), key=lambda p: int(p.stem[1:])):
            _add(f"{ext_tag}/{path.stem}", path)
    for r in range(1, before_r):
        _add(f"r{r}", out_dir / f"r{r}.swift")
    return peers


def probe_combo_select_gate(
    ctx: ProbeContext,
    agent_layout: SimpleNamespace,
    *,
    run_label: str,
    baseline_label: str,
    bindings: set[str],
    baseline_body: str,
    combo_block: str,
    peer_sources: list[tuple[str, str]],
    dry_run: bool,
    model: str | None,
    timeout: int,
    idle_timeout: int,
) -> str | None:
    """1B-select：有 peer combo 时选型 → 脚本验距离 → 定稿（与 run.py 一致，workspace=sandbox）。"""
    method_name = ctx.method_name
    entries = peer_combo_entries_for_method(
        method_name, peer_combos=collect_peer_combos(peer_sources)
    )
    if not entries:
        return None

    out_dir = agent_layout.log_dir
    draft_dir = out_dir / "combo_draft"
    draft_dir.mkdir(parents=True, exist_ok=True)
    combo_draft = draft_dir / f"{run_label}_{method_name}.txt"
    draft_rel = path_for_prompt(combo_draft, ctx.git_root)
    skill = path_for_prompt(ctx.skill, ctx.git_root)

    select_state = ComboSelectGateState()
    reject_notes: list[str] = []

    print(f"    → 1B-select combo（peer {len(entries)} 条）")

    while True:
        if dry_run:
            return None

        select_prompt = build_combo_select_prompt(
            core_rel=ctx.probe_rel,
            skill=skill,
            baseline_git=baseline_label,
            filename=PROBE_FILENAME,
            method_name=method_name,
            combo_draft_rel=draft_rel,
            bindings=bindings,
            baseline_body=baseline_body,
            combo_avoidance_block=combo_block,
            reject_notes=reject_notes or None,
        )
        select_log = out_dir / f"{run_label}_combo.log"
        rc = run_agent_prompt(
            agent_layout,
            select_prompt,
            select_log,
            dry_run,
            f"select {run_label}",
            workspace=ctx.sandbox_dir,
            cwd=ctx.sandbox_dir,
            model=model,
            timeout=timeout,
            idle_timeout=idle_timeout,
        )
        if rc != 0:
            print("    ⚠ combo 选型 agent 失败，跳过闸门")
            return None

        text = combo_draft.read_text(encoding="utf-8") if combo_draft.is_file() else ""
        step = resolve_combo_select_from_draft(
            select_state,
            text,
            method_name=method_name,
            peer_entries=entries,
            draft_rel=draft_rel,
            filename=PROBE_FILENAME,
        )
        reject_notes = step.reject_notes

        if step.kind == "accepted":
            detail = ""
            if step.reject_notes:
                detail = f"（{step.reject_notes[0]}）"
            print(f"    ✓ combo 定稿 `{step.combo}`{detail}")
            if step.combo:
                record_combo_locked(
                    out_dir, PROBE_FILENAME, method_name, step.combo
                )
            return step.combo

        if step.kind == "skip_gate":
            if select_state.agent_rounds > COMBO_SELECT_MAX_ROUNDS:
                print(
                    f"    ⚠ combo 选型已达 {COMBO_SELECT_MAX_ROUNDS} 轮上限，跳过闸门"
                )
            else:
                print(
                    f"    ⚠ combo 选型 {COMBO_SELECT_MAX_DISTANCE_RETRIES} 次失败，跳过闸门"
                )
            return None

        for msg in step.reject_notes:
            print(f"      {msg[:120]}")
        print(
            f"    ↻ combo 重选 {select_state.distance_attempts}/"
            f"{COMBO_SELECT_MAX_DISTANCE_RETRIES}"
        )


def violation_to_dict(v: SkillViolation) -> dict:
    return {"rule": v.rule, "line": v.line, "excerpt": v.excerpt, "message": v.message}


def scan_run(
    current: str,
    baseline: str,
    method_name: str,
    filename: str,
    peer_sources: list[tuple[str, str]],
    h_cfg: HorizontalDiversityConfig,
    *,
    locked_combo: str | None = None,
) -> dict:
    violations = scan_single_method(
        current,
        baseline,
        method_name,
        filename,
        peer_sources=peer_sources,
        horizontal_cfg=h_cfg,
        locked_combo=locked_combo,
    )
    combos = collect_combos_from_source(current)
    combo = combos.get(method_name)
    bodies = _extract_ko_method_bodies(current)
    family = "other"
    if method_name in bodies:
        _, body = bodies[method_name]
        family = infer_structure_family(body)

    peer_sims: list[dict] = []
    if method_name in bodies:
        _, cur_body = bodies[method_name]
        for label, src in peer_sources:
            peer_bodies = _extract_ko_method_bodies(src)
            if method_name not in peer_bodies:
                continue
            _, peer_body = peer_bodies[method_name]
            sim = skeleton_similarity(cur_body, peer_body)
            peer_sims.append({"peer": label, "similarity": round(sim, 4)})

    return {
        "combo": combo,
        "structure_family": family,
        "violations": [violation_to_dict(v) for v in violations],
        "peer_similarities": peer_sims,
        "pass": len(violations) == 0,
    }


def build_probe_prompt(
    ctx: ProbeContext,
    *,
    baseline: str,
    baseline_label: str,
    peer_sources: list[tuple[str, str]],
    run_index: int,
    total_runs: int,
    locked_combo: str | None = None,
) -> str:
    method_name = ctx.method_name
    peer_combo_map = collect_peer_combos(peer_sources)
    horizontal_hint = build_method_horizontal_avoid_hint(
        method_name, peer_sources, cfg=ctx.h_cfg, filename=PROBE_FILENAME
    )
    combo_for_apply = ""
    if not locked_combo and peer_combo_map.get(method_name):
        combo_for_apply = build_method_combo_avoidance_block(
            method_name,
            intra_batch={},
            peer_combos=peer_combo_map,
            filename=PROBE_FILENAME,
            include_distance_rules=False,
        )
    skill = path_for_prompt(ctx.skill, ctx.git_root)

    base_bodies = _extract_ko_method_bodies(baseline)
    if method_name in base_bodies:
        _, baseline_body = base_bodies[method_name]
        bindings = _local_binding_names(baseline_body)
    else:
        baseline_body = ""
        bindings = set()

    prompt = build_single_method_refactor_prompt(
        core_rel=ctx.probe_rel,
        skill=skill,
        baseline_git=baseline_label,
        filename=PROBE_FILENAME,
        method_name=method_name,
        method_index=run_index,
        method_total=total_runs,
        bindings=bindings,
        baseline_body=baseline_body,
        combo_avoidance_block=combo_for_apply,
        horizontal_avoid_block=horizontal_hint,
        locked_combo=locked_combo,
    )
    extra = f"**探针 sandbox**：只改 `{ctx.probe_rel}`。"
    return prompt + "\n\n" + extra


def pairwise_matrix(run_files: list[tuple[str, Path]], method_name: str) -> list[dict]:
    bodies = []
    for _, path in run_files:
        text = path.read_text(encoding="utf-8")
        m = _extract_ko_method_bodies(text)
        bodies.append(m[method_name][1] if method_name in m else "")

    rows: list[dict] = []
    labels = [lbl for lbl, _ in run_files]
    for i, j in itertools.combinations(range(len(labels)), 2):
        sim = skeleton_similarity(bodies[i], bodies[j])
        rows.append({"a": labels[i], "b": labels[j], "similarity": round(sim, 4)})
    return rows


def combo_collision_matrix(run_files: list[tuple[str, Path]], method_name: str) -> list[dict]:
    combos: list[tuple[str, str | None, tuple[int, int] | None]] = []
    for lbl, path in run_files:
        raw = extract_raw_ko_method_bodies(path.read_text(encoding="utf-8"))
        if method_name not in raw:
            combos.append((lbl, None, None))
            continue
        _, body = raw[method_name]
        c = parse_combo_from_body(body)
        combos.append((lbl, c, bd_pair(c) if c else None))

    hits: list[dict] = []
    for i, j in itertools.combinations(range(len(combos)), 2):
        la, ca, ba = combos[i]
        lb, cb, bb = combos[j]
        if ca and cb and ca == cb:
            hits.append({"type": "combo", "a": la, "b": lb, "value": ca})
        if ba and bb and ba == bb:
            hits.append({"type": "bd", "a": la, "b": lb, "value": f"B{ba[0]}×D{ba[1]}"})
    return hits


def write_report(
    out_dir: Path,
    *,
    method_name: str,
    baseline_path: Path,
    probe_path: Path,
    run_paths: list[tuple[str, Path]],
    scan_results: dict[str, dict],
) -> Path:
    pairs = pairwise_matrix(run_paths, method_name) if len(run_paths) >= 2 else []
    max_sim = max((p["similarity"] for p in pairs), default=0.0)
    mean_sim = statistics.mean(p["similarity"] for p in pairs) if pairs else 0.0
    collisions = combo_collision_matrix(run_paths, method_name)

    def grade(sim: float) -> str:
        if sim >= 0.99:
            return "收敛"
        if sim >= 0.95:
            return "高风险"
        if sim >= 0.85:
            return "中"
        return "好"

    lines = [
        f"# 横向探针报告 · `{method_name}`",
        "",
        f"- 生成时间: {datetime.now().isoformat(timespec='seconds')}",
        f"- 探针文件: `{probe_path}`",
        f"- baseline 快照: `{baseline_path.name}`",
        f"- 完成轮次: {len(run_paths)}",
        f"- 门禁阈值: 骨架相似度 < {HorizontalDiversityConfig().max_similarity}",
        "",
        "## 总评",
        "",
        "| 指标 | 值 |",
        "|------|-----|",
        f"| 跨 run max 相似度 | {max_sim:.3f} ({grade(max_sim)}) |",
        f"| 跨 run mean 相似度 | {mean_sim:.3f} |",
        f"| combo/(B,D) 撞车对 | {len(collisions)} |",
        f"| scan 全通过轮次 | {sum(1 for s in scan_results.values() if s.get('pass'))}/{len(scan_results)} |",
        "",
    ]

    if pairs:
        lines.extend(["## 成对骨架相似度", "", "| A | B | sim | 等级 |", "|---|---|-----|------|"])
        for p in sorted(pairs, key=lambda x: -x["similarity"]):
            lines.append(
                f"| {p['a']} | {p['b']} | {p['similarity']:.3f} | {grade(p['similarity'])} |"
            )
        lines.append("")

    if collisions:
        lines.extend(["## combo / (B,D) 撞车", ""])
        for c in collisions:
            lines.append(f"- **{c['type']}** {c['a']} ↔ {c['b']}: `{c['value']}`")
        lines.append("")

    lines.extend(["## 各轮详情", "", "| run | combo | 结构族 | peer max sim | 违规数 | PASS |"])
    lines.append("|-----|-------|--------|--------------|--------|------|")
    for lbl, _ in run_paths:
        scan = scan_results.get(lbl, {})
        combo = scan.get("combo") or "—"
        fam = scan.get("structure_family", "—")
        peer_max = max(
            (p["similarity"] for p in scan.get("peer_similarities", [])),
            default=0.0,
        )
        vcount = len(scan.get("violations", []))
        ok = "✓" if scan.get("pass") else "✗"
        lines.append(
            f"| {lbl} | `{combo}` | {fam} | {peer_max:.3f} | {vcount} | {ok} |"
        )

    lines.extend(["", "## 违规明细", ""])
    for lbl, _ in run_paths:
        viols = scan_results.get(lbl, {}).get("violations", [])
        if not viols:
            continue
        lines.append(f"### {lbl}")
        for v in viols:
            lines.append(f"- `[{v['rule']}]` {v['message']}")
        lines.append("")

    report_path = out_dir / "REPORT.md"
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report_path


def _run_probe_rounds(
    args: argparse.Namespace,
    *,
    ctx: ProbeContext,
    out_dir: Path,
    peer_dir: Path | None,
    baseline: str,
    baseline_label: str,
    agent_layout: SimpleNamespace,
    method_name: str,
    start_r: int,
    end_r: int,
) -> list[tuple[str, Path]]:
    for r in range(start_r, end_r + 1):
        label = f"r{r}"
        print(
            f"\n--- {label}（{r - start_r + 1}/{end_r - start_r + 1}）· {method_name} ---",
            flush=True,
        )

        peer_sources = load_peer_sources(out_dir, r, peer_dir=peer_dir)
        if peer_sources:
            preview = ", ".join(l for l, _ in peer_sources[:8])
            if len(peer_sources) > 8:
                preview += f", …共{len(peer_sources)}"
            print(f"    peer: {preview}", flush=True)

        peer_combo_map = collect_peer_combos(peer_sources)
        combo_block = build_method_combo_avoidance_block(
            method_name,
            intra_batch={},
            peer_combos=peer_combo_map,
        )
        base_bodies = _extract_ko_method_bodies(baseline)
        if method_name in base_bodies:
            _, baseline_body = base_bodies[method_name]
            bindings = _local_binding_names(baseline_body)
        else:
            baseline_body = ""
            bindings = set()

        locked_combo = probe_combo_select_gate(
            ctx,
            agent_layout,
            run_label=label,
            baseline_label=baseline_label,
            bindings=bindings,
            baseline_body=baseline_body,
            combo_block=combo_block,
            peer_sources=peer_sources,
            dry_run=args.dry_run,
            model=args.model,
            timeout=args.agent_timeout,
            idle_timeout=args.agent_idle,
        )

        prompt = build_probe_prompt(
            ctx,
            baseline=baseline,
            baseline_label=baseline_label,
            peer_sources=peer_sources,
            run_index=r - start_r + 1,
            total_runs=end_r - start_r + 1,
            locked_combo=locked_combo,
        )
        (out_dir / f"{label}_prompt.txt").write_text(prompt, encoding="utf-8")

        ctx.probe_path.write_text(baseline, encoding="utf-8")

        print(f"    → 1B-apply {label}", flush=True)
        rc = run_agent_prompt(
            agent_layout,
            prompt,
            out_dir / f"{label}_agent.log",
            args.dry_run,
            f"{label} {method_name}",
            workspace=ctx.sandbox_dir,
            cwd=ctx.sandbox_dir,
            model=args.model,
            timeout=args.agent_timeout,
            idle_timeout=args.agent_idle,
        )
        if rc != 0 and not args.dry_run:
            print("    ✗ agent 失败", flush=True)
            continue

        if not args.dry_run:
            updated, stats = apply_autofix_source(ctx.probe_path.read_text(encoding="utf-8"))
            if stats:
                ctx.probe_path.write_text(updated, encoding="utf-8")
                print(f"    autofix: {stats}", flush=True)

        snapshot = out_dir / f"{label}.swift"
        snapshot.write_text(ctx.probe_path.read_text(encoding="utf-8"), encoding="utf-8")

        scan = scan_run(
            snapshot.read_text(encoding="utf-8"),
            baseline,
            method_name,
            PROBE_FILENAME,
            peer_sources,
            ctx.h_cfg,
            locked_combo=locked_combo,
        )
        (out_dir / f"{label}_scan.json").write_text(
            json.dumps(scan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        status = "PASS" if scan["pass"] else f"FAIL({len(scan['violations'])})"
        print(f"    ✓ {label} · {scan.get('combo') or '无 combo'} · {status}", flush=True)

    return [
        (p.stem, p)
        for p in sorted(out_dir.glob("r*.swift"), key=lambda x: int(x.stem[1:]))
    ]


def run_probe(args: argparse.Namespace) -> int:
    method_name = args.method
    out_dir = Path(args.out_dir) if args.out_dir else default_out_dir(method_name)
    peer_dir = Path(args.peer_dir).resolve() if args.peer_dir else None
    ctx = make_sandbox_context(method_name, out_dir=out_dir)

    # --- baseline ---
    if not args.report_only:
        if args.project or args.extract_from_ios:
            if not args.project:
                raise SystemExit("重新提取需 -p /path/to/ios")
            baseline_text = load_baseline_from_ios(
                resolve_project_root(args.project),
                args.source,
                method_name,
                baseline_ref=args.baseline_ref,
                baseline_file=Path(args.baseline_file) if args.baseline_file else None,
            )
            baseline_path = sync_baseline_artifacts(ctx, baseline_text, out_dir)
        else:
            baseline_text = ctx.probe_path.read_text(encoding="utf-8")
            out_dir.mkdir(parents=True, exist_ok=True)
            baseline_path = out_dir / "baseline.swift"
            baseline_path.write_text(baseline_text, encoding="utf-8")
            if args.extract_only:
                print(f"==> 使用已有探针 → {ctx.probe_path}")
                print(f"==> 快照副本     → {baseline_path}")

        if args.extract_only:
            return 0

    baseline_path = out_dir / "baseline.swift"
    if not baseline_path.is_file():
        baseline_path.write_text(ctx.probe_path.read_text(encoding="utf-8"), encoding="utf-8")
    baseline = baseline_path.read_text(encoding="utf-8")
    baseline_label = str(baseline_path.resolve())

    agent_layout = SimpleNamespace(log_dir=out_dir, git_root=ctx.git_root)

    existing = sorted(
        out_dir.glob("r*.swift"),
        key=lambda p: int(re.match(r"^r(\d+)$", p.stem).group(1)),  # type: ignore[union-attr]
    )
    run_paths: list[tuple[str, Path]] = []

    if args.report_only:
        run_paths = [(p.stem, p) for p in existing]
        if not run_paths:
            raise SystemExit(f"无 run 快照：{out_dir}/r*.swift")
    else:
        if existing and not args.force and not args.continue_runs:
            start_r = len(existing) + 1
            end_r = len(existing) + args.runs
            print(
                f"    → 已有 {len(existing)} 轮，续跑 r{start_r}–r{end_r}"
                f"（--force 覆盖重来）"
            )
        elif args.continue_runs:
            start_r, end_r = len(existing) + 1, len(existing) + args.runs
        else:
            start_r, end_r = 1, args.runs

        if start_r > end_r:
            print(f"    ⚠ 无需新轮次（已有 {len(existing)} 轮）")
            run_paths = [(p.stem, p) for p in existing]
        else:
            run_paths = _run_probe_rounds(
                args,
                ctx=ctx,
                out_dir=out_dir,
                peer_dir=peer_dir,
                baseline=baseline,
                baseline_label=baseline_label,
                agent_layout=agent_layout,
                method_name=method_name,
                start_r=start_r,
                end_r=end_r,
            )

    if not run_paths and not args.report_only:
        run_paths = [
            (p.stem, p)
            for p in sorted(out_dir.glob("r*.swift"), key=lambda x: int(x.stem[1:]))
        ]

    if run_paths and not args.dry_run:
        scan_results: dict[str, dict] = {}
        for lbl, _ in run_paths:
            sp = out_dir / f"{lbl}_scan.json"
            if sp.is_file():
                scan_results[lbl] = json.loads(sp.read_text(encoding="utf-8"))
            else:
                peer_sources = load_peer_sources(
                    out_dir, int(lbl[1:]) + 1, peer_dir=peer_dir
                )
                locked_combo = load_combo_locked_registry(out_dir).get(
                    PROBE_FILENAME, {}
                ).get(method_name)
                scan_results[lbl] = scan_run(
                    (out_dir / f"{lbl}.swift").read_text(encoding="utf-8"),
                    baseline,
                    method_name,
                    PROBE_FILENAME,
                    peer_sources,
                    ctx.h_cfg,
                    locked_combo=locked_combo,
                )
        report = write_report(
            out_dir,
            method_name=method_name,
            baseline_path=baseline_path,
            probe_path=ctx.probe_path,
            run_paths=run_paths,
            scan_results=scan_results,
        )
        print(f"\n==> 报告: {report}")

    return 0


def main() -> int:
    p = argparse.ArgumentParser(
        description="单方法横向多样性探针（sandbox 默认，无需 iOS 工程）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="探针文件: experiments/horizontal-probe/KoHorizontalProbe.swift\n\n候选方法:\n  "
        + "\n  ".join(f"{k}: {v}" for k, v in SUGGESTED_METHODS.items()),
    )
    p.add_argument(
        "-p", "--project",
        type=str,
        default=None,
        help="可选：从 iOS 工程 git 重新提取 baseline",
    )
    p.add_argument(
        "--extract-from-ios",
        action="store_true",
        help="强制从 -p 工程提取（覆盖 sandbox 探针文件）",
    )
    p.add_argument("--source", default=DEFAULT_SOURCE)
    p.add_argument("--method", default=DEFAULT_METHOD)
    p.add_argument("--baseline-ref", default="A_Stage/1.0_ai_test")
    p.add_argument("--baseline-file", type=Path, default=None)
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--out-dir", type=str, default=None)
    p.add_argument(
        "--peer-dir",
        type=str,
        default=None,
        help="外部 peer 快照目录（如 v1 的 activity 目录），与本 out-dir 内 r* 合并",
    )
    p.add_argument("--model", default=None)
    p.add_argument("--agent-timeout", type=int, default=30 * 60)
    p.add_argument("--agent-idle", type=int, default=6 * 60)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--extract-only", action="store_true")
    p.add_argument("--report-only", action="store_true")
    p.add_argument("--continue", dest="continue_runs", action="store_true")
    p.add_argument("--force", action="store_true")
    return run_probe(p.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
