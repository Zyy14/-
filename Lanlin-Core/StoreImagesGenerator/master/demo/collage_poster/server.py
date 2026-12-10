"""collage_poster demo 的极简本地画廊服务器。

只为**本机人眼验收** demo 产物而生：选模板 + 跑几套 → 后台异步调 engine → 画廊按
outputs 顺序看每套的交付图。不复用主工具 `app.py`，保持隔离；单向依赖 engine/handlers/
ai_client（口子3：落盘/交付是 server 的事，engine 只返回内存结果对象、不碰磁盘）。

安全约束（设计文档强制）：
    仅绑定 127.0.0.1、无鉴权、勿暴露公网 —— 纯本地看图工具，不要 host="0.0.0.0"。
"""
from __future__ import annotations

import json
import io
import re
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, request, send_file, send_from_directory
from PIL import Image

# 兼容两种启动方式：`python -m demo.collage_poster.server`（相对导入）与
# 验收要求的 `python demo/collage_poster/server.py`（直跑，无包上下文）——
# 后者把仓库根挂上 sys.path，再走绝对导入。
try:
    from . import ai_client, template_catalog
    from .engine import Canvas, ProjectInput, load_template, run
    from .handlers import HANDLERS
    from core.feishu_import import client as feishu_client
    from core.feishu_import import doc_parser, slogan
except ImportError:  # 直跑脚本时 __package__ 为空
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from demo.collage_poster import ai_client
    from demo.collage_poster import template_catalog
    from demo.collage_poster.engine import Canvas, ProjectInput, load_template, run
    from demo.collage_poster.handlers import HANDLERS
    from core.feishu_import import client as feishu_client
    from core.feishu_import import doc_parser, slogan

_HERE = Path(__file__).resolve().parent
_OUTPUTS = _HERE / "outputs"
_TEMPLATES = _HERE / "templates"
_PROJECTS = _HERE / "projects"
_STATIC = _HERE / "static"

app = Flask(__name__)


# ---- 模板与资源解析（口子2：相对 demo 根） ----

def _resolve_asset(rel: str) -> str:
    """把相对资源名解析到 demo 根下的绝对路径（handler 经 ctx.resolve_asset 调用）。"""
    return str((_HERE / rel).resolve())


def _template_need(tpl: dict) -> int:
    """本模板需要几张截图 = steps 里 `load_asset(from=screenshots)` 的最大 index + 1。

    模板 steps 按固定下标 `load_asset{from:"screenshots",index:N}` 硬取截图，不同模板
    需要的张数不同。无此类 step（如纯 AI 出图、不吃截图）时返回 0。供请求侧校验提交的
    截图张数**恰等于** need，挡住 IndexError。
    """
    max_index = -1
    for step in tpl.get("steps") or []:
        if not isinstance(step, dict) or step.get("type") != "load_asset":
            continue
        params = step.get("params") or {}
        if params.get("from") != "screenshots":
            continue
        idx = params.get("index")
        if isinstance(idx, int) and not isinstance(idx, bool):
            max_index = max(max_index, idx)
    return max_index + 1


def _list_templates() -> list[dict]:
    """扫 templates/*.json，返回 [{id, label, need, tiles}]（坏模板降级用文件名，不拖垮列表）。

    need：本模板需要几张截图（见 _template_need）；tiles：分格数（宽画布方案，缺省 1）。
    坏模板降级项 need 缺省 0、tiles 缺省 1。
    """
    out = []
    for p in sorted(_TEMPLATES.glob("*.json")):
        try:
            tpl = load_template(p, HANDLERS.keys())
            out.append({
                "id": tpl.get("id", p.stem),
                "label": tpl.get("label", p.stem),
                "need": _template_need(tpl),
                "tiles": int(tpl.get("tiles", 1)),
                "preview_images": template_catalog.template_previews(
                    tpl,
                    demo_root=_HERE,
                    strict=False,
                    url_builder=lambda template_id, index: (
                        f"/templates/{template_id}/previews/{index}"
                    ),
                ),
            })
        except Exception:  # noqa: BLE001 — 坏模板不该拖垮列表
            out.append({
                "id": p.stem, "label": p.stem, "need": 0, "tiles": 1,
                "preview_images": [],
            })
    return out


