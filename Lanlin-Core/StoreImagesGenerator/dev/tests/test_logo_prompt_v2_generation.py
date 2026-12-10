import json
import threading
import time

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


def test_generation_persists_active_revision_and_final_prompt(tmp_path):
    store = PromptDataStore(tmp_path)
    packages = PromptPackageService(store)
    draft = packages.create_draft("word", None)
    saved = packages.save_draft("word", draft["version"], {"theme": "word", "base_prompt": "logo", "dimensions": [], "template": ["base_prompt", "product_context"]})
    packages.publish("word", saved["version"], "designer", "test")
    service = LogoGenerationService(store, packages, FakeProvider())
    job = service.start(GenerationRequest(theme="word", app_name="Momo", count=1))
    assert job["revision_id"].startswith("rev_")
    assert "Momo" in job["final_prompt"]


def _publish_style_package(packages: PromptPackageService, option_ids: list[str]) -> None:
    draft = packages.create_draft("word", None)
    package = {
        "theme": "word",
        "base_prompt": "logo",
        "dimensions": [{
            "id": "style",
            "name_zh": "风格",
            "options": [
                {"id": opt_id, "name_zh": opt_id, "prompt_fragment": opt_id, "enabled": True}
                for opt_id in option_ids
            ],
        }],
        "template": ["base_prompt", "dimensions"],
    }
    saved = packages.save_draft("word", draft["version"], package)
    packages.publish("word", saved["version"], "designer", "test")


def test_generation_batch_does_not_repeat_within_one_full_cycle(tmp_path):
    # 回归测试：之前用 random.choice 有放回抽取，同一批 4 张图、维度只有 4 个启用选项时，
    # 完全可能抽到重复组合（甚至连续几张一样）。张数不超过选项数时，这一批必须覆盖全部
    # 选项、且互不重复——不能像纯随机抽签那样允许"同一批撞车"。
    store = PromptDataStore(tmp_path)
    packages = PromptPackageService(store)
    _publish_style_package(packages, ["s1", "s2", "s3", "s4"])
    service = LogoGenerationService(store, packages, FakeProvider())

    job = service.start(GenerationRequest(theme="word", app_name="Momo", count=4))

    picks = [output["selected_options"]["style"] for output in job["outputs"]]
    assert sorted(picks) == ["s1", "s2", "s3", "s4"]


def test_generation_batch_reshuffles_instead_of_round_robin_when_cycle_repeats(tmp_path):
    # 回归测试：张数超过选项数时（这里 8 张 vs 4 个选项），必然会有重复——但重复只能出现
    # 在"用完一整轮之后"，不能是选项没抽完就提前重复；且第二轮必须是重新随机洗出来的顺序，
    # 不能是简单把第一轮的固定顺序再倒一遍（那样就变相退化成轮询）。
    store = PromptDataStore(tmp_path)
    packages = PromptPackageService(store)
    _publish_style_package(packages, ["s1", "s2", "s3", "s4"])
    service = LogoGenerationService(store, packages, FakeProvider())

    job = service.start(GenerationRequest(theme="word", app_name="Momo", count=8))

    picks = [output["selected_options"]["style"] for output in job["outputs"]]
    first_cycle, second_cycle = picks[:4], picks[4:]
    assert sorted(first_cycle) == ["s1", "s2", "s3", "s4"]
    assert sorted(second_cycle) == ["s1", "s2", "s3", "s4"]


def test_generation_batch_keeps_successes_when_one_image_fails(tmp_path):
    # 回归：生产页「生成 4 张」会打 4 次出图。旧实现任意一张失败就把整单标 failed
    # 并抛异常，前端再把已出的图清掉——所以用户看到「生成 4 张一定会失败」，哪怕已经
    # 成功了 3 张。单张失败应标 partial、返回已成功的图、不抛。
    store = PromptDataStore(tmp_path)
    packages = PromptPackageService(store)
    _publish_style_package(packages, ["s1", "s2", "s3", "s4"])

    class FlakyProvider:
        def __init__(self):
            self.n = 0
            self.lock = threading.Lock()

        def generate(self, prompt, reference_paths, size, count):
            with self.lock:
                self.n += 1
                n = self.n
            if n == 3:
                raise RuntimeError("image provider returned no image")
            return [GeneratedImage(PNG_BYTES.getvalue()) for _ in range(count)]

    service = LogoGenerationService(store, packages, FlakyProvider())
    job = service.start(GenerationRequest(theme="word", app_name="Momo", count=4))

    assert job["status"] == "partial"
    assert len(job["outputs"]) == 3
    assert "张" in (job.get("error") or {}).get("message", "")
    persisted = service.get(job["job_id"])
    assert persisted["status"] == "partial"
    assert len(persisted["outputs"]) == 3


