from __future__ import annotations

import re

from .models import AddressCandidate


LEVEL_ORDER = (
    "province",
    "city",
    "district",
    "street",
    "road",
    "village",
    "house_number",
)

LEVEL_LABELS = {
    "province": "省",
    "city": "市",
    "district": "区县",
    "street": "街道乡镇",
    "road": "道路",
    "village": "村社区",
    "house_number": "门牌",
    "detail": "详细地址",
}

# Longer suffixes must precede their shorter forms.
_BOUNDARIES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("province", re.compile(r"(?:特别行政区|自治区|省)")),
    ("city", re.compile(r"(?:自治州|地区|市|盟)")),
    ("district", re.compile(r"(?:自治县|市辖区|开发区|新区|区|县|旗)")),
    ("street", re.compile(r"(?:街道办事处|街道|民族乡|苏木|镇|乡)")),
    ("village", re.compile(r"(?:居民委员会|村民委员会|居委会|委员会|社区|小区|嘎查|村)")),
    ("road", re.compile(r"(?:大道|大街|胡同|公路|路|街(?!道)|巷|弄)")),
)

_HOUSE_END = re.compile(
    r"(?:[甲乙丙丁]?\d+[A-Za-z]?号(?:院|楼|栋|幢|单元|室)?(?:\d+[室号]?)?|"
    r"\d+(?:栋|幢|号楼|单元|室))$"
)
_SPACE = re.compile(r"\s+")


def normalize_address(value: object) -> str:
    if value is None:
        return ""
    return _SPACE.sub("", str(value).strip())


def infer_level(address: str) -> str:
    if _HOUSE_END.search(address):
        return "house_number"

    best: tuple[int, str] | None = None
    for level, pattern in _BOUNDARIES:
        for match in pattern.finditer(address):
            if match.end() == len(address):
                best = (match.end() - match.start(), level)
    return best[1] if best else "detail"


def generate_candidates(address: str, min_level: str = "district") -> list[AddressCandidate]:
    """Return unique candidates from most specific to least specific."""
    normalized = normalize_address(address)
    if not normalized:
        return []
    if min_level not in LEVEL_ORDER:
        raise ValueError(f"Unknown minimum level: {min_level}")

    minimum_index = LEVEL_ORDER.index(min_level)
    by_end: dict[int, str] = {}
    for level, pattern in _BOUNDARIES:
        if LEVEL_ORDER.index(level) < minimum_index:
            continue
        for match in pattern.finditer(normalized):
            # A longer suffix ending at the same position is more meaningful.
            previous = by_end.get(match.end())
            if previous is None or LEVEL_ORDER.index(level) > LEVEL_ORDER.index(previous):
                by_end[match.end()] = level

    candidates = [AddressCandidate(normalized, infer_level(normalized))]
    seen = {normalized}
    for end in sorted(by_end, reverse=True):
        candidate = normalized[:end]
        if candidate not in seen:
            candidates.append(AddressCandidate(candidate, by_end[end]))
            seen.add(candidate)
    return candidates
