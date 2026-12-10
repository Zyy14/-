from __future__ import annotations

import hashlib
import random
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from PIL import Image
from io import BytesIO

from .compiler import compile_prompt, uses_name_lock, word_name_lock
from .contracts import PromptContractError
from .fair_draw import FairDrawStore
from .packages import PromptPackageService
from .product_theme import (
    ProductDocError,
    distill_product_theme,
    product_clause,
    read_product_doc_text,
    rewrite_image_prompt,
)
from .provider import OpenAILogoProvider
from .assets import KIND_GENERATED, AssetStore
from .store import PromptDataStore


@dataclass(frozen=True)
class AppSpec:
    theme: str
    app_name: str = ""
    description: str = ""
    logo_requirement: str = ""
    product_doc_url: str = ""
    selections: dict | None = None
    reference_asset_ids: list[str] | None = None
    revision_id: str | None = None


@dataclass(frozen=True)
class GenerationRequest:
    theme: str = ""
    app_name: str = ""
    description: str = ""
    logo_requirement: str = ""
    selections: dict | None = None
    count: int = 1
    size: str = "1024x1024"
    reference_asset_ids: list[str] | None = None
    revision_id: str | None = None
    mode: str = "direct"
    apps: tuple[AppSpec, ...] | None = None
    product_doc_url: str = ""


# 有参考图时走 OpenAI /images/edits，这个接口字面语义是「编辑这张图」——没有额外
# 说明的话，模型很容易直接在参考图上做局部修改/复用原图元素，而不是「参考它的风格
# 去创作一个全新 Logo」。这句话只在附了参考图时追加到最终 Prompt 末尾，没有参考图
# （走 /images/generations，纯文生图）时不受影响。
_REFERENCE_GUIDANCE = (
    " Note: the attached image(s) are style/mood/composition references only — use them for "
    "inspiration (color, shape language, overall feel), not as a base to edit. Create a "
    "brand-new, original logo design; do not reproduce, crop, or directly reuse the reference "
    "image's content or exact composition."
)