def _template_path(template_id: str) -> Path:
    return _TEMPLATES / f"{template_id}.json"


def _resolve_preview_file(template_id: str, index: int) -> Path:
    template = load_template(_template_path(template_id), HANDLERS.keys())
    entries = template_catalog.preview_entries(
        template, demo_root=_HERE, strict=True,
    )
    if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(entries):
        raise ValueError("模板参考图序号无效")
    return entries[index][0]


# ---- 项目库（内容侧：文案 / 截图池 / 设备分辨率；不含 tiles，tiles 跟风格走模板） ----

def _project_path(project_id: str) -> Path:
    return _PROJECTS / f"{project_id}.json"


def _load_project(project_id: str) -> dict:
    """读一套项目 JSON（缺文件 / 坏 JSON 当场抛，由上游落 .error.txt）。"""
    p = _project_path(project_id)
    if not p.exists():
        raise FileNotFoundError(f"未知 project: {project_id!r}（{p}）")
    with p.open(encoding="utf-8") as f:
        return json.load(f)


def _list_projects() -> list[dict]:
    """扫 projects/*.json，返回 [{id, label, screenshots, canvas}]。

    坏项目降级用文件名、不拖垮列表（仿 _list_templates）。
    """
    out = []
    for p in sorted(_PROJECTS.glob("*.json")):
        try:
            with p.open(encoding="utf-8") as f:
                d = json.load(f)
            out.append({
                "id": d.get("id", p.stem),
                "label": d.get("label", p.stem),
                "screenshots": d.get("screenshots") or [],
                "canvas": d.get("canvas") or {},
            })
        except Exception:  # noqa: BLE001 — 坏项目不该拖垮列表
            out.append({"id": p.stem, "label": p.stem, "screenshots": [], "canvas": {}})
    return out


# ---- 新建项目入口（同步：解析飞书文档 → 存截图 → 生成 slogan → 落盘） ----

def _generate_project_id(project_name: str) -> str:
    """项目名 → kebab-case slug + 时间戳的唯一 project_id。

    如 `glow-board-20260810-143052`。slug 只留小写字母数字，其余连字符归并；空名回落
    `project`。若与现有 `projects/*.json` 撞名，追加毫秒段 `...-143052-123` 重试到不撞。
    """
    slug = re.sub(r"[^a-z0-9]+", "-", (project_name or "").lower()).strip("-") or "project"
    ts = time.strftime("%Y%m%d-%H%M%S")
    pid = f"{slug}-{ts}"
    if not _project_path(pid).exists():
        return pid
    # 秒级时间戳撞了（同名项目同秒内连建）：追加毫秒段直到不撞。
    while True:
        ms = int((time.time() % 1) * 1000)
        cand = f"{slug}-{ts}-{ms:03d}"
        if not _project_path(cand).exists():
            return cand


