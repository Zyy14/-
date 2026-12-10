"""Shared, runtime-neutral parsing for collage template preview metadata."""

from __future__ import annotations

from pathlib import Path
from typing import Callable


PREVIEW_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


def preview_entries(
    template: dict, *, demo_root: Path, strict: bool,
) -> list[tuple[Path, str]]:
    raw = template.get("preview_images")
    try:
        if not isinstance(raw, list) or not raw:
            raise ValueError("生产模板必须配置非空 preview_images")
        template_id = str(template.get("id") or "").strip()
        label_default = str(template.get("label") or template_id).strip() or template_id
        entries = []
        resolved_root = demo_root.resolve()
        for index, item in enumerate(raw):
            if not isinstance(item, dict):
                raise ValueError(f"preview_images[{index}] 必须是对象")
            relative = item.get("path")
            if not isinstance(relative, str) or not relative.strip():
                raise ValueError(f"preview_images[{index}].path 必须是非空相对路径")
            requested = Path(relative)
            if requested.is_absolute():
                raise ValueError(f"preview_images[{index}].path 必须是相对路径")
            candidate = (demo_root / requested).resolve()
            try:
                confined = candidate.relative_to(resolved_root)
            except ValueError as exc:
                raise ValueError(f"preview_images[{index}].path 越出 demo 根目录") from exc
            if len(confined.parts) < 3 or confined.parts[:2] != ("references", template_id):
                raise ValueError(f"preview_images[{index}].path 必须位于模板 references 目录")
            if candidate.suffix.lower() not in PREVIEW_EXTENSIONS or not candidate.is_file():
                raise ValueError(f"preview_images[{index}] 不存在或格式不支持")
            label = item.get("label", label_default)
            if not isinstance(label, str) or not label.strip():
                raise ValueError(f"preview_images[{index}].label 必须是非空字符串")
            entries.append((candidate, label.strip()))
        return entries
    except ValueError:
        if strict:
            raise
        return []


def template_previews(
    template: dict,
    *,
    demo_root: Path,
    strict: bool,
    url_builder: Callable[[str, int], str],
) -> list[dict]:
    template_id = str(template.get("id") or "")
    return [
        {"label": label, "url": url_builder(template_id, index)}
        for index, (_, label) in enumerate(
            preview_entries(template, demo_root=demo_root, strict=strict)
        )
    ]
