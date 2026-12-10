from pathlib import Path

import pytest
from PIL import Image

from core.logo_prompt_v2.analysis import AnalysisService
from core.logo_prompt_v2.assets import AssetStore
from core.logo_prompt_v2.store import PromptDataStore


class CapturingVisionAnalyzer:
    def __init__(self):
        self.instruction = ""

    def analyze(self, image_bytes: bytes, instruction: str):
        self.instruction = instruction
        return {"dimensions": [{"id": "text_form", "name_zh": "文字造型", "observation_zh": "边角圆润", "prompt_fragment": "rounded lettering", "visible_evidence": "字角没有直角", "confidence": 0.9}]}


class MissingIdVisionAnalyzer:
    """模拟 Vision 分析器违规输出：某个 dimension 缺 id 字段。"""

    def analyze(self, image_bytes: bytes, instruction: str):
        return {"dimensions": [{"name_zh": "文字造型", "observation_zh": "边角圆润", "prompt_fragment": "rounded lettering", "visible_evidence": "字角没有直角", "confidence": 0.9}]}


class MalformedIdVisionAnalyzer:
    """模拟 Vision 分析器违规输出：dimension.id 含大写字母/空格，不满足 ^[a-z][a-z0-9_-]{0,127}$。"""

    def analyze(self, image_bytes: bytes, instruction: str):
        return {"dimensions": [{"id": "Text Form", "name_zh": "文字造型", "observation_zh": "边角圆润", "prompt_fragment": "rounded lettering", "visible_evidence": "字角没有直角", "confidence": 0.9}]}


def test_rediscover_instruction_excludes_existing_dimensions(tmp_path: Path):
    image = tmp_path / "logo.png"
    Image.new("RGB", (8, 8), "white").save(image)
    store = PromptDataStore(tmp_path / "data")
    assets = AssetStore(store)
    asset = assets.ingest(image.read_bytes(), "image/png")
    vision = CapturingVisionAnalyzer()
    service = AnalysisService(store, assets, vision)
    result = service.analyze("word", asset["asset_id"], "rediscover")
    assert "existing dimensions" not in vision.instruction
    assert result["dimensions"][0]["visible_evidence"]
    assert result["status"] == "completed"


def test_analyze_raises_runtime_error_when_dimension_missing_id(tmp_path: Path):
    image = tmp_path / "logo.png"
    Image.new("RGB", (8, 8), "white").save(image)
    store = PromptDataStore(tmp_path / "data")
    assets = AssetStore(store)
    asset = assets.ingest(image.read_bytes(), "image/png")
    vision = MissingIdVisionAnalyzer()
    service = AnalysisService(store, assets, vision)
    with pytest.raises(RuntimeError, match="id"):
        service.analyze("word", asset["asset_id"], "rediscover")


def test_analyze_raises_runtime_error_when_dimension_id_format_invalid(tmp_path: Path):
    """dimension.id 含大写字母/空格时，应在分析阶段提早报错，而不是拖到 promote/publish 才失败。"""
    image = tmp_path / "logo.png"
    Image.new("RGB", (8, 8), "white").save(image)
    store = PromptDataStore(tmp_path / "data")
    assets = AssetStore(store)
    asset = assets.ingest(image.read_bytes(), "image/png")
    vision = MalformedIdVisionAnalyzer()
    service = AnalysisService(store, assets, vision)
    with pytest.raises(RuntimeError, match="Text Form"):
        service.analyze("word", asset["asset_id"], "rediscover")
