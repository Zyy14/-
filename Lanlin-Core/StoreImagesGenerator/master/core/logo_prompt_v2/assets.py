from __future__ import annotations

import hashlib
import re
from io import BytesIO
from pathlib import Path

from PIL import Image

from .store import PromptDataStore

KIND_EXAMPLE = "example"
KIND_GENERATED = "generated"
_KINDS = {KIND_EXAMPLE, KIND_GENERATED}


class AssetStore:
    MAX_BYTES = 10 * 1024 * 1024

    def __init__(self, store: PromptDataStore) -> None:
        self.store = store

    @staticmethod
    def _rel(asset_id: str, filename: str, kind: str) -> tuple[str, ...]:
        if kind == KIND_GENERATED:
            return ("assets", "generated", filename)
        return ("assets", filename)

    def ingest(self, data: bytes, media_type: str, *, kind: str = KIND_EXAMPLE) -> dict:
        if kind not in _KINDS:
            raise ValueError(f"unsupported asset kind: {kind}")
        if len(data) > self.MAX_BYTES:
            raise ValueError("image exceeds 10 MiB limit")
        with Image.open(BytesIO(data)) as image:
            image.load()
            fmt = (image.format or "").lower()
        ext = {"png": "png", "jpeg": "jpg", "webp": "webp"}.get(fmt)
        if not ext:
            raise ValueError("unsupported image format")
        asset_id = "asset_" + hashlib.sha256(data).hexdigest()[:32]
        # 同一内容已经作为示例图存在时，生成路径不再另写一份：resolve 优先读
        # 示例图路径，生成任务仍可用同一个 asset_id。反向（先生成再当示例上传）
        # 必须把文件落到 git 跟踪的示例图路径。
        if kind == KIND_GENERATED:
            example_png = self.store.root.joinpath(*self._rel(asset_id, f"{asset_id}.{ext}", KIND_EXAMPLE))
            if example_png.exists():
                kind = KIND_EXAMPLE
        target = self._rel(asset_id, f"{asset_id}.{ext}", kind)
        path = self.store.root.joinpath(*target)
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        metadata = {
            "asset_id": asset_id,
            "media_type": media_type,
            "size": len(data),
            "extension": ext,
            "kind": kind,
        }
        self.store.write_json(self._rel(asset_id, f"{asset_id}.json", kind), metadata)
        return metadata

    def locate(self, asset_id: str) -> tuple[dict, Path]:
        if not re.fullmatch(r"asset_[0-9a-f]{32}", asset_id or ""):
            raise FileNotFoundError(asset_id)
        last_error: FileNotFoundError | None = None
        for kind in (KIND_EXAMPLE, KIND_GENERATED):
            try:
                metadata = self.store.read_json(self._rel(asset_id, f"{asset_id}.json", kind))
            except FileNotFoundError as exc:
                last_error = exc
                continue
            ext = metadata["extension"]
            path = self.store.root.joinpath(*self._rel(asset_id, f"{asset_id}.{ext}", kind))
            if path.exists():
                return metadata, path
        raise FileNotFoundError(asset_id) from last_error

    def resolve(self, asset_id: str) -> tuple[dict, bytes]:
        metadata, path = self.locate(asset_id)
        return metadata, path.read_bytes()
