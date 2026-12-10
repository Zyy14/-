"""Deterministic role and layout planning for Android collage pages.

The planner deliberately produces semantic assignments only. Pixel geometry stays in
the collage layout handlers so a plan can be archived and replayed safely.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping


ROLE_ALIASES = {
    "discover": "gallery",
    "feed": "gallery",
    "list": "chat_list",
    "messages": "chat",
    "conversation": "chat",
    "phone": "call",
    "video_call": "call",
    "details": "profile_detail",
}
VALID_ROLES = {
    "gallery",
    "profile",
    "profile_detail",
    "call",
    "chat",
    "chat_list",
    "showcase",
}
ROLE_TO_LAYOUT = {
    "gallery": "tilted_overflow",
    "profile": "clean_showcase",
    "profile_detail": "tilted_overflow",
    "call": "large_call",
    "chat": "chat_focus",
    "chat_list": "chat_focus",
    "showcase": "clean_showcase",
}
# This order keeps the high-value call page in the visual center of a five-page set.
ROLE_ORDER = ("gallery", "profile", "call", "chat", "chat_list", "profile_detail")


@dataclass(frozen=True)
class ScreenshotCandidate:
    source_page: int
    role: str
    confidence: float
    signals: tuple[str, ...] = ()
    safe_for_large_phone: bool = True

    def __post_init__(self) -> None:
        if isinstance(self.source_page, bool) or not isinstance(self.source_page, int) or self.source_page < 0:
            raise ValueError("source_page 必须为非负整数")
        role = str(self.role or "").strip().lower()
        role = ROLE_ALIASES.get(role, role)
        if role not in VALID_ROLES:
            role = "showcase"
        object.__setattr__(self, "role", role)
        if isinstance(self.confidence, bool) or not isinstance(self.confidence, (int, float)):
            raise ValueError("confidence 必须为数字")
        confidence = float(self.confidence)
        if not 0 <= confidence <= 1:
            raise ValueError("confidence 必须在 0..1 范围内")
        object.__setattr__(self, "confidence", confidence)
        if not isinstance(self.signals, tuple):
            object.__setattr__(self, "signals", tuple(str(item) for item in self.signals or ()))

    @classmethod
    def from_value(cls, value: Any) -> "ScreenshotCandidate":
        if isinstance(value, cls):
            return value
        if not isinstance(value, Mapping):
            raise ValueError("截图候选必须为对象")
        return cls(
            source_page=value.get("source_page", value.get("index")),
            role=value.get("role", "showcase"),
            confidence=value.get("confidence", 0.0),
            signals=tuple(value.get("signals") or ()),
            safe_for_large_phone=bool(value.get("safe_for_large_phone", True)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_page": self.source_page,
            "role": self.role,
            "confidence": self.confidence,
            "signals": list(self.signals),
            "safe_for_large_phone": self.safe_for_large_phone,
        }


@dataclass(frozen=True)
class AndroidPageAssignment:
    position: int
    source_page: int
    role: str
    confidence: float
    layout_profile: str
    title_position: str
    decor_zone: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "position": self.position,
            "source_page": self.source_page,
            "role": self.role,
            "confidence": self.confidence,
            "layout_profile": self.layout_profile,
            "title_position": self.title_position,
            "decor_zone": self.decor_zone,
        }


@dataclass(frozen=True)
class AndroidPagePlan:
    pages: tuple[AndroidPageAssignment, ...]
    warnings: tuple[dict[str, Any], ...] = ()
    seed: int = 0

    def __post_init__(self) -> None:
        if len(self.pages) != 5:
            raise ValueError("Android page_plan 必须正好包含 5 张页面")
        if isinstance(self.seed, bool) or not isinstance(self.seed, int):
            raise ValueError("seed 必须为整数")

    def to_dict(self) -> dict[str, Any]:
        return {
            "seed": self.seed,
            "pages": [page.to_dict() for page in self.pages],
            "warnings": [dict(item) for item in self.warnings],
        }


def _role_rank(role: str) -> int:
    try:
        return ROLE_ORDER.index(role)
    except ValueError:
        return len(ROLE_ORDER)


def _normalize_candidates(values: Iterable[Any]) -> list[ScreenshotCandidate]:
    candidates = [ScreenshotCandidate.from_value(value) for value in values]
    if not candidates:
        raise ValueError("Android planner 至少需要一个截图候选")
    by_source: dict[int, ScreenshotCandidate] = {}
    for candidate in candidates:
        current = by_source.get(candidate.source_page)
        if current is None or (candidate.confidence, -_role_rank(candidate.role)) > (
            current.confidence, -_role_rank(current.role)
        ):
            by_source[candidate.source_page] = candidate
    return list(by_source.values())


def _assignment(candidate: ScreenshotCandidate, position: int) -> AndroidPageAssignment:
    role = candidate.role
    layout = ROLE_TO_LAYOUT[role]
    title_position = "bottom" if role in {"chat", "chat_list"} else "top"
    decor_zone = "phone_outer_right" if role in {"gallery", "profile_detail"} else "phone_outer_left"
    return AndroidPageAssignment(
        position=position,
        source_page=candidate.source_page,
        role=role,
        confidence=candidate.confidence,
        layout_profile=layout,
        title_position=title_position,
        decor_zone=decor_zone,
    )


def plan_android_pages(
    candidates: Iterable[Any],
    *,
    seed: int,
    required_roles: Iterable[str] = ("call",),
    max_pages: int = 5,
) -> AndroidPagePlan:
    """Create a deterministic five-page semantic plan from classifier candidates."""
    if max_pages != 5:
        raise ValueError("Android planner 当前只支持 5 张页面")
    normalized = _normalize_candidates(candidates)
    warnings: list[dict[str, Any]] = []
    required = tuple(ROLE_ALIASES.get(str(role).strip().lower(), str(role).strip().lower()) for role in required_roles)
    selected: list[ScreenshotCandidate] = []
    used: set[int] = set()

    def choose(predicate) -> ScreenshotCandidate | None:
        available = [item for item in normalized if item.source_page not in used and predicate(item)]
        if not available:
            return None
        return max(available, key=lambda item: (item.confidence, -item.source_page))

    # Reserve required roles first, then place them at their profile-defined slot.
    for role in required:
        candidate = choose(lambda item, expected=role: item.role == expected and item.confidence >= 0.5)
        if candidate is None:
            warnings.append({"code": "required_role_missing", "role": role})
            continue
        selected.append(candidate)
        used.add(candidate.source_page)

    for role in ROLE_ORDER:
        if len(selected) >= max_pages:
            break
        candidate = choose(lambda item, expected=role: item.role == expected and item.confidence >= 0.5)
        if candidate is None:
            continue
        selected.append(candidate)
        used.add(candidate.source_page)

    # Low-confidence and unclassified screenshots are safe generic showcase pages.
    for candidate in sorted(normalized, key=lambda item: (-item.confidence, item.source_page)):
        if len(selected) >= max_pages:
            break
        if candidate.source_page in used:
            continue
        if candidate.confidence < 0.5 or candidate.role == "showcase":
            warnings.append({"code": "low_confidence", "source_page": candidate.source_page})
            fallback = ScreenshotCandidate(
                source_page=candidate.source_page,
                role="showcase",
                confidence=candidate.confidence,
                signals=candidate.signals,
                safe_for_large_phone=candidate.safe_for_large_phone,
            )
            selected.append(fallback)
            used.add(candidate.source_page)

    # If fewer than five source screenshots were classified, reuse the highest-value
    # candidate explicitly and record it so the UI can explain the fallback.
    if len(selected) < max_pages:
        warnings.append({"code": "source_reused", "count": max_pages - len(selected)})
        pool = selected or [ScreenshotCandidate(0, "showcase", 0.0)]
        cursor = 0
        while len(selected) < max_pages:
            selected.append(pool[(cursor + (seed % len(pool))) % len(pool)])
            cursor += 1

    # The visual order is semantic rather than input order; call is intentionally center.
    selected.sort(key=lambda item: (_role_rank(item.role), -item.confidence, item.source_page))
    pages = tuple(_assignment(candidate, position) for position, candidate in enumerate(selected[:max_pages]))
    return AndroidPagePlan(pages=pages, warnings=tuple(warnings), seed=seed)

