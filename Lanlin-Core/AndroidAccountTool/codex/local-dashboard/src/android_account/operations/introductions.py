from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime, timezone
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Iterable

from ..validation import is_empty, readable_primary_value


REGISTRATION_TABLE_NAME = "注册进度"
ACCOUNT_INFO_TABLE_NAME = "谷歌账号信息表"
MATERIAL_TABLE_NAME = "新安卓料子池"
REGISTRATION_ACCOUNT_LINK_FIELD = "关联"
REGISTRATION_USER_FIELD = "用户信息"
MATERIAL_ACCOUNT_LINK_FIELD = "映射谷歌账号"
MATERIAL_USER_FIELD = "人员信息"
ACCOUNT_SOURCE_LINK_FIELD = "关联账号"
ACCOUNT_SERIES_FIELD = "谷歌账号系列"
INTRODUCTION_FIELD = "申请开发者时候的介绍"
DEFAULT_CACHE_PATH = Path(
    "local_data/android_account/introduction_generation_cache.json"
)

TOPIC_KEYWORDS = {
    "android": ("android", "安卓", "客户端", "mobile application"),
    "quality": ("稳定", "质量", "性能", "兼容", "stability", "quality", "performance"),
    "experience": ("用户体验", "交互", "user experience", "usability"),
    "play": ("google play", "play console", "管理中心", "应用创建"),
    "release": ("aab", "测试轨道", "正式发布", "分阶段", "testing track", "staged rollout", "release"),
    "compliance": ("隐私", "权限", "数据安全", "合规", "privacy", "permission", "data safety", "compliance"),
    "monitoring": ("崩溃", "anr", "监控", "观察", "crash", "monitor"),
    "maintenance": ("修复", "复盘", "反馈", "维护", "fix", "review", "feedback", "maintenance"),
}


@dataclass(frozen=True)
class IntroductionTarget:
    account_record_id: str
    account_series: str
    developer_name: str
    language: str


@dataclass(frozen=True)
class SkippedIntroduction:
    account_series: str
    reason: str


@dataclass(frozen=True)
class IntroductionSelection:
    targets: tuple[IntroductionTarget, ...]
    skipped: tuple[SkippedIntroduction, ...]


@dataclass(frozen=True)
class SimilarityAssessment:
    accepted: bool
    score: float
    reasons: tuple[str, ...]
    nearest_index: int | None
    dimensions: dict[str, float]


@dataclass(frozen=True)
class OpeningAssessment:
    accepted: bool
    score: float
    nearest_index: int | None


