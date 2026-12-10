from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class AddressCandidate:
    address: str
    level: str


@dataclass
class GeocodeResult:
    query: str
    status: str
    has_result: bool = False
    formatted_address: str = ""
    google_level: str = ""
    latitude: float | None = None
    longitude: float | None = None
    place_id: str = ""
    partial_match: bool = False
    error_message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "GeocodeResult":
        return cls(**value)


@dataclass
class CleanResult:
    original_address: str
    recognized_address: str = ""
    matched_level: str = ""
    complete_match: bool = False
    google_has_result: bool = False
    formatted_address: str = ""
    google_level: str = ""
    latitude: float | None = None
    longitude: float | None = None
    place_id: str = ""
    partial_match: bool = False
    modified: bool = False
    google_status: str = ""
    error_message: str = ""

    def output_columns(self) -> dict[str, Any]:
        return {
            "原始地址": self.original_address,
            "Google可识别地址": self.recognized_address,
            "识别到的层级": self.matched_level,
            "是否完整识别": _yes_no(self.complete_match),
            "Google是否返回结果": _yes_no(self.google_has_result),
            "Google标准地址": self.formatted_address,
            "Google识别层级": self.google_level,
            "纬度": self.latitude,
            "经度": self.longitude,
            "Place ID": self.place_id,
            "是否部分匹配": _yes_no(self.partial_match),
            "原地址是否修改": _yes_no(self.modified),
            "Google状态": self.google_status,
            "错误信息": self.error_message,
        }


def _yes_no(value: bool) -> str:
    return "是" if value else "否"

