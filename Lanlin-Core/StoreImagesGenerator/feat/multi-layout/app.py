"""
BatchStoreImages —— 八级商店图批量生成 Web 应用。

基于 Flask + Google GenAI (Vertex AI) SDK。
- 首页展示所有产品及其页面文案/截图素材
- 选择产品 + 方案数量，后台线程批量生成
- 实时轮询进度，预览 / 下载结果
"""
import re
import io
import json
import uuid
import random
import zipfile
import threading
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

from flask import (
    Flask, render_template, request, jsonify,
    send_from_directory, send_file, abort,
)
from werkzeug.utils import secure_filename

import config
import materials
import generator
from core import batch_import as batch_import_mod

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 40 * 1024 * 1024  # 单次上传上限 40MB

import logging
logger = logging.getLogger(__name__)

class APIError(Exception):
    def __init__(self, message: str, status_code: int = 400, payload: dict | None = None):
        super().__init__()
        self.message = message
        self.status_code = status_code
        self.payload = payload

@app.errorhandler(APIError)
def handle_api_error(error):
    response = jsonify({"error": error.message, **(error.payload or {})})
    response.status_code = error.status_code
    return response

@app.errorhandler(500)
def handle_internal_error(error):
    logger.error(f"Internal server error: {error}", exc_info=True)
    return jsonify({"error": "服务器内部错误，请检查日志"}), 500

@app.errorhandler(Exception)
def handle_generic_exception(error):
    logger.error(f"Unhandled exception: {error}", exc_info=True)
    return jsonify({"error": "服务器内部错误，请检查日志"}), 500

ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".webp"}

# 输出文件名格式：{product_id}_p{page}_v{variant}_{batch_stamp}.png
# batch_stamp 为同一次生成共用的时间戳（新格式含微秒，如 20260602_101530123456；
# 旧格式 20260601_141407 也兼容）。同 batch_stamp = 同一批，用于画廊分组排序。
_FNAME_RE = re.compile(
    r"^(?P<pid>.+?)_p(?P<page>\d+)_v(?P<variant>\d+)_(?P<stamp>\d{8}_\d{6,})\.png$"
)


def _list_outputs(product_id: str | None = None) -> list[dict]:
    """扫描 outputs/ 目录，返回已持久化的生成图列表。

    返回顺序：按「生成批次」(batch_stamp) 倒序（最新批次在前），同一批次内
    按 (方案号, 图序) 升序排列。这样每一行结果都是「新1 新2 新3 新4」，
    与上排 4 张原图严格一一对应，且无论一次生成几份、生成多少次都不会乱序。
    重试的单张图沿用原批次号，原位替换不影响顺序。
    """
    items = []
    root = config.OUTPUT_DIR
    if not root.exists():
        return items

    product_ids = [product_id] if product_id else [
        d.name for d in root.iterdir() if d.is_dir()
    ]
    for pid in product_ids:
        pdir = root / pid
        if not pdir.is_dir():
            continue
        for f in pdir.glob("*.png"):
            m = _FNAME_RE.match(f.name)
            stat = f.stat()
            meta = {
                "rel_path": f"{pid}/{f.name}",
                "filename": f.name,
                "product_id": pid,
                "mtime": stat.st_mtime,
                "size": stat.st_size,
                "page_index": None,
                "variant": None,
                "batch": None,
            }
            if m:
                meta["page_index"] = int(m.group("page"))
                meta["variant"] = int(m.group("variant"))
                meta["batch"] = m.group("stamp")
            else:
                # 文件名不规范时退回用 mtime 当批次，至少不报错
                meta["batch"] = f"_mtime_{stat.st_mtime}"
            items.append(meta)

    if not items:
        return items

    # 按「批次号」分组：同一次生成的图归一组。
    from collections import defaultdict
    groups: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        groups[it["batch"]].append(it)
    # 组内按 (方案号, 图序) 升序 -> 每行 p1 p2 p3 p4
    for g in groups.values():
        g.sort(key=lambda x: ((x.get("variant") or 0), (x.get("page_index") or 0)))
    # 组间按批次号倒序（最新批次在前）；批次号含时间戳，字典序即时间序
    ordered = sorted(groups.values(), key=lambda g: g[0]["batch"], reverse=True)
    return [it for g in ordered for it in g]


def _failures_store_path(product_id: str) -> Path:
    return config.OUTPUT_DIR / product_id / "failures.json"


def _skip_log_recovery_marker(product_id: str) -> Path:
    """用户点「清空」后写入；画廊加载时不再从 logs 恢复旧失败，直到下次生成。"""
    return config.OUTPUT_DIR / product_id / ".skip_log_recovery"


def _clear_failure_log_artifacts(product_id: str) -> None:
    """删除该产品在 logs/failures/ 下的失败快照，避免清空后又被恢复。"""
    fail_dir = config.LOG_DIR / "failures"
    if not fail_dir.is_dir():
        return
    for path in fail_dir.glob(f"*_{product_id}_*.json"):
        try:
            path.unlink()
        except OSError:
            pass


def _clear_product_gallery(product_id: str, batch_stamp: str | None = None) -> int:
    """清空单产品（或特定批次）的生成图与失败记录。"""
    removed = 0
    for it in _list_outputs(product_id):
        if batch_stamp and it.get("batch") != batch_stamp:
            continue
        full = _safe_output_path(it["rel_path"])
        if full and full.exists():
            try:
                full.unlink()
                removed += 1
            except OSError:
                pass

    if batch_stamp:
        # 仅清除 failures.json 里对应的批次
        failures = _load_failures(product_id)
        new_failures = []
        for f in failures:
            f_batch = f.get("batch") or f.get("batch_stamp")
            if f_batch != batch_stamp:
                new_failures.append(f)
        _save_failures(product_id, new_failures)
    else:
        # 全量清空
        _save_failures(product_id, [])
        _clear_failure_log_artifacts(product_id)
        pdir = config.OUTPUT_DIR / product_id
        pdir.mkdir(parents=True, exist_ok=True)
        _skip_log_recovery_marker(product_id).write_text(
            datetime.now().isoformat(timespec="seconds"), encoding="utf-8"
        )
    return removed


