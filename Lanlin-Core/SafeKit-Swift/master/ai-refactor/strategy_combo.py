#!/usr/bin/env python3
"""combo 策略注释：解析、同 batch 避让、脚本校验。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from skill_validate import SkillViolation, _find_matching_brace, _line_of

try:
    from horizontal_diversity import is_horizontal_hotspot
except ImportError:
    def is_horizontal_hotspot(filename: str, method_name: str) -> bool:  # type: ignore[misc]
        return False

_KO_FUNC_BODY_RAW = re.compile(
    r"\bfunc\s+(ko_\w+)\s*\([^)]*\)\s*(?:->[^{]+)?\{", re.MULTILINE
)
_COMBO_FIRST_LINE = re.compile(
    r"^\s*//\s*combo:\s*([A-H]\d+(?:×[A-H]\d+)*)",
    re.IGNORECASE,
)
_COMBO_DIM = re.compile(r"^([A-H])(\d+)$", re.IGNORECASE)

COMBO_COMMENT_TEMPLATE = "// combo: A×B×C×D×E×F×G"
_COMBO_DIMS = "ABCDEFG"
_REMOVED_STRATEGIES = {"C": {10}, "E": {10}}


def normalize_combo(combo: str) -> str:
    s = combo.strip().replace("x", "×").replace("X", "×")
    parts = [p.strip() for p in s.split("×") if p.strip()]
    norm: list[str] = []
    for p in parts:
        m = _COMBO_DIM.match(p)
        if m:
            dim = m.group(1).upper()
            if dim == "H":
                continue
            norm.append(f"{dim}{m.group(2)}")
    return "×".join(norm)


def combo_has_h_dim(combo: str) -> bool:
    s = combo.strip().replace("x", "×").replace("X", "×")
    for part in s.split("×"):
        m = _COMBO_DIM.match(part.strip())
        if m and m.group(1).upper() == "H" and int(m.group(2)) > 0:
            return True
    return False


def parse_combo_dims(combo: str) -> dict[str, int]:
    dims: dict[str, int] = {}
    for part in normalize_combo(combo).split("×"):
        m = _COMBO_DIM.match(part.strip())
        if m:
            dims[m.group(1).upper()] = int(m.group(2))
    return dims


def bd_pair(combo: str) -> tuple[int, int] | None:
    dims = parse_combo_dims(combo)
    if "B" not in dims or "D" not in dims:
        return None
    return dims["B"], dims["D"]


def bde_triple(combo: str) -> tuple[int, int, int] | None:
    dims = parse_combo_dims(combo)
    if "B" not in dims or "D" not in dims or "E" not in dims:
        return None
    return dims["B"], dims["D"], dims["E"]


def extract_raw_ko_method_bodies(source: str) -> dict[str, tuple[int, str]]:
    """{ko_name: (start_line, raw_body_without_outer_braces)} — 保留注释。"""
    out: dict[str, tuple[int, str]] = {}
    for m in _KO_FUNC_BODY_RAW.finditer(source):
        name = m.group(1)
        brace = source.find("{", m.end() - 1)
        if brace < 0:
            continue
        close = _find_matching_brace(source, brace)
        if close < 0:
            continue
        body = source[brace + 1 : close]
        out[name] = (_line_of(source, m.start()), body)
    return out


def parse_combo_from_body(body: str) -> str | None:
    """方法体首条非空行须为 `// combo: …`。"""
    for line in body.splitlines():
        if not line.strip():
            continue
        m = _COMBO_FIRST_LINE.match(line)
        if m:
            return normalize_combo(m.group(1))
        return None
    return None


def collect_combos_from_source(source: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for name, (_, body) in extract_raw_ko_method_bodies(source).items():
        combo = parse_combo_from_body(body)
        if combo:
            out[name] = combo
    return out


def collect_combos_from_files(
    core_dir: Path, filenames: list[str]
) -> dict[str, list[tuple[str, str]]]:
    """{method: [(source_label, combo), ...]} — source_label 为文件名或 peer 标签。"""
    per_method: dict[str, list[tuple[str, str]]] = {}
    for fname in filenames:
        path = core_dir / fname
        if not path.is_file():
            continue
        src = path.read_text(encoding="utf-8")
        for method, combo in collect_combos_from_source(src).items():
            per_method.setdefault(method, []).append((fname, combo))
    return per_method


def collect_peer_combos(
    peer_sources: list[tuple[str, str]],
) -> dict[str, list[tuple[str, str]]]:
    per_method: dict[str, list[tuple[str, str]]] = {}
    for label, src in peer_sources:
        for method, combo in collect_combos_from_source(src).items():
            per_method.setdefault(method, []).append((label, combo))
    return per_method


def merge_combo_maps(
    *maps: dict[str, list[tuple[str, str]]],
) -> dict[str, list[tuple[str, str]]]:
    out: dict[str, list[tuple[str, str]]] = {}
    for m in maps:
        for method, rows in m.items():
            out.setdefault(method, []).extend(rows)
    return out


def combos_for_method(
    registry: dict[str, list[tuple[str, str]]], method_name: str
) -> list[tuple[str, str]]:
    return registry.get(method_name, [])


COMBO_SELECT_CANDIDATE_COUNT = 5
COMBO_SELECT_MAX_DISTANCE_RETRIES = 3
COMBO_SELECT_MAX_SAME_RETRIES = 2
COMBO_SELECT_MAX_ROUNDS = 12
_SKELETON_DIMS = "ABCD"
_MAX_PEER_COMBO_LINES = 12


def abcd_dim_diff(a: dict[str, int], b: dict[str, int]) -> int:
    return sum(1 for k in _SKELETON_DIMS if a.get(k, 0) != b.get(k, 0))


def parse_combo_draft_candidates(
    text: str,
    *,
    max_lines: int = COMBO_SELECT_CANDIDATE_COUNT,
) -> list[str]:
    """从定稿文件解析多行 `// combo:`（去重，最多 max_lines 条）。"""
    out: list[str] = []
    seen: set[str] = set()
    for line in text.splitlines():
        if not line.strip():
            continue
        m = _COMBO_FIRST_LINE.match(line.strip())
        if not m:
            continue
        combo = normalize_combo(m.group(1))
        if combo in seen:
            continue
        out.append(combo)
        seen.add(combo)
        if len(out) >= max_lines:
            break
    return out


def parse_combo_draft_text(text: str) -> str | None:
    """从 combo 定稿文件解析首条 combo（兼容旧单行格式）。"""
    candidates = parse_combo_draft_candidates(text, max_lines=1)
    return candidates[0] if candidates else None


def combo_select_score(combo: str, peer_entries: list[tuple[str, str]]) -> tuple[int, int, int]:
    """vs peer 差异分（字典序越大越好）：min A/B/C/D 差 → 总和 → B/C 换族次数。"""
    if not peer_entries:
        return (0, 0, 0)
    dims = parse_combo_dims(combo)
    min_abcd = 4
    sum_abcd = 0
    bc_diff = 0
    for _, other in peer_entries:
        od = parse_combo_dims(other)
        d = abcd_dim_diff(dims, od)
        min_abcd = min(min_abcd, d)
        sum_abcd += d
        if dims.get("B") != od.get("B"):
            bc_diff += 1
        if dims.get("C") != od.get("C"):
            bc_diff += 1
    return (min_abcd, sum_abcd, bc_diff)


def pick_best_valid_combo(
    candidates: list[str],
    *,
    method_name: str,
    peer_entries: list[tuple[str, str]],
    filename: str = "",
    discard_first_intuition: bool = True,
) -> tuple[str | None, int, int]:
    """在合法候选中选 vs peer 差异最大者；默认丢弃第 1 候选（第一直觉）。"""
    pool = list(candidates)
    if discard_first_intuition and len(pool) > 1:
        pool = pool[1:]
    valid: list[str] = []
    for combo in pool:
        if not scan_combo_select(
            combo,
            method_name,
            peer_entries=peer_entries,
            filename=filename,
        ):
            valid.append(combo)
    if not valid:
        return None, 0, len(candidates)
    best = max(valid, key=lambda c: combo_select_score(c, peer_entries))
    return best, len(valid), len(candidates)


def build_combo_distance_planning_block() -> str:
    return (
        "**配方距离（选型期 · 脚本验；非交付 scan FAIL）**："
        "**目标：vs 任一 peer 尽可能差异大**——优先换 **B 或 C**（骨架维），"
        "勿「只换 D/E/F/G」的最近邻配方；在满足可落地前提下选 **A/B/C/D 差得最多** 的合法 combo。"
        "底线：禁完整 combo 与 (B,D) 重复；禁 **B+C 双同**；**A/B/C/D 至少 2 维不同**。"
        "细则 → strategy-catalog.md §横向 combo 距离。"
    )


def scan_combo_select(
    combo: str,
    method_name: str,
    *,
    peer_entries: list[tuple[str, str]],
    filename: str = "",
) -> list[tuple[str, str]]:
    """选型闸门：返回 [(rule_id, message), …]；空 = 通过。"""
    out: list[tuple[str, str]] = []
    dims = parse_combo_dims(combo)
    nonzero = sum(1 for k in _COMBO_DIMS if dims.get(k, 0) > 0)
    if nonzero < 4:
        out.append(
            (
                "combo_select_sparse",
                f"方法 {method_name} combo `{combo}` 非 0 维仅 {nonzero} 个（须 ≥4）",
            )
        )
    if combo_has_h_dim(combo):
        out.append(
            (
                "combo_select_h_forbidden",
                f"方法 {method_name} combo `{combo}` 含已禁用 H 维（仅 A–G）",
            )
        )
    for dim, removed_ids in _REMOVED_STRATEGIES.items():
        strategy_id = dims.get(dim, 0)
        if strategy_id in removed_ids:
            out.append(
                (
                    "combo_select_removed_strategy",
                    f"方法 {method_name} combo `{combo}` 使用已停用 {dim}{strategy_id}；"
                    "无副作用死分支/等值指针 probe 会被 Release 优化删除",
                )
            )

    for label, other in peer_entries:
        if combo == other:
            out.append(
                (
                    "combo_select_identical",
                    f"方法 {method_name} combo 与 {label} 完全相同 `{combo}`",
                )
            )
            continue
        od = parse_combo_dims(other)
        cb, ob = dims.get("B"), od.get("B")
        cc, oc = dims.get("C"), od.get("C")
        if cb is not None and cc is not None and cb == ob and cc == oc and cb != 0 and cc != 0:
            out.append(
                (
                    "combo_select_bc_same",
                    f"方法 {method_name} vs {label}：B{cb}×C{cc} 双同（仅换 D/E/F/G 不够）",
                )
            )
        cbd, obd = bd_pair(combo), bd_pair(other)
        if cbd and obd and cbd == obd:
            out.append(
                (
                    "combo_select_bd_same",
                    f"方法 {method_name} (B,D)=B{cbd[0]}×D{cbd[1]} 与 {label} 重复",
                )
            )
        if abcd_dim_diff(dims, od) < 2:
            out.append(
                (
                    "combo_select_distance",
                    f"方法 {method_name} vs {label}：A/B/C/D 仅 {abcd_dim_diff(dims, od)} 维不同（须 ≥2）",
                )
            )
        if filename and is_horizontal_hotspot(filename, method_name):
            if cb is not None and cb == od.get("B"):
                out.append(
                    (
                        "combo_select_hotspot_b",
                        f"热点 {method_name} vs {label}：B{cb} 与 peer 相同（须换 B）",
                    )
                )
            if cc is not None and cc == od.get("C"):
                out.append(
                    (
                        "combo_select_hotspot_c",
                        f"热点 {method_name} vs {label}：C{cc} 与 peer 相同（须换 C）",
                    )
                )
    return out


@dataclass
class ComboSelectGateState:
    distance_attempts: int = 0
    same_resubmit: int = 0
    last_submitted: str | None = None
    agent_rounds: int = 0


@dataclass
class ComboSelectStepResult:
    kind: str  # accepted | retry | skip_gate | waive
    combo: str | None = None
    reject_notes: list[str] = field(default_factory=list)


def step_combo_select_gate(
    state: ComboSelectGateState,
    combo: str | None,
    *,
    method_name: str,
    peer_entries: list[tuple[str, str]],
    draft_rel: str,
    filename: str = "",
) -> ComboSelectStepResult:
    """1B-select 单轮解析后步进；防同 combo 无限重选 + 绝对轮次上限。"""
    state.agent_rounds += 1
    if state.agent_rounds > COMBO_SELECT_MAX_ROUNDS:
        return ComboSelectStepResult(kind="skip_gate")

    if not combo:
        state.distance_attempts += 1
        notes = [
            f"未解析到 combo；请只写单行 `{draft_rel}`：`// combo: A×B×…`"
        ]
        if state.distance_attempts >= COMBO_SELECT_MAX_DISTANCE_RETRIES:
            return ComboSelectStepResult(kind="skip_gate", reject_notes=notes)
        return ComboSelectStepResult(kind="retry", reject_notes=notes)

    if combo == state.last_submitted:
        state.same_resubmit += 1
        notes = ["与上轮提交完全相同，须换配方（不占距离重选次数）"]
        if state.same_resubmit >= COMBO_SELECT_MAX_SAME_RETRIES:
            state.distance_attempts += 1
            state.same_resubmit = 0
            notes.append(
                f"同配方重复 {COMBO_SELECT_MAX_SAME_RETRIES} 次，计入距离重选"
                f"（{state.distance_attempts}/{COMBO_SELECT_MAX_DISTANCE_RETRIES}）"
            )
            if state.distance_attempts >= COMBO_SELECT_MAX_DISTANCE_RETRIES:
                return ComboSelectStepResult(kind="skip_gate", reject_notes=notes)
        return ComboSelectStepResult(kind="retry", reject_notes=notes)

    state.same_resubmit = 0
    state.last_submitted = combo
    vios = scan_combo_select(
        combo, method_name, peer_entries=peer_entries, filename=filename
    )
    if not vios:
        return ComboSelectStepResult(kind="accepted", combo=combo)

    notes = [msg for _, msg in vios]
    state.distance_attempts += 1
    if state.distance_attempts >= COMBO_SELECT_MAX_DISTANCE_RETRIES:
        return ComboSelectStepResult(kind="waive", combo=combo, reject_notes=notes)
    return ComboSelectStepResult(kind="retry", reject_notes=notes)


def resolve_combo_select_from_draft(
    state: ComboSelectGateState,
    text: str,
    *,
    method_name: str,
    peer_entries: list[tuple[str, str]],
    draft_rel: str,
    filename: str = "",
) -> ComboSelectStepResult:
    """1B-select：解析 N 个候选 combo，脚本本地选 vs peer 差异最大且合法的一条。"""
    state.agent_rounds += 1
    if state.agent_rounds > COMBO_SELECT_MAX_ROUNDS:
        return ComboSelectStepResult(kind="skip_gate")

    candidates = parse_combo_draft_candidates(text)
    if not candidates:
        state.distance_attempts += 1
        notes = [
            f"未解析到 combo；请写 {COMBO_SELECT_CANDIDATE_COUNT} 行 "
            f"`{draft_rel}`，每行 `{COMBO_COMMENT_TEMPLATE}`"
        ]
        if state.distance_attempts >= COMBO_SELECT_MAX_DISTANCE_RETRIES:
            return ComboSelectStepResult(kind="skip_gate", reject_notes=notes)
        return ComboSelectStepResult(kind="retry", reject_notes=notes)

    best, n_valid, n_total = pick_best_valid_combo(
        candidates,
        method_name=method_name,
        peer_entries=peer_entries,
        filename=filename,
    )
    if best:
        notes: list[str] = []
        if len(candidates) > 1:
            notes.append("已丢弃第 1 候选（第一直觉）；从其余候选中选定")
        if n_valid < n_total or n_total < COMBO_SELECT_CANDIDATE_COUNT:
            notes.append(
                f"本地从 {n_valid}/{n_total} 个合法候选中选定（vs peer 差异最大）"
            )
        return ComboSelectStepResult(kind="accepted", combo=best, reject_notes=notes)

    notes = []
    for combo in candidates[:3]:
        vios = scan_combo_select(
            combo, method_name, peer_entries=peer_entries, filename=filename
        )
        if vios:
            notes.append(f"`{combo}`：{vios[0][1]}")
    if len(candidates) > 3:
        notes.append(f"…共 {len(candidates)} 个候选均不合法")
    state.distance_attempts += 1
    if state.distance_attempts >= COMBO_SELECT_MAX_DISTANCE_RETRIES:
        return ComboSelectStepResult(kind="skip_gate", reject_notes=notes)
    return ComboSelectStepResult(kind="retry", reject_notes=notes)


def peer_combo_entries_for_method(
    method_name: str,
    *,
    peer_combos: dict[str, list[tuple[str, str]]],
    intra_batch: dict[str, list[tuple[str, str]]] | None = None,
) -> list[tuple[str, str]]:
    return merge_combo_maps(intra_batch or {}, peer_combos).get(method_name, [])


def build_method_combo_avoidance_block(
    method_name: str,
    *,
    intra_batch: dict[str, list[tuple[str, str]]],
    peer_combos: dict[str, list[tuple[str, str]]],
    include_peer_list: bool = True,
    include_distance_rules: bool = True,
    filename: str = "",
) -> str:
    rows = merge_combo_maps(intra_batch, peer_combos).get(method_name, [])
    if not rows:
        return (
            f"体首行 `{COMBO_COMMENT_TEMPLATE}`（≥4 维非 0、≥2 HIGH）。"
            f"同名方法尚无已登记 combo。"
        )
    forbidden_bd: set[tuple[int, int]] = set()
    for _, combo in rows:
        bd = bd_pair(combo)
        if bd:
            forbidden_bd.add(bd)
    parts = [f"**`{method_name}` combo 避让**（{len(rows)} 个已占 · 禁完整重复）"]
    if filename and is_horizontal_hotspot(filename, method_name):
        parts[0] += " · **热点**：vs 全部 peer 须换 B **且** 换 C"
    if include_peer_list:
        shown = rows[-_MAX_PEER_COMBO_LINES:]
        for label, combo in shown:
            parts.append(f"- {label}: `{combo}`")
        if len(rows) > _MAX_PEER_COMBO_LINES:
            parts.append(f"- …另有 {len(rows) - _MAX_PEER_COMBO_LINES} 个 peer，均禁 combo 重复")
    elif peer_combos.get(method_name):
        parts.append(f"- {len(rows)} 个 peer 已占 combo（选型期见 1B-select）")
    if forbidden_bd:
        bd_list = ", ".join(f"B{b}×D{d}" for b, d in sorted(forbidden_bd))
        parts.append(f"禁 (B,D)：{bd_list}")
    if include_distance_rules:
        parts.append(build_combo_distance_planning_block())
    return "\n".join(parts)


def build_intra_file_combo_avoidance(
    prior_methods: list[tuple[str, str]],
) -> str:
    """同文件前序方法已登记 combo（选配方阶段避让连续 B / 重复 B,D,E）。"""
    if not prior_methods:
        return ""
    lines = ["**同文件前序 combo**（连续 B 须不同、(B,D,E) 不得重复）："]
    forbidden_bde: set[tuple[int, int, int]] = set()
    last_b: int | None = None
    for name, combo in prior_methods:
        dims = parse_combo_dims(combo)
        b = dims.get("B")
        if b is not None:
            last_b = b
        triple = bde_triple(combo)
        if triple:
            forbidden_bde.add(triple)
        lines.append(f"- `{name}`: `{combo}`")
    parts = ["\n".join(lines)]
    if last_b is not None:
        parts.append(f"禁 B{last_b}（上一方法 B 维，须换 B）")
    if forbidden_bde:
        bde_list = ", ".join(
            f"B{b}×D{d}×E{e}" for b, d, e in sorted(forbidden_bde)
        )
        parts.append(f"禁 (B,D,E)：{bde_list}")
    return "\n".join(parts)


def scan_intra_file_combo_rules(
    current: str,
    filename: str,
) -> list[SkillViolation]:
    """同文件内 combo 规划硬规则（连续 B、B,D,E 去重）。"""
    violations: list[SkillViolation] = []
    lines = current.splitlines()
    ordered: list[tuple[str, int, str]] = []
    for name, (start_line, body) in extract_raw_ko_method_bodies(current).items():
        combo = parse_combo_from_body(body)
        if not combo:
            continue
        body_line = start_line + 1
        for i, raw in enumerate(body.splitlines(), start=body_line):
            if raw.strip():
                body_line = i
                break
        ordered.append((name, body_line, combo))
    ordered.sort(key=lambda row: row[1])

    seen_bde: set[tuple[int, int, int]] = set()
    prev_b: int | None = None
    for name, body_line, combo in ordered:
        dims = parse_combo_dims(combo)
        for dim, removed_ids in _REMOVED_STRATEGIES.items():
            strategy_id = dims.get(dim, 0)
            if strategy_id in removed_ids:
                violations.append(
                    SkillViolation(
                        "combo_removed_strategy",
                        body_line,
                        _line_text(lines, body_line),
                        f"方法 {name} 使用已停用 {dim}{strategy_id}；"
                        "禁止无副作用死分支/等值指针 probe",
                    )
                )
        b = dims.get("B")
        if prev_b is not None and b is not None and b == prev_b:
            violations.append(
                SkillViolation(
                    "combo_consecutive_b",
                    body_line,
                    _line_text(lines, body_line),
                    f"方法 {name} B{b} 与上一方法 B 维相同（同文件连续两方法 B 须不同）",
                )
            )
        if b is not None:
            prev_b = b
        triple = bde_triple(combo)
        if triple and triple in seen_bde:
            violations.append(
                SkillViolation(
                    "combo_bde_duplicate",
                    body_line,
                    _line_text(lines, body_line),
                    f"方法 {name} (B,D,E)=B{triple[0]}×D{triple[1]}×E{triple[2]} "
                    f"与同文件前序方法重复",
                )
            )
        if triple:
            seen_bde.add(triple)
    return violations


def build_intra_batch_combo_briefing(
    *,
    current_file: str,
    batch_files: list[str],
    core_dir: Path,
    only_methods: frozenset[str] | None = None,
) -> str:
    if current_file not in batch_files:
        return ""
    prior = batch_files[: batch_files.index(current_file)]
    if not prior:
        return ""

    registry = collect_combos_from_files(core_dir, prior)
    if only_methods is not None:
        registry = {k: v for k, v in registry.items() if k in only_methods}
    if not registry:
        return (
            f"**本 batch 前序**（{', '.join(prior)}）尚无 combo 注释；"
            f"体首行仍须 `// combo:`。"
        )

    lines = [
        f"**本 batch 前序 combo 占用**（{', '.join(prior)}；同名方法须避开）：",
    ]
    for method in sorted(registry):
        used = "; ".join(f"`{combo}`@{src}" for src, combo in registry[method])
        lines.append(f"- `{method}`: {used}")
    return "\n".join(lines)


def build_peer_combo_briefing(
    *,
    peer_sources: list[tuple[str, str]],
    only_methods: frozenset[str] | None = None,
    filename: str = "",
    include_distance_rules: bool = True,
) -> str:
    """整文件 refactor：注入各 peer 已登记 combo（读 Core{r}_temp 快照或 git show）。"""
    if not peer_sources:
        return ""
    labels = [label for label, _ in peer_sources]
    label_head = ", ".join(labels[:8])
    if len(labels) > 8:
        label_head += f"…共{len(labels)}"
    peer_combo_map = collect_peer_combos(peer_sources)
    if only_methods is not None:
        peer_combo_map = {
            k: v for k, v in peer_combo_map.items() if k in only_methods
        }
    if not peer_combo_map:
        return (
            f"**横向 peer combo**（{label_head}）尚无 combo 注释；"
            f"体首行仍须 `// combo:`，规划时 vs peer 须差异大。"
        )

    lines = [
        f"**横向 peer combo 占用**（{label_head}；**同名方法**禁完整 combo、(B,D) 重复）：",
    ]
    forbidden_bd: set[tuple[int, int]] = set()
    for method in sorted(peer_combo_map):
        rows = peer_combo_map[method]
        used = "; ".join(f"`{combo}`@{label}" for label, combo in rows)
        hot = ""
        if filename and is_horizontal_hotspot(filename, method):
            hot = " **热点·须换 B 且 C**"
        lines.append(f"- `{method}`{hot}: {used}")
        for _, combo in rows:
            bd = bd_pair(combo)
            if bd:
                forbidden_bd.add(bd)
    if forbidden_bd:
        bd_list = ", ".join(f"B{b}×D{d}" for b, d in sorted(forbidden_bd))
        lines.append(f"**全局禁 (B,D)**：{bd_list}")
    if include_distance_rules:
        lines.append("")
        lines.append(build_combo_distance_planning_block())
    return "\n".join(lines)


def scan_combo_comments(
    current: str,
    filename: str,
    *,
    intra_batch: dict[str, list[tuple[str, str]]] | None = None,
    peer_combos: dict[str, list[tuple[str, str]]] | None = None,
    check_peer_recipe: bool = False,
) -> list[SkillViolation]:
    """校验 combo 首行注释；vs peer 配方撞车仅在选型期（交付默认不查）。"""
    violations: list[SkillViolation] = []
    lines = current.splitlines()
    occupied = merge_combo_maps(intra_batch or {}, peer_combos or {})

    for name, (start_line, body) in extract_raw_ko_method_bodies(current).items():
        combo = parse_combo_from_body(body)
        body_line = start_line + 1
        for i, raw in enumerate(body.splitlines(), start=body_line):
            if raw.strip():
                body_line = i
                break

        if not combo:
            violations.append(
                SkillViolation(
                    "missing_combo_comment",
                    body_line,
                    _line_text(lines, body_line),
                    f"方法 {name} 体首行须为 `// combo: A×B×C×D×E×F×G`（strategy-catalog.md）",
                )
            )
            continue

        dims = parse_combo_dims(combo)
        nonzero = sum(1 for k in _COMBO_DIMS if dims.get(k, 0) > 0)
        if nonzero < 4:
            violations.append(
                SkillViolation(
                    "combo_too_sparse",
                    body_line,
                    _line_text(lines, body_line),
                    f"方法 {name} combo `{combo}` 非 0 维仅 {nonzero} 个（须 ≥4）",
                )
            )
        if combo_has_h_dim(combo):
            violations.append(
                SkillViolation(
                    "combo_h_dim_forbidden",
                    body_line,
                    _line_text(lines, body_line),
                    f"方法 {name} combo `{combo}` 含已禁用 H 维（仅 A–G，勿写 ×H1/泛型屏障）",
                )
            )

        if check_peer_recipe:
            for label, other in occupied.get(name, []):
                if combo == other:
                    violations.append(
                        SkillViolation(
                            "combo_peer_collision",
                            body_line,
                            _line_text(lines, body_line),
                            f"方法 {name} combo `{combo}` 与 {label} 重复",
                        )
                    )
                obd = bd_pair(other)
                cbd = bd_pair(combo)
                if obd and cbd and obd == cbd:
                    violations.append(
                        SkillViolation(
                            "combo_bd_collision",
                            body_line,
                            _line_text(lines, body_line),
                            f"方法 {name} (B,D)=B{cbd[0]}×D{cbd[1]} 与 {label} 重复",
                        )
                    )

    return violations


COMBO_LOCKED_REGISTRY = "combo_locked_registry.tsv"


def record_combo_locked(
    log_dir: Path,
    filename: str,
    method_name: str,
    combo: str,
) -> None:
    """1B-select 定稿后写入 registry（filename\\tmethod\\tcombo）。"""
    log_dir.mkdir(parents=True, exist_ok=True)
    registry = log_dir / COMBO_LOCKED_REGISTRY
    key = (filename, method_name)
    rows: dict[tuple[str, str], str] = {}
    if registry.is_file():
        for line in registry.read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) >= 3:
                rows[(parts[0], parts[1])] = normalize_combo(parts[2])
    rows[key] = normalize_combo(combo)
    with registry.open("w", encoding="utf-8") as f:
        for (fn, mn), c in sorted(rows.items()):
            f.write(f"{fn}\t{mn}\t{c}\n")


def load_combo_locked_registry(
    log_dir: Path,
) -> dict[str, dict[str, str]]:
    """{filename: {method: normalized_combo}}；无 registry 则空 dict。"""
    registry = log_dir / COMBO_LOCKED_REGISTRY
    out: dict[str, dict[str, str]] = {}
    if not registry.is_file():
        return out
    for line in registry.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 3:
            fn, mn, combo = parts[0], parts[1], parts[2]
            out.setdefault(fn, {})[mn] = normalize_combo(combo)
    return out


def scan_combo_locked_mismatch(
    current: str,
    filename: str,
    locked: dict[str, str],
) -> list[SkillViolation]:
    """交付 scan：体首 combo 须与 1B-select 定稿一致；无 registry 条目不查。"""
    violations: list[SkillViolation] = []
    if not locked:
        return violations
    lines = current.splitlines()
    actual = collect_combos_from_source(current)
    bodies = extract_raw_ko_method_bodies(current)
    for method, expected in locked.items():
        if method not in actual:
            continue
        got = actual[method]
        if got == expected:
            continue
        body_line = 1
        if method in bodies:
            start_line, body = bodies[method]
            body_line = start_line + 1
            for i, raw in enumerate(body.splitlines(), start=body_line):
                if raw.strip():
                    body_line = i
                    break
        violations.append(
            SkillViolation(
                "combo_locked_mismatch",
                body_line,
                _line_text(lines, body_line),
                f"方法 {method} 定稿 combo `{expected}` ≠ 体首 `{got}`（须与 1B-select 一致）",
            )
        )
    return violations


def _line_text(lines: list[str], line: int) -> str:
    if 0 < line <= len(lines):
        return lines[line - 1].strip()
    return ""
