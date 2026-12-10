#!/usr/bin/env python3
"""逐方法重构：peer 参考 → 改写 → 即时脚本核验（阶段 1 子流程）。"""

from __future__ import annotations

import hashlib
import textwrap
from difflib import SequenceMatcher
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from horizontal_diversity import HorizontalDiversityConfig

from strategy_combo import (
    COMBO_COMMENT_TEMPLATE,
    COMBO_SELECT_CANDIDATE_COUNT,
    build_intra_file_combo_avoidance,
    build_method_combo_avoidance_block,
    collect_combos_from_files,
    collect_combos_from_source,
    collect_peer_combos,
    extract_raw_ko_method_bodies,
    parse_combo_from_body,
    scan_combo_comments,
)
from skill_validate import (
    CLOSURE_SELF_KOAST_RULE,
    SWIFT_COMPILE_RULES,
    SkillViolation,
    _BASELINE_NEAR_COPY_SIM,
    _LOCAL_VAR_RENAME_SIM,
    _effective_body_lines,
    _extract_ko_method_bodies,
    _line_text,
    _local_binding_names,
    _method_skeleton,
    scan_local_var_rename,
    scan_new_dead_computation_constructs,
    scan_skill_rules,
)


def baseline_method_order(baseline: str) -> list[str]:
    """按源码出现顺序返回 baseline ko_ 方法名。"""
    bodies = _extract_ko_method_bodies(baseline)
    return sorted(bodies, key=lambda n: bodies[n][0])


METHOD_PEER_REF_DIR_NAME = "MethodPeerRefs"

AGENT_NO_REPORT_RULE = (
    "**禁止 stdout 报告/表格**；规划在脑中完成；交付只有保存 swift"
    "（审查可末行 `REVIEW: PASS/FAIL`）。"
)


def format_baseline_body_block(method_name: str, baseline_body: str) -> str:
    """1B-select/apply：内联 baseline 方法体，免 agent Read 往返。"""
    body = baseline_body.strip("\n")
    if not body:
        return ""
    return (
        f"**baseline `{method_name}`（只读 · 勿改）**：\n"
        f"```swift\n{body}\n```"
    )


def method_peer_ref_path(core_dir: Path, filename: str, method_name: str) -> Path:
    stem = Path(filename).stem
    return core_dir.parent / METHOD_PEER_REF_DIR_NAME / stem / f"{method_name}.swift"


def _skeleton_fingerprint(body: str) -> str:
    return hashlib.sha256(_method_skeleton(body).encode()).hexdigest()[:12]


def _format_method_peer_section(
    label: str, method_name: str, body: str, *, combo: str | None = None
) -> list[str]:
    sk = _skeleton_fingerprint(body)
    eff = len(_effective_body_lines(body))
    from horizontal_diversity import infer_structure_family

    fam = infer_structure_family(body)
    fam_txt = f" fam={fam}" if fam != "other" else ""
    combo_txt = f" combo={combo}" if combo else ""
    return [
        f"// MARK: - {label}",
        f"// {method_name} · sk={sk} lines={eff}{fam_txt}{combo_txt}",
        "",
    ]


def write_method_peer_reference_file(
    path: Path,
    *,
    filename: str,
    method_name: str,
    baseline: str,
    peer_sources: list[tuple[str, str]],
    intra_batch_sources: list[tuple[str, str]] | None = None,
    max_peers: int = 16,
) -> None:
    sections: list[str] = [
        f"// peer-ref · {filename} · {method_name}",
        "// READ ONLY — base + peer + batch 前序。勿编辑。",
        f"// Target: Core/{filename} · `{method_name}`",
        "// skeleton <0.85 vs 每段；combo 行=已占用配方。",
        "",
    ]
    base_bodies = _extract_ko_method_bodies(baseline)
    base_raw = extract_raw_ko_method_bodies(baseline)
    if method_name in base_bodies:
        _, body = base_bodies[method_name]
        raw_body = base_raw.get(method_name, (0, ""))[1]
        sections.extend(
            _format_method_peer_section(
                "base",
                method_name,
                body,
                combo=parse_combo_from_body(raw_body),
            )
        )

    seen_labels: set[str] = {"base"}
    for label, src in peer_sources[-max_peers:]:
        if label in seen_labels:
            continue
        bodies = _extract_ko_method_bodies(src)
        raw_map = extract_raw_ko_method_bodies(src)
        if method_name not in bodies:
            continue
        _, body = bodies[method_name]
        raw_body = raw_map.get(method_name, (0, ""))[1]
        sections.extend(
            _format_method_peer_section(
                label,
                method_name,
                body,
                combo=parse_combo_from_body(raw_body),
            )
        )
        seen_labels.add(label)

    for label, src in intra_batch_sources or []:
        if label in seen_labels:
            continue
        bodies = _extract_ko_method_bodies(src)
        raw_map = extract_raw_ko_method_bodies(src)
        if method_name not in bodies:
            continue
        _, body = bodies[method_name]
        raw_body = raw_map.get(method_name, (0, ""))[1]
        sections.extend(
            _format_method_peer_section(
                label,
                method_name,
                body,
                combo=parse_combo_from_body(raw_body),
            )
        )
        seen_labels.add(label)

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(sections).rstrip() + "\n", encoding="utf-8")


