"""Logo 生产：多 App 批次、产品文档跳过、生硬/LLM 双路径。"""

from core.logo_prompt_v2.generation import AppSpec, GenerationRequest, LogoGenerationService
from core.logo_prompt_v2.packages import PromptPackageService
from core.logo_prompt_v2.product_theme import ProductDocError
from core.logo_prompt_v2.provider import GeneratedImage
from core.logo_prompt_v2.store import PromptDataStore
from io import BytesIO
from PIL import Image


PNG_BYTES = BytesIO()
Image.new("RGB", (2, 2), "white").save(PNG_BYTES, format="PNG")


class RecordingProvider:
    def __init__(self):
        self.prompts = []

    def generate(self, prompt, reference_paths, size, count):
        self.prompts.append(prompt)
        return [GeneratedImage(PNG_BYTES.getvalue()) for _ in range(count)]


def _publish(packages: PromptPackageService, theme: str) -> None:
    draft = packages.create_draft(theme, None)
    saved = packages.save_draft(
        theme,
        draft["version"],
        {
            "theme": theme,
            "base_prompt": f"{theme} logo",
            "dimensions": [],
            "template": ["base_prompt", "product_context"],
        },
    )
    packages.publish(theme, saved["version"], "designer", "test")


def _service(tmp_path, **hooks):
    store = PromptDataStore(tmp_path)
    packages = PromptPackageService(store)
    _publish(packages, "word")
    _publish(packages, "beauty")
    provider = RecordingProvider()
    service = LogoGenerationService(store, packages, provider, **hooks)
    return service, provider


def test_direct_mode_appends_beauty_product_clause_from_doc(tmp_path):
    def read_doc(url):
        assert "feishu" in url
        return "植物养护产品文档正文，足够提炼。"

    def distill(content, theme):
        assert "植物养护" in content
        assert theme == "beauty"
        return "theme: plant care; suggested prop: potted plant; mood: fresh green"

    service, provider = _service(tmp_path, read_product_doc=read_doc, distill_theme=distill)
    job = service.start(GenerationRequest(
        theme="beauty",
        app_name="Momo",
        product_doc_url="https://example.feishu.cn/docx/abc",
        count=1,
        mode="direct",
    ))

    prompt = provider.prompts[0]
    assert "potted plant" in prompt
    assert "hands" in prompt.lower() or "surroundings" in prompt.lower()
    assert "only text" not in prompt.lower()
    assert job["apps"][0]["product_theme"].startswith("theme: plant care")
    assert job["status"] == "completed"


def test_direct_word_prompt_keeps_name_lock_after_style_and_product_clause(tmp_path):
    # 回归：生硬模式下，风格片段和产品主题句都排在 App 名后面。
    # 锁如果只出现在句首，模型仍会改画 Candy Pop 这类标题词。
    store = PromptDataStore(tmp_path)
    packages = PromptPackageService(store)
    draft = packages.create_draft("word", None)
    saved = packages.save_draft(
        "word",
        draft["version"],
        {
            "theme": "word",
            "base_prompt": "Create a polished app logo.",
            "dimensions": [{
                "id": "style",
                "name_zh": "风格",
                "options": [{
                    "id": "candy",
                    "name_zh": "Candy Pop",
                    "prompt_fragment": "1. Candy Pop: playful candy-inspired lettering",
                    "enabled": True,
                }],
            }],
            "template": ["product_context", "base_prompt", "dimensions"],
        },
    )
    packages.publish("word", saved["version"], "designer", "test")
    provider = RecordingProvider()

    def read_doc(url):
        return "产品文档正文"

    def distill(content, theme):
        assert theme == "word"
        return "theme: chat; suggested prop: sparkle; mood: warm"

    service = LogoGenerationService(
        store, packages, provider, read_product_doc=read_doc, distill_theme=distill,
    )
    service.start(GenerationRequest(
        theme="word",
        app_name="Artslf",
        product_doc_url="https://example.feishu.cn/docx/abc",
        count=1,
        mode="direct",
    ))

    prompt = provider.prompts[0]
    assert 'The only text in the image must be the app name "Artslf"' in prompt
    assert "A-r-t-s-l-f" in prompt
    assert not prompt.startswith("Artslf ")
    assert prompt.rfind("A-r-t-s-l-f") > prompt.find("Candy Pop")
    assert prompt.rfind("A-r-t-s-l-f") > prompt.rfind("Product theme")