def _save_uploaded_screenshots(files) -> list[str]:
    """校验并保存上传截图，返回相对 demo 根的路径池 `["screenshots/xxx.png", ...]`。

    校验：数量 1–20 张；content-type 仅 png/jpeg；单文件 ≤ 10MB；`PIL.Image.open` 可打开。
    文件名 `<时间戳>_<uuid4前4位>_<sanitized原名>.png`，存到 `_HERE/"screenshots"`。
    任一校验不过抛 ValueError（由端点转 400）。
    """
    if not files:
        raise ValueError("未收到截图文件")
    if not (1 <= len(files) <= 20):
        raise ValueError(f"截图数量须为 1–20 张，收到 {len(files)} 张")

    allowed = {"image/png", "image/jpeg", "image/jpg"}
    dest_dir = _HERE / "screenshots"
    dest_dir.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    out: list[str] = []
    for f in files:
        ctype = (getattr(f, "mimetype", "") or "").lower()
        if ctype not in allowed:
            raise ValueError(f"仅支持 PNG/JPEG 截图，收到 {ctype or '未知类型'}")
        data = f.read()
        if len(data) > 10 * 1024 * 1024:
            raise ValueError("单张截图不得超过 10MB")
        try:
            Image.open(io.BytesIO(data)).verify()
        except Exception as e:  # noqa: BLE001 — 坏图统一转 ValueError
            raise ValueError(f"截图无法打开: {e}")
        orig = getattr(f, "filename", "") or "shot"
        stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(orig).stem) or "shot"
        filename = f"{ts}_{uuid.uuid4().hex[:4]}_{stem}.png"
        (dest_dir / filename).write_bytes(data)
        out.append(f"screenshots/{filename}")
    return out


def _parse_docx_desc(docx_url: str) -> str:
    """从飞书 wiki/docx 链接抽取 app 描述；任何解析/凭证/API 异常回落空串。

    wiki 节点先 `resolve_wiki_node` 拿真实对象、校验 obj_type == "docx" 再读；docx 直链
    直接读。`read_docx` → `doc_parser.extract` → `info["description"]`。空串由端点判错。
    """
    try:
        node_token = feishu_client.parse_wiki_url(docx_url)
        if node_token:
            obj_type, obj_token = feishu_client.resolve_wiki_node(node_token)
            if obj_type != "docx":
                return ""
            real_url = f"https://feishu.cn/docx/{obj_token}"
        else:
            if not feishu_client.parse_docx_url(docx_url):
                return ""
            real_url = docx_url
        blocks = feishu_client.read_docx(real_url)
        info = doc_parser.extract(blocks)
        return info.get("description") or ""
    except Exception:  # noqa: BLE001 — 飞书 API / 凭证 / 解析异常统一回落空串
        return ""


def _project_input(project: dict, tpl: dict) -> ProjectInput:
    """合并项目库与模板，构造 ProjectInput（黑板 shared）。

    内容侧（project_name / app_desc / slogan / screenshots / canvas.w / canvas.h）取自
    项目库；风格侧的分格数 canvas.tiles 取自模板顶层 tiles（缺省 1，不分格）。
    Canvas 契约不变——所有 handler 照旧从 ctx.shared.canvas 读 w/h/tiles。
    构造即校验，缺字段/类型错当场抛，由上游落 .error.txt。
    """
    canvas = project.get("canvas") or {}
    return ProjectInput(
        project_name=str(project.get("project_name", "")),
        app_desc=str(project.get("app_desc", "")),
        slogan=str(project.get("slogan", "")),
        screenshots=tuple(project.get("screenshots") or ()),
        slogans=tuple(project.get("slogans") or ()),  # 每张截图一句文案；无键 → () 行为不变
        canvas=Canvas(
            int(canvas.get("w", 0)),
            int(canvas.get("h", 0)),
            tiles=int(tpl.get("tiles", 1)),  # 分格数跟风格走模板；模板不写 → 1（行为不变）
        ),
    )


# ---- 跑一套 + 落盘（口子3：落盘/交付在 server，engine 只返回内存结果） ----

def _capturing_handlers() -> tuple[dict, dict]:
    """包一层 HANDLERS，把 engine 内部构造的 Context 捕获到 holder。

    engine.run 是原子的：中途某 step 抛错时它不返回，已产出的中间产物本来会随
    异常一起丢。这里在**不改 engine、不重写执行循环**的前提下，用 handler 首次调用
    拿到的 ctx（engine 递给每个 handler 的同一块黑板）回填 holder["ctx"]——异常发生
    后 server 仍能从这块黑板读到失败点之前已落的 ctx.products，照常落盘（沿用
    run_and_persist 的「中间产物照常落盘」语义）。
    """
    holder: dict[str, Any] = {"ctx": None}

    def _wrap(fn):
        def _inner(ctx, inputs, params):
            if holder["ctx"] is None:
                holder["ctx"] = ctx
            return fn(ctx, inputs, params)
        return _inner

    return {t: _wrap(fn) for t, fn in HANDLERS.items()}, holder


