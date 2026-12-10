"""结果页重合成所需的中间图层持久化。

生成时把「背景层 / 截图层 / 模特图 / 参数快照」存到 outputs/<pid>/_layers/，
供 /api/recompose 跳过 AI、纯 PIL 重放合成。命名风格对齐 core/cache_manager.py。

本模块只依赖标准库 + PIL 的存盘（save/copy），不做合成逻辑——合成在
orchestrator.recompose_single 里复用既有 _finalize_composite + add_headline。

API 分两层：
- 核心层用 (product_id, stem)：bg_path / app_path / model_path / meta_path /
  save_meta / load_meta / has_layers / clear_layers。
- 便捷层用 rel_path（app.py 手里只有 rel_path）：read_meta / delete_layers，
  内部拆出 (product_id, stem) 转调核心层。
"""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path

import config

logger = logging.getLogger(__name__)

META_SCHEMA = 1


def layers_dir(product_id: str) -> Path:
    d = config.OUTPUT_DIR / product_id / "_layers"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _stem(rel_or_name: str) -> str:
    """从 rel_path 或文件名取 stem（去目录、去 .png）。"""
    return Path(rel_or_name).name[:-4] if rel_or_name.endswith(".png") else Path(rel_or_name).stem


def _pid_stem(rel_path: str) -> tuple[str, str]:
    """从 rel_path（<pid>/<file>.png）拆出 (product_id, stem)。"""
    parts = rel_path.split("/", 1)
    pid = parts[0] if parts else ""
    return pid, _stem(rel_path)


def bg_path(product_id: str, stem: str) -> Path:
    return layers_dir(product_id) / f"{stem}__bg.png"


def bg_user_path(product_id: str, stem: str) -> Path:
    """即时调整里上传的本地背景覆盖层（独立于只读的 AI 背景 __bg.png）。"""
    return layers_dir(product_id) / f"{stem}__bg_user.png"


def has_user_bg(product_id: str, stem: str) -> bool:
    """是否存在用户上传的本地背景覆盖层。"""
    return bg_user_path(product_id, stem).exists()


def app_path(product_id: str, stem: str) -> Path:
    return layers_dir(product_id) / f"{stem}__app.png"


def model_path(product_id: str, stem: str) -> Path:
    return layers_dir(product_id) / f"{stem}__model.png"


def model_crop_path(product_id: str, stem: str) -> Path:
    """编辑器用的「最终裁剪后人物」预览图（去白底/抠图+裁留白）。recompose 不依赖它，
    仅供前端 1:1 显示，保证拖拽所见即所得。"""
    return layers_dir(product_id) / f"{stem}__model_crop.png"


def breakout_single_path(product_id: str, stem: str) -> Path:
    """突破式内嵌「单图路径」的人像图层（上半去背透明冲出框顶 + 下半场景铺满框内）。
    recompose 据此 + meta.breakout 几何纯 PIL 重贴，无需重新调 AI 出图。"""
    return layers_dir(product_id) / f"{stem}__breakout_single.png"


def breakout_model_path(product_id: str, stem: str) -> Path:
    """突破式内嵌「两图路径」的半身透明人像图层（与单图路径互斥）。
    配套的框内无人场景已回填进 __app.png，故此层只存人像。"""
    return layers_dir(product_id) / f"{stem}__breakout_model.png"


def headline_path(product_id: str, stem: str) -> Path:
    """截图编辑器用的「标题文字预览图」（裁到文字外接框的透明 PNG，带真实样式）。
    生成时暖缓存、recompose 改标题/样式时失效，缺失则懒渲染重建。配套几何（裁切图心
    相对文字几何中心的偏移）存在 meta.headline_geo——裁切后无法从 PNG 反推。"""
    return layers_dir(product_id) / f"{stem}__headline.png"


def headline_ai_path(product_id: str, stem: str) -> Path:
    """AI 艺术字标题图层 {stem}__headline_ai.png（透明背景、固定宽高的一整块艺术字）。

    仅 headline_mode == "ai_artword" 的图会有此层：生成时 AI 只跑一次并落盘，之后
    recompose 一律读回本层纯 PIL 居中贴回（零 AI）；缺失/损坏则回退 PIL 重画标题。
    与 headline_path（PIL 标题的编辑器预览缓存）用途不同，互不影响。
    """
    return layers_dir(product_id) / f"{stem}__headline_ai.png"


