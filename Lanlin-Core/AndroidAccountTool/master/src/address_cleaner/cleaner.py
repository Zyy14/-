from __future__ import annotations

from .address import LEVEL_LABELS, generate_candidates, normalize_address
from .cache import GeocodeCache
from .google import GoogleGeocoder
from .models import CleanResult, GeocodeResult


GOOGLE_LEVEL_LABELS = {
    "street_number": "门牌",
    "premise": "建筑",
    "subpremise": "建筑单元",
    "route": "道路",
    "neighborhood": "社区区域",
    "sublocality": "城区区域",
    "administrative_area_level_3": "街道乡镇",
    "administrative_area_level_2": "区县",
    "locality": "城市",
    "administrative_area_level_1": "省级",
    "country": "国家",
}


class AddressCleaner:
    def __init__(
        self,
        geocoder: GoogleGeocoder,
        cache: GeocodeCache,
        *,
        min_level: str = "district",
    ):
        self.geocoder = geocoder
        self.cache = cache
        self.min_level = min_level

    def clean(self, original_address: object) -> CleanResult:
        original = normalize_address(original_address)
        if not original:
            return CleanResult(original_address="", google_status="EMPTY_ADDRESS", error_message="地址为空")

        last_response: GeocodeResult | None = None
        for index, candidate in enumerate(generate_candidates(original, self.min_level)):
            response = self._geocode(candidate.address)
            last_response = response
            if response.has_result:
                recognized_address = (
                    response.formatted_address
                    if response.partial_match and response.formatted_address
                    else candidate.address
                )
                matched_level = (
                    GOOGLE_LEVEL_LABELS.get(response.google_level, response.google_level)
                    if response.partial_match
                    else LEVEL_LABELS[candidate.level]
                )
                return CleanResult(
                    original_address=original,
                    recognized_address=recognized_address,
                    matched_level=matched_level,
                    complete_match=index == 0 and not response.partial_match,
                    google_has_result=True,
                    formatted_address=response.formatted_address,
                    google_level=response.google_level,
                    latitude=response.latitude,
                    longitude=response.longitude,
                    place_id=response.place_id,
                    partial_match=response.partial_match,
                    modified=recognized_address != original,
                    google_status=response.status,
                    error_message=response.error_message,
                )

            # An API failure says nothing about address quality. Only a valid
            # response may cause the cleaner to try a shorter candidate.
            if response.status not in {"OK", "ZERO_RESULTS"}:
                break

        report_response = last_response
        return CleanResult(
            original_address=original,
            google_has_result=False,
            formatted_address=report_response.formatted_address if report_response else "",
            google_level=report_response.google_level if report_response else "",
            latitude=report_response.latitude if report_response else None,
            longitude=report_response.longitude if report_response else None,
            place_id=report_response.place_id if report_response else "",
            partial_match=bool(report_response and report_response.partial_match),
            google_status=report_response.status if report_response else "ZERO_RESULTS",
            error_message=report_response.error_message if report_response else "",
        )

    def _geocode(self, query: str) -> GeocodeResult:
        cached = self.cache.get(query, self.geocoder.language, self.geocoder.region)
        if cached is not None:
            return cached
        result = self.geocoder.geocode(query)
        # Temporary quota/network/auth failures must be retried on the next run.
        if result.status in {"OK", "ZERO_RESULTS"}:
            self.cache.put(result, self.geocoder.language, self.geocoder.region)
        return result