def test_direct_cartoon_name_lock_follows_product_clause_and_reference(tmp_path):
    store = PromptDataStore(tmp_path)
    packages = PromptPackageService(store)
    draft = packages.create_draft("cartoon", None)
    saved = packages.save_draft(
        "cartoon",
        draft["version"],
        {
            "theme": "cartoon",
            "base_prompt": "Create a polished app logo.",
            "dimensions": [{
                "id": "style",
                "name_zh": "风格",
                "options": [{
                    "id": "candy",
                    "name_zh": "Candy Pop",
                    "prompt_fragment": "1. Candy Pop: playful candy-inspired lettering",
                    "enabled": True,
                }],
            }],
            "template": ["product_context", "base_prompt", "dimensions"],
        },
    )
    packages.publish("cartoon", saved["version"], "designer", "test")
    provider = RecordingProvider()

    def read_doc(url):
        return "产品文档正文"

    def distill(content, theme):
        assert theme == "cartoon"
        return "theme: chat; suggested prop: bubble; mood: warm"

    service = LogoGenerationService(
        store, packages, provider, read_product_doc=read_doc, distill_theme=distill,
    )
    reference = service.assets.ingest(PNG_BYTES.getvalue(), "image/png")
    service.start(GenerationRequest(
        theme="cartoon",
        app_name="Motivo",
        product_doc_url="https://example.feishu.cn/docx/abc",
        reference_asset_ids=[reference["asset_id"]],
        count=1,
        mode="direct",
    ))

    prompt = provider.prompts[0]
    assert 'The only text in the image must be the app name "Motivo"' in prompt
    assert "M-o-t-i-v-o" in prompt
    assert not prompt.startswith("Motivo ")
    assert prompt.rfind("M-o-t-i-v-o") > prompt.find("Candy Pop")
    assert prompt.rfind("M-o-t-i-v-o") > prompt.rfind("Tailor the scene to this product theme")
    assert prompt.rfind("M-o-t-i-v-o") > prompt.rfind("style/mood/composition references")


def test_llm_cartoon_keeps_name_lock_after_rewrite(tmp_path):
    store = PromptDataStore(tmp_path)
    packages = PromptPackageService(store)
    draft = packages.create_draft("cartoon", None)
    saved = packages.save_draft(
        "cartoon",
        draft["version"],
        {
            "theme": "cartoon",
            "base_prompt": "cartoon logo",
            "dimensions": [],
            "template": ["base_prompt", "product_context"],
        },
    )
    packages.publish("cartoon", saved["version"], "designer", "test")

    def rewrite(**kwargs):
        assert kwargs["theme"] == "cartoon"
        assert kwargs["app_name"] == "Motivo"
        return "REWRITTEN CARTOON PROMPT"

    provider = RecordingProvider()
    service = LogoGenerationService(store, packages, provider, rewrite_prompt=rewrite)
    service.start(GenerationRequest(
        theme="cartoon",
        app_name="Motivo",
        description="theme: chat; suggested prop: bubble; mood: warm",
        count=1,
        mode="llm",
    ))

    prompt = provider.prompts[0]
    assert prompt.startswith("REWRITTEN CARTOON PROMPT")
    assert 'The only text in the image must be the app name "Motivo"' in prompt
    assert "M-o-t-i-v-o" in prompt
    assert prompt.rfind("M-o-t-i-v-o") > prompt.find("REWRITTEN")