def sticker_path(product_id: str, stem: str, index: int) -> Path:
    """AI 生成并抠图后的贴纸图层 {stem}__sticker_{index}.png（透明背景 PNG）。

    index 是该图内贴纸的稳定序号（0/1/2...，新增贴纸取当前最大 index+1），
    与 meta["stickers"] 里每条的 index 一一对应。
    """
    return layers_dir(product_id) / f"{stem}__sticker_{index}.png"


def list_sticker_paths(product_id: str, stem: str) -> list[Path]:
    """返回该图已落盘的全部贴纸图层路径，按 index 升序。"""
    ld = layers_dir(product_id)
    items: list[tuple[int, Path]] = []
    for p in ld.glob(f"{stem}__sticker_*.png"):
        suffix = p.name[len(stem) + len("__sticker_"):-4]
        try:
            items.append((int(suffix), p))
        except ValueError:
            continue  # 非数字后缀（如裁剪预览）跳过
    items.sort(key=lambda x: x[0])
    return [p for _, p in items]


def next_sticker_index(product_id: str, stem: str) -> int:
    """下一个可用贴纸 index = 现有最大 index + 1（无贴纸时 0）。"""
    paths = list_sticker_paths(product_id, stem)
    if not paths:
        return 0
    last = paths[-1].name[len(stem) + len("__sticker_"):-4]
    try:
        return int(last) + 1
    except ValueError:
        return len(paths)


def delete_sticker(product_id: str, stem: str, index: int) -> bool:
    """删除指定 index 的贴纸图层文件。存在并删除成功返回 True。"""
    p = sticker_path(product_id, stem, index)
    if p.exists():
        try:
            p.unlink()
            return True
        except OSError:
            return False
    return False


def meta_path(product_id: str, stem: str) -> Path:
    return layers_dir(product_id) / f"{stem}.meta.json"


def save_meta(product_id: str, stem: str, meta: dict) -> Path:
    """写参数快照（原子：先写 .tmp 再 replace）。"""
    p = meta_path(product_id, stem)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(meta)
    payload["schema"] = META_SCHEMA
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)
    return p


def load_meta(product_id: str, stem: str) -> dict | None:
    """读参数快照；不存在或损坏返回 None。"""
    p = meta_path(product_id, stem)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None


def save_layer_bytes(dst: Path, data: bytes) -> None:
    """把字节写为图层（背景层常是 AI 返回的原始字节）。原子写。"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(dst)


def save_layer_copy(dst: Path, src: str | Path) -> bool:
    """把已有文件复制为图层（截图层/模特图）。src 不存在返回 False。"""
    src = Path(src)
    if not src.exists():
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".tmp")
    shutil.copyfile(src, tmp)
    tmp.replace(dst)
    return True


def has_layers(product_id: str, stem: str) -> bool:
    """重合成的最低前提：背景层在 + meta 可读。

    截图层是可选的——recompose_single 用 `app_path 存在?str:None` 兜底，
    无截图（如纯角落模特页）一样能重画。故此处不把 app 层纳入硬门槛，
    否则那类页永远 NO_LAYERS 却其实可重合成。
    """
    return (
        bg_path(product_id, stem).exists()
        and load_meta(product_id, stem) is not None
    )


def clear_layers(product_id: str, stem: str) -> int:
    """删除某图的全部图层 + meta。返回删除文件数（用于产出图删除时联动清理）。"""
    n = 0
    targets = [
        bg_path(product_id, stem),
        bg_user_path(product_id, stem),
        app_path(product_id, stem),
        model_path(product_id, stem),
        model_crop_path(product_id, stem),
        breakout_single_path(product_id, stem),
        breakout_model_path(product_id, stem),
        headline_path(product_id, stem),
        headline_ai_path(product_id, stem),
        meta_path(product_id, stem),
    ]
    targets.extend(list_sticker_paths(product_id, stem))  # 贴纸图层（0..N）
    for p in targets:
        if p.exists():
            try:
                p.unlink()
                n += 1
            except OSError:
                pass
    return n


# ---- rel_path 便捷层（app.py 用）----

def read_meta(rel_path: str) -> dict:
    """按 rel_path 读参数快照；读不到/损坏返回空 dict（前端下拉回退全局值）。"""
    pid, stem = _pid_stem(rel_path)
    return load_meta(pid, stem) or {}


def delete_layers(rel_path: str) -> int:
    """按 rel_path 删除一张产出对应的全部图层 + meta。幂等：缺失不抛。"""
    pid, stem = _pid_stem(rel_path)
    return clear_layers(pid, stem)