def _run_one_set(
    tpl: dict, project: dict, run_dir: Path,
    seed: int | None = None, options: dict | None = None,
) -> None:
    """跑一套（一次 engine.run）并按 outputs 顺序落盘；单 step 失败落 .error.txt。

    - 成功：按 template.outputs 顺序把交付图存成 `01_<id>.png`、`02_<id>.png`…（id 进文件名）。
      产物是**图列表**时（`slice_tiles` 切宽图的那种）展开成 `01_<id>_1.png`…`01_<id>_4.png`。
    - 失败：某 step 抛错时，engine.run 中断；把失败点之前已落的中间产物照常落盘、
      写 `.error.txt`（含异常类型名——ModerationBlocked / AIGenerationError 等，供画廊
      人眼区分 moderation 拦截与技术失败），其余套继续（由调用方循环兜）。
    - 落快照：seed + 各 pick_person 固化的 picked_path，随 snapshot.json 落盘供复现。
    """
    shared = _project_input(project, tpl)
    handlers, holder = _capturing_handlers()

    error: str | None = None
    result = None
    trace_token = ai_client.begin_generation_trace()
    try:
        raw_workers = (options or {}).get("max_workers", 10)
        try:
            workers = int(raw_workers)
        except (TypeError, ValueError):
            workers = 10
        result = run(
            tpl, shared,
            ai=ai_client, resolve_asset=_resolve_asset,
            seed=seed, options=options, handlers=handlers,
            parallel=bool((options or {}).get("parallel", True)),
            max_workers=max(1, min(workers, 10)),
        )
    except Exception as e:  # noqa: BLE001 — 单套/单 step 失败落红卡，不炸整批
        error = f"{type(e).__name__}: {e}\n{traceback.format_exc()}"
    finally:
        generation_requests = ai_client.end_generation_trace(trace_token)

    run_dir.mkdir(parents=True, exist_ok=True)

    # 交付图：成功按 outputs 有序命名；失败则尽量落已产出的 outputs（多半为空）。
    products = result.products if result is not None else (
        holder["ctx"].products if holder["ctx"] is not None else {})
    used_seed = result.seed if result is not None else seed
    # 列表产物（slice_tiles 切出的多张上架图）按片序展开，单图照旧——现有模板文件名零变化。
    for i, oid in enumerate(tpl["outputs"], start=1):
        im = products.get(oid)
        if im is None:
            continue
        if isinstance(im, list):
            for j, tile in enumerate(im, start=1):
                tile.convert("RGB").save(run_dir / f"{i:02d}_{oid}_{j}.png")
        else:
            im.convert("RGB").save(run_dir / f"{i:02d}_{oid}.png")

    # 中间态（可选 debug_outputs）：落成 dbg_<id>.png，不参与交付图编号，供排查各层效果。
    # 透明底产物（如抠绿后的前景层）按 RGBA 存，以便直接看清抠出了什么。
    for did in (tpl.get("debug_outputs") or []):
        im = products.get(did)
        if im is None:
            continue
        _save_debug(run_dir, f"dbg_{did}", im)
        _save_ai_layers(run_dir, did, im)
        _save_focus_metadata(run_dir, did, im)

    _persist_snapshot(run_dir, tpl, used_seed, products, options)
    _persist_quality_reports(run_dir, result.quality_reports if result is not None else {})
    _persist_theme(run_dir, products)
    _persist_prompts(run_dir, tpl, products)
    _persist_generation_requests(run_dir, generation_requests)
    _persist_timings(run_dir, result.timings if result is not None else (holder["ctx"].timings if holder["ctx"] is not None else []))
    if error:
        (run_dir / ".error.txt").write_text(error, encoding="utf-8")