def _load_failures(product_id: str) -> list[dict]:
    """读取该产品持久化的生成失败记录（刷新页面后仍可展示错误卡与重试按钮）。"""
    path = _failures_store_path(product_id)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def _save_failures(product_id: str, failures: list[dict]) -> None:
    path = _failures_store_path(product_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not failures:
        if path.exists():
            try:
                path.unlink()
            except OSError:
                pass
        return
    path.write_text(
        json.dumps(failures, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _failure_slot_key(batch: str, variant: int, page_index: int) -> tuple:
    return (batch, int(variant), int(page_index))


def _sync_result_to_failures_store(product_id: str, res: dict,
                                   batch_stamp: str | None = None) -> None:
    """单张生成结果写入失败库：成功则移除同格失败记录，失败则覆盖保存。"""
    page = res.get("page_index")
    variant = res.get("variant")
    batch = res.get("batch_stamp") or res.get("batch") or batch_stamp
    if not product_id or not page or not variant or not batch:
        return

    marker = _skip_log_recovery_marker(product_id)
    if marker.exists():
        try:
            marker.unlink()
        except OSError:
            pass

    failures = _load_failures(product_id)
    by_key = {
        _failure_slot_key(
            f.get("batch") or f.get("batch_stamp") or "",
            f.get("variant") or 0,
            f.get("page_index") or 0,
        ): f
        for f in failures
        if f.get("page_index") and f.get("variant") and (f.get("batch") or f.get("batch_stamp"))
    }
    slot = _failure_slot_key(batch, int(variant), int(page))
    if res.get("ok"):
        by_key.pop(slot, None)
    else:
        by_key[slot] = {
            "ok": False,
            "page_index": int(page),
            "variant": int(variant),
            "batch": batch,
            "batch_stamp": batch,
            "error": res.get("error") or "生成失败",
            "detail": res.get("detail") or "",
            "reason": res.get("reason"),
            "blocked": bool(res.get("blocked")),
            "model": res.get("model"),
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }
    _save_failures(product_id, list(by_key.values()))


def _failure_record_from_log(rec: dict) -> dict | None:
    """把 generation.log 一行失败记录转为 failures.json 条目。"""
    if rec.get("ok") is not False:
        return None
    page = rec.get("page_index")
    variant = rec.get("variant")
    batch = rec.get("batch_stamp") or rec.get("batch")
    if not page or not variant or not batch:
        return None
    return {
        "ok": False,
        "page_index": int(page),
        "variant": int(variant),
        "batch": batch,
        "batch_stamp": batch,
        "error": rec.get("error") or "生成失败",
        "detail": rec.get("detail") or "",
        "reason": rec.get("reason"),
        "blocked": bool(rec.get("blocked")),
        "model": rec.get("model"),
        "updated_at": rec.get("ts"),
        "source": "generation.log",
    }


def _recover_failures_from_logs(product_id: str) -> list[dict]:
    """从 logs/generation.log 与 logs/failures/*.json 恢复未写入 failures.json 的失败记录。"""
    by_key: dict[tuple, dict] = {}
    log_path = config.LOG_DIR / "generation.log"
    if log_path.exists():
        try:
            for line in log_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if rec.get("product_id") != product_id:
                    continue
                entry = _failure_record_from_log(rec)
                if entry:
                    by_key[_failure_slot_key(
                        entry["batch"], entry["variant"], entry["page_index"]
                    )] = entry
        except OSError:
            pass

    fail_dir = config.LOG_DIR / "failures"
    if fail_dir.is_dir():
        for path in fail_dir.glob(f"*_{product_id}_p*.json"):
            try:
                rec = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            entry = {
                "ok": False,
                "page_index": int(rec["page_index"]),
                "variant": int(rec["variant"]),
                "batch": rec.get("batch_stamp") or rec.get("batch"),
                "batch_stamp": rec.get("batch_stamp") or rec.get("batch"),
                "error": rec.get("error") or "生成失败",
                "detail": rec.get("detail") or "",
                "reason": rec.get("reason"),
                "blocked": bool(rec.get("blocked")),
                "model": rec.get("model"),
                "updated_at": path.stat().st_mtime,
                "source": path.name,
            }
            if not entry["batch"]:
                continue
            by_key[_failure_slot_key(
                entry["batch"], entry["variant"], entry["page_index"]
            )] = entry

    return list(by_key.values())


def _merge_failure_lists(*lists: list[dict]) -> list[dict]:
    """多来源失败记录按格子去重，优先保留带 reason 的条目。"""
    by_key: dict[tuple, dict] = {}
    for failures in lists:
        for f in failures:
            batch = f.get("batch") or f.get("batch_stamp")
            page = f.get("page_index")
            variant = f.get("variant")
            if not batch or not page or not variant:
                continue
            key = _failure_slot_key(batch, int(variant), int(page))
            prev = by_key.get(key)
            if not prev or (f.get("reason") and not prev.get("reason")):
                by_key[key] = f
    return list(by_key.values())


def _filter_failures_with_success(items: list[dict], failures: list[dict]) -> list[dict]:
    """已有成功 png 的格子不再展示失败占位（避免重试成功后仍显示旧失败）。"""
    success_slots = set()
    for it in items:
        if it.get("page_index") and it.get("variant") and it.get("batch"):
            success_slots.add(
                (it["batch"], int(it["variant"]), int(it["page_index"]))
            )
    out = []
    for f in failures:
        batch = f.get("batch") or f.get("batch_stamp")
        if not batch or not f.get("page_index") or not f.get("variant"):
            continue
        key = (batch, int(f["variant"]), int(f["page_index"]))
        if key not in success_slots:
            out.append(f)
    return out


def _safe_output_path(rel_path: str) -> Path | None:
    """把 rel_path 解析为 outputs 下的安全绝对路径，越界返回 None。"""
    full = (config.OUTPUT_DIR / rel_path).resolve()
    root = config.OUTPUT_DIR.resolve()
    if root != full and root not in full.parents:
        return None
    return full


# ---------- 简单的内存任务存储 ----------
JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()
# 内存中保留的最近任务数上限，超过后清理最旧的已结束任务，避免长会话内存泄漏
_MAX_JOBS = 200


def _register_job(job: dict):
    """登记新任务，并清理过量的已结束历史任务（done/error）。"""
    with JOBS_LOCK:
        JOBS[job["id"]] = job
        if len(JOBS) > _MAX_JOBS:
            finished = [
                (jid, j) for jid, j in JOBS.items()
                if j.get("status") in ("done", "error")
            ]
            # 按完成时间（无则用 0）升序，优先删最旧的
            finished.sort(key=lambda kv: kv[1].get("finished_at", 0))
            for jid, _ in finished[: len(JOBS) - _MAX_JOBS]:
                JOBS.pop(jid, None)

# ---------- 上传项目存储（小白产品主流程） ----------
# 项目持久化为 uploads/<project_id>/ 下的原图 + meta.json
def _project_dir(pid: str) -> Path:
    return config.UPLOADS_DIR / pid


def _load_project(pid: str) -> dict | None:
    meta = _project_dir(pid) / "meta.json"
    if not meta.exists():
        return None
    try:
        return json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _save_project(proj: dict):
    d = _project_dir(proj["id"])
    d.mkdir(parents=True, exist_ok=True)
    (d / "meta.json").write_text(
        json.dumps(proj, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _list_projects() -> list[dict]:
    out = []
    if not config.UPLOADS_DIR.exists():
        return out
    for d in config.UPLOADS_DIR.iterdir():
        if d.is_dir():
            p = _load_project(d.name)
            if p:
                out.append(p)
    out.sort(key=lambda x: x.get("created", 0), reverse=True)
    return out


def _project_to_product(proj: dict) -> dict:
    """把上传项目转换成 generator 需要的 product 结构。"""
    pdir = _project_dir(proj["id"])
    pages = []
    for pg in proj["pages"]:
        shot = pdir / pg["file"]
        page = {
            "index": pg["index"],
            "page": pg.get("page", f"图{pg['index']}"),
            "title": pg.get("title", ""),
            "screenshot": str(shot) if shot.exists() else None,
        }
        # 每页本地背景：转为绝对路径供 orchestrator 使用（仅 background_source=upload 生效）。
        bg = pg.get("background")
        if bg:
            bg_path = pdir / bg
            if bg_path.exists():
                page["background"] = str(bg_path)
        # 每页本地人物图：转为绝对路径（屏内换人与角落模特两步共用）。
        mo = pg.get("model_override")
        if mo:
            mo_path = pdir / mo
            if mo_path.exists():
                page["model_override"] = str(mo_path)
        # 每页显隐 override（dict，不需转路径）：作为请求缺省时的回落值。
        if pg.get("overrides"):
            page["overrides"] = pg["overrides"]
        pages.append(page)

    product = {
        "id": proj["id"],
        "name": proj.get("name", proj["id"]),
        "intro": proj.get("intro") or proj.get("name") or proj["id"],
        "type": proj.get("type", "App"),
        "pages": pages,
        "screenshots": [p["screenshot"] for p in pages if p["screenshot"]],
    }
    # 项目全局背景：转为绝对路径（按页优先级的兜底）。
    gbg = proj.get("background_global")
    if gbg:
        gbg_path = pdir / gbg
        if gbg_path.exists():
            product["background_global"] = str(gbg_path)
    # 项目全局人物图：转为绝对路径（人物图三级解析的兜底）。
    gmodel = proj.get("model_global")
    if gmodel:
        gmodel_path = pdir / gmodel
        if gmodel_path.exists():
            product["model_global"] = str(gmodel_path)
    return product


def _generate_product_images(product: dict, variants: int, page_indexes: list[int],
                             batch_stamp: str, model: str | None = None,
                             color_family: str | None = None, layout_id: str | None = None,
                             background_source: str | None = None,
                             page_overrides: dict | None = None,
                             on_result=None) -> list[dict]:
    """对单个 product 逐方案逐页生成图片，返回结果列表。

    每生成一张图调用一次 on_result(res)（若提供），供调用方累加进度。
    行为与原 _run_job 内核一致：variant 外层、page 内层，调用
    generator.generate_single 并写失败库。批量线程可复用本函数。
    """
    pages = [p for p in product["pages"] if p["index"] in page_indexes]
    results: list[dict] = []
    for variant in range(variants):
        palette_index = generator.resolve_palette_index(variant, color_family)
        for page in pages:
            # 本页 override：实时请求优先，缺省回落持久化的 page["overrides"]。
            req_ov = (page_overrides or {}).get(str(page["index"]))
            eff_ov = req_ov if req_ov is not None else page.get("overrides")
            res = generator.generate_single(
                product, page, variant=variant,
                model=model, batch_stamp=batch_stamp,
                palette_index=palette_index,
                color_family=color_family,
                layout_id=layout_id,
                background_source=background_source,
                overrides=eff_ov,
            )
            _sync_result_to_failures_store(
                product["id"], res, batch_stamp=batch_stamp
            )
            results.append(res)
            if on_result is not None:
                on_result(res)
    return results


def _run_job(job_id: str, product: dict, variants: int, page_indexes: list[int],
             model: str | None = None, color_family: str | None = None,
             layout_id: str | None = None, background_source: str | None = None,
             page_overrides: dict | None = None):
    """后台线程：逐页逐方案生成，更新进度。product 为已就绪的产品结构。

    page_overrides：{页号(str): {显隐设置}}，来自实时 UI；某页缺省时回落该页
    持久化的 product page["overrides"]。一键生成 = 两者皆空 = 零漂移。
    """
    try:
        pages = [p for p in product["pages"] if p["index"] in page_indexes]
        total = len(pages) * variants
        # 本次生成的批次号：同批所有图共用，使画廊把它们归到一起并严格按
        # (方案号→图序) 排列，保证「新1 新2 新3 新4」的上下对应不被打乱。
        batch_stamp = datetime.now().strftime("%Y%m%d_%H%M%S%f")

        with JOBS_LOCK:
            JOBS[job_id].update(
                status="running", total=total, done=0,
                results=[], batch_stamp=batch_stamp,
                color_family=color_family,
            )

        def _on_result(res):
            with JOBS_LOCK:
                JOBS[job_id]["results"].append(res)
                JOBS[job_id]["done"] += 1

        _generate_product_images(
            product, variants, page_indexes, batch_stamp,
            model=model, color_family=color_family, layout_id=layout_id,
            background_source=background_source, page_overrides=page_overrides,
            on_result=_on_result,
        )

        with JOBS_LOCK:
            JOBS[job_id]["status"] = "done"
            JOBS[job_id]["finished_at"] = datetime.now().timestamp()
    except Exception as e:  # noqa: BLE001
        # 任何兜底失败都把任务标记为 error，避免前端卡在 running
        import traceback
        traceback.print_exc()
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "error"
            JOBS[job_id]["error"] = f"{type(e).__name__}: {e}"
            JOBS[job_id]["finished_at"] = datetime.now().timestamp()


def _run_batch_job(batch_id: str):
    """后台线程：托管串行生成。逐个项目调用 _generate_product_images，
    每个项目随机选一个布局（该项目 4 张图共用），on_result 累加批量级进度。

    单项目失败只记录在 per_project，不中断整批；外层兜底保留已累计进度。
    """
    from core.layouts import list_layouts

    job = JOBS[batch_id]
    with JOBS_LOCK:
        job["status"] = "running"
    variants = job["_variants"]
    model = job["_model"]
    color_family = job["_color_family"]
    layout_ids = [l["id"] for l in list_layouts()]

    try:
        for pid in job["project_ids"]:
            meta = _load_project(pid)
            if meta is None:
                with JOBS_LOCK:
                    job["per_project"][pid] = {
                        "name": pid, "ok_count": 0, "fail_count": 0,
                        "status": "error", "error": "项目不存在",
                    }
                    job["done_projects"] += 1
                continue

            # 与单项目路径一致：必须先转成 generator 需要的 product 结构，
            # 把 page["file"] 解析成绝对 page["screenshot"]、把 background_global
            # 重写为绝对路径。直接喂 raw meta 会导致截图层为空、上传背景失效。
            product = _project_to_product(meta)
            name = product.get("name", pid)
            page_indexes = [p["index"] for p in product["pages"]]
            total = len(page_indexes) * variants
            # 有解析到磁盘上的全局背景才走 upload，否则用 AI 背景。
            background_source = "upload" if product.get("background_global") else "ai"
            layout_id = random.choice(layout_ids)
            batch_stamp = datetime.now().strftime("%Y%m%d_%H%M%S%f")

            with JOBS_LOCK:
                job["per_project"][pid] = {
                    "name": name, "ok_count": 0, "fail_count": 0,
                    "status": "running",
                }
                job["current_project"] = {
                    "id": pid, "name": name, "total": total, "done": 0,
                }

            def _on_result(res, _pid=pid):
                with JOBS_LOCK:
                    job["done_images"] += 1
                    if job["current_project"] is not None:
                        job["current_project"]["done"] += 1
                    pp = job["per_project"][_pid]
                    if res.get("ok"):
                        pp["ok_count"] += 1
                    else:
                        pp["fail_count"] += 1

            try:
                _generate_product_images(
                    product, variants, page_indexes, batch_stamp,
                    model=model, color_family=color_family, layout_id=layout_id,
                    background_source=background_source, page_overrides=None,
                    on_result=_on_result,
                )
            except Exception as exc:  # noqa: BLE001
                import traceback
                traceback.print_exc()
                with JOBS_LOCK:
                    job["per_project"][pid]["status"] = "error"
                    job["per_project"][pid]["error"] = f"{type(exc).__name__}: {exc}"
                    job["done_projects"] += 1
                continue

            with JOBS_LOCK:
                job["per_project"][pid]["status"] = "done"
                job["done_projects"] += 1

        with JOBS_LOCK:
            job["status"] = "done"
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        with JOBS_LOCK:
            job["status"] = "error"
            job["error"] = f"{type(e).__name__}: {e}"
    finally:
        with JOBS_LOCK:
            job["finished_at"] = datetime.now().timestamp()
            job["current_project"] = None


def _run_retry_job(job_id: str, product: dict, page_index: int, variant_index: int,
                   model: str | None = None, batch_stamp: str | None = None,
                   color_family: str | None = None,
                   layout_id: str | None = None, background_source: str | None = None,
                   page_overrides: dict | None = None):
    """后台线程：重试单张图（先删旧图，再按同图序/方案号生成）。

    batch_stamp 传入原图批次号，使重试生成的新图原位替换、不改变行内位置。
    """
    try:
        page = next((p for p in product["pages"] if p["index"] == page_index), None)
        if not page:
            raise ValueError(f"未找到图序 {page_index}")

        with JOBS_LOCK:
            JOBS[job_id].update(status="running", total=1, done=0, results=[])

        # 显隐 override：请求（实时 UI）优先，缺省回落已持久化的 page["overrides"]。
        req_ov = (page_overrides or {}).get(str(page_index))
        eff_ov = req_ov if req_ov is not None else page.get("overrides")
        palette_index = generator.resolve_palette_index(variant_index, color_family)
        res = generator.generate_single(
            product, page, variant=variant_index, model=model,
            batch_stamp=batch_stamp,
            palette_index=palette_index,
            color_family=color_family,
            layout_id=layout_id,
            background_source=background_source,
            overrides=eff_ov,
        )
        _sync_result_to_failures_store(
            product["id"], res, batch_stamp=batch_stamp
        )
        with JOBS_LOCK:
            JOBS[job_id]["results"].append(res)
            JOBS[job_id]["done"] = 1
            JOBS[job_id]["finished_at"] = datetime.now().timestamp()
            if res.get("ok"):
                JOBS[job_id]["status"] = "done"
            else:
                JOBS[job_id]["status"] = "error"
                JOBS[job_id]["error"] = res.get("error") or "生成失败"
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "error"
            JOBS[job_id]["error"] = f"{type(e).__name__}: {e}"
            JOBS[job_id]["finished_at"] = datetime.now().timestamp()


def _resolve_product(product_id: str) -> dict | None:
    """在上传项目或内置示例中查找产品结构。"""
    if not product_id:
        return None
    proj = _load_project(product_id)
    if proj:
        return _project_to_product(proj)
    return materials.get_product(product_id)


def _run_compare_job(job_id: str, product: dict, page_indexes: list[int],
                     models: list[str]):
    """后台线程：用多个模型并发生成同一组图，便于横向对比效果。

    结果按「模型」分组写入 JOBS，每个模型一组结果。
    并发度 = 模型数 × 页数，全部用线程池一起跑。
    """
    try:
        pages = [p for p in product["pages"] if p["index"] in page_indexes]
        tasks = [(m, pg) for m in models for pg in pages]
        total = len(tasks)

        with JOBS_LOCK:
            JOBS[job_id].update(
                status="running", total=total, done=0,
                results=[], models=models,
            )

        def _one(model_id: str, page: dict) -> dict:
            res = generator.generate_single(
                product, page, variant=0, model=model_id, tag="compare"
            )
            res["model"] = model_id
            res.setdefault("page_index", page.get("index"))
            return res

        # 线程池并发；上限设为任务数（通常 3 模型 × 4 页 = 12）但封顶 12 防过载
        max_workers = min(len(tasks), 12) or 1
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            future_map = {
                ex.submit(_one, m, pg): (m, pg) for (m, pg) in tasks
            }
            for fut in as_completed(future_map):
                m, pg = future_map[fut]
                try:
                    res = fut.result()
                except Exception as e:  # noqa: BLE001
                    res = {
                        "ok": False,
                        "error": f"{type(e).__name__}: {e}",
                        "model": m,
                        "page_index": pg.get("index"),
                    }
                with JOBS_LOCK:
                    JOBS[job_id]["results"].append(res)
                    JOBS[job_id]["done"] += 1

        with JOBS_LOCK:
            JOBS[job_id]["status"] = "done"
            JOBS[job_id]["finished_at"] = datetime.now().timestamp()
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "error"
            JOBS[job_id]["error"] = f"{type(e).__name__}: {e}"
            JOBS[job_id]["finished_at"] = datetime.now().timestamp()


@app.route("/favicon.ico")
def favicon():
    """浏览器自动请求的站点图标。"""
    return send_from_directory(
        app.static_folder, "favicon.ico", mimetype="image/x-icon"
    )


@app.route("/")
def index():
    products = materials.load_products()
    return render_template(
        "index.html",
        products=products,
        model=config.IMAGE_MODEL,
        models=config.AVAILABLE_IMAGE_MODELS,
        default_model=config.IMAGE_MODEL,
        project=config.GCP_PROJECT_ID,
        asset_version=_asset_version(),
    )


def _asset_version() -> int:
    """以静态文件最新修改时间作为版本号，避免浏览器缓存旧的 JS/CSS。"""
    static_dir = Path(app.static_folder or "static")
    latest = 0.0
    for name in ("app.js", "style.css"):
        f = static_dir / name
        if f.exists():
            latest = max(latest, f.stat().st_mtime)
    return int(latest)


@app.route("/api/products")
def api_products():
    return jsonify(materials.load_products())


@app.route("/api/layouts")
def api_layouts():
    """返回可选布局列表 [{id, label}, ...]，第一项为默认布局。"""
    from core.layouts import list_layouts
    return jsonify({"layouts": list_layouts()})


@app.route("/api/generate", methods=["POST"])
def api_generate():
    data = request.get_json(force=True)
    product_id = data.get("product_id")
    try:
        variants = max(1, min(int(data.get("variants", 1)), 3))
    except (TypeError, ValueError):
        variants = 1
    page_indexes = data.get("pages")
    model = config.resolve_model(data.get("model"))
    color_family = (data.get("color_family") or "auto").strip() or "auto"
    layout_id = (data.get("layout") or "").strip() or None
    background_source = (data.get("background_source") or "ai").strip() or "ai"
    # 每页显隐 override：{页号(str): {headline, stickers, corner_model, screen_replace}}。
    # 全默认页前端会省略；缺省的页由 _run_job 回落到持久化 page["overrides"]。
    page_overrides = data.get("page_overrides") or {}
    if not isinstance(page_overrides, dict):
        page_overrides = {}

    # 优先在上传项目中查找，其次回退到内置示例素材
    product = _resolve_product(product_id)
    if not product:
        raise APIError("未找到产品", 404)

    if not page_indexes:
        page_indexes = [p["index"] for p in product["pages"]]

    job_id = uuid.uuid4().hex[:12]
    _register_job({
        "id": job_id,
        "product_id": product["id"],
        "status": "queued",
        "total": 0,
        "done": 0,
        "results": [],
        "error": None,
        "model": model,
        "color_family": color_family,
        "layout": layout_id,
        "background_source": background_source,
        "page_overrides": page_overrides,
    })

    t = threading.Thread(
        target=_run_job,
        args=(job_id, product, variants, page_indexes, model, color_family,
              layout_id, background_source, page_overrides),
        daemon=True,
    )
    t.start()

    return jsonify({"job_id": job_id})


@app.route("/api/compare", methods=["POST"])
def api_compare():
    """模型对比生成：用全部可选模型并发对同一组页面各出一套图。"""
    data = request.get_json(force=True)
    product_id = data.get("product_id")
    page_indexes = data.get("pages")

    product = _resolve_product(product_id)
    if not product:
        raise APIError("未找到产品", 404)

    if not page_indexes:
        page_indexes = [p["index"] for p in product["pages"]]

    # 用全部可选模型；也允许前端传子集
    req_models = data.get("models")
    all_ids = [m["id"] for m in config.AVAILABLE_IMAGE_MODELS]
    if req_models:
        models = [m for m in req_models if m in set(all_ids)]
    else:
        models = all_ids
    if not models:
        raise APIError("无可用模型", 400)

    job_id = uuid.uuid4().hex[:12]
    _register_job({
        "id": job_id,
        "product_id": product["id"],
        "status": "queued",
        "total": 0,
        "done": 0,
        "results": [],
        "error": None,
        "mode": "compare",
        "models": models,
    })

    t = threading.Thread(
        target=_run_compare_job,
        args=(job_id, product, page_indexes, models),
        daemon=True,
    )
    t.start()

    return jsonify({"job_id": job_id})


@app.route("/api/retry", methods=["POST"])
def api_retry():
    """重试单张生成图：删除旧文件，按同图序/方案号重新生成。"""
    data = request.get_json(force=True)
    product_id = data.get("product_id")
    rel_path = (data.get("rel_path") or "").strip()
    req_model = (data.get("model") or "").strip()
    if not req_model:
        raise APIError("请指定 model（使用页面顶部当前所选模型）", 400)
    model = config.resolve_model(req_model)
    color_family = (data.get("color_family") or "auto").strip() or "auto"
    layout_id = (data.get("layout") or "").strip() or None
    background_source = (data.get("background_source") or "ai").strip() or "ai"
    # 每页显隐 override（重试通常只发该页一项）。请求优先、持久化回落由 _run_retry_job 处理。
    page_overrides = data.get("page_overrides") or {}

    try:
        page_index = int(data.get("page_index"))
        variant = int(data.get("variant"))  # 1-based，与画廊展示一致
    except (TypeError, ValueError):
        raise APIError("图序或方案号无效", 400)

    if not product_id or not rel_path:
        raise APIError("参数不完整", 400)
    if variant < 1 or variant > 3:
        raise APIError("方案号无效", 400)

    # rel_path 须属于该产品，防越权删除
    if not rel_path.startswith(f"{product_id}/"):
        raise APIError("非法路径", 403)

    full = _safe_output_path(rel_path)
    if full is None:
        raise APIError("非法路径", 403)
    # 解析原图批次号，重试后用同一批次号 + 同图序/方案号生成，原位替换不打乱顺序。
    # 初始生成就失败（如 429）的图从未落盘、文件名无批次号，回退用前端透传的批次号，
    # 避免重试结果因拿到全新时间戳而自成新批次跑到最前面。
    batch_stamp = None
    m = _FNAME_RE.match(Path(rel_path).name)
    if m:
        batch_stamp = m.group("stamp")
    if not batch_stamp:
        req_stamp = (data.get("batch_stamp") or "").strip()
        if re.fullmatch(r"\d{8}_\d{6,}", req_stamp):
            batch_stamp = req_stamp
    if full.exists():
        try:
            full.unlink()
        except OSError as e:
            raise APIError(str(e), 500)

    product = _resolve_product(product_id)
    if not product:
        raise APIError("未找到产品", 404)

    job_id = uuid.uuid4().hex[:12]
    _register_job({
        "id": job_id,
        "product_id": product["id"],
        "status": "queued",
        "total": 1,
        "done": 0,
        "results": [],
        "error": None,
        "model": model,
        "retry": True,
        "page_index": page_index,
        "variant": variant,
        "color_family": color_family,
        "layout": layout_id,
        "background_source": background_source,
    })

    t = threading.Thread(
        target=_run_retry_job,
        args=(job_id, product, page_index, variant - 1, model, batch_stamp, color_family,
              layout_id, background_source, page_overrides),
        daemon=True,
    )
    t.start()

    return jsonify({"job_id": job_id, "model": model})


@app.route("/api/job/<job_id>")
def api_job(job_id):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise APIError("未找到任务", 404)
        # 返回副本
        return jsonify(dict(job))


@app.route("/api/gallery")
def api_gallery():
    """列出已持久化的生成图与失败记录（刷新后仍可显示错误格与重试按钮）。"""
    product_id = request.args.get("product_id") or None
    items = _list_outputs(product_id)
    failures = []
    if product_id:
        # 不再从 logs 自动恢复历史失败，避免一次点击后画廊出现大量旧卡片。
        # 画廊仅展示当前产品 outputs/<pid>/failures.json 中的失败记录。
        stored = _load_failures(product_id)
        failures = _filter_failures_with_success(items, stored)
    return jsonify({"items": items, "failures": failures})


# ---------- 上传项目相关接口（小白产品主流程） ----------
@app.route("/api/projects")
def api_projects():
    """列出所有上传项目。"""
    return jsonify({"projects": _list_projects()})


@app.route("/api/batch_preview", methods=["POST"])
def api_batch_preview():
    """无副作用预览：仅凭路径清单 + 文案文本算匹配表，不落盘。"""
    data = request.get_json(silent=True) or {}
    rel_paths = data.get("rel_paths") or []
    titles_text = data.get("titles_text") or ""
    titles_map = batch_import_mod.parse_titles_text(titles_text)
    grouped = batch_import_mod.group_files_by_project(rel_paths, titles_map)
    projects = [
        {
            "name": p["name"],
            "norm_name": p["norm_name"],
            "screenshot_count": len(p["screenshots"]),
            "has_background": p["has_background"],
            "matched_titles": any(t for t in p["titles"]),
            "titles": p["titles"],
        }
        for p in grouped["projects"]
    ]
    return jsonify({"projects": projects, "warnings": grouped["warnings"]})


@app.route("/api/batch_import", methods=["POST"])
def api_batch_import():
    """确认导入：按分组真正建 N 个项目（复用 _save_project 与目录约定）。"""
    titles_text = request.form.get("titles_text", "")
    try:
        rel_paths = json.loads(request.form.get("rel_paths") or "[]")
    except (ValueError, TypeError):
        rel_paths = []
    uploaded = request.files.getlist("files")

    # 前端约定：files 与 rel_paths 一一对应、同序、同长度（见 batchImport 上传逻辑）。
    # 若两者长度不一致（异常客户端/丢包），zip 会静默截断造成 rel→file 错位，
    # 故在此显式校验，宁可整批拒绝也不要把内容存到错误的文件名下。
    if len(rel_paths) != len(uploaded):
        return jsonify({"error": "上传文件与路径清单数量不一致"}), 400

    # 并行数组：rel_path -> FileStorage
    path_to_file: dict[str, "FileStorage"] = {}
    for rel, fs in zip(rel_paths, uploaded):
        path_to_file[rel] = fs

    titles_map = batch_import_mod.parse_titles_text(titles_text)
    grouped = batch_import_mod.group_files_by_project(rel_paths, titles_map)
    if not grouped["projects"]:
        return jsonify({"error": "未找到可导入的项目"}), 400

    created = []
    for plan in grouped["projects"]:
        meta = _create_project_from_plan(plan, path_to_file)
        created.append(meta)

    return jsonify({"projects": created, "warnings": grouped["warnings"]})


@app.route("/api/batch_generate", methods=["POST"])
def api_batch_generate():
    """批量托管串行生成：一次点击，后台单线程依次生成所选项目。

    每个项目随机选一种布局（该项目 4 张图共用），复用 _generate_product_images，
    on_result 回调累加批量级进度。前端按 batch_job_id 轮询 /api/batch_job。
    """
    data = request.get_json(force=True)
    project_ids = data.get("project_ids") or []
    if not project_ids:
        return jsonify({"error": "未选择任何项目"}), 400

    variants = int(data.get("variants") or 1)
    model = config.resolve_model(data.get("model")) if data.get("model") else None
    color_family = data.get("color_family")

    # 预扫描：仅对可加载的项目累加图片总数；项目数按请求清单计。
    total_images = 0
    for pid in project_ids:
        meta = _load_project(pid)
        if meta:
            total_images += len(meta["pages"]) * variants

    batch_id = uuid.uuid4().hex[:12]
    _register_job({
        "id": batch_id,
        "mode": "batch",
        "status": "queued",
        "project_ids": list(project_ids),
        "total_projects": len(project_ids),
        "done_projects": 0,
        "total_images": total_images,
        "done_images": 0,
        "current_project": None,
        "per_project": {},
        "finished_at": None,
        "error": None,
        # 内部生成参数：仅供线程读取，公开 JSON 不暴露（_ 前缀过滤）。
        "_variants": variants,
        "_model": model,
        "_color_family": color_family,
    })

    t = threading.Thread(target=_run_batch_job, args=(batch_id,), daemon=True)
    t.start()

    return jsonify({"batch_job_id": batch_id})


@app.route("/api/batch_job/<batch_id>")
def api_batch_job(batch_id):
    """轮询批量任务进度。剔除 _ 前缀的内部键，不向前端暴露生成参数。"""
    job = JOBS.get(batch_id)
    if job is None or job.get("mode") != "batch":
        return jsonify({"error": "not found"}), 404
    return jsonify({k: v for k, v in job.items() if not k.startswith("_")})


def _create_project_from_plan(plan: dict, path_to_file: "dict[str, FileStorage]") -> dict:
    """按单个分组计划落盘建项目，返回 meta。"""
    pid = uuid.uuid4().hex[:10]          # 与 /api/upload 一致：10 字符短 hex
    proj_dir = _project_dir(pid)
    proj_dir.mkdir(parents=True, exist_ok=True)

    # 只为「确有上传文件」的截图建页，并按落盘顺序重新编号 src_1..src_N，
    # 保证 meta 里的 file 字段与磁盘实际文件严格一致（不留悬空引用）。
    pages = []
    titles = plan["titles"]
    saved = 0
    for rel in plan["screenshots"]:
        fs = path_to_file.get(rel)
        if fs is None:
            continue
        title = titles[saved] if saved < len(titles) else ""
        saved += 1
        ext = Path(rel).suffix.lower() or ".png"
        filename = f"src_{saved}{ext}"
        fs.save(str(proj_dir / filename))
        pages.append({"index": saved, "page": f"图{saved}", "title": title, "file": filename})

    now_ts = datetime.now().timestamp()  # float timestamp，与 /api/upload 一致
    meta: dict = {
        "id": pid,
        "name": plan["name"],
        "type": "App",
        "created": now_ts,
        "updated": now_ts,
        "pages": pages,
    }
    if plan["has_background"] and plan["background"]:
        bg_fs = path_to_file.get(plan["background"])
        if bg_fs is not None:
            bg_ext = Path(plan["background"]).suffix.lower() or ".png"
            bg_name = f"bg_global{bg_ext}"
            bg_fs.save(str(proj_dir / bg_name))
            meta["background_global"] = bg_name
            meta["background_source"] = "upload"

    _save_project(meta)
    return meta


@app.route("/api/upload", methods=["POST"])
def api_upload():
    """
    创建/更新一个上传项目。

    表单字段：
      name        项目名（如 App 名）
      titles      JSON 数组，4 个标题文案（可空）
      file_1..4   4 张原始 App 截图（图1-3 默认女性，图4 默认男性）
      project_id  可选，传入则更新已有项目
    """
    name = (request.form.get("name") or "").strip() or "未命名项目"
    project_id = request.form.get("project_id") or uuid.uuid4().hex[:10]

    try:
        titles = json.loads(request.form.get("titles") or "[]")
    except ValueError:
        titles = []

    pdir = _project_dir(project_id)
    pdir.mkdir(parents=True, exist_ok=True)

    def _save_or_keep_upload(field: str, stem: str) -> str | None:
        """保存上传的本地图（背景/人物图）；未上传则复用已存在的同名文件。返回文件名或 None。"""
        bf = request.files.get(field)
        if bf and bf.filename:
            ext = Path(secure_filename(bf.filename)).suffix.lower()
            if ext not in ALLOWED_EXT:
                raise APIError(f"{field} 格式不支持：{ext}", 400)
            fname = f"{stem}{ext}"
            # 清掉同 stem 的旧扩展名文件，避免 .png/.jpg 并存导致解析歧义
            for old in pdir.glob(f"{stem}.*"):
                if old.name != fname:
                    old.unlink(missing_ok=True)
            bf.save(pdir / fname)
            return fname
        existing_file = list(pdir.glob(f"{stem}.*"))
        return existing_file[0].name if existing_file else None

    # 每页显隐 override（持久化）：前端以 {页号: {...}} 的 JSON 字符串传入。
    try:
        page_overrides_in = json.loads(request.form.get("page_overrides") or "{}")
    except ValueError:
        page_overrides_in = {}
    if not isinstance(page_overrides_in, dict):
        page_overrides_in = {}

    existing = _load_project(project_id)
    # 更新已有项目而本次未传某页 override 时，回落旧值，避免静默丢失。
    existing_ov_by_idx = {}
    if existing:
        for pg in existing.get("pages", []):
            if pg.get("overrides"):
                existing_ov_by_idx[pg.get("index")] = pg["overrides"]

    pages = []
    saved = 0
    for i in range(1, 5):
        f = request.files.get(f"file_{i}")
        title = titles[i - 1] if i - 1 < len(titles) else ""
        page_entry = None
        if f and f.filename:
            ext = Path(secure_filename(f.filename)).suffix.lower()
            if ext not in ALLOWED_EXT:
                raise APIError(f"图{i} 格式不支持：{ext}", 400)
            fname = f"src_{i}{ext}"
            f.save(pdir / fname)
            saved += 1
            page_entry = {"index": i, "page": f"图{i}", "title": title, "file": fname}
        else:
            # 复用已存在的同序号文件（更新标题场景）
            existing_src = list(pdir.glob(f"src_{i}.*"))
            if existing_src:
                page_entry = {"index": i, "page": f"图{i}", "title": title,
                              "file": existing_src[0].name}
        # 每页本地背景（可选）：bg_<i>。即使该页无截图，也不单独成页。
        bg_name = _save_or_keep_upload(f"bg_{i}", f"bg_{i}")
        # 每页本地人物图（可选）：model_<i>。供屏内换人与角落模特两步共用。
        model_name = _save_or_keep_upload(f"model_{i}", f"model_{i}")
        if page_entry is not None:
            if bg_name:
                page_entry["background"] = bg_name
            if model_name:
                page_entry["model_override"] = model_name
            # 显隐 override：本次请求优先，缺省回落已持久化的旧值。
            ov = page_overrides_in.get(str(i))
            if ov is None:
                ov = existing_ov_by_idx.get(i)
            if ov:
                page_entry["overrides"] = ov
            pages.append(page_entry)

    if not pages:
        raise APIError("请至少上传 1 张截图", 400)

    # 项目全局背景（可选）：bg_global，按页优先级的兜底。
    global_bg = _save_or_keep_upload("bg_global", "bg_global")
    # 项目全局人物图（可选）：model_global，按页优先级的兜底。
    global_model = _save_or_keep_upload("model_global", "model_global")

    proj = {
        "id": project_id,
        "name": name,
        "type": "App",
        "created": existing.get("created") if existing else datetime.now().timestamp(),
        "updated": datetime.now().timestamp(),
        "pages": sorted(pages, key=lambda x: x["index"]),
    }
    if global_bg:
        proj["background_global"] = global_bg
    if global_model:
        proj["model_global"] = global_model
    _save_project(proj)
    return jsonify({"ok": True, "project": proj})


@app.route("/api/project/<pid>")
def api_project(pid):
    proj = _load_project(pid)
    if not proj:
        raise APIError("未找到项目", 404)
    return jsonify(proj)


@app.route("/api/project/<pid>/delete", methods=["POST"])
def api_project_delete(pid):
    """删除整个上传项目（原图 + 生成结果）。"""
    import shutil
    pdir = _project_dir(pid)
    if pdir.exists():
        shutil.rmtree(pdir, ignore_errors=True)
    odir = config.OUTPUT_DIR / pid
    if odir.exists():
        shutil.rmtree(odir, ignore_errors=True)
    return jsonify({"ok": True})


@app.route("/upload_src/<pid>/<path:fname>")
def serve_upload(pid, fname):
    """提供上传原图预览。"""
    d = _project_dir(pid).resolve()
    full = (d / fname).resolve()
    if d != full and d not in full.parents:
        abort(403)
    if not full.exists():
        abort(404)
    return send_from_directory(d, fname)


@app.route("/api/download_zip")
def api_download_zip():
    """把某产品的全部生成图打包成 ZIP 下载。"""
    product_id = request.args.get("product_id", "")
    batch_stamp = request.args.get("batch_stamp", "")
    items = _list_outputs(product_id or None)
    if not items:
        raise APIError("没有可下载的图片", 404)

    # 如果指定了批次号，过滤该批次的图片
    if batch_stamp:
        items = [it for it in items if it.get("batch") == batch_stamp]

    if not items:
        raise APIError("该批次下没有可下载的图片", 404)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for it in items:
            full = _safe_output_path(it["rel_path"])
            if full and full.exists():
                zf.write(full, arcname=it["filename"])
    buf.seek(0)
    label = product_id or "all"
    if batch_stamp:
        label = f"{label}_{batch_stamp}"
    return send_file(
        buf, mimetype="application/zip", as_attachment=True,
        download_name=f"store_images_{label}.zip",
    )


@app.route("/api/delete", methods=["POST"])
def api_delete():
    """删除单张生成图。"""
    data = request.get_json(force=True)
    rel_path = data.get("rel_path", "")
    full = _safe_output_path(rel_path)
    if full is None:
        raise APIError("非法路径", 403)
    if not full.exists() or full.suffix.lower() != ".png":
        raise APIError("文件不存在", 404)
    try:
        full.unlink()
        return jsonify({"ok": True, "rel_path": rel_path})
    except OSError as e:
        raise APIError(str(e), 500)


@app.route("/api/clear", methods=["POST"])
def api_clear():
    """清空指定产品（或全部）的生成图与失败记录；清空后不再从 logs 恢复旧失败。"""
    data = request.get_json(force=True)
    product_id = data.get("product_id") or None
    batch_stamp = data.get("batch_stamp") or None

    removed = 0
    if product_id:
        removed = _clear_product_gallery(product_id, batch_stamp=batch_stamp)
    else:
        if config.OUTPUT_DIR.is_dir():
            for d in config.OUTPUT_DIR.iterdir():
                if d.is_dir() and not d.name.startswith("_"):
                    removed += _clear_product_gallery(d.name, batch_stamp=batch_stamp)

    return jsonify({"ok": True, "removed": removed})


@app.route("/outputs/<path:rel_path>")
def serve_output(rel_path):
    """提供生成结果图片访问。"""
    full = _safe_output_path(rel_path)
    if full is None:
        abort(403)
    if not full.exists() or full.suffix.lower() != ".png":
        abort(404)
    return send_from_directory(config.OUTPUT_DIR, rel_path)


@app.route("/screenshot")
def serve_screenshot():
    """提供原始截图预览（通过查询参数传绝对路径，限制在素材目录内）。"""
    path = request.args.get("path", "")
    full = Path(path).resolve()
    base = config.SCREENSHOTS_DIR.resolve()
    if base != full and base not in full.parents:
        abort(403)
    if not full.exists():
        abort(404)
    return send_from_directory(full.parent, full.name)


if __name__ == "__main__":
    print(f"项目: {config.GCP_PROJECT_ID} | 模型: {config.IMAGE_MODEL}")
    print(f"素材目录: {config.SCREENSHOTS_DIR}")
    print("访问 http://0.0.0.0:5001 (局域网内可通过本机 IP 访问)")
    app.run(host="0.0.0.0", port=5001, debug=True, threaded=True)
