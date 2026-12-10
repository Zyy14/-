from core.logo_prompt_v2.fair_draw import DrawLedger, FairDrawStore, option_weight
from core.logo_prompt_v2.generation import GenerationRequest, LogoGenerationService
from core.logo_prompt_v2.packages import PromptPackageService
from core.logo_prompt_v2.provider import GeneratedImage
from core.logo_prompt_v2.store import PromptDataStore
from io import BytesIO
from PIL import Image


PNG_BYTES = BytesIO()
Image.new("RGB", (2, 2), "white").save(PNG_BYTES, format="PNG")


class FakeProvider:
    def generate(self, prompt, reference_paths, size, count):
        return [GeneratedImage(PNG_BYTES.getvalue()) for _ in range(count)]


class MaxWeightRng:
    def choices(self, population, weights, k=1):
        best = max(range(len(population)), key=lambda i: (weights[i], -i))
        return [population[best]] * k


def test_unused_option_weight_dwarfs_just_used():
    unused = option_weight(count=0, age=None)
    just_used = option_weight(count=1, age=0)
    assert unused / just_used > 20


def test_just_used_weight_is_still_positive():
    assert option_weight(count=1, age=0) > 0


def test_recency_weight_recovers_as_age_grows():
    fresh = option_weight(count=1, age=0)
    cooled = option_weight(count=1, age=15)
    assert cooled > fresh
    assert cooled < option_weight(count=0, age=None)


def test_more_uses_lower_frequency_weight():
    once = option_weight(count=1, age=20)
    twice = option_weight(count=2, age=20)
    assert once > twice


def test_pick_never_returns_excluded_when_alternatives_exist():
    ledger = DrawLedger()
    picked = ledger.pick(["a", "b", "c"], exclude={"a", "b"})
    assert picked == "c"


def test_pick_falls_back_to_full_pool_when_all_excluded():
    ledger = DrawLedger()
    picked = ledger.pick(["a", "b"], exclude={"a", "b"})
    assert picked in {"a", "b"}


def test_ledger_prefers_unused_when_weights_are_argmax():
    ledger = DrawLedger()
    ledger.record("a")
    ledger.record("b")
    picked = ledger.pick(["a", "b", "c", "d"], exclude=set(), rng=MaxWeightRng())
    assert picked in {"c", "d"}


def test_fair_draw_store_persists_counts_per_app(tmp_path):
    store = FairDrawStore(PromptDataStore(tmp_path))
    first = store.draw_batch("cartoon", "subject-action", "Momo", "hash-1", ["a", "b", "c", "d"], 2, rng=MaxWeightRng())
    second = store.draw_batch("cartoon", "subject-action", "Momo", "hash-1", ["a", "b", "c", "d"], 2, rng=MaxWeightRng())
    assert len(first) == 2
    assert len(set(first)) == 2
    assert set(first).isdisjoint(set(second))

    other = store.draw_batch("cartoon", "subject-action", "Neko", "hash-1", ["a", "b", "c", "d"], 2, rng=MaxWeightRng())
    assert set(other) == set(first)


def test_fair_draw_store_resets_when_package_hash_changes(tmp_path):
    store = FairDrawStore(PromptDataStore(tmp_path))
    first = store.draw_batch("cartoon", "subject-action", "Momo", "hash-1", ["a", "b", "c", "d"], 3, rng=MaxWeightRng())
    again = store.draw_batch("cartoon", "subject-action", "Momo", "hash-2", ["a", "b", "c", "d"], 3, rng=MaxWeightRng())
    assert set(again) == set(first)


def test_persisted_state_is_counts_not_a_queue(tmp_path):
    backend = PromptDataStore(tmp_path)
    store = FairDrawStore(backend)
    store.draw_batch("cartoon", "subject-action", "Momo", "hash-1", ["a", "b", "c"], 1, rng=MaxWeightRng())
    payload = backend.read_json(("draw-stats", "cartoon", "subject-action", store.app_key("Momo") + ".json"))
    used = next(iter(payload["stats"]))
    assert "bag" not in payload
    assert payload["seq"] == 1
    assert payload["package_hash"] == "hash-1"
    assert payload["stats"][used]["count"] == 1


def _publish_ip_package(packages: PromptPackageService, *, fair_draw: bool) -> None:
    draft = packages.create_draft("cartoon", None)
    package = {
        "theme": "cartoon",
        "base_prompt": "logo",
        "dimensions": [{
            "id": "subject-action",
            "name_zh": "主体与动作",
            "fair_draw": fair_draw,
            "options": [
                {"id": opt_id, "name_zh": opt_id, "prompt_fragment": opt_id, "enabled": True}
                for opt_id in ["ip1", "ip2", "ip3", "ip4"]
            ],
        }],
        "template": ["base_prompt", "dimensions"],
    }
    saved = packages.save_draft("cartoon", draft["version"], package)
    packages.publish("cartoon", saved["version"], "designer", "test")


def test_generation_fair_draw_records_stats_and_stays_unique_in_batch(tmp_path):
    store = PromptDataStore(tmp_path)
    packages = PromptPackageService(store)
    _publish_ip_package(packages, fair_draw=True)
    service = LogoGenerationService(store, packages, FakeProvider())
    job = service.start(GenerationRequest(theme="cartoon", app_name="Momo", count=4))
    picks = [output["selected_options"]["subject-action"] for output in job["outputs"]]
    assert sorted(picks) == ["ip1", "ip2", "ip3", "ip4"]
    payload = store.read_json(("draw-stats", "cartoon", "subject-action", FairDrawStore.app_key("Momo") + ".json"))
    assert payload["seq"] == 4
    assert set(payload["stats"]) == {"ip1", "ip2", "ip3", "ip4"}


def test_generation_without_fair_draw_does_not_write_draw_stats(tmp_path):
    store = PromptDataStore(tmp_path)
    packages = PromptPackageService(store)
    _publish_ip_package(packages, fair_draw=False)
    service = LogoGenerationService(store, packages, FakeProvider())
    service.start(GenerationRequest(theme="cartoon", app_name="Momo", count=2))
    stats_root = tmp_path / "draw-stats"
    assert not stats_root.exists() or not any(stats_root.rglob("*.json"))


def test_validate_package_keeps_fair_draw_flag():
    from core.logo_prompt_v2.schema import validate_package
    package = validate_package({
        "theme": "cartoon",
        "base_prompt": "logo",
        "dimensions": [{
            "id": "subject-action",
            "name_zh": "IP",
            "fair_draw": True,
            "options": [
                {"id": "a", "name_zh": "a", "prompt_fragment": "a", "enabled": True},
                {"id": "b", "name_zh": "b", "prompt_fragment": "b", "enabled": True},
            ],
        }],
        "template": ["base_prompt", "dimensions"],
    })
    assert package["dimensions"][0]["fair_draw"] is True