class LogoGenerationService:
    def __init__(
        self,
        store: PromptDataStore,
        packages: PromptPackageService,
        assets=None,
        provider=None,
        *,
        read_product_doc=None,
        distill_theme=None,
        rewrite_prompt=None,
        fair_draws=None,
    ) -> None:
        # Keep the old (store, packages, provider) construction valid during rollout.
        if assets is not None and not isinstance(assets, AssetStore) and provider is None:
            provider, assets = assets, None
        self.store = store
        self.packages = packages
        self.assets = assets or AssetStore(store)
        self.provider = provider or OpenAILogoProvider()
        self._read_product_doc = read_product_doc or read_product_doc_text
        self._distill_theme = distill_theme or distill_product_theme
        self._rewrite_prompt = rewrite_prompt or rewrite_image_prompt
        self.fair_draws = fair_draws or FairDrawStore(self.store)

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def _write(self, record: dict) -> dict:
        self.store.write_json(("generation-jobs", f"{record['job_id']}.json"), record)
        return record

    def _transition(self, record: dict, status: str, error: str | None = None) -> None:
        record["status"] = status
        record.setdefault("transitions", []).append({"status": status, "at": self._now()})
        if error:
            record["error"] = {"message": error}
        self._write(record)

    @staticmethod
    def _normalize_apps(request: GenerationRequest) -> list[AppSpec]:
        if request.apps:
            return list(request.apps)
        return [AppSpec(
            theme=request.theme,
            app_name=request.app_name,
            description=request.description,
            logo_requirement=request.logo_requirement,
            product_doc_url=request.product_doc_url,
            selections=request.selections,
            reference_asset_ids=request.reference_asset_ids,
            revision_id=request.revision_id,
        )]

    def _active_for(self, app: AppSpec, request: GenerationRequest) -> dict:
        revision_id = app.revision_id
        if not revision_id and request.revision_id and app.theme == request.theme:
            revision_id = request.revision_id
        if revision_id:
            return self.store.read_json(("packages", app.theme, "revisions", f"{revision_id}.json"))
        return self.packages.active(app.theme)

    @staticmethod
    def _randomizable_dimensions(package: dict, pinned: dict) -> dict[str, list[str]]:
        """找出没被用户显式指定（pinned）、且有 ≥2 个启用选项的维度。

        这些维度会在每张图的生成过程中独立重新随机取值，而不是整批生成共用
        同一个（此前总是取第一个启用选项的）编译结果——否则「生成数量」调大
        只会拿同一张 Prompt 反复出图，起不到探索不同维度组合的作用。
        """
        result: dict[str, list[str]] = {}
        for dimension in package.get("dimensions", []):
            dim_id = dimension.get("id")
            if not dim_id or dim_id in pinned:
                continue
            option_ids = [
                option["id"] for option in dimension.get("options", [])
                if option.get("enabled", True)
            ]
            if len(option_ids) >= 2:
                result[dim_id] = option_ids
        return result

    @staticmethod
    def _draw_without_immediate_repeat(bags: dict[str, list[str]], dim_id: str, option_ids: list[str]) -> str:
        """从「洗牌袋」里为某个可随机维度取一个值。

        纯 random.choice 是有放回抽取，同一批里同一维度完全可能连续抽到同一个选项，
        甚至张数不多也会撞车。这里改成「洗牌袋」：把该维度全部选项洗牌后放进袋子，
        每次从袋尾弹出一个；只要批次张数不超过选项数，这一轮内保证不重复、且覆盖
        全部选项。袋子耗尽（张数超过选项数）才重新洗牌补满，继续随机抽——不是简单
        按固定顺序轮询（round-robin）重来一遍，下一轮的顺序依然是重新随机洗出来的。
        """
        bag = bags.get(dim_id)
        if not bag:
            bag = list(option_ids)
            random.shuffle(bag)
            bags[dim_id] = bag
        return bag.pop()

    def _resolve_product_theme(self, app: AppSpec, mode: str) -> str:
        url = (app.product_doc_url or "").strip()
        if url:
            text = self._read_product_doc(url)
            summary = self._distill_theme(text, app.theme)
            if not summary:
                raise ProductDocError("产品文档提炼失败")
            return summary
        if mode == "llm":
            return (app.description or "").strip()
        return ""

    def _prompt_for_output(self, compiled, app: AppSpec, mode: str, product_theme: str, has_reference: bool) -> str:
        prompt = compiled.prompt
        if mode == "llm":
            prompt = self._rewrite_prompt(
                compiled_prompt=prompt,
                theme=app.theme,
                app_name=app.app_name,
                product_theme=product_theme,
            )
        elif product_theme:
            prompt = prompt + product_clause(app.theme, product_theme)
        if has_reference:
            prompt = prompt + _REFERENCE_GUIDANCE
        # 产品主题句和参考图说明会接在编译结果后面。名字锁必须留在
        # 真正发给生图模型的句子末尾，否则后文标题词仍会盖过 App 名。
        if uses_name_lock(app.theme):
            lock = word_name_lock(app.app_name)
            if lock and not prompt.endswith(lock):
                prompt = f"{prompt} {lock}".strip()
        return prompt

    def _run_app(self, record: dict, entry: dict, app: AppSpec, request: GenerationRequest) -> None:
        mode = request.mode or "direct"
        active = self._active_for(app, request)
        entry["revision_id"] = active["revision_id"]
        entry["package_hash"] = active.get("package_hash")
        product_theme = self._resolve_product_theme(app, mode)
        entry["product_theme"] = product_theme
        pinned = dict(app.selections or {})
        randomizable = self._randomizable_dimensions(active["package"], pinned)
        fair_ids = {
            str(dimension.get("id"))
            for dimension in active["package"].get("dimensions", [])
            if dimension.get("fair_draw") and dimension.get("id") in randomizable
        }
        entry["randomized_dimensions"] = sorted(randomizable.keys())
        # 走产品文档时不把长文塞进 product_context，摘要只走 product_clause / LLM 改写。
        inputs = {
            "app_name": app.app_name,
            "description": "" if (app.product_doc_url or "").strip() else app.description,
            "logo_requirement": "" if (app.product_doc_url or "").strip() else app.logo_requirement,
        }
        references = list(app.reference_asset_ids or [])
        entry["reference_asset_ids"] = references
        reference_paths = []
        for asset_id in references:
            _, path = self.assets.locate(asset_id)
            reference_paths.append(path)
        bags: dict[str, list[str]] = {}
        planned: list[tuple[int, object, str]] = []
        count = max(1, int(request.count))
        package_hash = str(active.get("package_hash") or "")
        fair_picks = {
            dim_id: self.fair_draws.draw_batch(
                app.theme, dim_id, app.app_name, package_hash, option_ids, count,
            )
            for dim_id, option_ids in randomizable.items()
            if dim_id in fair_ids
        }
        for index in range(1, count + 1):
            iter_selections = dict(pinned)
            for dim_id, option_ids in randomizable.items():
                if dim_id in fair_picks:
                    iter_selections[dim_id] = fair_picks[dim_id][index - 1]
                else:
                    iter_selections[dim_id] = self._draw_without_immediate_repeat(bags, dim_id, option_ids)
            compiled = compile_prompt(active["package"], inputs, iter_selections)
            prompt_for_provider = self._prompt_for_output(
                compiled, app, mode, product_theme, bool(reference_paths),
            )
            planned.append((index, compiled, prompt_for_provider))

        item_errors: list[str] = []
        successes: dict[int, tuple] = {}
        write_lock = threading.Lock()
        app_index = entry["index"]

        def _render_one(index: int, compiled, prompt_for_provider: str) -> dict:
            images = self.provider.generate(prompt_for_provider, reference_paths, request.size, 1)
            metadata = self.assets.ingest(images[0].data, "image/png", kind=KIND_GENERATED)
            return {
                "asset_id": metadata["asset_id"], "index": index,
                "extension": metadata["extension"],
                "provider": images[0].provider, "model": images[0].model,
                "prompt": prompt_for_provider, "selected_options": compiled.selected_options,
                "app_name": app.app_name, "app_index": app_index,
            }

        workers = max(1, min(int(request.count), 8))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            future_map = {
                pool.submit(_render_one, index, compiled, prompt): (index, compiled, prompt)
                for index, compiled, prompt in planned
            }
            for fut in as_completed(future_map):
                index, compiled, prompt = future_map[fut]
                try:
                    output = fut.result()
                except Exception as item_exc:  # noqa: BLE001 - 单张失败不阻断整批
                    with write_lock:
                        item_errors.append(f"第 {index} 张：{item_exc}")
                        self._write(record)
                    continue
                with write_lock:
                    entry["outputs"].append(output)
                    entry["outputs"].sort(key=lambda item: item["index"])
                    record["outputs"].append(output)
                    record["outputs"].sort(key=lambda item: (item.get("app_index", 0), item["index"]))
                    successes[index] = (compiled, prompt)
                    self._write(record)
        if successes:
            first_index = min(successes)
            first_result, first_prompt = successes[first_index]
            entry["final_prompt"] = first_prompt
            entry["selected_options"] = first_result.selected_options
            entry["source_trace"] = first_result.source_trace
            if "final_prompt" not in record:
                record["final_prompt"] = first_prompt
                record["selected_options"] = first_result.selected_options
                record["source_trace"] = first_result.source_trace
                record["revision_id"] = active["revision_id"]
                record["package_hash"] = active.get("package_hash")
                record["randomized_dimensions"] = entry["randomized_dimensions"]
        if not entry["outputs"]:
            raise RuntimeError("；".join(item_errors) or "image provider returned no image")
        entry["status"] = "completed" if not item_errors else "partial"
        if item_errors:
            entry["error"] = {"message": "；".join(item_errors)}
        self._write(record)

    def start(self, request: GenerationRequest) -> dict:
        apps = self._normalize_apps(request)
        first_active = self._active_for(apps[0], request)
        job_id = f"gen_{uuid4().hex}"
        first = apps[0]
        references = list(first.reference_asset_ids or request.reference_asset_ids or [])
        record = {
            "job_id": job_id,
            "status": "queued",
            "theme": first.theme,
            "revision_id": first_active["revision_id"],
            "package_hash": first_active.get("package_hash"),
            "reference_asset_ids": references,
            "count": request.count,
            "size": request.size,
            "mode": request.mode or "direct",
            "selected_options": dict(first.selections or request.selections or {}),
            "app_name": first.app_name,
            "description": first.description,
            "logo_requirement": first.logo_requirement,
            "product_doc_url": first.product_doc_url,
            "outputs": [],
            "apps": [],
            "transitions": [{"status": "queued", "at": self._now()}],
        }
        self._write(record)
        try:
            self._transition(record, "compiling")
            self._transition(record, "generating")
            app_errors: list[str] = []
            for index, app in enumerate(apps):
                entry = {
                    "index": index,
                    "theme": app.theme,
                    "app_name": app.app_name,
                    "description": app.description,
                    "logo_requirement": app.logo_requirement,
                    "product_doc_url": app.product_doc_url,
                    "selections": dict(app.selections or {}),
                    "reference_asset_ids": list(app.reference_asset_ids or []),
                    "revision_id": app.revision_id or "",
                    "status": "generating",
                    "outputs": [],
                }
                record["apps"].append(entry)
                self._write(record)
                try:
                    self._run_app(record, entry, app, request)
                except (ProductDocError, FileNotFoundError, RuntimeError) as exc:
                    entry["status"] = "failed"
                    message = (
                        "该主题尚未发布 Prompt 版本"
                        if isinstance(exc, FileNotFoundError)
                        else str(exc)
                    )
                    entry["error"] = {"message": message}
                    app_errors.append(f"{app.app_name or f'App {index + 1}'}：{message}")
                    self._write(record)
            if not record["outputs"]:
                raise RuntimeError("；".join(app_errors) or "image provider returned no image")
            failed = [item for item in record["apps"] if item.get("status") != "completed"]
            status = "completed" if not failed else "partial"
            messages = []
            for item in record["apps"]:
                if item.get("status") == "completed":
                    continue
                err = (item.get("error") or {}).get("message") or ""
                if not err:
                    continue
                if len(record["apps"]) == 1:
                    messages.append(err)
                else:
                    messages.append(f"{item.get('app_name') or 'App'}：{err}")
            self._transition(record, status, None if not messages else "；".join(messages))
        except Exception as exc:  # noqa: BLE001 - persist failures for polling clients
            self._transition(record, "failed", str(exc))
            # 失败记录已经带着真实 job_id 落盘了；把 job_id 挂到异常对象上，让路由层能把它
            # 一起返回给前端，否则前端拿不到 id，POST .../retry 接口形同虚设（无法触达）。
            exc.job_id = job_id
            raise
        return record

    def get(self, job_id: str) -> dict:
        return self.store.read_json(("generation-jobs", f"{job_id}.json"))

    _HISTORY_LIMIT = 50

    @staticmethod
    def _summary(record: dict) -> dict:
        transitions = record.get("transitions") or []
        created_at = ""
        if transitions and isinstance(transitions[0], dict):
            created_at = str(transitions[0].get("at") or "")
        apps = record.get("apps") or []
        return {
            "job_id": record.get("job_id"),
            "status": record.get("status"),
            "theme": record.get("theme") or "",
            "app_name": record.get("app_name") or "",
            "count": int(record.get("count") or 0),
            "output_count": len(record.get("outputs") or []),
            "created_at": created_at,
            "mode": record.get("mode") or "direct",
            "app_count": len(apps) if apps else 1,
        }

    def list(self, *, limit: int = _HISTORY_LIMIT) -> list[dict]:
        root = self.store.root / "generation-jobs"
        if not root.is_dir():
            return []
        summaries = []
        for path in root.glob("gen_*.json"):
            try:
                record = self.store.read_json(("generation-jobs", path.name))
            except (FileNotFoundError, PromptContractError):
                continue
            if not isinstance(record.get("job_id"), str):
                continue
            summaries.append(self._summary(record))
        summaries.sort(key=lambda item: item.get("created_at") or "", reverse=True)
        return summaries[: max(0, int(limit))]

    def cancel(self, job_id: str) -> dict:
        record = self.get(job_id)
        if record["status"] == "cancelled":
            raise ValueError("job is already terminal")
        self._transition(record, "cancelled")
        return record

    @staticmethod
    def _app_spec_from_entry(entry: dict, record: dict) -> AppSpec:
        return AppSpec(
            theme=entry.get("theme") or record.get("theme") or "",
            app_name=entry.get("app_name") or "",
            description=entry.get("description") or "",
            logo_requirement=entry.get("logo_requirement") or "",
            product_doc_url=entry.get("product_doc_url") or "",
            selections=entry.get("selections") or {},
            reference_asset_ids=entry.get("reference_asset_ids") or [],
            revision_id=entry.get("revision_id") or None,
        )

    def _apps_from_record(self, record: dict) -> list[AppSpec]:
        entries = record.get("apps") or []
        if entries:
            return [self._app_spec_from_entry(entry, record) for entry in entries]
        return [AppSpec(
            theme=record.get("theme") or "",
            app_name=record.get("app_name") or "",
            description=record.get("description") or "",
            logo_requirement=record.get("logo_requirement") or "",
            product_doc_url=record.get("product_doc_url") or "",
            selections=record.get("selected_options") or {},
            reference_asset_ids=record.get("reference_asset_ids") or [],
            revision_id=record.get("revision_id"),
        )]

    def retry(self, job_id: str, app_index: int | None = None) -> dict:
        record = self.get(job_id)
        if record["status"] not in {"failed", "cancelled", "completed", "partial"}:
            raise ValueError("job is not terminal")
        apps = self._apps_from_record(record)
        if app_index is not None:
            if app_index < 0 or app_index >= len(apps):
                raise ValueError("app_index is out of range")
            apps = [apps[app_index]]
        first = apps[0]
        request = GenerationRequest(
            theme=first.theme,
            app_name=first.app_name,
            description=first.description,
            logo_requirement=first.logo_requirement,
            selections=first.selections,
            count=max(1, int(record.get("count") or len(record.get("outputs") or []))),
            size=record.get("size") or "1024x1024",
            reference_asset_ids=first.reference_asset_ids,
            revision_id=first.revision_id if len(apps) == 1 else None,
            mode=record.get("mode") or "direct",
            apps=tuple(apps),
            product_doc_url=first.product_doc_url,
        )
        retried = self.start(request)
        retried["retry_of"] = job_id
        self._write(retried)
        return retried