def _save_debug(run_dir: Path, stem: str, im: Any) -> None:
    """把一张中间态图落成 `<stem>.png`：RGBA 原样存（看得见透明区），其余转 RGB。"""
    if getattr(im, "mode", "") == "RGBA":
        im.save(run_dir / f"{stem}.png")
    else:
        im.convert("RGB").save(run_dir / f"{stem}.png")


# handler 挂在产物 .info 上的 AI 中间态（keep_debug_layers=true 时才有）→ 落盘文件名后缀。
# greenscreen_raw：抠绿**前**的 AI 原图（模型画了什么、绿够不够纯）。
# foreground_layer：抠绿**后**的透明底前景层（抠干净没有、前景被摆在哪）。
_AI_DEBUG_LAYERS = (
    ("greenscreen_raw", "raw"),
    ("foreground_layer", "fg"),
    ("foreground_mask", "mask"),
    ("badge_original", "original"),
)


def _save_ai_layers(run_dir: Path, step_id: str, im: Any) -> None:
    """落 AI 中间态：`dbg_<id>.raw.png` / `dbg_<id>.fg.png` / `dbg_<id>.mask.png`。

    这些层不进黑板（它们是单个 handler 内部的一次 AI 调用产物，不是 step 产物），由
    handler 挂在产物 `.info` 上带出来——故只在模板给该 step 开了 `keep_debug_layers`
    且把它列进 `debug_outputs` 时才存在。缺失就跳过，不报错。
    """
    info = getattr(im, "info", None)
    if not isinstance(info, dict):
        return
    for key, suffix in _AI_DEBUG_LAYERS:
        layer = info.get(key)
        if layer is not None:
            _save_debug(run_dir, f"dbg_{step_id}.{suffix}", layer)
    screen_photo = info.get("screen_photo_generated")
    if screen_photo is not None:
        _save_debug(run_dir, f"dbg_{step_id}.screen-photo", screen_photo)
    screen_debug = info.get("screen_photo_debug")
    if isinstance(screen_debug, dict):
        (run_dir / f"dbg_{step_id}.screen-photo.json").write_text(
            json.dumps(screen_debug, ensure_ascii=False, indent=2), encoding="utf-8")


