from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Mapping

from .schema import validate_package


@dataclass(frozen=True)
class CompileResult:
    prompt: str
    selected_options: dict[str, str]
    applied_rules: list[str]
    source_trace: dict[str, list[str]]


def _spell_words(text: str) -> str:
    parts = []
    for word in text.split():
        if any(ch.isalpha() for ch in word):
            parts.append(f'"{word}" spelled ' + "-".join(word))
    return "; ".join(parts)


def uses_name_lock(theme: str) -> bool:
    """word 与 cartoon 填了 App 名时，画面上只能出现这个名字。"""
    return (theme or "") in {"word", "cartoon"}


def word_name_lock(app_name: str) -> str:
    """把 App 名锁成画面上的唯一文字，并给出逐字母拼写。

    裸前缀（Artslf Create a polished app logo...）会被生图模型当成可有可无的提示，
    改去画风格片段里的标题词。空名字返回空串。word 与 cartoon 共用。
    """
    name = " ".join((app_name or "").replace('"', "'").split())
    if not name:
        return ""
    spelled = _spell_words(name)
    spelling = f", spelled letter by letter in this exact order: {spelled}" if spelled else ""
    return (
        f'The only text in the image must be the app name "{name}"{spelling}. '
        "Draw that name and no other word, letter, or numeral. "
        "Numbered labels, style titles, and descriptive words in this prompt "
        "are visual directions only and must not appear as lettering."
    )


def compile_prompt(package: Mapping, inputs: Mapping, selections: Mapping[str, str]) -> CompileResult:
    value = validate_package(package)
    dimensions = {item["id"]: item for item in value.get("dimensions", [])}
    selected: dict[str, str] = {}
    fragments: list[str] = []
    trace: dict[str, list[str]] = {}
    for dimension_id, dimension in dimensions.items():
        option_id = selections.get(dimension_id)
        options = {item["id"]: item for item in dimension.get("options", []) if item.get("enabled", True)}
        if option_id is None and options:
            option_id = next(iter(options))
        if option_id not in options:
            continue
        option = options[option_id]
        selected[dimension_id] = option_id
        fragments.append(str(option["prompt_fragment"]).strip())
        trace[dimension_id] = list(option.get("sources", []))
    sections = []
    for section in value.get("template", []):
        if section == "product_context":
            app_name = str(inputs.get("app_name") or "").strip()
            description = str(inputs.get("description") or "").strip()
            # 名字锁主题不能把 App 名裸贴在句首，否则模型会拿风格标题当画面文字。
            if uses_name_lock(str(value.get("theme") or "")) and app_name:
                parts = [word_name_lock(app_name)]
                if description:
                    parts.append(description)
                sections.append(" ".join(parts))
            else:
                context = " ".join(part for part in (app_name, description) if part)
                if context:
                    sections.append(context)
        elif section == "base_prompt" and value.get("base_prompt"):
            sections.append(str(value["base_prompt"]).strip())
        elif section == "dimensions":
            sections.extend(fragments)
        elif section == "rules":
            for rule in value.get("rules", []):
                if all(selected.get(key) == expected for key, expected in (rule.get("when") or {}).items()):
                    sections.append(str(rule.get("append") or "").strip())
        elif section == "logo_requirement" and inputs.get("logo_requirement"):
            sections.append(str(inputs["logo_requirement"]).strip())
        elif section == "negative_constraints" and value.get("negative_constraints"):
            sections.append(str(value["negative_constraints"]).strip())
    applied = [str(rule.get("id")) for rule in value.get("rules", []) if all(selected.get(k) == v for k, v in (rule.get("when") or {}).items())]
    prompt = " ".join(part for part in sections if part)
    # 风格片段排在名字后面，句首约束容易被后文标题词盖掉，所以再在全文末尾锁一次。
    if uses_name_lock(str(value.get("theme") or "")):
        lock = word_name_lock(str(inputs.get("app_name") or ""))
        if lock and not prompt.endswith(lock):
            prompt = f"{prompt} {lock}".strip()
    return CompileResult(prompt, selected, applied, trace)
