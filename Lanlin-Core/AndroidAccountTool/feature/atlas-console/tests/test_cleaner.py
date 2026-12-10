from pathlib import Path

from address_cleaner.cache import GeocodeCache
from address_cleaner.cleaner import AddressCleaner
from address_cleaner.models import GeocodeResult


class FakeGeocoder:
    language = "zh-CN"
    region = "cn"

    def __init__(self, responses: dict[str, GeocodeResult]):
        self.responses = responses
        self.calls: list[str] = []

    def geocode(self, query: str) -> GeocodeResult:
        self.calls.append(query)
        return self.responses.get(query, GeocodeResult(query=query, status="ZERO_RESULTS"))


def result(query: str, *, partial: bool = False) -> GeocodeResult:
    return GeocodeResult(
        query=query,
        status="OK",
        has_result=True,
        formatted_address=query,
        google_level="sublocality",
        latitude=36.8,
        longitude=119.2,
        place_id="test-place",
        partial_match=partial,
    )


def test_cleaner_stops_at_first_recognized_candidate(tmp_path: Path) -> None:
    original = "山东省潍坊市寒亭区开元街道张金杨孟村93号"
    village = "山东省潍坊市寒亭区开元街道张金杨孟村"
    geocoder = FakeGeocoder({village: result(village)})

    with GeocodeCache(tmp_path / "cache.sqlite3") as cache:
        cleaned = AddressCleaner(geocoder, cache).clean(original)

    assert cleaned.recognized_address == village
    assert cleaned.matched_level == "村社区"
    assert cleaned.complete_match is False
    assert cleaned.modified is True
    assert geocoder.calls == [original, village]


def test_cache_avoids_duplicate_api_calls(tmp_path: Path) -> None:
    address = "某省某市某区XX路18号"
    geocoder = FakeGeocoder({address: result(address)})

    with GeocodeCache(tmp_path / "cache.sqlite3") as cache:
        cleaner = AddressCleaner(geocoder, cache)
        cleaner.clean(address)
        cleaner.clean(address)

    assert geocoder.calls == [address]


def test_partial_match_uses_google_address_without_more_calls(tmp_path: Path) -> None:
    original = "某省某市某区某街道某村26号"
    google_address = "中国某省某市某区"
    partial_result = result(original, partial=True)
    partial_result.formatted_address = google_address
    geocoder = FakeGeocoder(
        {original: partial_result}
    )

    with GeocodeCache(tmp_path / "cache.sqlite3") as cache:
        cleaned = AddressCleaner(geocoder, cache).clean(original)

    assert cleaned.recognized_address == google_address
    assert cleaned.matched_level == "城区区域"
    assert cleaned.complete_match is False
    assert cleaned.partial_match is True
    assert cleaned.modified is True
    assert geocoder.calls == [original]


def test_temporary_error_is_not_cached(tmp_path: Path) -> None:
    address = "某省某市某区某街道某村26号"
    geocoder = FakeGeocoder({})
    geocoder.responses[address] = GeocodeResult(query=address, status="NETWORK_ERROR")

    with GeocodeCache(tmp_path / "cache.sqlite3") as cache:
        cleaner = AddressCleaner(geocoder, cache)
        cleaner.clean(address)
        cleaner.clean(address)

    assert geocoder.calls == [address, address]