def _save_focus_metadata(run_dir: Path, step_id: str, im: Any) -> None:
    """把真实截图聚焦卡实际选中的候选落盘，便于核对裁剪事实。"""
    info = getattr(im, "info", None)
    candidate = info.get("focus_candidate") if isinstance(info, dict) else None
    if isinstance(candidate, dict):
        payload = {"candidate": candidate, "style": info.get("focus_style"), "fit": info.get("focus_fit")}
        (run_dir / f"dbg_{step_id}.focus.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _persist_snapshot(
    run_dir: Path, tpl: dict, seed: int | None, products: dict, options: dict | None = None,
) -> None:
    """落 snapshot.json：模板 + run-level seed + 各 pick_person 固化的 picked_path。

    picked_path 从产物图的 .info 回收（pick_person handler 把 {picked_path,gender,seed}
    挂在图上）——复跑同一 run 时可据此固化人物、不重掷 rng。
    """
    picked = {}
    for pid, val in products.items():
        info = getattr(val, "info", None)
        if isinstance(info, dict) and info.get("picked_path"):
            picked[pid] = info["picked_path"]
    snap = {"template": tpl, "seed": seed, "options": options or {}, "picked_paths": picked}
    with (run_dir / "snapshot.json").open("w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, indent=2)


def _persist_prompts(run_dir: Path, tpl: dict, products: dict) -> None:
    """落 prompts.json：记录本套所有 build_prompt step 产出的 prompt 文本，供人眼比对。

    每个 build_prompt step 的产物即一条 str prompt（decorate/portrait_bg/clean_bg），
    ai_image 收到后原样喂出图模型、不改一字。这里把所有 str 产物按 step id 收集落盘，
    便于对齐「四张 title 字体/字号/粗细不一致」这类问题——直接看每张交付图对应
    decorate step（如 sc2dp/sc3dp/sc4dp/hero_prompt）实际喂了什么。
    """
    prompts = {sid: val for sid, val in products.items() if isinstance(val, str)}
    if not prompts:
        return
    with (run_dir / "prompts.json").open("w", encoding="utf-8") as f:
        json.dump(prompts, f, ensure_ascii=False, indent=2)


def _persist_quality_reports(run_dir: Path, reports: dict[str, dict]) -> None:
    """落每个质量门的全部候选评分，供复跑后审计选中原因。"""
    if not reports:
        return
    with (run_dir / "quality_reports.json").open("w", encoding="utf-8") as f:
        json.dump(reports, f, ensure_ascii=False, indent=2)


def _persist_generation_requests(run_dir: Path, requests: list[dict]) -> None:
    """落每次出图的实际请求与回包尺寸，供排查 provider 是否忽略 size。"""
    if not requests:
        return
    with (run_dir / "generation_requests.json").open("w", encoding="utf-8") as f:
        json.dump({"requests": requests}, f, ensure_ascii=False, indent=2)


def _persist_timings(run_dir: Path, timings: list[dict]) -> None:
    """落盘 step 级耗时，供串行/并行关键路径对比。"""
    if not timings:
        return
    total = round(sum(float(item.get("elapsed_seconds", 0)) for item in timings), 6)
    slowest = sorted(timings, key=lambda item: float(item.get("elapsed_seconds", 0)), reverse=True)[:10]
    with (run_dir / "timings.json").open("w", encoding="utf-8") as f:
        json.dump({"step_elapsed_total": total, "slowest_steps": slowest, "steps": timings},
                  f, ensure_ascii=False, indent=2)


def _persist_theme(run_dir: Path, products: dict) -> None:
    """Persist the resolved theme when a template exposes a ``theme`` step."""
    theme = products.get("theme")
    if isinstance(theme, dict):
        with (run_dir / "theme.json").open("w", encoding="utf-8") as f:
            json.dump(theme, f, ensure_ascii=False, indent=2)


def _run_batch(
    template_id: str, tpl: dict, project: dict, count: int, batch_ts: str,
    options: dict | None = None,
) -> None:
    """后台线程：跑 count **套**，每套一次 engine.run，各占一个目录。

    目录名 `<template_id>_<batch_ts>_s<set_no>`：同 batch_ts 归一批，s<set_no> 区分套。
    每套独立 seed（缺省派生），单套失败落红卡不炸整批（沿用 plan 135 语义）。
    options 为本批次运行期开关（如 person_grid），逐套透传给 engine.run。

    project 由请求侧校验后传入（含按序选定的 screenshots），不再默认取第一套。
    同时最多跑 2 套，第 3 套在线程池里等空位。
    """
    def run_set(set_no: int) -> None:
        run_dir = _OUTPUTS / f"{template_id}_{batch_ts}_s{set_no}"
        try:
            _run_one_set(tpl, project, run_dir, options=options)
        except Exception as e:  # noqa: BLE001 — 落盘/构造异常也不炸整批
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / ".error.txt").write_text(
                f"{type(e).__name__}: {e}\n{traceback.format_exc()}", encoding="utf-8")

    workers = 1 if count <= 1 else 2
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(run_set, range(1, count + 1)))


# ---- HTTP 端点 ----

@app.get("/")
def index():
    return send_from_directory(_STATIC, "index.html")


@app.get("/templates")
def templates():
    return jsonify({"templates": _list_templates()})


@app.get("/templates/<template_id>/previews/<int:index>")
def template_preview(template_id: str, index: int):
    try:
        path = _resolve_preview_file(template_id, index)
    except (OSError, ValueError):
        return jsonify({"ok": False, "error": "参考图不存在"}), 404
    return send_file(path, conditional=True)


@app.get("/projects")
def projects():
    """列项目库：每条含 {id, label, screenshots(相对路径池), canvas}，供前端出缩略图选图。"""
    return jsonify({"projects": _list_projects()})