def test_batch_keeps_successful_app_when_other_product_doc_fails(tmp_path):
    def read_doc(url):
        if "bad" in url:
            raise ProductDocError("产品文档正文为空")
        return "可用文档"

    def distill(content, theme):
        return "theme: chat; suggested prop: phone; mood: warm"

    service, provider = _service(tmp_path, read_product_doc=read_doc, distill_theme=distill)
    job = service.start(GenerationRequest(
        count=1,
        mode="direct",
        apps=(
            AppSpec(theme="word", app_name="Ok", product_doc_url="https://example.feishu.cn/docx/good"),
            AppSpec(theme="word", app_name="Bad", product_doc_url="https://example.feishu.cn/docx/bad"),
        ),
    ))

    assert job["status"] == "partial"
    names = {item["app_name"]: item["status"] for item in job["apps"]}
    assert names["Ok"] == "completed"
    assert names["Bad"] == "failed"
    assert "产品文档" in (job["apps"][1].get("error") or {}).get("message", "")
    assert len(provider.prompts) == 1
    assert "Ok" in provider.prompts[0]


def test_batch_two_apps_produce_separate_outputs(tmp_path):
    service, provider = _service(tmp_path)
    job = service.start(GenerationRequest(
        count=2,
        apps=(
            AppSpec(theme="word", app_name="Alpha"),
            AppSpec(theme="beauty", app_name="Beta"),
        ),
    ))

    assert job["status"] == "completed"
    assert [item["app_name"] for item in job["apps"]] == ["Alpha", "Beta"]
    assert job["apps"][0]["theme"] == "word"
    assert job["apps"][1]["theme"] == "beauty"
    assert len(job["apps"][0]["outputs"]) == 2
    assert len(job["apps"][1]["outputs"]) == 2
    assert len(job["outputs"]) == 4
    assert {out["app_name"] for out in job["outputs"]} == {"Alpha", "Beta"}
    assert any("Alpha" in prompt for prompt in provider.prompts)
    assert any("Beta" in prompt for prompt in provider.prompts)


def test_llm_mode_sends_rewritten_prompt_to_provider(tmp_path):
    def rewrite(**kwargs):
        assert kwargs["compiled_prompt"]
        assert kwargs["app_name"] == "Momo"
        assert "plant care" in kwargs["product_theme"]
        return "REWRITTEN PROMPT FOR MOMO"

    service, provider = _service(tmp_path, rewrite_prompt=rewrite)
    job = service.start(GenerationRequest(
        theme="word",
        app_name="Momo",
        description="theme: plant care; suggested prop: leaf; mood: fresh green",
        count=1,
        mode="llm",
    ))

    assert provider.prompts[0].startswith("REWRITTEN PROMPT FOR MOMO")
    assert 'The only text in the image must be the app name "Momo"' in provider.prompts[0]
    assert "M-o-m-o" in provider.prompts[0]
    assert provider.prompts[0].rfind("M-o-m-o") > provider.prompts[0].find("REWRITTEN")
    assert job["final_prompt"] == provider.prompts[0]
    assert job["mode"] == "llm"


def test_retry_single_failed_app_does_not_rerun_successes(tmp_path):
    def read_doc(url):
        if "bad" in url:
            raise ProductDocError("读不到")
        return "可用文档"

    def distill(content, theme):
        return "theme: ok; suggested prop: x; mood: y"

    service, provider = _service(tmp_path, read_product_doc=read_doc, distill_theme=distill)
    job = service.start(GenerationRequest(
        count=1,
        apps=(
            AppSpec(theme="word", app_name="Ok", product_doc_url="https://example.feishu.cn/docx/good"),
            AppSpec(theme="word", app_name="Bad", product_doc_url="https://example.feishu.cn/docx/bad"),
        ),
    ))
    first_ok_asset = job["apps"][0]["outputs"][0]["asset_id"]

    def read_doc_later(url):
        return "修复后的文档"

    service._read_product_doc = read_doc_later
    retried = service.retry(job["job_id"], app_index=1)

    assert retried["retry_of"] == job["job_id"]
    assert retried["apps"][0]["app_name"] == "Bad"
    assert retried["apps"][0]["status"] == "completed"
    # 原任务里成功的 App 不应被重跑进新任务
    assert [item["app_name"] for item in retried["apps"]] == ["Bad"]
    persisted = service.get(job["job_id"])
    assert persisted["apps"][0]["outputs"][0]["asset_id"] == first_ok_asset