def scan_single_method(
    current: str,
    baseline: str,
    method_name: str,
    filename: str,
    *,
    peer_sources: list[tuple[str, str]] | None = None,
    horizontal_cfg: HorizontalDiversityConfig | None = None,
    intra_batch_prior_files: list[str] | None = None,
    core_dir: Path | None = None,
    locked_combo: str | None = None,
) -> list[SkillViolation]:
    from horizontal_diversity import HorizontalDiversityConfig, scan_horizontal_peer_diversity

    violations: list[SkillViolation] = []
    cur_bodies = _extract_ko_method_bodies(current)
    base_bodies = _extract_ko_method_bodies(baseline)
    if method_name not in cur_bodies:
        return [
            SkillViolation(
                "missing_method",
                1,
                filename,
                f"方法 {method_name} 在当前文件中不存在",
            )
        ]
    if method_name not in base_bodies:
        return violations

    lines = current.splitlines()
    line, cur_body = cur_bodies[method_name]
    _, base_body = base_bodies[method_name]

    method_rule_hits = scan_skill_rules(cur_body, filename)
    method_rule_hits.extend(
        scan_new_dead_computation_constructs(cur_body, base_body, filename)
    )
    for hit in method_rule_hits:
        source_line = line + hit.line
        violations.append(
            SkillViolation(
                hit.rule,
                source_line,
                _line_text(lines, source_line),
                f"方法 {method_name}: {hit.message}",
            )
        )

    if _method_skeleton(cur_body) == _method_skeleton(base_body):
        eff = len(_effective_body_lines(base_body))
        if eff > 3:
            violations.append(
                SkillViolation(
                    "baseline_method_copy",
                    line,
                    _line_text(lines, line),
                    f"方法 {method_name} 与 baseline 骨架相同；须体内实质变换",
                )
            )
    else:
        eff = len(_effective_body_lines(base_body))
        if eff >= 4:
            sim = SequenceMatcher(
                None, _method_skeleton(cur_body), _method_skeleton(base_body)
            ).ratio()
            if sim >= _BASELINE_NEAR_COPY_SIM:
                violations.append(
                    SkillViolation(
                        "baseline_method_near_copy",
                        line,
                        _line_text(lines, line),
                        f"方法 {method_name} 与 baseline 骨架过像（{sim:.0%}≥{_BASELINE_NEAR_COPY_SIM:.0%}）",
                    )
                )

    for v in scan_local_var_rename(current, baseline, filename):
        if method_name in v.message:
            violations.append(v)

    if peer_sources:
        cfg = horizontal_cfg or HorizontalDiversityConfig()
        for v in scan_horizontal_peer_diversity(
            current, peer_sources, filename, cfg=cfg
        ):
            if method_name in v.message:
                violations.append(v)

    intra: dict[str, list[tuple[str, str]]] = {}
    if intra_batch_prior_files and core_dir is not None:
        intra = collect_combos_from_files(core_dir, intra_batch_prior_files)
    for v in scan_combo_comments(
        current,
        filename,
        intra_batch={},
        peer_combos={},
        check_peer_recipe=False,
    ):
        if method_name in v.message:
            violations.append(v)

    if locked_combo:
        from strategy_combo import scan_combo_locked_mismatch

        for v in scan_combo_locked_mismatch(
            current, filename, {method_name: locked_combo}
        ):
            violations.append(v)

    return violations


def build_file_structure_refactor_prompt(
    *,
    core_rel: str,
    skill: str,
    baseline_git: str,
    filename: str,
    contract_block: str,
) -> str:
    contract = contract_block or ""
    return textwrap.dedent(
        f"""
        ### Task: 1A 文件级结构 {filename}（不改方法体）

        **只改** {core_rel} · 基线 `{baseline_git}` · 细则 {skill}/method-planning.md §1–2

        {contract}

        **只做**：合并短方法群、吸收/重分配调用图；可增删 `ko_` 边界；**禁止**深改任一方法体。

        {AGENT_NO_REPORT_RULE}

        **交付**：已保存 {filename}
        """
    ).strip()