@app.post("/api/projects/create")
def create_project():
    """同步建项目：飞书文档 + 项目名 + 截图 → 解析描述 → 存截图 → 生成 slogan → 落盘 JSON。

    收 `multipart/form-data`（docx_url / project_name / files[]）。任一步失败立即返回原因，
    只建项目、不触发生图。已存的截图文件不主动清理（留作排查）。
    """
    docx_url = request.form.get("docx_url", "").strip()
    project_name = request.form.get("project_name", "").strip()
    files = request.files.getlist("files")

    if not docx_url or not project_name or not files:
        return jsonify({"ok": False, "error": "缺少必填字段"}), 400

    app_desc = _parse_docx_desc(docx_url)
    if not app_desc:
        return jsonify({"ok": False, "error": "文档解析失败或为空"}), 400

    try:
        screenshots = _save_uploaded_screenshots(files)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400

    images = [Image.open(_HERE / s) for s in screenshots]
    slogans_list = slogan.generate(app_desc, images, len(screenshots))

    project_id = _generate_project_id(project_name)
    project_data = {
        "id": project_id,
        "label": project_name,
        "project_name": project_name,
        "app_desc": app_desc,
        "slogan": slogans_list[0] if slogans_list else "",
        "slogans": slogans_list,
        "screenshots": screenshots,
        "canvas": {"w": 1290, "h": 2796},
    }
    try:
        with _project_path(project_id).open("w", encoding="utf-8") as f:
            json.dump(project_data, f, ensure_ascii=False, indent=2)
    except OSError:
        return jsonify({"ok": False, "error": "项目保存失败"}), 500

    return jsonify({"ok": True, "project_id": project_id, "message": "项目创建成功"})


@app.get("/assets/<path:relpath>")
def assets_file(relpath: str):
    """只读暴露 demo 根下的资源（仅供前端预览 screenshots/* 缩略图）。

    安全：解析后路径必须落在 _HERE 之内，否则 404（防 `../../etc/passwd` 目录穿越）。
    """
    resolved = Path(_resolve_asset(relpath))
    try:
        resolved.relative_to(_HERE)
    except ValueError:
        return jsonify({"ok": False, "error": "非法资源路径"}), 404
    if not resolved.is_file():
        return jsonify({"ok": False, "error": "资源不存在"}), 404
    return send_from_directory(_HERE, str(resolved.relative_to(_HERE)))