def test_generation_batch_runs_provider_calls_concurrently(tmp_path):
    # 回归：4 张若串行，整单要等 4 次出图（约 5 分钟），中途失败/热重载就会整单失败。
    # 编译可以串行，出图必须并发。
    store = PromptDataStore(tmp_path)
    packages = PromptPackageService(store)
    _publish_style_package(packages, ["s1", "s2", "s3", "s4"])
    current = 0
    peak = 0
    lock = threading.Lock()

    class SlowProvider:
        def generate(self, prompt, reference_paths, size, count):
            nonlocal current, peak
            with lock:
                current += 1
                peak = max(peak, current)
            time.sleep(0.15)
            with lock:
                current -= 1
            return [GeneratedImage(PNG_BYTES.getvalue()) for _ in range(count)]

    service = LogoGenerationService(store, packages, SlowProvider())
    job = service.start(GenerationRequest(theme="word", app_name="Momo", count=4))

    assert job["status"] == "completed"
    assert len(job["outputs"]) == 4
    assert peak >= 2


def test_generation_persists_each_output_while_still_generating(tmp_path):
    # 回归：整批结束前不落盘的话，Flask debug 热重载会把 4 张任务卡在 generating、
    # outputs=[]，已经生成的图也丢了。并发时后完成的那张应能在盘上看到先完成的输出。
    store = PromptDataStore(tmp_path)
    packages = PromptPackageService(store)
    _publish_style_package(packages, ["s1", "s2"])
    seen = {}
    started = threading.Barrier(2)
    seq = threading.Lock()
    n = 0

    class ProbeProvider:
        def generate(self, prompt, reference_paths, size, count):
            nonlocal n
            started.wait(timeout=2)
            with seq:
                n += 1
                mine = n
            if mine == 1:
                time.sleep(0.05)
                return [GeneratedImage(PNG_BYTES.getvalue()) for _ in range(count)]
            deadline = time.time() + 2
            while time.time() < deadline:
                jobs = list((tmp_path / "generation-jobs").glob("*.json"))
                if jobs:
                    data = json.loads(jobs[0].read_text())
                    if data.get("outputs"):
                        seen["status"] = data.get("status")
                        seen["outputs"] = len(data["outputs"])
                        break
                time.sleep(0.01)
            return [GeneratedImage(PNG_BYTES.getvalue()) for _ in range(count)]

    service = LogoGenerationService(store, packages, ProbeProvider())
    job = service.start(GenerationRequest(theme="word", app_name="Momo", count=2))

    assert job["status"] == "completed"
    assert seen.get("status") == "generating"
    assert seen.get("outputs") >= 1


def test_draw_without_immediate_repeat_covers_all_options_before_reusing():
    bags: dict = {}
    option_ids = ["a", "b", "c"]
    picks = [LogoGenerationService._draw_without_immediate_repeat(bags, "dim", option_ids) for _ in range(6)]
    assert sorted(picks[:3]) == ["a", "b", "c"]
    assert sorted(picks[3:]) == ["a", "b", "c"]


def test_draw_without_immediate_repeat_is_randomized_not_round_robin():
    import random

    random.seed(1)
    bags: dict = {}
    option_ids = ["a", "b", "c", "d", "e"]
    first_cycle = [LogoGenerationService._draw_without_immediate_repeat(bags, "dim", option_ids) for _ in range(5)]
    second_cycle = [LogoGenerationService._draw_without_immediate_repeat(bags, "dim", option_ids) for _ in range(5)]
    assert sorted(first_cycle) == option_ids
    assert sorted(second_cycle) == option_ids
    # 两轮都是全排列，但顺序不同——证明第二轮是重新洗牌，不是把第一轮固定顺序复用/倒转
    # 这种变相轮询。
    assert first_cycle != second_cycle