def build_combo_select_prompt(
    *,
    core_rel: str,
    skill: str,
    baseline_git: str,
    filename: str,
    method_name: str,
    combo_draft_rel: str,
    bindings: set[str],
    baseline_body: str = "",
    combo_avoidance_block: str = "",
    intra_file_avoidance: str = "",
    reject_notes: list[str] | None = None,
) -> str:
    bind_txt = ", ".join(f"`{b}`" for b in sorted(bindings)[:8]) or "—"
    blocks = [
        b
        for b in (combo_avoidance_block, intra_file_avoidance)
        if b
    ]
    context = "\n\n".join(blocks)
    reject = ""
    if reject_notes:
        reject = "**上轮驳回**：\n" + "\n".join(f"- {n}" for n in reject_notes) + "\n\n"
    baseline_section = format_baseline_body_block(method_name, baseline_body)
    if not baseline_section:
        baseline_section = (
            f"读 baseline `{method_name}` 于 {core_rel}（`{baseline_git}`）。"
        )
    return textwrap.dedent(
        f"""
        ### Task: 1B-select `{method_name}` · 选型（勿改方法体）

        {baseline_section}

        基于 baseline **形态分析** → 选可落地 combo（源文件 `{baseline_git}`，勿再 Read）。

        **首要**：vs 全部 peer **配方尽可能差异大**（优先 B/C 换族）；给出 **{COMBO_SELECT_CANDIDATE_COUNT} 个互不相同** 的可落地 combo。
        脚本会**丢弃第 1 候选**（第一直觉），从其余候选中**本地**选用 vs peer **差异最大且合法**的一条。

        {reject}{context}

        **只做**：写入 `{combo_draft_rel}` **恰好 {COMBO_SELECT_CANDIDATE_COUNT} 行**，每行 `{COMBO_COMMENT_TEMPLATE}`。
        **禁止**改 {filename}；禁止 stdout 报告。

        须 ≥4 维非 0、≥2 HIGH；binding 禁改名（{bind_txt}）。细则 {skill}/strategy-catalog.md
        """
    ).strip()


def build_single_method_refactor_prompt(
    *,
    core_rel: str,
    skill: str,
    baseline_git: str,
    filename: str,
    method_name: str,
    method_index: int,
    method_total: int,
    bindings: set[str],
    baseline_body: str = "",
    combo_avoidance_block: str = "",
    horizontal_avoid_block: str = "",
    intra_file_avoidance: str = "",
    locked_combo: str | None = None,
) -> str:
    bind_txt = ", ".join(f"`{b}`" for b in sorted(bindings)[:8]) or "—"
    if locked_combo:
        combo_section = (
            f"**已定配方（禁止更改）**：`{locked_combo}`\n"
            f"按 catalog 各维 **施加** 变换；体首行须与此一致。"
        )
    else:
        combo_section = combo_avoidance_block or f"体首行 `{COMBO_COMMENT_TEMPLATE}`。"
    intra_section = intra_file_avoidance or ""
    horizontal_section = horizontal_avoid_block or ""
    blocks = [b for b in (combo_section, intra_section, horizontal_section) if b]
    context = "\n\n".join(blocks)
    baseline_section = format_baseline_body_block(method_name, baseline_body)
    if not baseline_section:
        baseline_section = f"基线 `{baseline_git}`（须 Read 后改）。"
    return textwrap.dedent(
        f"""
        ### Task: 1B `{method_name}` · {filename}（{method_index}/{method_total}）

        **只改** {core_rel} 中此方法体 · 基线 `{baseline_git}`（勿再 Read baseline）

        {baseline_section}

        {context}

        **KoAst 硬约束**：{CLOSURE_SELF_KOAST_RULE}

        **Swift 编译**：{SWIFT_COMPILE_RULES}

        阈值：体首行 combo；skeleton <{_BASELINE_NEAR_COPY_SIM:.0%} vs base；<0.85 vs peer；binding 禁改名（{bind_txt}）。

        {AGENT_NO_REPORT_RULE}

        **交付**：已保存 {filename}
        """
    ).strip()


def build_single_method_fix_prompt(
    *,
    core_rel: str,
    filename: str,
    method_name: str,
    baseline_git: str,
    violations: list[SkillViolation],
) -> str:
    issues = "\n".join(f"- [{v.rule}] {v.message}" for v in violations)
    closure_hint = ""
    if any(v.rule == "closure_missing_self" for v in violations):
        closure_hint = f"\n**闭包 self**：{CLOSURE_SELF_KOAST_RULE}\n"
    return textwrap.dedent(
        f"""
        ### Task: 修复 `{method_name}`（{filename}）

        只改 {core_rel} 中此方法 · 基线 `{baseline_git}`
        {closure_hint}
        **违规**：
        {issues}

        换 B/D 或边界；禁 guard↔if / 改名换皮；缺 combo 首行则补上。

        {AGENT_NO_REPORT_RULE}

        **交付**：已保存 {filename}
        """
    ).strip()