@app.post("/generate")
def generate():
    """收 {template_id, project_id, screenshots, count} → 后台异步跑 count **套** → 返回 batch 标识。

    count 是「生成几套」（每套 = 一次 engine.run，产出 template.outputs 张交付图）。
    夹在 1..4 套，避免一口气烧太多额度（一套已含多次 AI 调用）。

    project_id 必填、screenshots 为按序选定的截图相对路径列表。校验：模板需 need 张截图
    （见 _template_need），提交的张数须**恰等于** need、且每张都属于该项目的截图池，
    否则 400，不放行到 IndexError。
    """
    body = request.get_json(silent=True) or {}
    template_id = str(body.get("template_id", "")).strip()
    project_id = str(body.get("project_id", "")).strip()
    screenshots = body.get("screenshots") or []
    try:
        count = int(body.get("count", 1))
    except (TypeError, ValueError):
        count = 1
    count = max(1, min(count, 4))  # demo：夹在 1..4 套，别一口气烧太多额度

    # 运行期开关：前端「模特网格」勾选 → person_grid=True，透传给 gen_theme_photos。
    if "parallel_screen_replace" in body:
        parallel = bool(body.get("parallel_screen_replace"))
    else:
        parallel = True
    try:
        requested_workers = int(body.get("max_workers", 10))
    except (TypeError, ValueError):
        requested_workers = 10
    options = {
        "person_grid": bool(body.get("person_grid", False)),
        "parallel": parallel,
        "max_workers": max(1, min(requested_workers, 10)),
    }

    tpl_path = _template_path(template_id)
    if not template_id or not tpl_path.exists():
        return jsonify({"ok": False, "error": f"未知 template: {template_id!r}"}), 400
    try:
        tpl = load_template(tpl_path, HANDLERS.keys())
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": f"模板解析失败: {e}"}), 400

    # 项目 + 截图校验（挡 IndexError）。
    if not project_id or not _project_path(project_id).exists():
        return jsonify({"ok": False, "error": f"未知 project: {project_id!r}"}), 400
    try:
        project = _load_project(project_id)
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": f"项目加载失败: {e}"}), 400
    if not isinstance(screenshots, list) or not all(isinstance(s, str) for s in screenshots):
        return jsonify({"ok": False, "error": "screenshots 须为字符串列表"}), 400
    need = _template_need(tpl)
    if len(screenshots) != need:
        return jsonify({
            "ok": False,
            "error": f"本模板需 {need} 张截图，收到 {len(screenshots)} 张",
        }), 400
    pool = set(project.get("screenshots") or [])
    for s in screenshots:
        if s not in pool:
            return jsonify({"ok": False, "error": f"非该项目截图: {s!r}"}), 400

    # 把校验后的有序截图注入项目，透传给批处理（不改原项目 dict）。
    project_effective = {**project, "screenshots": list(screenshots)}

    batch_ts = time.strftime("%Y%m%d-%H%M%S")
    t = threading.Thread(
        target=_run_batch, args=(template_id, tpl, project_effective, count, batch_ts, options),
        daemon=True)
    t.start()
    return jsonify({"ok": True, "batch": f"{template_id}_{batch_ts}", "count": count})


def _scan_gallery() -> list[dict]:
    """扫 outputs/，按 <template_id>_<batch_ts> 分组，每组含各套的交付图概况。

    目录名形如 <template_id>_<batch_ts>_s<set_no>；从右切一刀取 set 段，其余归 batch key。
    每套报告：是否有 .error.txt（红卡）、按序命名的交付图（`NN_<id>.png`）相对路径列表。
    """
    groups: dict[str, dict] = {}
    if not _OUTPUTS.exists():
        return []
    for d in sorted(_OUTPUTS.iterdir()):
        if not d.is_dir():
            continue
        name = d.name
        base, sep, set_seg = name.rpartition("_")
        if not sep or not set_seg.startswith("s"):
            continue
        set_no = set_seg[1:]
        # base = <template_id>_<batch_ts>；再切出 template_id / batch_ts 供展示。
        template_id, _, batch_ts = base.rpartition("_")

        # 交付图按文件名前缀 NN_ 排序（即 outputs 顺序）。
        images = [
            f"/outputs/{name}/{p.name}"
            for p in sorted(d.glob("*.png"), key=lambda p: p.name)
        ]
        run = {
            "run": name,
            "set_no": set_no,
            "error": (d / ".error.txt").exists(),
            "images": images,
        }
        g = groups.setdefault(
            base, {"batch": base, "template_id": template_id, "ts": batch_ts, "runs": []})
        g["runs"].append(run)

    for g in groups.values():
        g["runs"].sort(key=lambda r: r["set_no"])
    # 新批次排前面
    return sorted(groups.values(), key=lambda g: g["ts"], reverse=True)


@app.get("/gallery")
def gallery():
    return jsonify({"batches": _scan_gallery()})


@app.get("/outputs/<path:relpath>")
def outputs_file(relpath: str):
    """只读暴露 outputs/ 下的 png，仅供本地画廊 <img> 引用。"""
    return send_from_directory(_OUTPUTS, relpath)


if __name__ == "__main__":
    port = 5057
    print(f"collage_poster demo 画廊：http://0.0.0.0:{port}  （局域网可访问，勿暴露公网）")
    # 无鉴权：仅在可信局域网使用，切勿配置公网端口映射。
    app.run(host="0.0.0.0", port=port, debug=False)
