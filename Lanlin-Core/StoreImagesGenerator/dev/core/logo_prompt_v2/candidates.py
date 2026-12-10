from __future__ import annotations

import logging
from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4

from .contracts import PromptContractError
from .store import PromptDataStore

logger = logging.getLogger(__name__)

# 每个 batch 的 versions/ 只保留最近这么多个历史版本文件（undo/redo 快照），
# 超出的从最老的编号开始清理。current.json（当前状态）不受影响，只是丢失更早
# 的 undo 能力。见 docs/superpowers/specs/2026-09-17-仓库资源治理-design.md。
_MAX_VERSIONS_PER_BATCH = 30


class CandidateBatchService:
    def __init__(self, store: PromptDataStore) -> None:
        self.store = store

    def _path(self, batch_id: str, *parts: str) -> tuple[str, ...]:
        return ("candidate-batches", batch_id, *parts)

    def _latest_version_snapshot(self, batch_id: str) -> dict | None:
        """读取该 batch versions/ 里编号最大的一份快照。没有可用文件时返回 None。"""
        versions_dir = self.store.root.joinpath("candidate-batches", batch_id, "versions")
        try:
            files = sorted(
                (p for p in versions_dir.glob("*.json") if p.stem.isdigit()),
                key=lambda p: int(p.stem),
            )
        except OSError as e:
            logger.warning(
                f"读取 Logo 候选历史版本失败（列目录，batch={batch_id}）：{type(e).__name__}: {e}"
            )
            return None
        if not files:
            return None
        try:
            return self.store.read_json(self._path(batch_id, "versions", files[-1].name))
        except (FileNotFoundError, OSError, PromptContractError) as e:
            logger.warning(
                f"读取 Logo 候选历史版本失败（{files[-1]}）：{type(e).__name__}: {e}"
            )
            return None

    def _restore_current(self, batch_id: str, value: dict) -> dict:
        self.store.write_json(self._path(batch_id, "current.json"), value)
        return value

    def _find_existing_batch_for_theme(self, theme: str) -> tuple[str, dict] | None:
        """在磁盘上找同主题、版本最高的已有 batch（current.json 或 versions 快照）。"""
        root = self.store.root / "candidate-batches"
        if not root.is_dir():
            return None
        best: tuple[int, int, str, dict] | None = None
        try:
            batch_dirs = [p for p in root.iterdir() if p.is_dir()]
        except OSError as e:
            logger.warning(f"扫描 Logo 候选批次失败：{type(e).__name__}: {e}")
            return None
        for batch_dir in batch_dirs:
            batch_id = batch_dir.name
            try:
                value = self.get(batch_id)
            except FileNotFoundError:
                value = self._latest_version_snapshot(batch_id)
            if not value or value.get("theme") != theme:
                continue
            score = (int(value.get("version") or 0), len(value.get("dimensions") or []))
            if best is None or score > best[:2]:
                best = (*score, batch_id, value)
        if best is None:
            return None
        return best[2], best[3]

    def _prune_versions(self, batch_id: str, keep: int = _MAX_VERSIONS_PER_BATCH) -> None:
        """只保留该 batch 最近 `keep` 个版本文件，超出的从最老编号开始删除。

        清理失败（如文件被占用）只记 warning，不阻断正常的版本写入流程——与
        仓库现有「辅助功能异常绝不阻断主流程」的约定一致。
        """
        versions_dir = self.store.root.joinpath("candidate-batches", batch_id, "versions")
        try:
            files = sorted(
                (p for p in versions_dir.glob("*.json") if p.stem.isdigit()),
                key=lambda p: int(p.stem),
            )
        except OSError as e:
            logger.warning(f"清理 Logo 候选历史版本失败（列目录，batch={batch_id}）：{type(e).__name__}: {e}")
            return
        excess = len(files) - keep
        if excess <= 0:
            return
        for stale in files[:excess]:
            try:
                stale.unlink()
            except OSError as e:
                logger.warning(f"清理 Logo 候选历史版本失败（{stale}）：{type(e).__name__}: {e}")

    # ── 持久工作区 ──

    def ensure_workspace(self, theme: str, published_dims: list | None = None,
                         template_dims: list | None = None, *,
                         reuse_existing: bool = True) -> dict:
        """获取或创建主题的持久化工作区批次。

        首次访问时从已发布维度初始化；若无已发布维度则从预设模板种入；
        后续访问复用同一批次。

        current.json 或 workspaces 指针丢失时（例如 git 合并把已跟踪文件删掉），
        默认从该主题磁盘上残留的 batch / versions 快照恢复，绝不静默用预设模板
        另起炉灶——那会把设计师已写的维度换成代码里的通用模板。
        `reuse_existing=False` 仅给 reset_workspace 用：明确丢弃当前工作区后再新建。
        """
        ws_path = ("workspaces", f"{theme}.json")
        pointed_id: str | None = None
        try:
            ws = self.store.read_json(ws_path)
            pointed_id = ws.get("batch_id")
            if pointed_id:
                try:
                    return self.get(pointed_id)
                except FileNotFoundError:
                    snapshot = self._latest_version_snapshot(pointed_id)
                    if snapshot:
                        logger.warning(
                            f"Logo 工作区 current.json 缺失，已从历史版本恢复"
                            f"（theme={theme}, batch={pointed_id}, version={snapshot.get('version')}）"
                        )
                        return self._restore_current(pointed_id, snapshot)
        except FileNotFoundError:
            pass

        if reuse_existing:
            found = self._find_existing_batch_for_theme(theme)
            if found:
                batch_id, value = found
                try:
                    self.get(batch_id)
                except FileNotFoundError:
                    self._restore_current(batch_id, value)
                self.store.write_json(ws_path, {"batch_id": batch_id, "theme": theme})
                if batch_id != pointed_id:
                    logger.warning(
                        f"Logo 工作区指针已丢失或失效，已接回同主题已有批次"
                        f"（theme={theme}, batch={batch_id}, version={value.get('version')}）"
                    )
                return value

        # 优先从已发布维度初始化，其次从预设模板种入
        if published_dims:
            dims = deepcopy(published_dims)
            for dim in dims:
                dim.setdefault("sources", ["published"])
                for opt in dim.get("options", []):
                    opt.setdefault("sources", ["published"])
        elif template_dims:
            dims = self._convert_templates(template_dims)
        else:
            dims = []
        batch_id = f"batch_{uuid4().hex}"
        value = {
            "batch_id": batch_id,
            "theme": theme,
            "version": 1,
            "analysis_id": None,
            "seed_ids": [],
            "dimensions": dims,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self.store.write_json(self._path(batch_id, "current.json"), value)
        self.store.write_json(self._path(batch_id, "versions", "1.json"), value)
        self.store.write_json(ws_path, {"batch_id": batch_id, "theme": theme})
        return value

    @staticmethod
    def _convert_templates(templates: list[dict]) -> list[dict]:
        """把维度模板格式转为工作区维度格式。"""
        dims: list[dict] = []
        for tmpl in templates:
            options = []
            for opt in tmpl.get("options", []):
                options.append({
                    "id": opt.get("id", ""),
                    "name_zh": opt.get("name_zh", ""),
                    "prompt_fragment": opt.get("prompt_fragment", ""),
                    "enabled": True,
                    "sources": ["template"],
                })
            first_frag = options[0]["prompt_fragment"] if options else ""
            dims.append({
                "id": tmpl["id"],
                "name_zh": tmpl.get("name_zh", tmpl["id"]),
                "prompt_fragment": first_frag,
                "observation_zh": tmpl.get("description_zh", ""),
                "sources": ["template"],
                "options": options,
            })
        return dims

    def reset_workspace(self, theme: str, published_dims: list | None = None) -> dict:
        """丢弃当前工作区，从已发布维度重新初始化。"""
        ws_path = ("workspaces", f"{theme}.json")
        try:
            self.store.root.joinpath("workspaces", f"{theme}.json").unlink(missing_ok=True)
        except OSError:
            pass
        return self.ensure_workspace(theme, published_dims, reuse_existing=False)

    def merge_analysis(self, batch_id: str, analysis_dims: list) -> dict:
        """把一次分析的维度合并进工作区：新维度追加，已存在的追加为备选 option。"""
        current = self.get(batch_id)
        existing_ids = {d.get("id") for d in current.get("dimensions", [])}
        ops: list[dict] = []
        for dim in analysis_dims:
            dim_id = dim.get("id")
            if not dim_id:
                continue
            if dim_id not in existing_ids:
                ops.append({
                    "op": "add_dimension",
                    "dimension_id": dim_id,
                    "name_zh": dim.get("name_zh") or dim_id,
                    "prompt_fragment": dim.get("prompt_fragment") or "",
                    "observation_zh": dim.get("observation_zh") or "",
                    "sources": ["analysis"],
                })
            else:
                fragment = (dim.get("prompt_fragment") or "").strip()
                if fragment:
                    ops.append({
                        "op": "add_option",
                        "dimension_id": dim_id,
                        "option_id": f"analysis-{uuid4().hex[:8]}",
                        "name_zh": f"分析建议：{dim.get('name_zh') or dim_id}",
                        "prompt_fragment": fragment,
                    })
        if not ops:
            return {**current, "merge_summary": {"new": 0, "updated": 0}}
        result = self.update(batch_id, current["version"], ops)
        new_count = sum(1 for o in ops if o["op"] == "add_dimension")
        updated_count = sum(1 for o in ops if o["op"] == "add_option")
        result["merge_summary"] = {"new": new_count, "updated": updated_count}
        return result

    # ── 原有批次操作 ──

    def create(self, theme: str, analysis: dict | None, seed_ids: list[str]) -> dict:
        batch_id = f"batch_{uuid4().hex}"
        dimensions = deepcopy((analysis or {}).get("dimensions", []))
        for dimension in dimensions:
            dimension["sources"] = list(dict.fromkeys([dimension.get("source"), *(dimension.get("sources") or []), *seed_ids]))
        value = {"batch_id": batch_id, "theme": theme, "version": 1, "analysis_id": (analysis or {}).get("analysis_id"), "seed_ids": seed_ids, "dimensions": dimensions, "created_at": datetime.now(timezone.utc).isoformat()}
        self.store.write_json(self._path(batch_id, "current.json"), value)
        self.store.write_json(self._path(batch_id, "versions", "1.json"), value)
        return value

    def get(self, batch_id: str) -> dict:
        return self.store.read_json(self._path(batch_id, "current.json"))

    def update(self, batch_id: str, expected_version: int, operations: list[dict]) -> dict:
        current = self.get(batch_id)
        if current["version"] != expected_version:
            raise ValueError("version_conflict")
        value = deepcopy(current)
        for operation in operations:
            if operation.get("op") == "replace_fragment":
                for dimension in value["dimensions"]:
                    if dimension.get("id") == operation.get("dimension_id"):
                        new_fragment = str(operation.get("prompt_fragment") or "").strip()
                        dimension["prompt_fragment"] = new_fragment
                        dimension["sources"] = list(dict.fromkeys([*dimension.get("sources", []), "manual_edit"]))
                        # 如果这个维度已经被 add_option 物化过默认 option（id 为
                        # {dimension_id}-default），必须同步更新它的 prompt_fragment，
                        # 否则 promote_to_draft 在 options 非空时只读 options，会用物化
                        # 时的旧文案，和顶部 textarea 刚保存的新文案静默不一致。
                        default_id = f"{dimension.get('id')}-default"
                        for option in dimension.get("options", []):
                            if option.get("id") == default_id:
                                option["prompt_fragment"] = new_fragment
            elif operation.get("op") == "rename_dimension":
                for dimension in value["dimensions"]:
                    if dimension.get("id") == operation.get("dimension_id"):
                        dimension["name_zh"] = str(operation.get("name_zh") or dimension.get("name_zh") or "")
            elif operation.get("op") == "add_option":
                for dimension in value["dimensions"]:
                    if dimension.get("id") == operation.get("dimension_id"):
                        options = dimension.setdefault("options", [])
                        # 第一次给这个维度新增备选时，先把原有 prompt_fragment 物化成一个
                        # 真实 option（否则 promote_to_draft 只会用 dimension.options，原表达
                        # 会在预览/发布时静默消失——这是真实数据丢失，不是 UX 问题）。
                        default_id = f"{dimension.get('id')}-default"
                        if not options and dimension.get("prompt_fragment") and not any(o.get("id") == default_id for o in options):
                            options.append({"id": default_id, "name_zh": "原始表达", "prompt_fragment": dimension["prompt_fragment"], "enabled": True, "sources": list(dimension.get("sources", []))})
                        name_zh = str(operation.get("name_zh") or "").strip() or f"备选 {len(options)}"
                        options.append({"id": str(operation.get("option_id") or uuid4().hex[:8]), "name_zh": name_zh, "prompt_fragment": str(operation.get("prompt_fragment") or ""), "enabled": True, "sources": ["manual_edit"]})
            elif operation.get("op") == "update_option":
                for dimension in value["dimensions"]:
                    if dimension.get("id") == operation.get("dimension_id"):
                        for option in dimension.get("options", []):
                            if option.get("id") == operation.get("option_id"):
                                if "name_zh" in operation:
                                    option["name_zh"] = str(operation.get("name_zh") or "")
                                if "prompt_fragment" in operation:
                                    new_fragment = str(operation.get("prompt_fragment") or "")
                                    option["prompt_fragment"] = new_fragment
                                    # 默认子项是维度顶层 prompt_fragment 的镜像（由 add_option
                                    # 物化而来）。编辑它必须反向同步顶层字段，否则 Step 2 顶部
                                    # textarea 会一直显示物化时的旧文案，跟这条子项的新文案对不上
                                    # （对称于 replace_fragment 正向同步默认子项的现有逻辑）。
                                    default_id = f"{dimension.get('id')}-default"
                                    if option.get("id") == default_id:
                                        dimension["prompt_fragment"] = new_fragment
            elif operation.get("op") in {"delete_option", "reject_variant"}:
                for dimension in value["dimensions"]:
                    if dimension.get("id") == operation.get("dimension_id"):
                        default_id = f"{dimension.get('id')}-default"
                        deleted_default = operation.get("option_id") == default_id
                        dimension["options"] = [option for option in dimension.get("options", []) if option.get("id") != operation.get("option_id")]
                        # 默认子项被删且维度不再剩任何子项时，必须同步清空顶层 prompt_fragment，
                        # 否则下一次 add_option 或 promote_to_draft 会重新从顶层字段物化出一个
                        # 新的默认子项——删除操作等于白删（体感是"删了又自己长回来"）。
                        if deleted_default and not dimension["options"]:
                            dimension["prompt_fragment"] = ""
            elif operation.get("op") == "set_option_enabled":
                wanted = bool(operation.get("enabled"))
                for dimension in value["dimensions"]:
                    if dimension.get("id") == operation.get("dimension_id"):
                        for option in dimension.get("options", []):
                            if option.get("id") == operation.get("option_id"):
                                option["enabled"] = wanted
            elif operation.get("op") == "disable_option":
                for dimension in value["dimensions"]:
                    if dimension.get("id") == operation.get("dimension_id"):
                        dimension["enabled"] = False
            elif operation.get("op") == "add_dimension":
                dim_id = str(operation.get("dimension_id") or "")
                if not dim_id:
                    raise PromptContractError("dimension_id is required")
                # 维度 ID 已存在时必须报错，不能静默忽略这次新增——否则调用方（含设计台
                # 手动新增维度表单）会拿到 200 + version+1 的"成功"响应，但维度列表其实
                # 没有任何变化，体感就是"点击新增无效"。
                if any(d.get("id") == dim_id for d in value["dimensions"]):
                    raise PromptContractError(f"维度 ID 已存在：{dim_id}")
                value["dimensions"].append({
                    "id": dim_id,
                    "name_zh": str(operation.get("name_zh") or dim_id),
                    "prompt_fragment": str(operation.get("prompt_fragment") or ""),
                    "observation_zh": str(operation.get("observation_zh") or ""),
                    "sources": list(operation.get("sources") or ["imported"]),
                    "options": list(operation.get("options") or []),
                })
            elif operation.get("op") == "set_fair_draw":
                wanted = bool(operation.get("fair_draw"))
                for dimension in value["dimensions"]:
                    if dimension.get("id") == operation.get("dimension_id"):
                        dimension["fair_draw"] = wanted
            elif operation.get("op") == "remove_dimension":
                dim_id = operation.get("dimension_id")
                value["dimensions"] = [
                    d for d in value["dimensions"] if d.get("id") != dim_id
                ]
        value["version"] += 1
        self.store.write_json(self._path(batch_id, "versions", f"{value['version']}.json"), value)
        self.store.write_json(self._path(batch_id, "current.json"), value)
        self._prune_versions(batch_id)
        return value

    def restore_dimensions(self, batch_id: str, *args) -> dict:
        if len(args) == 2:
            source_version, dimension_ids = args
            expected_version = self.get(batch_id)["version"]
        elif len(args) == 3:
            expected_version, source_version, dimension_ids = args
        else:
            raise TypeError("restore_dimensions expects source version and dimension IDs")
        current = self.get(batch_id)
        if current["version"] != expected_version:
            raise ValueError("version_conflict")
        source = self.store.read_json(self._path(batch_id, "versions", f"{int(source_version)}.json"))
        wanted = set(dimension_ids)
        value = deepcopy(current)
        source_dimensions = {item.get("id"): item for item in source.get("dimensions", [])}
        value["dimensions"] = [deepcopy(source_dimensions[item.get("id")]) if item.get("id") in wanted and item.get("id") in source_dimensions else item for item in current.get("dimensions", [])]
        value["version"] += 1
        self.store.write_json(self._path(batch_id, "versions", f"{value['version']}.json"), value)
        self.store.write_json(self._path(batch_id, "current.json"), value)
        self._prune_versions(batch_id)
        return value

    def promote_to_draft(self, batch_id: str, option_ids: list[str] | None = None) -> dict:
        current = self.get(batch_id)
        selected = set(option_ids or [])
        dimensions = []
        for dimension in current.get("dimensions", []):
            options = list(dimension.get("options") or [])
            # 每个维度的合成默认项必须有全局唯一 id（发布校验要求 option id 全包唯一），
            # 否则两个以上未手动编辑过的维度一起发布时会因 id 都叫 "default" 而冲突
            # （schema.py::validate_package 的 option_ids 去重是整包级别，不是按维度）。
            # 保留原有语义：只要该维度没有被显式选中别的 option，合成默认项总是留着。
            default_id = f"{dimension.get('id')}-default"
            if not options and dimension.get("prompt_fragment"):
                options = [{"id": default_id, "name_zh": "默认表达", "prompt_fragment": dimension["prompt_fragment"], "enabled": True, "sources": dimension.get("sources", [])}]
            if selected:
                options = [option for option in options if option.get("id") in selected or option.get("id") == default_id]
            promoted = {
                "id": dimension.get("id"),
                "name_zh": dimension.get("name_zh") or dimension.get("id"),
                "options": options,
            }
            if dimension.get("fair_draw"):
                promoted["fair_draw"] = True
            dimensions.append(promoted)
        # negative_constraints 段落必须显式声明「方角、不要圆角」：图片模型看到很多维度里
        # 反复出现的 "app icon" 措辞（以及 cartoon/framing 里字面写的 "rounded square app
        # icon frame"）会天然联想到 iOS/Android 的圆角图标视觉惯例，主动画出圆角。此前
        # 编译模板从未包含任何防护说明，是"生成的 Logo 自带圆角"的根因。
        return {
            "theme": current["theme"],
            "base_prompt": "Create a polished app logo.",
            "dimensions": dimensions,
            "rules": [],
            "negative_constraints": "Sharp square corners, no rounded corners, no rounded-rectangle app-icon frame, no circular crop.",
            "template": ["product_context", "base_prompt", "dimensions", "rules", "logo_requirement", "negative_constraints"],
            "candidate_batch_id": batch_id,
            "candidate_version": current["version"],
        }
