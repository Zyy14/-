#!/usr/bin/env python3
"""Static audit for collage_poster template input boundaries; never edits files."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
DEFAULT_DIR = ROOT / "demo/collage_poster/templates"
HEX_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b")
PROJECT_FACT_RE = re.compile(r"\b(?:app name|app名称|应用名称|this app is|减肥|dating|recipe|fitness|wedding)\b", re.IGNORECASE)


def load(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict) or not isinstance(value.get("steps"), list):
        raise ValueError("top-level object with a steps array is required")
    return value


def title_source(params: dict[str, Any]) -> tuple[str, str]:
    if isinstance(params.get("text"), str) and params["text"].strip():
        return "FAIL", f"hard-coded params.text={params['text']!r}"
    if params.get("text") == "":
        return "FAIL", "explicit empty text: model invents copy instead of using shared.slogans"
    index = params.get("slogan_index")
    if isinstance(index, int) and not isinstance(index, bool):
        if index >= 0:
            return "PASS", f"shared.slogans[{index}]"
        return "FAIL", f"invalid negative slogan_index={index}"
    return "FAIL", "missing slogan_index; handler falls back to disallowed shared.slogan"


def screenshot_sources(step_id: str, steps: dict[str, dict[str, Any]], memo: dict[str, set[int]]) -> set[int]:
    if step_id in memo:
        return memo[step_id]
    step = steps.get(step_id, {})
    params = step.get("params") if isinstance(step.get("params"), dict) else {}
    found: set[int] = set()
    if step.get("type") == "load_asset" and params.get("from") == "screenshots":
        index = params.get("index")
        if isinstance(index, int) and not isinstance(index, bool):
            found.add(index)
    inputs = step.get("inputs", [])
    refs = [inputs] if isinstance(inputs, str) else inputs if isinstance(inputs, list) else []
    for ref in refs:
        if isinstance(ref, str):
            found |= screenshot_sources(ref, steps, memo)
    memo[step_id] = found
    return found


def audit(path: Path) -> list[str]:
    template = load(path)
    steps_list = template["steps"]
    steps = {item.get("id"): item for item in steps_list if isinstance(item, dict) and isinstance(item.get("id"), str)}
    lines = [f"## {path.name}", "", "### Title"]
    title_steps = 0
    for step in steps_list:
        if not isinstance(step, dict):
            continue
        params = step.get("params") if isinstance(step.get("params"), dict) else {}
        is_title = step.get("type") == "gen_title" or (step.get("type") == "build_prompt" and params.get("template") == "title_decor_layer")
        if not is_title:
            continue
        title_steps += 1
        status, source = title_source(params)
        if step.get("type") == "gen_title":
            color = "theme.title_text_color" if params.get("color_mode") == "theme_title_text_color" else "dynamic palette from background + theme mood"
            renderer = f"gen_title/{params.get('engine', 'pil')} style={params.get('text_style_id', 'default')}"
        else:
            color, renderer = "AI prompt; inspect instruction for fixed color locks", "AI title_decor_layer"
        colors = sorted(set(HEX_RE.findall(json.dumps(params, ensure_ascii=False))))
        suffix = f"; fixed colors={', '.join(colors)}" if colors else ""
        lines.append(f"- [{status}] `{step.get('id')}` — {renderer}; source: {source}; color: {color}{suffix}")
    if not title_steps:
        lines.append("- [REVIEW] No recognized title step; verify whether the template intentionally has no title.")

    lines.extend(["", "### Theme inputs"])
    themes = [item for item in steps_list if isinstance(item, dict) and item.get("type") == "analyze_theme"]
    if not themes:
        lines.append("- [FAIL] No `analyze_theme` step.")
    for theme in themes:
        raw = theme.get("inputs", [])
        refs = [raw] if isinstance(raw, str) else raw if isinstance(raw, list) else []
        indexes: set[int] = set()
        for ref in refs:
            if isinstance(ref, str):
                indexes |= screenshot_sources(ref, steps, {})
        status = "PASS" if indexes == {0, 1, 2, 3} else "FAIL"
        lines.append(f"- [{status}] `{theme.get('id')}` screenshots traced from inputs: {sorted(indexes)}; required: [0, 1, 2, 3].")
        lines.append("- [PASS] App description is read by `analyze_theme` from runtime `shared.app_desc`.")
        lines.append("- [CAPABILITY GAP] `analyze_theme` does not read `shared.project_name`; JSON cannot supply an app name to theme analysis. Change the handler/prompt if the product requires it.")

    lines.extend(["", "### Slogan source", "- [RULE] Every title must use `shared.slogans` via an explicit `slogan_index`; `shared.slogan` fallback is not compliant. Inspect the title findings above for per-step source.", "", "### Hardcoding"])
    findings = 0
    for step in steps_list:
        if not isinstance(step, dict):
            continue
        params = step.get("params") if isinstance(step.get("params"), dict) else {}
        for key in ("text", "content", "instruction", "prompt_hint"):
            value = params.get(key)
            if not isinstance(value, str) or not value.strip():
                continue
            if key == "text":
                findings += 1
                lines.append(f"- [FAIL] `{step.get('id')}.params.text` fixes copy: {value!r}")
            elif PROJECT_FACT_RE.search(value):
                findings += 1
                lines.append(f"- [REVIEW] `{step.get('id')}.params.{key}` may embed project/category facts; confirm it is a reusable visual rule.")
    if not findings:
        lines.append("- [PASS] No obvious fixed copy or category keywords in title/prompt parameters. Still review all prompt text for project facts that cannot be detected reliably.")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", type=Path, help="Template JSON files; default audits all templates.")
    args = parser.parse_args()
    paths = args.paths or sorted(DEFAULT_DIR.glob("*.json"))
    for index, path in enumerate(paths):
        if index:
            print()
        try:
            print("\n".join(audit(path)))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"## {path}\n\n- [FAIL] Cannot audit: {exc}")


if __name__ == "__main__":
    main()
