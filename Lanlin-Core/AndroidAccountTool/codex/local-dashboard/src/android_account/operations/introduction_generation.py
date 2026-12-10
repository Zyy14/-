from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv

from .introductions import (
    IntroductionTarget,
    SimilarityAssessment,
    assess_similarity,
    assess_opening_similarity,
    validate_generated_content,
)


DEFAULT_CONFIG_PATH = Path("config/android_account_introduction_generation.json")
DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"


class IntroductionGenerationError(RuntimeError):
    """The model failed to generate a usable introduction."""


@dataclass(frozen=True)
class GeneratedIntroduction:
    content: str
    assessment: SimilarityAssessment
    attempt: int
    profile: dict[str, Any]


def load_generation_config(
    path: str | Path = DEFAULT_CONFIG_PATH,
) -> dict[str, Any]:
    config = json.loads(Path(path).read_text(encoding="utf-8"))
    if config.get("schema_version") != 1:
        raise ValueError("开发者介绍配置 schema_version 必须为 1")
    for key in (
        "prompt_version",
        "model",
        "candidate_count",
        "max_attempts",
        "base_instructions",
    ):
        if not config.get(key):
            raise ValueError(f"开发者介绍配置缺少：{key}")
    for key in (
        "perspectives",
        "primary_focuses",
        "topic_orders",
        "styles",
        "opening_modes",
    ):
        if not isinstance(config.get(key), list) or not config[key]:
            raise ValueError(f"开发者介绍配置 {key} 必须是非空数组")
    return config


def diversity_profile(
    target: IntroductionTarget, config: dict[str, Any], attempt: int
) -> dict[str, Any]:
    def choose(key: str) -> Any:
        values = config[key]
        material = (
            f"{target.account_series}\0{target.developer_name}\0{attempt}\0{key}"
        ).encode("utf-8")
        seed = int.from_bytes(hashlib.sha256(material).digest()[:8], "big")
        return values[seed % len(values)]

    profile = {
        "perspective": choose("perspectives"),
        "primary_focus": choose("primary_focuses"),
        "topic_order": choose("topic_orders"),
        "style": choose("styles"),
        "opening_mode": choose("opening_modes"),
    }
    personal_angles = config.get("personal_angles", [])
    if personal_angles:
        profile["personal_angle"] = personal_angles[
            int.from_bytes(
                hashlib.sha256(
                    f"{target.account_series}\0{target.developer_name}\0{attempt}\0personal_angle".encode(
                        "utf-8"
                    )
                ).digest()[:8],
                "big",
            )
            % len(personal_angles)
        ]
    return profile