def _text_fragments(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        output: list[str] = []
        for item in value:
            output.extend(_text_fragments(item))
        return output
    if isinstance(value, dict):
        for key in ("text", "name", "value"):
            if key in value:
                return _text_fragments(value[key])
        return []
    return [str(value)]


def _linked_record_ids(value: Any) -> set[str]:
    if isinstance(value, list):
        result: set[str] = set()
        for item in value:
            result.update(_linked_record_ids(item))
        return result
    if isinstance(value, dict):
        result: set[str] = set()
        for key in ("record_id", "record_ids", "id"):
            if key in value:
                result.update(_linked_record_ids(value[key]))
        return result
    if value is None:
        return set()
    return {str(value).strip()}


def _candidate_name(fragment: str) -> str | None:
    text = re.sub(r"\s+", " ", fragment).strip(" \t\r\n,，;；、")
    if not text:
        return None
    labelled = re.search(
        r"(?:姓名|名字|full\s+name|name)\s*[:：]\s*"
        r"([\u4e00-\u9fff]{2,5}|[A-Za-z][A-Za-z .'-]{1,60})",
        text,
        re.IGNORECASE,
    )
    if labelled:
        return labelled.group(1).strip(" .,'-")
    if re.fullmatch(r"[\u4e00-\u9fff]{2,5}", text):
        return text
    if re.fullmatch(r"[A-Za-z][A-Za-z.'-]*(?:\s+[A-Za-z][A-Za-z.'-]*){1,4}", text):
        return text
    leading_chinese = re.match(r"^([\u4e00-\u9fff]{2,5})(?=[\s、,，;；])", text)
    if leading_chinese:
        return leading_chinese.group(1)
    leading_english = re.match(
        r"^([A-Za-z][A-Za-z.'-]*(?:\s+[A-Za-z][A-Za-z.'-]*){1,3})"
        r"(?=\s+(?:\d|[\u4e00-\u9fff]))",
        text,
    )
    return leading_english.group(1) if leading_english else None


def extract_unique_name(value: Any) -> tuple[str | None, str | None]:
    candidates = {
        candidate
        for fragment in _text_fragments(value)
        if (candidate := _candidate_name(fragment))
    }
    if not candidates:
        return None, "人员信息中未识别到姓名"
    if len(candidates) > 1:
        return None, "人员信息包含多个姓名"
    name = next(iter(candidates))
    if re.fullmatch(r"[\u4e00-\u9fff]{2,5}", name):
        return name, None
    if re.fullmatch(
        r"[A-Za-z][A-Za-z.'-]*(?:\s+[A-Za-z][A-Za-z.'-]*){1,4}", name
    ):
        return name, None
    return None, "姓名语言无法明确识别"


def detect_name_language(name: str) -> str | None:
    if re.fullmatch(r"[\u4e00-\u9fff]{2,5}", name):
        return "zh"
    if re.fullmatch(
        r"[A-Za-z][A-Za-z.'-]*(?:\s+[A-Za-z][A-Za-z.'-]*){1,4}", name
    ):
        return "en"
    return None


def select_introduction_targets(
    registration_records: Iterable[dict[str, Any]],
    account_records: Iterable[dict[str, Any]],
    material_records: Iterable[dict[str, Any]] | None = None,
) -> IntroductionSelection:
    accounts_by_source: dict[str, list[dict[str, Any]]] = {}
    for account in account_records:
        for source_id in _linked_record_ids(
            account.get("fields", {}).get(ACCOUNT_SOURCE_LINK_FIELD)
        ):
            accounts_by_source.setdefault(source_id, []).append(account)

    users_by_source: dict[str, list[Any]] = {}
    if material_records is not None:
        for material in material_records:
            fields = material.get("fields", {})
            for source_id in _linked_record_ids(
                fields.get(MATERIAL_ACCOUNT_LINK_FIELD)
            ):
                users_by_source.setdefault(source_id, []).append(
                    fields.get(MATERIAL_USER_FIELD)
                )

    targets: list[IntroductionTarget] = []
    skipped: list[SkippedIntroduction] = []
    seen_account_ids: set[str] = set()
    for registration in registration_records:
        fields = registration.get("fields", {})
        account_series = readable_primary_value(fields.get("账号"))
        source_ids = _linked_record_ids(fields.get(REGISTRATION_ACCOUNT_LINK_FIELD))
        if len(source_ids) != 1:
            skipped.append(
                SkippedIntroduction(account_series, "注册进度的账号关联不唯一")
            )
            continue
        matching_accounts = accounts_by_source.get(next(iter(source_ids)), [])
        if len(matching_accounts) != 1:
            skipped.append(
                SkippedIntroduction(account_series, "谷歌账号信息记录不存在或不唯一")
            )
            continue
        account = matching_accounts[0]
        account_id = str(account.get("record_id", "")).strip()
        account_fields = account.get("fields", {})
        account_series = readable_primary_value(
            account_fields.get(ACCOUNT_SERIES_FIELD)
        )
        if account_id in seen_account_ids:
            skipped.append(SkippedIntroduction(account_series, "注册进度中账号重复"))
            continue
        seen_account_ids.add(account_id)
        if not is_empty(account_fields.get(INTRODUCTION_FIELD)):
            skipped.append(SkippedIntroduction(account_series, "已有开发者介绍"))
            continue
        user_value = (
            users_by_source.get(next(iter(source_ids)), [])
            if material_records is not None
            else fields.get(REGISTRATION_USER_FIELD)
        )
        name, name_error = extract_unique_name(user_value)
        if name_error or name is None:
            skipped.append(SkippedIntroduction(account_series, name_error or "姓名为空"))
            continue
        language = detect_name_language(name)
        if language is None:
            skipped.append(SkippedIntroduction(account_series, "姓名语言无法明确识别"))
            continue
        targets.append(
            IntroductionTarget(account_id, account_series, name, language)
        )
    return IntroductionSelection(tuple(targets), tuple(skipped))


def _normalise_text(text: str) -> str:
    folded = text.casefold()
    folded = re.sub(r"[\W_]+", "", folded, flags=re.UNICODE)
    return folded


def content_hash(text: str) -> str:
    return hashlib.sha256(_normalise_text(text).encode("utf-8")).hexdigest()


def _shingles(text: str, size: int = 5) -> set[str]:
    normalised = _normalise_text(text)
    if len(normalised) <= size:
        return {normalised} if normalised else set()
    return {
        normalised[index : index + size]
        for index in range(len(normalised) - size + 1)
    }


def _jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def topic_sequence(text: str) -> tuple[str, ...]:
    folded = text.casefold()
    positions: list[tuple[int, str]] = []
    for topic, keywords in TOPIC_KEYWORDS.items():
        position = min(
            (folded.find(keyword) for keyword in keywords if keyword in folded),
            default=-1,
        )
        if position >= 0:
            positions.append((position, topic))
    return tuple(topic for _, topic in sorted(positions))


def _structure_similarity(left: str, right: str) -> float:
    left_topics = topic_sequence(left)
    right_topics = topic_sequence(right)
    if not left_topics or not right_topics:
        return 0.0
    topic_overlap = _jaccard(set(left_topics), set(right_topics))
    order_similarity = SequenceMatcher(None, left_topics, right_topics).ratio()
    return (topic_overlap + order_similarity) / 2


def _style_vector(text: str) -> tuple[float, float, float, float]:
    paragraphs = max(len([part for part in re.split(r"\n+", text) if part.strip()]), 1)
    sentences = [part for part in re.split(r"[。！？.!?]+", text) if part.strip()]
    sentence_count = max(len(sentences), 1)
    average_length = len(text) / sentence_count
    first_person = len(re.findall(r"(?:我|本人|I\b|my\b)", text, re.IGNORECASE))
    return (
        min(paragraphs / 5, 1),
        min(sentence_count / 15, 1),
        min(average_length / 80, 1),
        min(first_person / 10, 1),
    )


def _vector_similarity(left: tuple[float, ...], right: tuple[float, ...]) -> float:
    distance = math.sqrt(sum((a - b) ** 2 for a, b in zip(left, right)))
    return max(0.0, 1 - distance / math.sqrt(len(left)))


def _pair_dimensions(candidate: str, history: str) -> dict[str, float]:
    candidate_normalised = _normalise_text(candidate)
    history_normalised = _normalise_text(history)
    return {
        "full_text": SequenceMatcher(
            None, candidate_normalised, history_normalised
        ).ratio(),
        "phrase_overlap": _jaccard(_shingles(candidate), _shingles(history)),
        "opening": SequenceMatcher(
            None, candidate_normalised[:100], history_normalised[:100]
        ).ratio(),
        "ending": SequenceMatcher(
            None, candidate_normalised[-100:], history_normalised[-100:]
        ).ratio(),
        "topic_structure": _structure_similarity(candidate, history),
        "style": _vector_similarity(_style_vector(candidate), _style_vector(history)),
    }


def opening_excerpt(text: str, *, sentence_limit: int = 2) -> str:
    """Return the beginning used for batch-level opening diversity checks."""
    sentences = [
        part.strip()
        for part in re.split(r"(?<=[。！？.!?])|\n+", text)
        if part.strip()
    ]
    return "".join(sentences[:sentence_limit])


def assess_opening_similarity(
    candidate: str,
    history_texts: Iterable[str],
    *,
    threshold: float = 0.82,
) -> OpeningAssessment:
    candidate_opening = _normalise_text(opening_excerpt(candidate))[:180]
    best_score = 0.0
    best_index: int | None = None
    for index, history in enumerate(history_texts):
        history_opening = _normalise_text(opening_excerpt(history))[:180]
        if not candidate_opening or not history_opening:
            continue
        score = SequenceMatcher(None, candidate_opening, history_opening).ratio()
        if score > best_score:
            best_score = score
            best_index = index
    return OpeningAssessment(
        accepted=best_score < threshold,
        score=round(best_score, 4),
        nearest_index=best_index,
    )


def assess_similarity(
    candidate: str, history_texts: Iterable[str]
) -> SimilarityAssessment:
    best_score = 0.0
    best_index: int | None = None
    best_dimensions: dict[str, float] = {}
    rejection_reasons: list[str] = []
    candidate_digest = content_hash(candidate)
    for index, history in enumerate(history_texts):
        if not history.strip():
            continue
        dimensions = _pair_dimensions(candidate, history)
        score = (
            dimensions["full_text"] * 0.28
            + dimensions["phrase_overlap"] * 0.24
            + dimensions["topic_structure"] * 0.18
            + dimensions["opening"] * 0.12
            + dimensions["ending"] * 0.08
            + dimensions["style"] * 0.10
        )
        reasons: list[str] = []
        if candidate_digest == content_hash(history):
            reasons.append("正文完全重复")
        if dimensions["full_text"] >= 0.80:
            reasons.append("全文措辞高度相似")
        if (
            dimensions["phrase_overlap"] >= 0.62
            and dimensions["topic_structure"] >= 0.78
        ):
            reasons.append("短语组合和主题结构同时相似")
        if (
            dimensions["opening"] >= 0.90
            and dimensions["ending"] >= 0.82
            and dimensions["phrase_overlap"] >= 0.45
        ):
            reasons.append("开头、结尾和核心表达形成模板重复")
        if score >= 0.72:
            reasons.append("多维综合相似度过高")
        if score > best_score:
            best_score = score
            best_index = index
            best_dimensions = dimensions
        for reason in reasons:
            if reason not in rejection_reasons:
                rejection_reasons.append(reason)
    return SimilarityAssessment(
        accepted=not rejection_reasons,
        score=round(best_score, 4),
        reasons=tuple(rejection_reasons),
        nearest_index=best_index,
        dimensions={key: round(value, 4) for key, value in best_dimensions.items()},
    )


def validate_generated_content(
    content: str, name: str, language: str
) -> tuple[str, ...]:
    errors: list[str] = []
    opening_sentences = [
        part.strip()
        for part in re.split(r"(?<=[。！？.!?])|\n+", content)
        if part.strip()
    ][:2]
    if language == "zh":
        chinese_count = len(re.findall(r"[\u4e00-\u9fff]", content))
        if not 300 <= chinese_count <= 500:
            errors.append("中文正文需为300至500个汉字")
        first_sentence = opening_sentences[0] if opening_sentences else ""
        if len(re.findall(r"[\u4e00-\u9fff]", first_sentence)) > 50:
            errors.append("中文开头第一句过长")
        has_application_context = bool(
            re.search(
                r"您好|感谢您|谢谢|申请说明|个人介绍|审核团队|开发者账号申请|"
                r"申请成为|希望申请|Google Play",
                first_sentence,
            )
            or re.match(
                rf"^(?:我是|我叫)\s*{re.escape(name)}.{{0,30}}(?:申请|希望)",
                first_sentence,
            )
        )
        if not has_application_context:
            errors.append("中文开头缺少自然的申请语境")
        if re.search(rf"(?:作为|身为)申请人\s*{re.escape(name)}", content):
            errors.append("姓名与申请人身份衔接生硬")
        opening = "".join(opening_sentences)
        unnatural_opening_patterns = (
            r"^对.{0,30}的理解[，,].{0,20}应",
            r"^希望通过申请.{0,30}(?:建立|构建|形成)",
            r"^持续学习对我来说",
            r"对我而言",
            r"我的名字是",
            r"(?:落实在|停留在).{0,25}(?:层面|流程|材料)",
            r"^应用上线前",
            r"^我申请Android开发者账号",
        )
        if any(re.search(pattern, opening) for pattern in unnatural_opening_patterns):
            errors.append("中文开头表达生硬或过于抽象")
        learning_heavy_patterns = (
            r"正在学习.{0,20}(?:Android|安卓|移动应用)",
            r"逐步积累.{0,12}(?:经验|实践)",
            r"积累完整的应用.{0,8}经验",
            r"尝试把.{0,20}(?:学习|所学).{0,20}(?:发布|实践)",
            r"在持续学习.{0,25}(?:开发|应用)",
        )
        if any(re.search(pattern, content, re.IGNORECASE) for pattern in learning_heavy_patterns):
            errors.append("不应把学习或积累经验作为申请主线")
        ending = content[-120:]
        if not re.search(r"感谢|谢谢", ending) or not re.search(
            r"期待|希望.{0,12}(?:机会|获准|通过|成为)", ending
        ):
            errors.append("中文结尾需自然表达感谢和期待")
    else:
        word_count = len(re.findall(r"\b[A-Za-z]+(?:'[A-Za-z]+)?\b", content))
        if not 180 <= word_count <= 320:
            errors.append("英文正文需为180至320词")
        ending = content[-240:].casefold()
        if "thank" not in ending or not re.search(
            r"look forward|hope to|opportunity", ending
        ):
            errors.append("英文结尾需自然表达感谢和期待")
    if len(topic_sequence(content)) < 6:
        errors.append("必需主题覆盖不足")
    overclaims = (
        "多年资深",
        "行业专家",
        "精通所有",
        "senior expert",
        "many years of expert",
    )
    if any(item in content.casefold() for item in overclaims):
        errors.append("包含过度包装表述")
    return tuple(errors)


def existing_introductions(account_records: Iterable[dict[str, Any]]) -> list[str]:
    introductions: list[str] = []
    for record in account_records:
        value = record.get("fields", {}).get(INTRODUCTION_FIELD)
        if is_empty(value):
            continue
        content = "\n".join(
            fragment.strip()
            for fragment in _text_fragments(value)
            if fragment.strip()
        )
        if content:
            introductions.append(content)
    return introductions


def load_introduction_cache(path: str | Path = DEFAULT_CACHE_PATH) -> dict[str, Any]:
    cache_path = Path(path)
    if not cache_path.exists():
        return {"cache_version": 1, "entries": []}
    payload = json.loads(cache_path.read_text(encoding="utf-8"))
    if payload.get("cache_version") != 1 or not isinstance(payload.get("entries"), list):
        raise ValueError("开发者介绍缓存格式无效")
    return payload


def save_introduction_cache(
    cache: dict[str, Any], path: str | Path = DEFAULT_CACHE_PATH
) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(f"{destination.suffix}.tmp")
    temporary.write_text(
        json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temporary.replace(destination)


def cached_content(
    cache: dict[str, Any], target: IntroductionTarget, prompt_version: str
) -> dict[str, Any] | None:
    return next(
        (
            entry
            for entry in reversed(cache.get("entries", []))
            if entry.get("account_series") == target.account_series
            and entry.get("name") == target.developer_name
            and entry.get("prompt_version") == prompt_version
            and entry.get("status") == "accepted"
        ),
        None,
    )


def cache_history(cache: dict[str, Any]) -> list[str]:
    return [
        str(entry["content"])
        for entry in cache.get("entries", [])
        if entry.get("content") and entry.get("status") == "accepted"
    ]


def append_cache_entry(
    cache: dict[str, Any],
    target: IntroductionTarget,
    prompt_version: str,
    content: str,
    assessment: SimilarityAssessment,
    *,
    model: str,
) -> None:
    cache.setdefault("entries", []).append(
        {
            "account_series": target.account_series,
            "name": target.developer_name,
            "language": target.language,
            "prompt_version": prompt_version,
            "model": model,
            "content": content,
            "content_hash": content_hash(content),
            "topic_sequence": list(topic_sequence(content)),
            "similarity": asdict(assessment),
            "status": "accepted",
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
    )
