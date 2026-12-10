from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from .assets import AssetStore
from .contracts import PromptContractError, validate_id
from .dimension_templates import get_dimension_names
from .store import PromptDataStore


_REQUIRED_DIMENSION_FIELDS = ("id", "name_zh", "prompt_fragment")


def _instruction(mode: str, *, theme: str = "", existing_ids: list[str] | None = None) -> str:
    """构建分析指令，引导 AI 尽量对齐已有维度 ID。"""
    # 从预设模板获取维度 ID → 中文名映射
    template_names = get_dimension_names(theme) if theme else {}
    # 合并工作区已有的维度 ID
    all_known_ids = list(template_names.keys())
    if existing_ids:
        for eid in existing_ids:
            if eid not in template_names:
                all_known_ids.append(eid)

    alignment_hint = ""
    if all_known_ids:
        id_list = ", ".join(all_known_ids)
        alignment_hint = (
            f"\n\nIMPORTANT: When possible, use these existing dimension IDs "
            f"so your analysis aligns with the established dimension taxonomy: [{id_list}]. "
            f"If a visible feature clearly maps to one of these IDs, use that ID. "
            f"Only create a new ID if the feature genuinely does not fit any existing category. "
            f"New IDs must be lowercase_snake_case."
        )

    base = (
        "Analyze the Logo and identify its visual design dimensions. "
        "For each dimension, provide: id (lowercase_snake_case), name_zh (Chinese label), "
        "observation_zh (what you see, in Chinese), prompt_fragment (English description "
        "for image generation), visible_evidence (what in the image supports this), "
        "and confidence (0.0-1.0)."
    )
    if mode == "rediscover":
        base += " Build a fresh dimension structure from visible evidence only."
    else:
        base += " Map visible features to reusable visual dimensions."
    return base + alignment_hint


class AnalysisService:
    def __init__(self, store: PromptDataStore, assets: AssetStore, vision) -> None:
        self.store = store
        self.assets = assets
        self.vision = vision

    def analyze(self, theme: str, asset_id: str, mode: str,
                existing_dimension_ids: list[str] | None = None) -> dict:
        _, data = self.assets.resolve(asset_id)
        result = self.vision.analyze(
            data,
            _instruction(mode, theme=theme, existing_ids=existing_dimension_ids),
        )
        dimensions = []
        for index, item in enumerate(result.get("dimensions", [])):
            missing = [
                field for field in _REQUIRED_DIMENSION_FIELDS
                if not str(item.get(field) or "").strip()
            ]
            if missing:
                raise RuntimeError(
                    f"Vision 分析结果第 {index + 1} 个维度缺少必需字段：{', '.join(missing)}"
                )
            dimension_id = str(item["id"])
            try:
                validate_id(dimension_id, field="dimension.id")
            except PromptContractError:
                raise RuntimeError(
                    f"Vision 分析结果第 {index + 1} 个维度的 id 格式不合规：{dimension_id!r}；"
                    "要求以小写字母开头，且只能包含小写字母、数字、下划线、连字符"
                    "（正则：^[a-z][a-z0-9_-]{0,127}$）"
                )
            confidence = float(item.get("confidence", 0))
            dimensions.append({
                "id": dimension_id, "name_zh": str(item.get("name_zh") or dimension_id),
                "observation_zh": str(item.get("observation_zh") or ""),
                "prompt_fragment": str(item.get("prompt_fragment") or "").strip(),
                "visible_evidence": str(item.get("visible_evidence") or ""),
                "confidence": max(0.0, min(1.0, confidence)), "action": "review",
            })
        analysis_id = f"analysis_{uuid4().hex}"
        record = {"analysis_id": analysis_id, "theme": theme, "asset_id": asset_id, "mode": mode, "status": "completed", "dimensions": dimensions, "created_at": datetime.now(timezone.utc).isoformat()}
        self.store.write_json(("analyses", f"{analysis_id}.json"), record)
        return record
