#!/usr/bin/env python3
"""SKILL.md 合规静态检查（ai-refactor 阶段 1.1 审查门禁的脚本判据，对照 Core_temp 快照基线）。"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from horizontal_diversity import HorizontalDiversityConfig


@dataclass(frozen=True)
class SkillViolation:
    rule: str
    line: int
    excerpt: str
    message: str


# KoAst：重构阶段须写进代码，不能指望事后 autofix 才补
CLOSURE_SELF_KOAST_RULE = (
    "**闭包内**（`append {}` / IIFE / `.map {}` / `forEach {}` / `DispatchQueue` / "
    "字典值 `\"key\": {}` / 闭包数组 `[ { }, … ]` / `defer {}` 等）凡调用 `ko_*`、`ko_get`、`ko_set` **必须** "
    "`self.ko_*()` / `self.ko_get()` / `self.ko_set()`；**方法体顶层直接调用不需要 self**"
)

SWIFT_COMPILE_RULES = (
    "**Swift 编译必守**："
    "(1) D1/D2 逃逸容器（`[(() -> Void)]`、路由字典）**禁直接写 `inout` 形参** → `var xxxDraft` 末回写；"
    "(2) `guard … else` **须** `return`/`throw`（禁空 fallthrough）；"
    "(3) 单 tuple 参数类型 `((A,B,C)) -> T`，非 `(A,B,C) -> T`；"
    "(4) 语句后 IIFE 写 `({ … })()`，禁裸 `{ … }()`（会变成 trailing closure）；"
    "(5) **禁 extension/class 外** `func`/`var`（D10 须在方法体内 inline）；"
    "(6) **`String.withUTF8` 是 mutating**：禁 `let s.withUTF8`、禁字面量 `\"x\".withUTF8`、"
    "禁 `var s; s = s.withUTF8 { … return s }`（exclusive access）。"
    "同时禁止仅扫描后丢弃结果的 `withUTF8`/指针 probe；"
    "(7) **局部绑定禁 `@escaping`**：`let work: () -> Void = { … }`，勿写 `let work: @escaping () -> Void`；"
    "高阶局部闭包勿写 `(() -> Void) -> () -> Void` 再捕获 prior（改合成一步或方法参数 `@escaping`）；"
    "(8) **禁自赋值** `x = x`；`#selector` 目标须 `@objc`，否则直接调方法；"
    "(9) G1 `handler` 分发须置退出标志或循环末兜底；"
    "(10) **禁无副作用计算岛**：禁 `_ = expr`、常量 opaque predicate、`Int.min` 门闩、"
    "`MemoryLayout` 混淆、Mix/Acc/Li 模板；新增计算必须连接业务可观察数据流。"
)


_KO_FUNC = re.compile(r"\bfunc\s+(ko_\w+)\s*\(")
_KO_SET_KEY = re.compile(r"\bko_set(?:Host)?\s*\(\s*(?:[^,]+,\s*)?\"([^\"]+)\"")
_STRING_LITERAL = re.compile(r"\"(?:\\.|[^\"\\])*\"")
_TYPE_DECL = re.compile(
    r"^\s*(?:@\w+\s+)*(?:public\s+|private\s+|internal\s+|fileprivate\s+|open\s+|final\s+)*"
    r"(class|struct|enum)\s+(\w+)",
    re.MULTILINE,
)
_LOCAL_ENUM = re.compile(r"^\s+enum\s+\w+", re.MULTILINE)
_NESTED_FUNC = re.compile(r"^\s+func\s+(?!ko_)\w+\s*\(", re.MULTILINE)
_GUARD_CONST = re.compile(r"\bguard\s+(true|false)\b")
_DISCARD_BINDING = re.compile(r"(?<![\w])(?:let\s+)?_\s*=")
_TYPEALIAS = re.compile(
    r"^\s*(?:@\w+\s+)*(?:public\s+|private\s+|internal\s+|fileprivate\s+|open\s+)*typealias\s+\w+",
    re.MULTILINE,
)
_DEAD_COMPUTATION_MARKER = re.compile(
    r"\br\d+(?:Mix|Acc|Li)\d+\b|\b__(?:g|m|a|q|tail)\d+\b",
)
_MEMORY_LAYOUT = re.compile(r"\bMemoryLayout\s*<")
_INT_MIN_PREDICATE = re.compile(
    r"\bif\s+[^{\n]*(?:==|!=)\s*Int\.min\b|0x9E37_79B9\b",
)
_KVC = re.compile(r"\b(?:value\(forKey:|setValue\s*\([^,]+,\s*forKey:)\b")
_NS_SELECTOR = re.compile(r"\bNSSelectorFromString\s*\(")
_S_LOOP = re.compile(
    r"\b(?:var|let)\s+(phase|step|lane|route|stage)\b[^;{]*\bwhile\b",
    re.DOTALL | re.IGNORECASE,
)
_S_LOOP_ALT = re.compile(
    r"\bwhile\b[^{]*\{[^}]*\b(?:phase|step|lane|route|stage)\b",
    re.DOTALL | re.IGNORECASE,
)
_FALLTHROUGH = re.compile(r"\bfallthrough\b")
_FLAG_WHILE_LOOP = re.compile(
    r"while\s+(?:!(?P<neg_flag>\w+)|(?P<eq_flag>\w+)\s*==\s*false)\s*\{"
)
_LOCAL_BINDING_RE = re.compile(
    r"(?:\blet|\bvar|\bguard\s+let|\bif\s+let)\s+([a-zA-Z_][a-zA-Z0-9_]*)"
)
_SKIP_LOCAL_BINDING_NAMES = frozenset({"self", "true", "false", "nil"})
_BASELINE_NEAR_COPY_SIM = 0.92
_LOCAL_VAR_RENAME_SIM = 0.80


def git_baseline_source(git_root: Path, file_path: Path) -> str | None:
    rel = file_path.relative_to(git_root).as_posix()
    try:
        proc = subprocess.run(
            ["git", "show", f"HEAD:{rel}"],
            cwd=git_root,
            capture_output=True,
            text=True,
            check=True,
        )
        return proc.stdout
    except (subprocess.CalledProcessError, ValueError):
        return None


def _strip_comments(source: str) -> str:
    out: list[str] = []
    i = 0
    n = len(source)
    while i < n:
        if source.startswith("//", i):
            while i < n and source[i] != "\n":
                i += 1
            continue
        if source.startswith("/*", i):
            end = source.find("*/", i + 2)
            i = n if end < 0 else end + 2
            continue
        out.append(source[i])
        i += 1
    return "".join(out)


def _ko_method_names(source: str) -> set[str]:
    return set(_KO_FUNC.findall(source))


def _ko_set_keys(source: str) -> set[str]:
    return set(_KO_SET_KEY.findall(source))


def _string_literals(source: str) -> set[str]:
    cleaned = _strip_comments(source)
    return set(_STRING_LITERAL.findall(cleaned))


def _line_of(source: str, pos: int) -> int:
    return source[:pos].count("\n") + 1


def _line_text(lines: list[str], line: int) -> str:
    if 0 < line <= len(lines):
        return lines[line - 1].strip()
    return ""


_KO_FUNC_BODY = re.compile(r"\bfunc\s+(ko_\w+)\s*\([^)]*\)\s*(?:->[^{]+)?\{", re.MULTILINE)
_THIN_SPLIT_NAME = re.compile(
    r"\bko_(?:part|step|helper|chunk|block|section|segment|slice)\d*\b",
    re.IGNORECASE,
)
_KO_INVOKE = re.compile(r"\b(?:self\.)?(ko_\w+)\s*\(")


def _find_matching_brace(source: str, open_idx: int) -> int:
    depth = 0
    i = open_idx
    n = len(source)
    in_string = False
    escape = False
    while i < n:
        ch = source[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            i += 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _extract_ko_method_bodies(source: str) -> dict[str, tuple[int, str]]:
    """{ko_name: (start_line, body_without_outer_braces)}"""
    cleaned = _strip_comments(source)
    out: dict[str, tuple[int, str]] = {}
    for m in _KO_FUNC_BODY.finditer(cleaned):
        name = m.group(1)
        brace = cleaned.find("{", m.end() - 1)
        if brace < 0:
            continue
        close = _find_matching_brace(cleaned, brace)
        if close < 0:
            continue
        body = cleaned[brace + 1 : close]
        line = _line_of(source, m.start())
        out[name] = (line, body)
    return out


def _effective_body_lines(body: str) -> list[str]:
    lines: list[str] = []
    for raw in body.splitlines():
        s = raw.strip()
        if not s or s in ("{", "}"):
            continue
        lines.append(s)
    return lines


def _is_guard_self_line(line: str) -> bool:
    return bool(re.match(r"guard\s+let\s+self\s*=", line))


def _is_thin_ko_forward(body: str) -> bool:
    """子方法体仅 1–3 行有效逻辑且全是 ko_* 调用/return。"""
    lines = _effective_body_lines(body)
    substantive = [ln for ln in lines if not _is_guard_self_line(ln)]
    if not substantive or len(substantive) > 3:
        return False
    for ln in substantive:
        if ln == "return":
            continue
        if not _KO_INVOKE.search(ln):
            return False
    return True


def _method_span_lines(source: str, start_line: int, bodies: dict[str, tuple[int, str]]) -> int:
    """从 func 行到下一 ko_ func 或文件末尾的近似行数。"""
    lines = source.splitlines()
    if start_line < 1 or start_line > len(lines):
        return 0
    next_starts = sorted(line for line, _ in bodies.values() if line > start_line)
    end = (next_starts[0] - 1) if next_starts else len(lines)
    return max(0, end - start_line + 1)


def scan_method_splits(
    current: str,
    baseline: str | None,
    filename: str,
) -> list[SkillViolation]:
    """method-planning.md §2：禁止按行切块与薄壳子方法。"""
    violations: list[SkillViolation] = []
    cur_bodies = _extract_ko_method_bodies(current)
    base_bodies = _extract_ko_method_bodies(baseline) if baseline else {}
    base_names = set(base_bodies)
    cur_names = set(cur_bodies)
    new_names = cur_names - base_names
    lines = current.splitlines()

    for name in sorted(new_names):
        start_line, body = cur_bodies[name]
        if _THIN_SPLIT_NAME.search(name):
            violations.append(
                SkillViolation(
                    "thin_split_name",
                    start_line,
                    _line_text(lines, start_line),
                    "禁止按行号切块命名（Part/Step/Helper 等）；须用语义名（动词+业务对象，见 method-planning §2.1）",
                )
            )
        if _is_thin_ko_forward(body):
            violations.append(
                SkillViolation(
                    "thin_ko_wrapper",
                    start_line,
                    _line_text(lines, start_line),
                    "新增子方法不得为薄壳转发（仅 1–3 行 ko_* 调用）；合并回父方法或赋予 ≥8 行业务体",
                )
            )

    if baseline is None:
        return violations

    for name in sorted(base_names & cur_names):
        start_line, body = cur_bodies[name]
        if not _is_thin_ko_forward(body):
            continue
        base_span = _method_span_lines(baseline, base_bodies[name][0], base_bodies)
        if base_span < 15:
            continue
        if not new_names:
            continue
        violations.append(
            SkillViolation(
                "parent_thin_after_split",
                start_line,
                _line_text(lines, start_line),
                f"原 ≥15 行方法 {name} 拆分后沦为薄壳转发；父方法应保留编排（P33/P50）而非仅调子方法",
            )
        )

    if new_names:
        shallow = 0
        for name in new_names:
            _, body = cur_bodies[name]
            if _is_thin_ko_forward(body):
                continue
            substantive = [
                ln
                for ln in _effective_body_lines(body)
                if not _is_guard_self_line(ln)
            ]
            if len(substantive) < 6 and not _has_real_branch(body):
                shallow += 1
        if len(new_names) >= 3 and shallow >= 2:
            violations.append(
                SkillViolation(
                    "split_inflation",
                    1,
                    filename,
                    f"新增 {len(new_names)} 个子方法中 {shallow} 个体过短（<6 行且无分支）；"
                    "合并为任务表/闭包表或赋予完整语义体（无单文件新增数量上限，禁止按行切块式大量拆分）",
                )
            )

    return violations


def _has_real_branch(body: str) -> bool:
    cleaned = body
    return bool(
        re.search(r"\b(?:switch|for|while|repeat)\b", cleaned)
        or len(re.findall(r"\bguard\b", cleaned)) >= 2
        or len(re.findall(r"\belse\b", cleaned)) >= 2
    )


def _literal_contents(source: str) -> list[str]:
    """从源码提取字符串字面量并做最小转义解码。"""
    out: list[str] = []
    for lit in _string_literals(_strip_comments(source)):
        if len(lit) < 2:
            continue
        body = lit[1:-1]
        body = (
            body.replace(r"\\", "\\")
            .replace(r"\"", '"')
            .replace(r"\n", "\n")
            .replace(r"\t", "\t")
        )
        out.append(body)
    return out


def _file_string_corpus(source: str) -> str:
    return "".join(_literal_contents(source))


def scan_string_semantics(
    current: str,
    baseline: str,
    filename: str,
    *,
    min_token_len: int = 10,
) -> list[SkillViolation]:
    """不要求源码字面量逐字保留；长静态段须仍出现在当前文件字面量语料中（可拆分/join）。"""
    violations: list[SkillViolation] = []
    base_contents = _literal_contents(baseline)
    corpus = _file_string_corpus(current)
    if not base_contents:
        return violations

    missing: list[str] = []
    seen: set[str] = set()
    for content in base_contents:
        if len(content) < min_token_len:
            continue
        if content in seen:
            continue
        seen.add(content)
        if content in corpus:
            continue
        missing.append(content)

    if missing:
        preview = ", ".join(
            s[:36] + ("…" if len(s) > 36 else "") for s in missing[:5]
        )
        violations.append(
            SkillViolation(
                "string_content_missing",
                1,
                filename,
                f"基线中 ≥{min_token_len} 字符的静态字符串段在当前源码中找不到（可拆分写法，"
                f"但运行时拼接结果须与基线一致）；疑似缺失 {len(missing)} 段，例如: {preview}",
            )
        )
    return violations


def _normalize_guard_if_src(text: str) -> str:
    """源码级 guard↔if 归一化。

    ``guard COND else { return[/nil] }  REST`` → ``if COND { REST }``
    链式 guard 会嵌套为 if。处理方法体（已去外层花括号）。
    """
    iterations = 0
    while iterations < 20:
        m = re.search(r"guard\s+(.*?)else\s*\{", text, re.DOTALL)
        if not m:
            break
        brace_start = m.end() - 1
        close = _find_matching_brace(text, brace_start)
        if close < 0:
            break
        else_body = text[brace_start + 1 : close].strip()
        if else_body not in ("return", "return nil", ""):
            break
        condition = m.group(1).strip()
        rest = text[close + 1 :].strip()
        before = text[: m.start()]
        text = f"{before}if {condition} {{\n{rest}\n}}"
        iterations += 1
    return text


def _inline_trivial_aliases(text: str) -> str:
    """源码级：把 ``let/var x = EXPR`` 后仅用一次的简单别名内联回去。"""
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        m = re.match(r"(?:let|var)\s+([a-zA-Z_]\w*)\s*=\s*(.+)$", stripped)
        if m:
            vname, expr = m.group(1), m.group(2).rstrip()
            if not re.search(r"[{(\[]$", expr) and "{" not in expr:
                rest = "\n".join(lines[i + 1 :])
                count = len(re.findall(r"\b" + re.escape(vname) + r"\b", rest))
                if count == 1:
                    for j in range(i + 1, len(lines)):
                        old = lines[j]
                        new = re.sub(r"\b" + re.escape(vname) + r"\b", expr, old, count=1)
                        if new != old:
                            lines[j] = new
                            break
                    lines.pop(i)
                    continue
        i += 1
    return "\n".join(lines)


def _normalize_switch_to_if_src(text: str) -> str:
    """源码级 switch→if-chain 归一化。

    ``switch EXPR { case P1: B1  case P2: B2  default: Bd }``
    → ``if EXPR == P1 { B1 } if EXPR == P2 { B2 } Bd``

    让 switch→if-chain 的"假重构"骨架与 baseline 相同。
    仅处理简单 case（单值匹配），复杂模式匹配不动。
    """
    iterations = 0
    while iterations < 10:
        m = re.search(r"\bswitch\s+(.+?)\s*\{", text)
        if not m:
            break
        expr = m.group(1).strip()
        brace_start = text.index("{", m.start())
        brace_end = _find_matching_brace(text, brace_start)
        if brace_end < 0:
            break
        switch_body = text[brace_start + 1 : brace_end]

        case_re = re.compile(r"\bcase\s+(.+?)\s*:", re.DOTALL)
        default_re = re.compile(r"\bdefault\s*:")
        all_markers = list(case_re.finditer(switch_body)) + list(
            default_re.finditer(switch_body)
        )
        all_markers.sort(key=lambda x: x.start())

        if not all_markers:
            break

        branches: list[str] = []
        default_body = ""
        for idx, marker in enumerate(all_markers):
            body_start = marker.end()
            body_end = (
                all_markers[idx + 1].start()
                if idx + 1 < len(all_markers)
                else len(switch_body)
            )
            body_text = switch_body[body_start:body_end].strip()
            body_text = body_text.rstrip()
            if body_text == "break":
                body_text = ""

            is_default = bool(default_re.match(marker.group()))
            if is_default:
                default_body = body_text
            else:
                pattern = marker.group(1).strip()
                if pattern.startswith("let ") or "where " in pattern or "(" in pattern:
                    break
                branches.append(f"if {expr} == {pattern} {{\n{body_text}\n}}")
        else:
            replacement = "\n".join(branches)
            if default_body:
                replacement += f"\n{default_body}"
            before = text[: m.start()]
            after = text[brace_end + 1 :]
            text = before + replacement + after
            iterations += 1
            continue
        break
    return text


def _normalize_comma_if_let(text: str) -> str:
    """Expand comma-chained `if let a = x, let b = y { BODY }` → nested `if let a = x { if let b = y { BODY } }`.

    This catches guard→nested-if-let convergence (baseline: guard let a, let b else {return} use()
    → if let a, let b { use() } → runs do nested if let a { if let b { use() } }).
    """
    iterations = 0
    while iterations < 30:
        m = re.search(r"\bif\s+(let\s+\w+\s*=\s*[^,{]+),\s*((?:let|var)\s+.+?)\s*\{", text, re.DOTALL)
        if not m:
            break
        first_binding = m.group(1).strip()
        rest_bindings = m.group(2).strip()
        brace_start = text.rindex("{", m.start(), m.end())
        brace_end = _find_matching_brace(text, brace_start)
        if brace_end < 0:
            break
        body = text[brace_start + 1 : brace_end]
        before = text[: m.start()]
        after = text[brace_end + 1 :]
        text = f"{before}if {first_binding} {{\nif {rest_bindings} {{\n{body}\n}}\n}}{after}"
        iterations += 1
    return text


def _strip_trailing_returns(text: str) -> str:
    """Strip `return` at the end of if-blocks to normalize early-return style."""
    text = re.sub(r"\breturn\s*\n\s*\}", "}", text)
    return text


def _local_binding_names(body: str) -> set[str]:
    """方法体内 let/var/guard let/if let 绑定名（不含 self）。"""
    cleaned = _strip_comments(body)
    return {
        m.group(1)
        for m in _LOCAL_BINDING_RE.finditer(cleaned)
        if m.group(1) not in _SKIP_LOCAL_BINDING_NAMES
    }


def _method_skeleton(body: str) -> str:
    """归一化方法体用于与 baseline 比对。

    步骤：guard↔if 归一化 → switch→if 归一化 → comma-if-let 展开
    → 去尾部 return → trivial 别名内联 → 标识符归一 → 去空白。
    """
    text = _normalize_guard_if_src(body)
    text = _normalize_switch_to_if_src(text)
    text = _normalize_comma_if_let(text)
    text = _strip_trailing_returns(text)
    text = _inline_trivial_aliases(text)
    text = re.sub(r"\b[a-z][a-zA-Z0-9_]*\b", "id", text)
    text = re.sub(r"\s+", "", text)
    return text


def scan_baseline_method_diversity(
    current: str,
    baseline: str,
    filename: str,
    *,
    max_unchanged_ratio: float = 0.0,
) -> list[SkillViolation]:
    """每个仍保留的 baseline ko_ 方法必须与 baseline 方法体骨架不同。"""
    violations: list[SkillViolation] = []
    cur_bodies = _extract_ko_method_bodies(current)
    base_bodies = _extract_ko_method_bodies(baseline)
    lines = current.splitlines()
    common = sorted(set(base_bodies) & set(cur_bodies))
    if not common:
        return violations

    unchanged: list[str] = []
    for name in common:
        _, cur_body = cur_bodies[name]
        _, base_body = base_bodies[name]
        if _method_skeleton(cur_body) == _method_skeleton(base_body):
            unchanged.append(name)
            base_eff_lines = len(_effective_body_lines(base_body))
            if base_eff_lines <= 3:
                # ≤3 行极短方法变换空间有限，不单独报 baseline_method_copy，
                # 但仍计入 unchanged_method_ratio（鼓励合并/吸收消除）
                continue
            line, _ = cur_bodies[name]
            violations.append(
                SkillViolation(
                    "baseline_method_copy",
                    line,
                    _line_text(lines, line),
                    f"方法 {name} 与 baseline 骨架相同（禁止原样抄录）；须体内实质变换 CFG/调用图/数据流",
                )
            )
            continue

        base_eff_lines = len(_effective_body_lines(base_body))
        if base_eff_lines >= 4:
            skel_sim = SequenceMatcher(
                None, _method_skeleton(cur_body), _method_skeleton(base_body)
            ).ratio()
            from horizontal_diversity import BASELINE_SHALLOW_FILE_THRESHOLD

            shallow_thr = BASELINE_SHALLOW_FILE_THRESHOLD.get(filename)
            if shallow_thr is not None and skel_sim >= shallow_thr:
                unchanged.append(name)
                line, _ = cur_bodies[name]
                violations.append(
                    SkillViolation(
                        "baseline_method_shallow",
                        line,
                        _line_text(lines, line),
                        f"方法 {name} 与 baseline 骨架过近（{skel_sim:.0%}≥{shallow_thr:.0%}）；"
                        f"须实质变换 CFG/调用图（{filename} 浅改热点）",
                    )
                )
                continue
            if skel_sim >= _BASELINE_NEAR_COPY_SIM:
                unchanged.append(name)
                line, _ = cur_bodies[name]
                violations.append(
                    SkillViolation(
                        "baseline_method_near_copy",
                        line,
                        _line_text(lines, line),
                        f"方法 {name} 与 baseline 骨架过像（{skel_sim:.0%}≥{_BASELINE_NEAR_COPY_SIM:.0%}）；"
                        "禁止仅 guard↔if/换行/提取中间变量等假重构",
                    )
                )

    if unchanged and max_unchanged_ratio >= 0:
        ratio = len(unchanged) / len(common)
        if ratio > max_unchanged_ratio:
            preview = ", ".join(unchanged[:6])
            if len(unchanged) > 6:
                preview += f" …（共 {len(unchanged)} 个）"
            violations.append(
                SkillViolation(
                    "unchanged_method_ratio",
                    1,
                    filename,
                    f"未改方法占比 {ratio:.0%}（{len(unchanged)}/{len(common)}），"
                    f"上限 {max_unchanged_ratio:.0%}；须回改: {preview}",
                )
            )
    return violations


def scan_local_var_rename(
    current: str,
    baseline: str,
    filename: str,
    *,
    min_skeleton_sim: float = _LOCAL_VAR_RENAME_SIM,
) -> list[SkillViolation]:
    """禁止在保留方法体内把 baseline 已有局部变量改名（如 uuid→traceId）。"""
    violations: list[SkillViolation] = []
    cur_bodies = _extract_ko_method_bodies(current)
    base_bodies = _extract_ko_method_bodies(baseline)
    lines = current.splitlines()

    for name in sorted(set(base_bodies) & set(cur_bodies)):
        _, cur_body = cur_bodies[name]
        _, base_body = base_bodies[name]
        base_vars = _local_binding_names(base_body)
        if not base_vars:
            continue
        cur_vars = _local_binding_names(cur_body)
        missing = base_vars - cur_vars
        if not missing:
            continue
        added = cur_vars - base_vars
        if not added:
            continue
        skel_sim = SequenceMatcher(
            None, _method_skeleton(cur_body), _method_skeleton(base_body)
        ).ratio()
        if skel_sim < min_skeleton_sim:
            continue
        preview = ", ".join(sorted(missing)[:6])
        line, _ = cur_bodies[name]
        violations.append(
            SkillViolation(
                "local_var_rename",
                line,
                _line_text(lines, line),
                f"方法 {name} 禁止改动已有局部变量名（baseline 绑定 {preview} 已更名）；"
                f"须保留原名或做结构性重构（骨架相似度 {skel_sim:.0%}）",
            )
        )
    return violations


def build_refactor_script_contract_lite(
    *,
    horizontal_max_sim: float = 0.85,
) -> str:
    """1A 文件级结构：最小阈值。"""
    return "\n".join(
        [
            "## 脚本阈值（1A 仅改边界，体留给 1B）",
            f"- 骨架 vs base ≥{_BASELINE_NEAR_COPY_SIM:.0%} FAIL；vs peer ≥{horizontal_max_sim:.2f} FAIL",
            f"- {CLOSURE_SELF_KOAST_RULE}",
            f"- {SWIFT_COMPILE_RULES}",
            "- 1B prompt 内联 peer 摘要 + combo 避让；1A **禁止**深改方法体",
        ]
    )


def build_refactor_script_contract_compact(
    baseline: str,
    *,
    filename: str = "",
    horizontal_max_sim: float = 0.85,
) -> str:
    """整文件重构：阈值摘要 + 统计，不 dump 全表方法清单。"""
    bodies = _extract_ko_method_bodies(baseline)
    if not bodies:
        return ""
    total = len(bodies)
    short = sum(
        1 for _, body in bodies.values() if len(_effective_body_lines(body)) <= 3
    )
    long_n = total - short
    file_prefix = ko_file_method_prefix(filename) if filename else "ko_"
    return "\n".join(
        [
            "## 脚本阈值（对照源码 + baseline，勿依赖长表）",
            f"- vs base 骨架 ≥{_BASELINE_NEAR_COPY_SIM:.0%} FAIL；vs peer ≥{horizontal_max_sim:.2f} FAIL",
            f"- 禁改 binding 名换皮；体首行 `// combo:`；≥4 维非 0、≥2 HIGH",
            f"- 新增 `ko_*` 须 **`{file_prefix}*`**（全局唯一，例 `{file_prefix}AssembleHeaders`）",
            f"- 本文件 **{total}** 个 `ko_`（{long_n} 个≥4行须实质改写；{short} 个≤3行优先 A9 吸收/合并）",
            f"- {CLOSURE_SELF_KOAST_RULE}（脚本 `closure_missing_self`）",
            f"- {SWIFT_COMPILE_RULES}（脚本 `guard_fallthrough` / `inout_escaping_capture`）",
            "- 同构禁：guard↔if、switch↔if-chain、仅改名/换行",
        ]
    )


def build_refactor_script_contract(
    baseline: str,
    *,
    filename: str = "",
    horizontal_max_sim: float = 0.85,
    lite: bool = False,
    compact: bool = True,
) -> str:
    """重构阶段注入：脚本门禁阈值（默认 compact，不 dump 全表）。"""
    if lite:
        return build_refactor_script_contract_lite(horizontal_max_sim=horizontal_max_sim)
    if compact:
        return build_refactor_script_contract_compact(
            baseline,
            filename=filename,
            horizontal_max_sim=horizontal_max_sim,
        )
    bodies = _extract_ko_method_bodies(baseline)
    if not bodies:
        return ""

    lines: list[str] = []
    lines.append("## ⛔ 脚本门禁合约（动手前必读 · 审查只核验不重做）")
    lines.append("")
    lines.append(
        "下列规则由 `skill_validate` **在你保存文件后**原样执行。"
        "**必须先规划、再编码**——禁止先写一版再指望审查三轮补漏。"
    )
    lines.append("")
    lines.append("| 规则 ID | 触发条件 | 阈值 |")
    lines.append("|---------|----------|------|")
    lines.append(
        f"| `baseline_method_copy` | 与 base 归一化骨架**完全相同**（≥4 行） | 0 容忍 |"
    )
    lines.append(
        f"| `baseline_method_near_copy` | 与 base 骨架相似度 | **≥ {_BASELINE_NEAR_COPY_SIM:.0%} FAIL** |"
    )
    lines.append(
        f"| `local_var_rename` | 改了 base 已有 `let`/`var`/`guard let`/`if let` 绑定名"
        f"且骨架仍像 | **≥ {_LOCAL_VAR_RENAME_SIM:.0%} FAIL** |"
    )
    lines.append("| `unchanged_method_ratio` | 仍保留但未实质改动的 baseline 方法占比 | **> 0% FAIL** |")
    lines.append(
        f"| `horizontal_method_similar` | 与**任一已交付 peer** 同名方法骨架相似度"
        f" | **≥ {horizontal_max_sim:.2f} FAIL** |"
    )
    lines.append("| `horizontal_method_streak` | 连续 3 peer 同结构族且本版仍同族 | FAIL |")
    lines.append(
        "| `closure_missing_self` | 闭包体内裸调 `ko_*` / `ko_get` / `ko_set`（无 `self.`） | 0 容忍 |"
    )
    lines.append("")
    lines.append(
        "骨架归一化（规划时须按此 mentally 自检）：guard↔if、switch↔if-chain、"
        "trivial 别名内联、**全部标识符→同一占位**、去空白。"
        "仅 guard↔if / 换行 / 提取中间变量 / **仅改变量名** → 归一化后仍 ≥92% → 必 FAIL。"
    )
    lines.append("")
    lines.append("### base 方法清单（保留则须满足左列约束）")
    lines.append("")
    lines.append("| 方法 | 有效行 | base 局部绑定名（**禁止仅更名**） | 规划约束 |")
    lines.append("|------|--------|----------------------------------|----------|")

    short_count = 0
    for name in sorted(bodies):
        _, body = bodies[name]
        eff = _effective_body_lines(body)
        n = len(eff)
        bindings = sorted(_local_binding_names(body))
        bind_preview = ", ".join(f"`{b}`" for b in bindings[:8])
        if len(bindings) > 8:
            bind_preview += f" …+{len(bindings) - 8}"
        if not bind_preview:
            bind_preview = "—"
        if n <= 3:
            short_count += 1
            constraint = "≤3行：优先删/合/吸收/重分配，勿原样留"
        else:
            constraint = (
                f"≥4行：骨架须与 base **< {_BASELINE_NEAR_COPY_SIM:.0%}**；"
                "须改 CFG/调用图/数据流，禁 guard↔if 换皮"
            )
        lines.append(f"| `{name}` | {n} | {bind_preview} | {constraint} |")

    if short_count:
        lines.append("")
        lines.append(
            f"另有 **{short_count}** 个 ≤3 行方法：须文件级批量重组，禁止逐个 while/sentinel 包装。"
        )
    lines.append("")
    lines.append("### 动手前（脑中规划即可，勿写入 stdout）")
    lines.append("")
    lines.append("```")
    lines.append("□ 已读横向简报（若有）并为 peer 同名方法选定不同 combo/(B,D)")
    lines.append("□ 确认变换方案不是 guard↔if / 换 binding 名 / 换行")
    lines.append("```")
    return "\n".join(lines)


def ko_file_method_prefix(filename: str) -> str:
    """新增 ko_* 全局唯一前缀：ko_{FileStem}…，如 KoBusiness.swift → ko_KoBusiness。"""
    from pathlib import Path

    return f"ko_{Path(filename).stem}"


def scan_new_ko_method_prefix(
    current: str,
    baseline: str,
    filename: str,
) -> list[SkillViolation]:
    """新增 ko_* 须 ko_{文件名去.swift} 前缀。"""
    prefix = ko_file_method_prefix(filename)
    cur_bodies = _extract_ko_method_bodies(current)
    base_bodies = _extract_ko_method_bodies(baseline)
    lines = current.splitlines()
    violations: list[SkillViolation] = []
    for name in sorted(set(cur_bodies) - set(base_bodies)):
        if name.startswith(prefix):
            continue
        line, _ = cur_bodies[name]
        violations.append(
            SkillViolation(
                "new_ko_method_prefix",
                line,
                _line_text(lines, line),
                f"新增方法须 `{prefix}*`（全局唯一），当前 `{name}`",
            )
        )
    return violations


def scan_preservation(
    current: str,
    baseline: str,
    filename: str,
) -> list[SkillViolation]:
    """对照 git HEAD：ko_set 键、关键静态字符串语料、类型声明。"""
    violations: list[SkillViolation] = []

    base_keys = _ko_set_keys(baseline)
    cur_keys = _ko_set_keys(current)
    missing_keys = sorted(base_keys - cur_keys)
    if missing_keys:
        violations.append(
            SkillViolation(
                "ko_set_key_removed",
                1,
                filename,
                f"禁止删除/修改 ko_set 键；缺失: {', '.join(missing_keys[:8])}"
                + (" …" if len(missing_keys) > 8 else ""),
            )
        )

    violations.extend(scan_string_semantics(current, baseline, filename))
    violations.extend(
        scan_baseline_method_diversity(current, baseline, filename, max_unchanged_ratio=0.0)
    )
    violations.extend(scan_local_var_rename(current, baseline, filename))
    violations.extend(scan_new_ko_method_prefix(current, baseline, filename))

    base_types = {name for _, name in _TYPE_DECL.findall(baseline)}
    cur_types = {name for _, name in _TYPE_DECL.findall(current)}
    added_types = sorted(cur_types - base_types)
    if added_types:
        violations.append(
            SkillViolation(
                "new_type_decl",
                1,
                filename,
                f"禁止新增 class/struct/enum: {', '.join(added_types)}",
            )
        )

    return violations


_FILE_SCOPE_SKIP_PREFIXES = (
    "import ",
    "//",
    "#",
    "public ",
    "private ",
    "internal ",
    "open ",
    "@available",
    "@objc",
)


def scan_file_scope_declarations(
    source: str, filename: str = ""
) -> list[SkillViolation]:
    """禁止 extension/class 外的 func/var（旧 D10 类外辅助）。"""
    violations: list[SkillViolation] = []
    lines = source.splitlines()
    pending_attr = False
    for i, raw in enumerate(lines, 1):
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("//"):
            pending_attr = False
            continue
        if raw[:1] in " \t":
            pending_attr = False
            continue
        stripped = line.strip()
        if stripped.startswith("@"):
            pending_attr = True
            continue
        if any(stripped.startswith(p) for p in _FILE_SCOPE_SKIP_PREFIXES):
            pending_attr = False
            continue
        if re.match(r"^(?:class|struct|enum|extension)\b", stripped):
            pending_attr = False
            continue
        if re.match(r"^func\s+\w+", stripped) or re.match(
            r"^(?:fileprivate|private|internal|public)\s+(?:func|var)\s+\w+", stripped
        ):
            violations.append(
                SkillViolation(
                    "file_scope_declaration",
                    i,
                    _line_text(lines, i),
                    "禁止 extension/class 外声明 func/var（D10 槽位须在方法体内）",
                )
            )
        pending_attr = False
    return violations


def scan_g1_flag_loop_handler_exit(
    source: str,
    filename: str = "",
) -> list[SkillViolation]:
    """G1: handler dispatch inside flag while-loop must set exit flag or use post-handler safety net."""
    violations: list[SkillViolation] = []
    lines = source.splitlines()
    cleaned = _strip_comments(source)

    for m in _FLAG_WHILE_LOOP.finditer(cleaned):
        flag = m.group("neg_flag") or m.group("eq_flag")
        brace_open = m.end() - 1
        brace_close = _find_matching_brace(cleaned, brace_open)
        if brace_close < 0:
            continue
        block = cleaned[brace_open + 1 : brace_close]
        if not re.search(r"\bhandler\s*=", block):
            continue
        if re.search(
            rf"if\s+(?:!{re.escape(flag)}|{re.escape(flag)}\s*==\s*false)\s*\{{[^}}]*\b{re.escape(flag)}\s*=\s*true",
            block,
            re.DOTALL,
        ):
            continue
        for hm in re.finditer(r"\bhandler\s*=\s*\{", block):
            h_open = hm.end() - 1
            h_close = _find_matching_brace(block, h_open)
            if h_close < 0:
                continue
            h_body = block[h_open + 1 : h_close]
            if re.search(rf"\b{re.escape(flag)}\s*=\s*true", h_body):
                continue
            abs_pos = brace_open + 1 + hm.start()
            line = _line_of(cleaned, abs_pos)
            violations.append(
                SkillViolation(
                    "g1_flag_loop_missing_exit",
                    line,
                    _line_text(lines, line),
                    (
                        f"G1 `{flag}` 循环：`handler` 闭包须置 `{flag} = true`，"
                        f"或在 `handler!()` 后加 `if !{flag} {{ {flag} = true }}` 兜底"
                    ),
                )
            )
            break
    return violations


def scan_skill_rules(
    source: str,
    filename: str = "",
    *,
    forbidden_families: list[str] | None = None,
) -> list[SkillViolation]:
    """SKILL.md 硬性约束（KoAst 未覆盖部分）。"""
    violations: list[SkillViolation] = []
    violations.extend(scan_file_scope_declarations(source, filename))
    violations.extend(scan_g1_flag_loop_handler_exit(source, filename))
    lines = source.splitlines()

    for m in _LOCAL_ENUM.finditer(source):
        line = _line_of(source, m.start())
        violations.append(
            SkillViolation(
                "local_enum",
                line,
                _line_text(lines, line),
                "禁止方法体内局部 enum；用 P51 字符串任务表 / P60 guard 链",
            )
        )

    for m in _NESTED_FUNC.finditer(source):
        line = _line_of(source, m.start())
        violations.append(
            SkillViolation(
                "nested_function",
                line,
                _line_text(lines, line),
                "禁止方法内嵌套函数；拆为同文件 ko_* 子方法",
            )
        )

    for m in _GUARD_CONST.finditer(source):
        line = _line_of(source, m.start())
        violations.append(
            SkillViolation(
                "guard_const",
                line,
                _line_text(lines, line),
                "禁止 guard true/false 等编译期恒真/恒假门控",
            )
        )

    discard_hits = list(_DISCARD_BINDING.finditer(source))
    if discard_hits:
        line = _line_of(source, discard_hits[0].start())
        violations.append(
            SkillViolation(
                "discard_binding",
                line,
                _line_text(lines, line),
                f"禁止 `_ = expr` / `let _ = expr` 丢弃结果（当前 {len(discard_hits)} 处；"
                "纯表达式会被 DCE；有副作用调用也不得把弃值写法计作重构差异）",
            )
        )

    dead_marker_hits = list(_DEAD_COMPUTATION_MARKER.finditer(source))
    if dead_marker_hits:
        line = _line_of(source, dead_marker_hits[0].start())
        violations.append(
            SkillViolation(
                "dead_computation_island",
                line,
                _line_text(lines, line),
                f"禁止无副作用计算岛、常量 opaque predicate 及 Mix/Acc/Li 混淆模板"
                f"（当前命中 {len(dead_marker_hits)} 处）；"
                "局部计算未影响业务输出时会被优化器整体删除",
            )
        )

    for m in _TYPEALIAS.finditer(source):
        line = _line_of(source, m.start())
        violations.append(
            SkillViolation(
                "typealias",
                line,
                _line_text(lines, line),
                "禁止 typealias（编译期别名，无 CFG/调用图差异）",
            )
        )

    for m in _KVC.finditer(source):
        line = _line_of(source, m.start())
        violations.append(
            SkillViolation(
                "kvc",
                line,
                _line_text(lines, line),
                "禁止 KVC（value(forKey:) / setValue(forKey:)）",
            )
        )

    for m in _NS_SELECTOR.finditer(source):
        line = _line_of(source, m.start())
        violations.append(
            SkillViolation(
                "nss_selector",
                line,
                _line_text(lines, line),
                "禁止 NSSelectorFromString",
            )
        )

    s_loop_hits = len(_S_LOOP.findall(source)) + len(_S_LOOP_ALT.findall(source))
    if s_loop_hits > 2:
        violations.append(
            SkillViolation(
                "s_loop_quota",
                1,
                filename,
                f"S-循环族（phase/step/lane/route + while）全文件 ≤2，当前约 {s_loop_hits}",
            )
        )

    fall_count = len(_FALLTHROUGH.findall(source))
    if fall_count > 3:
        violations.append(
            SkillViolation(
                "fallthrough_quota",
                1,
                filename,
                f"fallthrough 全文件 ≤3（patterns.md 配额），当前 {fall_count}",
            )
        )

    violations.extend(
        _scan_strategy_quotas(source, filename, forbidden_families=forbidden_families)
    )

    return violations


def scan_new_dead_computation_constructs(
    current: str,
    baseline: str,
    filename: str = "",
) -> list[SkillViolation]:
    """禁止重构新增常见纯计算屏障；仅检查相对 baseline 的增量。"""
    violations: list[SkillViolation] = []
    lines = current.splitlines()
    checks = (
        (
            _MEMORY_LAYOUT,
            "new_memory_layout",
            "禁止重构新增 MemoryLayout 混淆计算；不承载业务结果时会被优化器删除",
        ),
        (
            _INT_MIN_PREDICATE,
            "new_opaque_predicate",
            "禁止重构新增 Int.min / 固定 magic number opaque predicate、恒真恒假门闩",
        ),
    )
    for pattern, rule, message in checks:
        current_hits = list(pattern.finditer(current))
        added_count = len(current_hits) - len(pattern.findall(baseline))
        if added_count <= 0:
            continue
        match = current_hits[-added_count]
        line = _line_of(current, match.start())
        violations.append(
            SkillViolation(
                rule,
                line,
                _line_text(lines, line),
                f"{message}（相对 baseline 新增 {added_count} 处）",
            )
        )
    return violations


_CLOSURE_WRAP = re.compile(
    r"\blet\s+\w+\s*:\s*\([^)]*\)\s*->\s*\w[^=]*=\s*\{", re.MULTILINE
)
_CLOSURE_WRAP_ALT = re.compile(
    r"\blet\s+\w+\s*:\s*\(\)\s*->\s*Void\s*=\s*\{", re.MULTILINE
)
_IIFE_CALL = re.compile(r"\}\s*\(\s*\)")
_PREP_EXEC = re.compile(
    r"let\s+(\w+)\s*:\s*\(\)\s*->\s*\w[^=]*=\s*\{[\s\S]{0,400}?\b\1\s*\("
)
_NIL_FORCE_UNWRAP = re.compile(
    r"if\s+(\w+)\s*!=\s*nil\s*\{[^}]*\1!", re.DOTALL
)
_MAP_CHAIN_ADJACENT = re.compile(
    r"\.(?:map|flatMap|compactMap)\s*\{[\s\S]*?\}\s*\.(?:map|flatMap|compactMap)\s*\{"
)
_NIL_FORCE_QUOTA_MAX = 6
_EXTRACT_KO_NEW_METHOD_MAX = 4


def _forbidden_family_active(
    forbidden_families: list[str] | None, *keywords: str
) -> bool:
    if not forbidden_families:
        return False
    return any(
        _family_matches(family, *keywords) for family in forbidden_families
    )


def _count_ternary_ops(body: str) -> int:
    """只计 ?? 与 ? :；不计 optional call (foo?()) / optional chain (foo?.bar)。"""
    count = len(re.findall(r"\?\?", body))
    for match in re.finditer(r"\?", body):
        nxt = match.end()
        if nxt < len(body) and body[nxt] == "?":
            continue
        if nxt < len(body) and body[nxt] in ".(":
            continue
        if re.match(r"[^:]*:", body[nxt:]):
            count += 1
    return count


def _method_has_ternary_dense(body: str, *, min_ops: int) -> bool:
    return _count_ternary_ops(body) >= min_ops


def _method_has_if_let_chain(body: str) -> bool:
    """仅 comma 链式绑定；两个独立 if let 不算链。"""
    return bool(re.search(r"if\s+let\s+[^,{]+,\s*let\s+", body))


def _has_map_flatmap_chain(body: str) -> bool:
    """仅相邻 map/flatMap/compactMap 闭包链；单次 optional flatMap 不算。"""
    return bool(_MAP_CHAIN_ADJACENT.search(body))


def _scan_strategy_quotas(
    source: str,
    filename: str,
    *,
    forbidden_families: list[str] | None = None,
) -> list[SkillViolation]:
    """检测吸引子策略配额（按方法计数）。"""
    violations: list[SkillViolation] = []
    bodies = _extract_ko_method_bodies(source)
    if not bodies:
        return violations

    skip_switch = _forbidden_family_active(
        forbidden_families, "switch-case", "switch"
    )
    skip_ternary = _forbidden_family_active(forbidden_families, "三元", "ternary")
    skip_closure = _forbidden_family_active(
        forbidden_families, "闭包包裹", "closure wrapping"
    )
    skip_iife = _forbidden_family_active(forbidden_families, "IIFE", "立即执行闭包")
    skip_prep_exec = _forbidden_family_active(
        forbidden_families, "prep-exec", "prep-exec 分离"
    )

    switch_methods = 0
    ternary_methods = 0
    closure_wrap_methods = 0
    iife_methods = 0
    prep_exec_methods = 0
    nil_force_methods = 0

    for name, (line, body) in bodies.items():
        has_switch = bool(re.search(r"\bswitch\b", body))
        has_closure_wrap = bool(
            _CLOSURE_WRAP.search(body) or _CLOSURE_WRAP_ALT.search(body)
        )

        if has_switch:
            switch_methods += 1
        if _method_has_ternary_dense(body, min_ops=2):
            ternary_methods += 1
        if has_closure_wrap:
            closure_wrap_methods += 1
        if _IIFE_CALL.search(body):
            iife_methods += 1
        if _PREP_EXEC.search(body):
            prep_exec_methods += 1
        if _NIL_FORCE_UNWRAP.search(body):
            nil_force_methods += 1

    if switch_methods > 6 and not skip_switch:
        violations.append(
            SkillViolation(
                "switch_quota",
                1,
                filename,
                f"switch-case 调度全文件 ≤6 个方法，当前 {switch_methods} 个方法使用 switch"
                "（v5 实测超标导致跨 run 收敛）",
            )
        )

    if ternary_methods > 6 and not skip_ternary:
        violations.append(
            SkillViolation(
                "ternary_quota",
                1,
                filename,
                f"三元表达式密集全文件 ≤6 个方法（含≥2个三元），当前 {ternary_methods} 个方法"
                "（v5 实测超标导致跨 run 收敛）",
            )
        )

    if closure_wrap_methods > 2 and not skip_closure:
        violations.append(
            SkillViolation(
                "closure_wrap_quota",
                1,
                filename,
                f"闭包包裹单调用全文件 ≤2 个方法，当前 {closure_wrap_methods} 个方法"
                "（头号吸引子，编译器内联后二进制无差异）",
            )
        )

    if iife_methods > 4 and not skip_iife:
        violations.append(
            SkillViolation(
                "iife_quota",
                1,
                filename,
                f"IIFE 全文件 ≤4 个方法，当前 {iife_methods} 个方法使用 {{ ... }}()",
            )
        )

    if prep_exec_methods > 4 and not skip_prep_exec:
        violations.append(
            SkillViolation(
                "prep_exec_quota",
                1,
                filename,
                f"prep-exec 分离全文件 ≤4 个方法，当前 {prep_exec_methods} 个方法",
            )
        )

    if nil_force_methods > _NIL_FORCE_QUOTA_MAX:
        violations.append(
            SkillViolation(
                "nil_force_quota",
                1,
                filename,
                f"nil check + force unwrap 全文件 ≤{_NIL_FORCE_QUOTA_MAX} 个方法，当前 {nil_force_methods} 个方法",
            )
        )

    return violations


_METADATA_FORBIDDEN_RE = re.compile(r"^//\s+forbidden:\s*(.+)$", re.MULTILINE)
_DATA_TABLE_CLOSURE_ARRAY = re.compile(r"\[\s*\(\)\s*->\s*\w")
_DATA_TABLE_STRING_LOOP = re.compile(
    r"let\s+\w+\s*:\s*\[String\][\s\S]{0,200}?for\s+\w+\s+in\s+\w+[\s\S]{0,120}?\bswitch\b"
)


def parse_forbidden_families(source: str) -> list[str]:
    m = _METADATA_FORBIDDEN_RE.search(source)
    if not m:
        return []
    return [part.strip() for part in m.group(1).split(",") if part.strip()]


def read_core_forbidden_families(core_dir: Path) -> list[str]:
    for path in sorted(core_dir.glob("Ko*.swift")):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        forbidden = parse_forbidden_families(text)
        if forbidden:
            return forbidden
    return []


def _family_matches(family: str, *keywords: str) -> bool:
    lowered = family.lower()
    return any(keyword in family or keyword in lowered for keyword in keywords)


def _scan_forbidden_families(
    source: str,
    filename: str,
    forbidden_families: list[str],
    *,
    baseline: str | None = None,
) -> list[SkillViolation]:
    """检测本次 run 禁止族违规（从 metadata forbidden 行读取）。"""
    if not forbidden_families:
        return []

    violations: list[SkillViolation] = []
    bodies = _extract_ko_method_bodies(source)
    base_bodies = _extract_ko_method_bodies(baseline) if baseline else {}

    for family in forbidden_families:
        if _family_matches(family, "闭包包裹", "closure wrapping"):
            for name, (line, body) in bodies.items():
                if _CLOSURE_WRAP.search(body) or _CLOSURE_WRAP_ALT.search(body):
                    violations.append(
                        SkillViolation(
                            "forbidden_family",
                            line,
                            filename,
                            f"禁止族「{family}」违规：方法 {name} 使用闭包包裹",
                        )
                    )

        if _family_matches(family, "IIFE", "立即执行闭包"):
            for name, (line, body) in bodies.items():
                if re.search(r"\}\s*\(\s*\)", body):
                    violations.append(
                        SkillViolation(
                            "forbidden_family",
                            line,
                            filename,
                            f"禁止族「{family}」违规：方法 {name} 使用 IIFE",
                        )
                    )

        if _family_matches(family, "guard 链", "guard chaining"):
            for name, (line, body) in bodies.items():
                if len(re.findall(r"\bguard\b", body)) >= 2:
                    violations.append(
                        SkillViolation(
                            "forbidden_family",
                            line,
                            filename,
                            f"禁止族「{family}」违规：方法 {name} 含 guard 链",
                        )
                    )

        if _family_matches(family, "map", "flatMap", "compactMap"):
            for name, (line, body) in bodies.items():
                if _has_map_flatmap_chain(body):
                    violations.append(
                        SkillViolation(
                            "forbidden_family",
                            line,
                            filename,
                            f"禁止族「{family}」违规：方法 {name} 使用 map/flatMap/compactMap 链",
                        )
                    )

        if _family_matches(family, "prep-exec", "prep-exec 分离"):
            for name, (line, body) in bodies.items():
                if _PREP_EXEC.search(body):
                    violations.append(
                        SkillViolation(
                            "forbidden_family",
                            line,
                            filename,
                            f"禁止族「{family}」违规：方法 {name} 使用 prep-exec 分离",
                        )
                    )

        if _family_matches(family, "数据表", "data table"):
            for name, (line, body) in bodies.items():
                if (
                    _DATA_TABLE_CLOSURE_ARRAY.search(body)
                    or _DATA_TABLE_STRING_LOOP.search(body)
                    or re.search(r"let\s+\w+\s*:\s*\[\(\s*String\s*,", body)
                ):
                    violations.append(
                        SkillViolation(
                            "forbidden_family",
                            line,
                            filename,
                            f"禁止族「{family}」违规：方法 {name} 使用数据表驱动",
                        )
                    )

        if _family_matches(family, "三元", "ternary"):
            for name, (line, body) in bodies.items():
                if _method_has_ternary_dense(body, min_ops=2):
                    violations.append(
                        SkillViolation(
                            "forbidden_family",
                            line,
                            filename,
                            f"禁止族「{family}」违规：方法 {name} 使用三元表达式",
                        )
                    )

        if _family_matches(family, "if-let", "if-let 绑定链"):
            for name, (line, body) in bodies.items():
                if _method_has_if_let_chain(body):
                    violations.append(
                        SkillViolation(
                            "forbidden_family",
                            line,
                            filename,
                            f"禁止族「{family}」违规：方法 {name} 使用 if-let 绑定链",
                        )
                    )

        if _family_matches(family, "子方法提取", "extract to ko_") and baseline:
            new_names = sorted(set(bodies) - set(base_bodies))
            if len(new_names) > _EXTRACT_KO_NEW_METHOD_MAX:
                preview = ", ".join(new_names[:6])
                if len(new_names) > 6:
                    preview += f" …（共 {len(new_names)} 个）"
                violations.append(
                    SkillViolation(
                        "forbidden_family",
                        1,
                        filename,
                        f"禁止族「{family}」违规：新增 ko_ 子方法 {preview}",
                    )
                )

        if _family_matches(family, "switch-case", "switch-case 调度"):
            for name, (line, body) in bodies.items():
                if re.search(r"\bswitch\b", body):
                    violations.append(
                        SkillViolation(
                            "forbidden_family",
                            line,
                            filename,
                            f"禁止族「{family}」违规：方法 {name} 使用 switch-case 调度",
                        )
                    )

    return violations


def scan_file(
    path: Path,
    *,
    baseline: str | None = None,
    forbidden_families: list[str] | None = None,
    peer_sources: list[tuple[str, str]] | None = None,
    horizontal_cfg: HorizontalDiversityConfig | None = None,
    intra_batch_prior_files: list[str] | None = None,
    core_dir: Path | None = None,
    combo_locked_registry: dict[str, dict[str, str]] | None = None,
) -> list[SkillViolation]:
    if not path.is_file():
        return []
    current = path.read_text(encoding="utf-8")
    return scan_source(
        current,
        filename=path.name,
        baseline=baseline,
        forbidden_families=forbidden_families,
        peer_sources=peer_sources,
        horizontal_cfg=horizontal_cfg,
        intra_batch_prior_files=intra_batch_prior_files,
        core_dir=core_dir or path.parent,
        combo_locked_registry=combo_locked_registry,
    )


def scan_source(
    current: str,
    *,
    filename: str = "",
    baseline: str | None = None,
    forbidden_families: list[str] | None = None,
    peer_sources: list[tuple[str, str]] | None = None,
    horizontal_cfg: HorizontalDiversityConfig | None = None,
    intra_batch_prior_files: list[str] | None = None,
    core_dir: Path | None = None,
    combo_locked_registry: dict[str, dict[str, str]] | None = None,
) -> list[SkillViolation]:
    violations: list[SkillViolation] = []
    # 优先用调用方传入；否则读本文件头 `// forbidden:`（禁止再用「Core 里第一个文件」冒充全局）
    if forbidden_families is None:
        forbidden_families = parse_forbidden_families(current) or None
    if baseline is not None:
        violations.extend(scan_preservation(current, baseline, filename))
        violations.extend(scan_method_splits(current, baseline, filename))
        violations.extend(
            scan_new_dead_computation_constructs(current, baseline, filename)
        )
    violations.extend(scan_skill_rules(current, filename, forbidden_families=forbidden_families))
    if intra_batch_prior_files is not None and core_dir is not None:
        from strategy_combo import (
            collect_combos_from_files,
            collect_peer_combos,
            scan_combo_comments,
        )

        intra = collect_combos_from_files(core_dir, intra_batch_prior_files)
        peer_combo_map = (
            collect_peer_combos(peer_sources) if peer_sources else {}
        )
        violations.extend(
            scan_combo_comments(
                current,
                filename,
                intra_batch=intra,
                peer_combos=peer_combo_map,
                check_peer_recipe=False,
            )
        )
    if forbidden_families:
        violations.extend(
            _scan_forbidden_families(
                current,
                filename,
                forbidden_families,
                baseline=baseline,
            )
        )
    if peer_sources:
        from horizontal_diversity import HorizontalDiversityConfig, scan_horizontal_peer_diversity

        cfg = horizontal_cfg if isinstance(horizontal_cfg, HorizontalDiversityConfig) else HorizontalDiversityConfig()
        violations.extend(
            scan_horizontal_peer_diversity(
                current,
                peer_sources,
                filename,
                cfg=cfg,
            )
        )
    from strategy_combo import scan_combo_locked_mismatch, scan_intra_file_combo_rules

    if combo_locked_registry and filename:
        locked = combo_locked_registry.get(filename, {})
        if locked:
            violations.extend(
                scan_combo_locked_mismatch(current, filename, locked)
            )
    violations.extend(scan_intra_file_combo_rules(current, filename))
    violations.extend(_scan_koast_rules(current, filename))
    from swift_compile_scan import scan_swift_compile_rules

    violations.extend(scan_swift_compile_rules(current, filename))
    return violations


def _scan_koast_rules(source: str, filename: str = "") -> list[SkillViolation]:
    """KoAst 友好规则（并入统一 scan，不再单独阶段 1.5）。"""
    from koast_validate import scan_source as koast_scan

    return [
        SkillViolation(v.rule, v.line, v.excerpt, v.message)
        for v in koast_scan(source, filename)
    ]


def format_report(violations: list[SkillViolation], filename: str) -> str:
    if not violations:
        return ""
    rows = [f"  [{v.rule}] L{v.line}: {v.message}\n    {v.excerpt}" for v in violations]
    return f"{filename}:\n" + "\n".join(rows)


def _cli() -> int:
    import argparse
    import os
    import sys

    parser = argparse.ArgumentParser(description="SKILL.md 合规检查（ai-refactor 阶段 1.1 审查门禁脚本判据）")
    parser.add_argument("-p", "--project-root", type=Path, help="iOS 工程目录（含 Runner/）")
    parser.add_argument(
        "--no-baseline",
        action="store_true",
        help="不对照 git HEAD（仅扫形态规则）",
    )
    parser.add_argument("files", nargs="*", help="Core 下 Swift 文件名")
    args = parser.parse_args()

    root = args.project_root
    if root is None:
        raw = os.environ.get("KO_AST_PROJECT_ROOT", "").strip()
        root = Path(raw).expanduser() if raw else None
    if root is None:
        print("请指定 -p /path/to/ios/", file=sys.stderr)
        return 2

    git_root = root
    for parent in [root, *root.parents]:
        if (parent / ".git").exists():
            git_root = parent
            break

    core = root / "Runner" / "src" / "Core"
    if args.files:
        paths = [core / name for name in args.files]
    else:
        paths = sorted(p for p in core.glob("Ko*.swift") if not p.name.startswith("KoR"))

    failed = 0
    for path in paths:
        baseline = None if args.no_baseline else git_baseline_source(git_root, path)
        hits = scan_file(path, baseline=baseline)
        if not hits:
            continue
        failed += 1
        print(format_report(hits, path.name))
        print()

    if failed:
        print(f"FAIL: {failed} 个文件违反 SKILL 约束")
        return 1
    print("OK: SKILL 合规")
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
