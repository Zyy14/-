#!/usr/bin/env python3
"""横向多样性：与同 batch 已交付 peer 比对同名 ko_ 方法骨架（全方法，无文件特例）。"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

# 结构族启发式（用于连续同族检测）
_FAMILY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("jobs_queue", re.compile(r"\bvar\s+jobs\s*:\s*\[\(\)\s*->")),
    ("pending_drain", re.compile(r"\bpending\s*:\s*\[\(\)\s*->|pending\.forEach")),
    ("string_plan", re.compile(r"\bfor\s+\w+\s+in\s+\w+\s*\{[^}]{0,200}\bswitch\b", re.S)),
    ("switch_fallthrough", re.compile(r"\bfallthrough\b")),
    ("prep_exec", re.compile(r"\blet\s+exec\s*:\s*\(\)\s*->|\blet\s+ctx\s*=\s*\(")),
    ("iife_block", re.compile(r"=\s*\{[^}]{10,}\}\(\)")),
    ("guard_chain", re.compile(r"(?:\bguard\b[^;{]{0,80};?\s*){2,}")),
    ("manual_while_pad", re.compile(r"\bwhile\s+\w+\.count\s*<\s*\w+")),
    ("padding_api", re.compile(r"\.padding\(toLength:")),
    ("map_flatmap", re.compile(r"\.(?:compactMap|flatMap|map)\s*\(")),
    (
        "dual_if_predicate",
        re.compile(
            r"if\s+\w+\s*\{[^}]{0,500}\}\s*if\s+\w+\s*==\s*false",
            re.S,
        ),
    ),
    (
        "closure_route_table",
        re.compile(
            r"\[(?:String|Bool)\s*:\s*\(\)\s*->\s*Void\]"
            r"|handlers:\s*\[\(Bool"
            r"|routes:\s*\[String:\s*\(\)\s*->\s*Void\]",
        ),
    ),
]

# 0703 batch 实测横向弱项（单处维护；config 可覆盖 method_by_method_files）
HORIZONTAL_HOTSPOT_METHODS: dict[str, frozenset[str]] = {
    "KoWebSetup.swift": frozenset({"ko_webUserContent"}),
    "KoWebLogic.swift": frozenset(
        {"ko_webScriptOpenAppStoreReview", "ko_webHandleScriptAuthAndLinks"}
    ),
    "KoData.swift": frozenset(
        {"ko_ordersSave", "ko_orderLogFlush", "ko_cryptoEncryptRisk"}
    ),
    "KoDelegateLogic.swift": frozenset({"ko_gestureShouldBegin"}),
    "KoWebScript.swift": frozenset(
        {"ko_webLoginConfigJson", "ko_webConfigScript", "ko_webMessageHandlers"}
    ),
}
HORIZONTAL_HOTSPOT_FILES: frozenset[str] = frozenset(HORIZONTAL_HOTSPOT_METHODS.keys())

# vs baseline 骨架相似度上限（≥ 即浅改 FAIL）；KoIAP 整文件 handle* 族
BASELINE_SHALLOW_FILE_THRESHOLD: dict[str, float] = {
    "KoIAP.swift": 0.85,
}


def is_horizontal_hotspot(filename: str, method_name: str) -> bool:
    methods = HORIZONTAL_HOTSPOT_METHODS.get(filename)
    return methods is not None and method_name in methods


def is_horizontal_hotspot_file(filename: str) -> bool:
    return filename in HORIZONTAL_HOTSPOT_FILES


def horizontal_similarity_limit(
    cfg: HorizontalDiversityConfig,
    filename: str,
    method_name: str,
) -> float:
    if is_horizontal_hotspot(filename, method_name):
        return cfg.hotspot_max_similarity
    return cfg.max_similarity


@dataclass(frozen=True)
class HorizontalDiversityConfig:
    enabled: bool = True
    max_similarity: float = 0.85
    hotspot_max_similarity: float = 0.85
    hotspot_streak_limit: int = 3
    batch_start_r: int = 2
    peer_min_r: int | None = None
    branch_template: str = "A_Stage/1.{r}_r{r}"
    legacy_branch_template: str | None = None
    legacy_branch_max_r: int | None = None
    method_by_method_files: frozenset[str] = HORIZONTAL_HOTSPOT_FILES

    @classmethod
    def from_raw(cls, raw: dict | None) -> HorizontalDiversityConfig:
        if not raw:
            return cls()
        peer_min_raw = raw.get("peer_min_r")
        peer_min_r = int(peer_min_raw) if peer_min_raw not in (None, "") else None
        streak = int(raw.get("method_streak_limit", raw.get("hotspot_streak_limit", 3)))
        legacy_tpl = raw.get("legacy_branch_template")
        legacy_max = raw.get("legacy_branch_max_r")
        mbm_raw = raw.get("method_by_method_files")
        if mbm_raw is None:
            mbm_files = HORIZONTAL_HOTSPOT_FILES
        else:
            mbm_files = frozenset(str(x) for x in mbm_raw)
        return cls(
            enabled=bool(raw.get("enabled", True)),
            max_similarity=float(raw.get("max_similarity", 0.85)),
            hotspot_max_similarity=float(raw.get("hotspot_max_similarity", 0.85)),
            hotspot_streak_limit=streak,
            batch_start_r=int(raw.get("batch_start_r", 2)),
            peer_min_r=peer_min_r,
            branch_template=str(raw.get("branch_template", "A_Stage/1.{r}_r{r}")),
            legacy_branch_template=str(legacy_tpl) if legacy_tpl not in (None, "") else None,
            legacy_branch_max_r=int(legacy_max) if legacy_max not in (None, "") else None,
            method_by_method_files=mbm_files,
        )

    @property
    def streak_limit(self) -> int:
        return self.hotspot_streak_limit


def effective_peer_start_r(cfg: HorizontalDiversityConfig) -> int:
    """peer 快照/git 加载的起始 r（peer_min_r 与 batch_start_r 取较大）。"""
    start = cfg.batch_start_r
    if cfg.peer_min_r is not None:
        start = max(start, cfg.peer_min_r)
    return start


def skeleton_similarity(body_a: str, body_b: str) -> float:
    from skill_validate import _method_skeleton

    return SequenceMatcher(None, _method_skeleton(body_a), _method_skeleton(body_b)).ratio()


def infer_structure_family(body: str) -> str:
    for name, pat in _FAMILY_PATTERNS:
        if pat.search(body):
            return name
    return "other"


def summarize_peer_families(
    peer_sources: list[tuple[str, str]],
    *,
    only_methods: frozenset[str] | None = None,
) -> dict[str, list[tuple[str, str]]]:
    """{method: [(peer_label, family), ...]}，按 peer 顺序，仅含 peer 真实存在的方法。

    用于把横向 peer 的结构族前移到重构 prompt，让重构阶段一次规划好差异。
    """
    from skill_validate import _extract_ko_method_bodies

    per_method: dict[str, list[tuple[str, str]]] = {}
    for label, src in peer_sources:
        bodies = _extract_ko_method_bodies(src)
        for name, (_, body) in bodies.items():
            if only_methods is not None and name not in only_methods:
                continue
            per_method.setdefault(name, []).append((label, infer_structure_family(body)))
    return per_method


def build_refactor_briefing(
    peer_sources: list[tuple[str, str]],
    *,
    cfg: HorizontalDiversityConfig | None = None,
    filename: str = "",
    only_methods: frozenset[str] | None = None,
) -> str:
    """横向简报：默认仅含**本文件存在的**同名方法（避免 dump 全 batch 方法表）。"""
    if not peer_sources:
        return ""
    cfg = cfg or HorizontalDiversityConfig()
    families = summarize_peer_families(peer_sources, only_methods=only_methods)
    if not families:
        return ""

    peer_labels = [label for label, _ in peer_sources]
    lines: list[str] = [
        f"## 横向避让（{len(peer_labels)} peer：{', '.join(peer_labels[:6])}"
        f"{f'…' if len(peer_labels) > 6 else ''}）",
        f"相似度 ≥{cfg.max_similarity:.2f} FAIL（热点 ≥{cfg.hotspot_max_similarity:.2f}）；连续 {cfg.streak_limit} 版同族 FAIL。",
        "",
        "| 方法 | peer 结构族 | 避开 |",
        "|------|-------------|------|",
    ]

    streak = cfg.streak_limit
    for name in sorted(families):
        rows = families[name]
        used = ", ".join(f"{lbl}={fam}" for lbl, fam in rows[-8:])
        if len(rows) > 8:
            used = f"{used}, …共{len(rows)}"
        avoid_set: list[str] = []
        tail = [fam for _, fam in rows[-streak:]]
        if len(tail) >= streak and len(set(tail)) == 1 and tail[0] != "other":
            avoid_set.append(tail[0])
        last_fam = rows[-1][1]
        if last_fam != "other" and last_fam not in avoid_set:
            avoid_set.append(last_fam)
        if filename and is_horizontal_hotspot(filename, name):
            for _, fam in rows:
                if fam != "other" and fam not in avoid_set:
                    avoid_set.append(fam)
        avoid = "、".join(avoid_set) if avoid_set else "须不同骨架"
        hot = " **热点**" if filename and is_horizontal_hotspot(filename, name) else ""
        lim = horizontal_similarity_limit(cfg, filename, name) if filename else cfg.max_similarity
        lines.append(
            f"| `{name}`{hot} | {used} | {avoid}（<{lim:.2f}） |"
        )

    lines.append("")
    lines.append("交付 scan 验骨架；结构族连续同族 FAIL。combo 在 1B-select 已定。")
    return "\n".join(lines)


def build_method_horizontal_avoid_hint(
    method_name: str,
    peer_sources: list[tuple[str, str]],
    *,
    cfg: HorizontalDiversityConfig | None = None,
    filename: str = "",
) -> str:
    """单方法 1B-apply：一行可执行的横向提示（无 sk hash / 无 combo 重复）。"""
    if not peer_sources:
        return ""
    cfg = cfg or HorizontalDiversityConfig()
    families = summarize_peer_families(
        peer_sources, only_methods=frozenset({method_name})
    )
    rows = families.get(method_name, [])
    limit = (
        horizontal_similarity_limit(cfg, filename, method_name)
        if filename
        else cfg.max_similarity
    )
    if not rows:
        hot = " **热点**" if filename and is_horizontal_hotspot(filename, method_name) else ""
        return (
            f"**横向**{hot}：{len(peer_sources)} peer；"
            f"scan 骨架 vs 任一 peer <{limit:.2f}。"
        )

    avoid_set: list[str] = []
    streak = cfg.streak_limit
    tail = [fam for _, fam in rows[-streak:] if fam != "other"]
    if len(tail) >= streak and len(set(tail)) == 1:
        avoid_set.append(tail[0])
    last_fam = rows[-1][1]
    if last_fam != "other" and last_fam not in avoid_set:
        avoid_set.append(last_fam)
    if filename and is_horizontal_hotspot(filename, method_name):
        for _, fam in rows:
            if fam != "other" and fam not in avoid_set:
                avoid_set.append(fam)

    hot = " **热点**" if filename and is_horizontal_hotspot(filename, method_name) else ""
    parts = [
        f"**横向**{hot}：{len(peer_sources)} peer；"
        f"scan 骨架 vs 任一 peer <{limit:.2f}。"
    ]
    if avoid_set:
        parts.append(f"禁结构族：{'、'.join(avoid_set)}。")
    if filename and is_horizontal_hotspot(filename, method_name):
        parts.append("1B-select 须 vs 全部 peer 换 B **且** 换 C。")
    return " ".join(parts)


CORE_PEER_TEMP_DIR_RE = re.compile(r"^Core(\d+)_temp$")


def core_peer_temp_dir_name(r: int) -> str:
    return f"Core{r}_temp"


def infer_peer_r_from_branch(branch: str) -> int | None:
    """从分支名推断 batch r（如 A_Stage/1.17-ai → 17）。"""
    m = re.search(r"(?:^|[./_-])(?:r)?(\d+)(?:[./_-]|$)", branch)
    return int(m.group(1)) if m else None


def load_peers_from_core_temp_dirs(
    core_dir: Path,
    filename: str,
    *,
    before_r: int | None = None,
    start_r: int = 2,
    min_r: int | None = None,
) -> list[tuple[str, str]]:
    """从 Runner/src/Core{r}_temp/ 读取横向 peer 快照（避免频繁 git show / 切分支）。"""
    parent = core_dir.parent
    peers: list[tuple[str, str]] = []
    if not parent.is_dir():
        return peers
    floor = max(start_r, min_r) if min_r is not None else start_r
    for path in sorted(parent.iterdir()):
        if not path.is_dir():
            continue
        m = CORE_PEER_TEMP_DIR_RE.match(path.name)
        if not m:
            continue
        r = int(m.group(1))
        if r < floor:
            continue
        if before_r is not None and r >= before_r:
            continue
        fpath = path / filename
        if fpath.is_file():
            peers.append((f"r{r}", fpath.read_text(encoding="utf-8")))
    peers.sort(key=lambda item: int(item[0][1:]))
    return peers


GIT_SHOW_TIMEOUT_SECS = 30


def git_show_file(
    git_root: Path,
    ref: str,
    rel_path: str,
    *,
    timeout: float = GIT_SHOW_TIMEOUT_SECS,
) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "show", f"{ref}:{rel_path}"],
            cwd=git_root,
            capture_output=True,
            text=True,
            check=True,
            timeout=timeout,
        )
        return proc.stdout
    except subprocess.TimeoutExpired:
        print(
            f"    ⚠ git show 超时（{int(timeout)}s）: {ref}:{rel_path}",
            flush=True,
        )
        return None
    except (subprocess.CalledProcessError, ValueError, OSError):
        return None


def branch_for_r(cfg: HorizontalDiversityConfig, r: int) -> str:
    """按 r 解析 git 分支名；r≤legacy_branch_max_r 时用 legacy_branch_template。"""
    if (
        cfg.legacy_branch_template
        and cfg.legacy_branch_max_r is not None
        and r <= cfg.legacy_branch_max_r
    ):
        return cfg.legacy_branch_template.format(r=r)
    return cfg.branch_template.format(r=r)


def load_peers_from_batch_r(
    git_root: Path,
    core_rel: str,
    *,
    batch_r: int,
    cfg: HorizontalDiversityConfig,
) -> list[tuple[str, str]]:
    peers: list[tuple[str, str]] = []
    for r in range(effective_peer_start_r(cfg), batch_r):
        label = f"r{r}"
        branch = branch_for_r(cfg, r)
        src = git_show_file(git_root, branch, core_rel)
        if src:
            peers.append((label, src))
    return peers


def load_peers_from_branches(
    git_root: Path,
    core_rel: str,
    branches: list[str],
) -> list[tuple[str, str]]:
    peers: list[tuple[str, str]] = []
    for branch in branches:
        src = git_show_file(git_root, branch, core_rel)
        if src:
            peers.append((branch, src))
    return peers


def load_peers_from_snapshot_dir(
    snapshot_dir: Path,
    filename: str,
    *,
    before_r: int | None = None,
    min_r: int | None = None,
) -> list[tuple[str, str]]:
    """快照布局：<dir>/<FileStem>/r{N}.swift 或 <dir>/r{N}_<File>.swift"""
    stem = Path(filename).stem
    peers: list[tuple[str, str]] = []
    per_file = snapshot_dir / stem
    if per_file.is_dir():
        for path in sorted(per_file.glob("r*.swift")):
            m = re.match(r"^r(\d+)$", path.stem)
            if not m:
                continue
            r = int(m.group(1))
            if min_r is not None and r < min_r:
                continue
            if before_r is not None and r >= before_r:
                continue
            peers.append((path.stem, path.read_text(encoding="utf-8")))
        return peers
    for path in sorted(snapshot_dir.glob(f"r*_{filename}")):
        m = re.match(r"^r(\d+)_", path.name)
        if not m:
            continue
        r = int(m.group(1))
        if min_r is not None and r < min_r:
            continue
        if before_r is not None and r >= before_r:
            continue
        peers.append((f"r{r}", path.read_text(encoding="utf-8")))
    return peers


def scan_horizontal_peer_diversity(
    current: str,
    peer_sources: list[tuple[str, str]],
    filename: str,
    *,
    cfg: HorizontalDiversityConfig | None = None,
) -> list:
    """与同 batch 已交付版本比对；peer_sources 为 [(label, source), ...]。"""
    from skill_validate import SkillViolation, _extract_ko_method_bodies, _line_text

    if not peer_sources:
        return []
    cfg = cfg or HorizontalDiversityConfig()
    if not cfg.enabled:
        return []

    violations: list[SkillViolation] = []
    lines = current.splitlines()
    cur_bodies = _extract_ko_method_bodies(current)
    peer_bodies = [
        (label, _extract_ko_method_bodies(src)) for label, src in peer_sources
    ]

    for name, (line, cur_body) in cur_bodies.items():
        limit = horizontal_similarity_limit(cfg, filename, name)
        cur_family = infer_structure_family(cur_body)

        peer_hits: list[tuple[str, float]] = []
        peer_families: list[tuple[str, str]] = []
        for label, bodies in peer_bodies:
            if name not in bodies:
                continue
            _, peer_body = bodies[name]
            sim = skeleton_similarity(cur_body, peer_body)
            peer_hits.append((label, sim))
            peer_families.append((label, infer_structure_family(peer_body)))

        if not peer_hits:
            continue

        if is_horizontal_hotspot(filename, name) and cur_family != "other":
            peer_fam_set = {fam for _, fam in peer_families if fam != "other"}
            if cur_family in peer_fam_set:
                violations.append(
                    SkillViolation(
                        "horizontal_hotspot_family",
                        line,
                        _line_text(lines, line),
                        f"热点方法 {name} 结构族「{cur_family}」与 peer 重复；"
                        f"须换 B/C 结构族（见 horizontal-diversity.md §高风险）",
                    )
                )

        worst_label, worst_sim = max(peer_hits, key=lambda x: x[1])
        if worst_sim >= limit:
            violations.append(
                SkillViolation(
                    "horizontal_method_similar",
                    line,
                    _line_text(lines, line),
                    f"方法 {name} 与已交付版本 {worst_label} 骨架相似度 {worst_sim:.2f} "
                    f"≥ {limit:.2f}；须换结构族（见 skill/horizontal-diversity.md）",
                )
            )

        if cfg.streak_limit >= 2:
            tail = peer_families[-cfg.streak_limit :]
            if len(tail) >= cfg.streak_limit:
                families = [f for _, f in tail]
                if len(set(families)) == 1 and cur_family == families[0] and cur_family != "other":
                    streak_labels = ", ".join(lbl for lbl, _ in tail)
                    violations.append(
                        SkillViolation(
                            "horizontal_method_streak",
                            line,
                            _line_text(lines, line),
                            f"方法 {name} 连续 {cfg.streak_limit} 版 "
                            f"（{streak_labels}）均为结构族「{cur_family}」，当前仍同族；"
                            f"须改用不同编排（见 skill/horizontal-diversity.md）",
                        )
                    )

    return violations