def _response_schema(candidate_count: int) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "candidates": {
                "type": "array",
                "minItems": candidate_count,
                "maxItems": candidate_count,
                "items": {
                    "type": "object",
                    "properties": {
                        "content": {"type": "string"},
                        "focus": {"type": "string"},
                        "structure": {"type": "array", "items": {"type": "string"}},
                        "style": {"type": "string"},
                    },
                    "required": ["content", "focus", "structure", "style"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["candidates"],
        "additionalProperties": False,
    }


class OpenAIIntroductionClient:
    def __init__(
        self,
        api_key: str | None = None,
        *,
        model: str,
        base_url: str | None = None,
        timeout: float = 120.0,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        load_dotenv(".env", override=False)
        self.api_key = (api_key or os.environ.get("OPENAI_API_KEY", "")).strip()
        if not self.api_key:
            raise IntroductionGenerationError(
                "OpenAI 未配置：请在 .env 设置 OPENAI_API_KEY"
            )
        configured_base_url = (
            base_url
            or os.environ.get("OPENAI_BASE_URL", "").strip()
            or DEFAULT_OPENAI_BASE_URL
        )
        self.responses_url = _responses_url(configured_base_url)
        self.model = os.environ.get("OPENAI_MODEL", "").strip() or model
        self.timeout = timeout
        self._opener = opener or urllib.request.urlopen

    def generate_candidates(
        self,
        target: IntroductionTarget,
        config: dict[str, Any],
        profile: dict[str, Any],
        avoidance: list[str],
    ) -> list[dict[str, Any]]:
        language_rule = (
            "使用中文，正文包含300至500个汉字。"
            if target.language == "zh"
            else "Write in English using 180 to 320 words."
        )
        candidate_count = int(config["candidate_count"])
        prompt = (
            f"申请人姓名：{target.developer_name}\n"
            f"语言与长度：{language_rule}\n"
            f"本轮视角：{profile['perspective']}\n"
            f"主要侧重：{profile['primary_focus']}\n"
            f"主题顺序参考：{json.dumps(profile['topic_order'], ensure_ascii=False)}\n"
            f"表达风格：{profile['style']}\n"
            f"开头方式：{profile['opening_mode']}\n"
            + (
                f"申请动机与开发关注角度：{profile['personal_angle']}\n"
                if profile.get("personal_angle")
                else ""
            )
            + "姓名只用于判断语言，不要求出现在正文中。若姓名放入当前句子自然，可以出现一次；"
            "如果会打断语意或让中文开头突兀，就完全省略姓名。不要使用“作为申请人XXX”这类生硬表达。\n"
            f"生成{candidate_count}份实质不同的候选。主题都要覆盖，但主题顺序、篇幅分配、"
            "句式和具体表达必须有差异。\n"
        )
        if avoidance:
            prompt += "本轮必须规避以下历史重复特征：\n- " + "\n- ".join(
                avoidance[-8:]
            )
        body = {
            "model": self.model,
            "instructions": config["base_instructions"],
            "input": prompt,
            "max_output_tokens": 6000,
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "developer_introduction_candidates",
                    "strict": True,
                    "schema": _response_schema(candidate_count),
                }
            },
        }
        payload = self._request(body)
        text = self._extract_output_text(payload)
        try:
            parsed = json.loads(text)
            candidates = parsed["candidates"]
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise IntroductionGenerationError("模型返回的候选 JSON 无效") from exc
        if len(candidates) != candidate_count:
            raise IntroductionGenerationError("模型返回的候选数量不正确")
        return candidates

    def _request(self, body: dict[str, Any]) -> dict[str, Any]:
        request = urllib.request.Request(
            self.responses_url,
            method="POST",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json; charset=utf-8",
            },
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        )
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                with self._opener(request, timeout=self.timeout) as response:
                    return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                raw = exc.read().decode("utf-8", errors="replace")
                if exc.code not in {429, 500, 502, 503, 504}:
                    raise IntroductionGenerationError(
                        f"OpenAI API HTTP {exc.code}: {raw[:500]}"
                    ) from exc
                last_error = exc
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                last_error = exc
            if attempt < 2:
                time.sleep(2**attempt)
        raise IntroductionGenerationError(f"OpenAI API 请求失败：{last_error}")

    @staticmethod
    def _extract_output_text(payload: dict[str, Any]) -> str:
        for output in payload.get("output", []):
            for content in output.get("content", []):
                if content.get("type") == "output_text" and content.get("text"):
                    return str(content["text"])
        raise IntroductionGenerationError("OpenAI API 响应缺少 output_text")


def _responses_url(base_url: str) -> str:
    value = base_url.strip().rstrip("/")
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise IntroductionGenerationError(
            "OPENAI_BASE_URL 必须是有效的 http 或 https 地址"
        )
    path = parsed.path.rstrip("/")
    if path.endswith("/responses"):
        endpoint_path = path
    elif path.endswith("/v1"):
        endpoint_path = f"{path}/responses"
    elif not path:
        endpoint_path = "/v1/responses"
    else:
        endpoint_path = f"{path}/v1/responses"
    return urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, endpoint_path, parsed.query, "")
    )


def generate_distinct_introduction(
    target: IntroductionTarget,
    history: list[str],
    config: dict[str, Any],
    client: OpenAIIntroductionClient,
    *,
    opening_history: list[str] | None = None,
) -> GeneratedIntroduction:
    avoidance: list[str] = []
    rejected_assessments: list[SimilarityAssessment] = []
    for attempt in range(int(config["max_attempts"])):
        profile = diversity_profile(target, config, attempt)
        candidates = client.generate_candidates(
            target, config, profile, avoidance
        )
        accepted: list[tuple[float, str, SimilarityAssessment]] = []
        for candidate in candidates:
            content = str(candidate.get("content", "")).strip()
            quality_errors = validate_generated_content(
                content, target.developer_name, target.language
            )
            if quality_errors:
                avoidance.extend(quality_errors)
                continue
            assessment = assess_similarity(content, history)
            opening_assessment = assess_opening_similarity(
                content, opening_history or []
            )
            if not opening_assessment.accepted:
                avoidance.append("本批次已有相似开头，必须改用不同的申请信开场")
                continue
            if assessment.accepted:
                accepted.append((assessment.score, content, assessment))
            else:
                rejected_assessments.append(assessment)
                avoidance.extend(assessment.reasons)
                high_dimensions = [
                    key
                    for key, value in assessment.dimensions.items()
                    if value >= 0.75
                ]
                if high_dimensions:
                    avoidance.append(
                        "降低这些维度的相似性：" + "、".join(high_dimensions)
                    )
        if accepted:
            _, content, assessment = min(accepted, key=lambda item: item[0])
            return GeneratedIntroduction(content, assessment, attempt + 1, profile)
    reasons = sorted(
        {reason for assessment in rejected_assessments for reason in assessment.reasons}
    )
    detail = "、".join(reasons) or "候选未通过长度、主题或内容质量检查"
    raise IntroductionGenerationError(f"多轮生成后仍无合格文案：{detail}")
