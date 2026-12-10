from io import BytesIO

import pytest
from PIL import Image

from core.logo_prompt_v2.assets import AssetStore
from core.logo_prompt_v2.generation import GenerationRequest, LogoGenerationService
from core.logo_prompt_v2.packages import PromptPackageService
from core.logo_prompt_v2.provider import GeneratedImage
from core.logo_prompt_v2.store import PromptDataStore


def _png_bytes(color="white"):
    stream = BytesIO()
    Image.new("RGB", (3, 3), color).save(stream, format="PNG")
    return stream.getvalue()


class FakeProvider:
    def __init__(self):
        self.calls = []

    def generate(self, prompt, reference_paths, size, count):
        self.calls.append((prompt, list(reference_paths), size, count))
        return [GeneratedImage(_png_bytes("white")) for _ in range(count)]


def _service(tmp_path):
    store = PromptDataStore(tmp_path)
    packages = PromptPackageService(store)
    draft = packages.create_draft("word", None)
    saved = packages.save_draft(
        "word",
        draft["version"],
        {
            "theme": "word",
            "base_prompt": "logo",
            "dimensions": [],
            "template": ["base_prompt", "product_context"],
        },
    )
    packages.publish("word", saved["version"], "designer", "test")
    provider = FakeProvider()
    return LogoGenerationService(store, packages, AssetStore(store), provider), provider


def test_generation_persists_transitions_provenance_and_reference_asset(tmp_path):
    service, provider = _service(tmp_path)
    reference = service.assets.ingest(_png_bytes("red"), "image/png")

    job = service.start(
        GenerationRequest(
            theme="word",
            app_name="Momo",
            count=1,
            reference_asset_ids=[reference["asset_id"]],
        )
    )

    assert job["status"] == "completed"
    assert job["revision_id"].startswith("rev_")
    assert "Momo" in job["final_prompt"]
    assert job["reference_asset_ids"] == [reference["asset_id"]]
    assert job["outputs"][0]["asset_id"].startswith("asset_")
    assert job["transitions"][0]["status"] == "queued"
    assert job["transitions"][-1]["status"] == "completed"
    assert str(provider.calls[0][1][0]).endswith(".png")
    output_id = job["outputs"][0]["asset_id"]
    assert (tmp_path / "assets" / "generated" / f"{output_id}.png").is_file()
    assert not (tmp_path / "assets" / f"{output_id}.png").exists()
    assert (tmp_path / "assets" / f"{reference['asset_id']}.png").is_file()


def test_generation_cancel_and_retry_pin_original_revision(tmp_path):
    service, _ = _service(tmp_path)
    job = service.start(GenerationRequest(theme="word", count=1))
    active = service.packages.active("word")
    draft = service.packages.create_draft("word", None)
    saved = service.packages.save_draft(
        "word",
        draft["version"],
        {"theme": "word", "base_prompt": "new logo", "dimensions": [], "template": ["base_prompt"]},
    )
    service.packages.publish("word", saved["version"], "designer", "new revision")
    cancelled = service.cancel(job["job_id"])
    assert cancelled["status"] == "cancelled"
    with pytest.raises(ValueError, match="terminal"):
        service.cancel(job["job_id"])
    retry = service.retry(job["job_id"])
    assert retry["retry_of"] == job["job_id"]
    assert retry["revision_id"] == active["revision_id"]


def test_retry_preserves_app_name_description_and_logo_requirement(tmp_path):
    # 回归测试：retry() 此前重建 GenerationRequest 时没有回填 app_name/description/
    # logo_requirement（因为 start() 从未把它们存进 job 记录），重试后的 final_prompt
    # 会静默丢失产品上下文。
    service, _ = _service(tmp_path)
    job = service.start(GenerationRequest(
        theme="word", app_name="Momo", description="冥想 App", logo_requirement="配色柔和", count=1,
    ))
    assert "Momo" in job["final_prompt"]
    assert "冥想 App" in job["final_prompt"]

    retried = service.retry(job["job_id"])
    assert "Momo" in retried["final_prompt"]
    assert "冥想 App" in retried["final_prompt"]
    assert retried["app_name"] == "Momo"
    assert retried["description"] == "冥想 App"


def test_failed_generation_exception_carries_job_id_for_retry(tmp_path):
    # 回归测试：生成失败时，job 记录已经带真实 job_id 落盘，但异常对象本身此前不带
    # job_id，导致路由层的失败响应体拿不到它——前端无法定位失败任务触发 retry。
    class BoomProvider:
        def generate(self, prompt, reference_paths, size, count):
            raise RuntimeError("provider exploded")

    store = PromptDataStore(tmp_path)
    packages = PromptPackageService(store)
    draft = packages.create_draft("word", None)
    saved = packages.save_draft("word", draft["version"], {"theme": "word", "base_prompt": "logo", "dimensions": [], "template": ["base_prompt"]})
    packages.publish("word", saved["version"], "designer", "test")
    service = LogoGenerationService(store, packages, AssetStore(store), BoomProvider())

    with pytest.raises(RuntimeError) as exc_info:
        service.start(GenerationRequest(theme="word", count=1))

    job_id = exc_info.value.job_id
    assert job_id.startswith("gen_")
    assert service.get(job_id)["status"] == "failed"


def test_generation_lists_recent_jobs_newest_first_without_prompts(tmp_path):
    service, _ = _service(tmp_path)
    older = service.start(GenerationRequest(theme="word", app_name="Alpha", count=1))
    newer = service.start(GenerationRequest(theme="word", app_name="Beta", count=1))

    listed = service.list()

    assert [item["job_id"] for item in listed] == [newer["job_id"], older["job_id"]]
    assert listed[0]["app_name"] == "Beta"
    assert listed[0]["theme"] == "word"
    assert listed[0]["status"] == "completed"
    assert listed[0]["count"] == 1
    assert listed[0]["output_count"] == 1
    assert listed[0]["created_at"]
    assert "final_prompt" not in listed[0]
    assert "outputs" not in listed[0]


def test_generation_list_skips_unreadable_job_files(tmp_path):
    service, _ = _service(tmp_path)
    good = service.start(GenerationRequest(theme="word", app_name="Ok", count=1))
    junk = tmp_path / "generation-jobs" / "gen_notjson.json"
    junk.write_text("{not json", encoding="utf-8")

    listed = service.list()

    assert [item["job_id"] for item in listed] == [good["job_id"]]
