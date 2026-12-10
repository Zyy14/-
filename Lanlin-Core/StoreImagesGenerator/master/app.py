"""
BatchStoreImages —— 八级商店图批量生成 Web 应用。

基于 Flask + Google GenAI (Vertex AI) SDK。
- 首页展示所有产品及其页面文案/截图素材
- 选择产品 + 方案数量，后台线程批量生成
- 实时轮询进度，预览 / 下载结果
"""
import os
import re
import io
import copy
import json
import time
import uuid
import random
import zipfile
import threading
from pathlib import Path
from datetime import date, datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

from flask import (
    Flask, render_template, request, jsonify,
    send_from_directory, send_file, abort,
)
from werkzeug.exceptions import HTTPException
from werkzeug.utils import secure_filename

import config
import generator
from core import batch_import as batch_import_mod
from core import scheduler
from core import feishu_notify
from core import logo_jobs
from core import logo_runtime
from core import collage_adapter
from core.generation_contracts import GenerationRequest, TemplateRunManifest
from core.collage_result_store import (
    delete_template_variant, list_template_artifacts, list_template_manifests,
    manifest_artifact_for_path, read_manifest, read_template_snapshot,
)
from core.project_store import (
    _project_dir, _load_project, _save_project, _list_projects,
    BATCH_DEFAULT_PAGE_OVERRIDE,
    load_selection, save_selection, clear_selection, list_selections,
)
from web.model_studio import bp as model_studio_bp
from web.logo_prompt_studio import bp as logo_prompt_studio_bp
from web.logo_prompt_v2 import bp as logo_prompt_v2_bp
from web.model_pool import bp as model_pool_bp
from web.title_styles import bp as title_styles_bp
from web.designer import bp as designer_bp
from web.relay_settings import bp as relay_settings_bp

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 400 * 1024 * 1024  # 单次上传上限 400MB
app.register_blueprint(model_studio_bp)
app.register_blueprint(logo_prompt_studio_bp)
app.register_blueprint(logo_prompt_v2_bp)
app.register_blueprint(model_pool_bp)
app.register_blueprint(title_styles_bp)
app.register_blueprint(designer_bp)
app.register_blueprint(relay_settings_bp)

# Logo Prompt v2 示例分析：196 迁移后 GeminiLogoVisionAnalyzer 底层改走
# core.ai_providers.fallback.analyze_with_fallback（Gemini 中转站，失败退化
# OpenAI），不再依赖 config.GCP_PROJECT_ID / 官方 Vertex 客户端，故这里无条件挂真
# 实适配器；凭据缺失/全站调用失败时由 analyze() 自身在调用期抛 RuntimeError，
# /api/logo-prompts/v2/analyses 等路由已有 502 分支兜底，不在导入期抛异常。
from core.logo_prompt_v2.vision import GeminiLogoVisionAnalyzer

app.logo_prompt_v2_vision = GeminiLogoVisionAnalyzer()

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
    if isinstance(error, HTTPException):
        return error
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
                "engine": "standard",
                "position": None,
                "capabilities": {"artifact_retry": True, "set_rerun": False},
            }
            if m:
                meta["page_index"] = int(m.group("page"))
                meta["variant"] = int(m.group("variant"))
                meta["batch"] = m.group("stamp")
            else:
                # 文件名不规范时退回用 mtime 当批次，至少不报错
                meta["batch"] = f"_mtime_{stat.st_mtime}"
            # 重合成参数快照（结果页下拉初值）。无图层/旧图返回空 dict，前端回退全局值。
            from core.layers_store import read_meta
            meta["recompose_meta"] = read_meta(meta["rel_path"])
            items.append(meta)

        for manifest in list_template_manifests(pid):
            existing = list_template_artifacts(pid, manifest.batch_stamp, manifest.variant)
            capabilities = dict(manifest.capabilities or {})
            snapshot = read_template_snapshot(pid, manifest.batch_stamp, manifest.variant)
            if isinstance(snapshot, dict) and snapshot.get("engine") == "designer_ai":
                capabilities["artifact_retry"] = True
            for artifact in existing:
                full = config.OUTPUT_DIR / artifact.rel_path
                stat = full.stat()
                items.append({
                    "rel_path": artifact.rel_path,
                    "filename": full.name,
                    "product_id": pid,
                    "mtime": stat.st_mtime,
                    "size": stat.st_size,
                    "page_index": None,
                    "position": artifact.position,
                    "variant": manifest.variant,
                    "batch": manifest.batch_stamp,
                    "engine": "collage",
                    "template_id": manifest.template_id,
                    "template_label": manifest.template_metadata.get("label") or manifest.template_id,
                    "artifact_count": len(existing),
                    "warnings": [
                        _collage_public_event(event) for event in manifest.warnings
                    ],
                    "capabilities": capabilities,
                    "recompose_meta": {},
                })

    if not items:
        return items

    # 按「批次号」分组：同一次生成的图归一组。
    from collections import defaultdict
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for it in items:
        groups[(it.get("engine", "standard"), it["batch"])].append(it)
    # 组内按 (方案号, 图序) 升序 -> 每行 p1 p2 p3 p4
    for g in groups.values():
        g.sort(key=lambda x: ((x.get("variant") or 0),
                              (x.get("position") or x.get("page_index") or 0)))
    # 组间按批次号倒序（最新批次在前）；批次号含时间戳，字典序即时间序
    ordered = sorted(groups.values(), key=lambda g: g[0]["batch"], reverse=True)
    return [it for g in ordered for it in g]


# 失败库（failures.json）是「读 JSON → 合并 → 写 JSON」的读-改-写序列，页级并发
# 同时写同一产品会相互覆盖、损坏文件。按产品名加锁，串行化同产品的失败库写入。
_FAILURES_LOCKS: dict[str, threading.Lock] = {}
_FAILURES_LOCKS_GUARD = threading.Lock()


def _failures_lock(product_id: str) -> threading.Lock:
    """返回某产品专用的失败库写锁（懒创建，全局守卫保证唯一）。"""
    with _FAILURES_LOCKS_GUARD:
        lock = _FAILURES_LOCKS.get(product_id)
        if lock is None:
            lock = threading.Lock()
            _FAILURES_LOCKS[product_id] = lock
        return lock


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


def _clear_product_gallery(product_id: str, batch_stamp: str | None = None,
                           variant: int | None = None, engine: str = "standard") -> int:
    """清空单产品（或特定批次 / 批次内某一套方案）的生成图与失败记录。

    过滤粒度：product_id > batch_stamp（某一次生成）> variant（该批次内某一套方案）。
    传了 variant 时只清「同 batch + 同 variant」的那一套（需与 batch_stamp 配合）。
    """
    removed = 0
    deleted_collage: set[tuple[str, int]] = set()
    for it in _list_outputs(product_id):
        if it.get("engine", "standard") != engine:
            continue
        if batch_stamp and it.get("batch") != batch_stamp:
            continue
        if variant is not None and it.get("variant") != variant:
            continue
        if engine == "collage":
            key = (it["batch"], int(it["variant"]))
            if key not in deleted_collage:
                count = len(list_template_artifacts(product_id, key[0], key[1]))
                if delete_template_variant(product_id, key[0], key[1]):
                    removed += count
                deleted_collage.add(key)
            continue
        full = _safe_output_path(it["rel_path"])
        if full and full.exists():
            try:
                full.unlink()
                # 联动清理该图的重合成图层 + meta。
                from core.layers_store import delete_layers
                delete_layers(it["rel_path"])
                removed += 1
            except OSError:
                pass

    if engine != "standard":
        return removed
    if batch_stamp:
        # 仅清除 failures.json 里对应的批次（传了 variant 再收窄到该套）
        failures = _load_failures(product_id)
        new_failures = []
        for f in failures:
            f_batch = f.get("batch") or f.get("batch_stamp")
            if f_batch != batch_stamp:
                new_failures.append(f)
                continue
            if variant is not None and f.get("variant") != variant:
                new_failures.append(f)
                continue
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

    # 读-改-写整体进锁：页级并发下多线程同时改同一产品失败库会相互覆盖。
    with _failures_lock(product_id):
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


# 批量导入「手机位置上下错开」的可错开布局对。每对两个成员靠溢出/摆位方向相反
# 产生「手机偏上 vs 偏下」的视觉错落（成员均为 top 锚点，无法用 phone_anchor
# 自动推导），故在此显式列出作单一真源。_run_batch_job 把它们和单布局合进等权
# 候选池：抽中某对则项目内逐页交替该对两成员（起始成员随机）。
# 改动错开规则只动这一处。
BATCH_LAYOUT_PAIRS: list[tuple[str, str]] = [
    ("centered_top_overflow_text_bottom", "centered_top_bleed"),
    ("centered_bottom_overflow_tilt_left", "top_overflow_tilt_left"),
    ("centered_bottom_overflow_tilt_right", "top_overflow_tilt_right"),
]

# 批量导入「逐页固定布局序列」：与 BATCH_LAYOUT_PAIRS（二元交替对）并存的另一种
# 按页布局来源。用 list（区别于 pair 的 tuple）表示一条严格按页顺序展开的序列：
# 抽中后按 seq[i % len(seq)] 逐页取，**不翻转**、方向照序列原样（第 len+1 页起循环回
# 序列首）。适合「一组图内方向非交替」的确定造型（如右→左→右→右）。改序列只动这一处。
BATCH_LAYOUT_SEQUENCES: list[list[str]] = [
    # 8° 左右错落：右→左→右→右（centered_top_overflow_tilt_* 为现有 ±8° 居中倾斜布局，
    # 名含 overflow 系历史命名，spec 实际未开溢出）。
    [
        "centered_top_overflow_tilt_right",   # 右 -8°
        "centered_top_overflow_tilt_left",    # 左 +8°
        "centered_top_overflow_tilt_right",   # 右 -8°
        "centered_top_overflow_tilt_right",   # 右 -8°
    ],
    # 跨页连续构图（方案 B）：延伸页 + 接收页成对。序列长 2 → 页 1/3 为延伸页
    # （手机右溢被裁）、页 2/4 为接收页（左缘纯算重建上一页那部右溢手机的右半），
    # 天然形成 1→2、3→4 两组「手机横跨相邻两页」。接收页所需的「上一页 layout_id +
    # 上一页截图」由 _generate_product_images 按页索引 index-1 运行时透传给 generate_single
    # （见 core.orchestrator 的 prev_extend_* 约定，并发安全、不读上一页产物）。
    [
        "phone_extend_right_tilt_left",       # 延伸页：手机右移右溢，右半被裁
        "phone_extend_receive_tilt_left",     # 接收页：左缘接续上一页右溢半边
    ],
]

# ---------- 简单的内存任务存储 ----------
JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()
# 内存中保留的最近任务数上限，超过后清理最旧的已结束任务，避免长会话内存泄漏
_MAX_JOBS = 200

# ---------- 任务落盘持久化（进程重启后恢复任务中心）----------
# JOBS 是纯内存字典，进程一重启/崩溃即归零。这里把它落盘到单文件，启动时重灌，
# 让任务中心跨重启存活；加载进来仍是 running/queued 的任务已随进程消失、不会自愈，
# 启动时改判为终态 interrupted（供后续手动续跑）。
_JOBS_STORE = config.OUTPUT_DIR / "jobs" / "jobs.json"
# 节流写盘：脏标记 + 时间窗，避免 _job_on_result 每张图都写盘。
_jobs_dirty = False
_jobs_last_persist = 0.0
_PERSIST_MIN_INTERVAL = 2.0  # 秒


def _persist_jobs_now():
    """持锁快照 JOBS → 只保留可 JSON 化的键（含 _ 私有生成参数，供续跑用；仅剔除
    不可序列化的运行时对象，如未来 131 的 _stop_event）→ 原子写单文件。

    落盘失败绝不影响生成主流程：异常吞掉并 warning。
    """
    try:
        with JOBS_LOCK:
            # 剔除不可序列化的运行时对象（_stop_event）；私有键里凡 set（如 131/132 的
            # _skip_pids）一律转 list 落盘，_restore_jobs 再转回 set。
            def _jsonable(job: dict) -> dict:
                out: dict = {}
                for k, v in job.items():
                    if k == "_stop_event":
                        continue
                    v = list(v) if isinstance(v, set) else v
                    # 兜底：任何不可 JSON 化的运行时对象（如 logo 任务的 _proc Popen、
                    # _cancel_event）一律跳过，避免整份 jobs.json 落盘失败。
                    try:
                        json.dumps(v)
                    except (TypeError, ValueError):
                        continue
                    out[k] = v
                return out

            snapshot = {jid: _jsonable(job) for jid, job in JOBS.items()}
        _JOBS_STORE.parent.mkdir(parents=True, exist_ok=True)
        tmp = _JOBS_STORE.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(snapshot, f, ensure_ascii=False)
        os.replace(tmp, _JOBS_STORE)
    except Exception as e:  # noqa: BLE001 落盘失败不影响主流程
        logger.warning("持久化任务失败：%s", e)


def _persist_jobs(force: bool = False):
    """节流写盘：置脏；force 或距上次写盘 ≥ _PERSIST_MIN_INTERVAL 才真正落盘。

    不新起后台 flush 线程——被动模式即可：终态 / 新任务用 force 保证不丢，
    高频进度靠时间窗兜住（kill -9 时最后 ≤2s 进度可能丢，可接受）。

    注意：本函数内部会经 _persist_jobs_now 抢 JOBS_LOCK，务必在 with JOBS_LOCK
    块之外调用（放到持锁 helper 的函数末尾）。
    """
    global _jobs_dirty, _jobs_last_persist
    _jobs_dirty = True
    now = time.monotonic()
    if force or (now - _jobs_last_persist) >= _PERSIST_MIN_INTERVAL:
        _persist_jobs_now()
        _jobs_last_persist = now
        _jobs_dirty = False


def _restore_jobs():
    """启动时从 _JOBS_STORE 重灌 JOBS：仍是 queued/running 的改判 interrupted
    （线程已随进程消失、不会自愈），按 _MAX_JOBS 裁剪。

    文件缺失 / 解析失败 → warning 跳过，视作空历史；恢复本身不写盘，仅当有任务被
    改判 interrupted 时 force 落一次让文件与内存一致。
    """
    try:
        if not _JOBS_STORE.exists():
            return
        with open(_JOBS_STORE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:  # noqa: BLE001 解析失败视作空历史
        logger.warning("恢复任务失败（视作空历史）：%s", e)
        return

    changed = False
    with JOBS_LOCK:
        for jid, job in data.items():
            if not isinstance(job, dict):
                continue
            if job.get("status") in ("queued", "running"):
                job["status"] = "interrupted"
                if not job.get("finished_at"):
                    job["finished_at"] = datetime.now().timestamp()
                job["current"] = None
                changed = True
            # 私有 set 键落盘为 list，恢复时转回 set（132 的 _skip_pids）。
            if isinstance(job.get("_skip_pids"), list):
                job["_skip_pids"] = set(job["_skip_pids"])
            JOBS[jid] = job
        # 灌回后按 _MAX_JOBS 裁剪（复用 _register_job 的淘汰口径：删最旧的已结束任务）。
        if len(JOBS) > _MAX_JOBS:
            finished = [
                (j_id, j) for j_id, j in JOBS.items()
                if j.get("status") in ("done", "error", "interrupted")
            ]
            finished.sort(key=lambda kv: kv[1].get("finished_at", 0))
            for j_id, _ in finished[: len(JOBS) - _MAX_JOBS]:
                JOBS.pop(j_id, None)

    if changed:
        _persist_jobs(force=True)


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
    _persist_jobs(force=True)  # 新任务立即落盘


# ---------- 统一任务进度视图（执行层与任务中心展示层的唯一接口）----------
# 任务中心只读这套标准字段（kind/status/total/done/current/items），执行函数（串行/
# 并发/未来怎么改）只通过下面的 helper 写入。底层生成逻辑变动不影响任务中心展示。
#
# 统一 schema（single 与 batch 共用）：
#   id, kind: "single"|"batch", status: queued|running|done|error,
#   created_at, finished_at, error,
#   total, done,                 # 图片级总进度
#   current: {name, done, total} | None,
#   items: [ {key, name, status, total, done, ok_count, fail_count} ],
# single 任务额外保留 results（画廊用）。
#
# 这些 helper 内部统一持 JOBS_LOCK，调用方无需再自行加锁。

def _job_progress_init(job_id: str, *, total: int, items: list[dict] | None = None):
    """初始化任务进度：置 running、写总数与子项清单（done 归零）。"""
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            return
        job["status"] = "running"
        job["total"] = total
        job["done"] = 0
        if items is not None:
            job["items"] = items
    _persist_jobs()


def _job_set_current(job_id: str, current: dict | None):
    """设置「当前子项」视图（如当前项目 / 当前方案）。None 表示无当前项。"""
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is not None:
            job["current"] = current
    _persist_jobs()


def _job_on_result(job_id: str, res: dict, *, item_key: str | None = None):
    """累计一张图的结果到统一进度：done+1，并更新对应子项的成/败计数。

    item_key 指定要累计到 items 里的哪个子项（按 key 匹配）；同时若有 current
    则其 done 也 +1。线程安全，供并发回调直接调用。
    """
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            return
        job["done"] = (job.get("done") or 0) + 1
        ok = bool(res.get("ok"))
        cur = job.get("current")
        if isinstance(cur, dict):
            cur["done"] = (cur.get("done") or 0) + 1
        if item_key is not None:
            for it in job.get("items") or []:
                if it.get("key") == item_key:
                    if ok:
                        it["ok_count"] = (it.get("ok_count") or 0) + 1
                    else:
                        it["fail_count"] = (it.get("fail_count") or 0) + 1
                    it["done"] = (it.get("done") or 0) + 1
                    break
    _persist_jobs()


def _job_set_item_status(job_id: str, item_key: str, status: str,
                         error: str | None = None,
                         error_detail: dict | None = None):
    """更新某子项的状态（done/error/running），可选错误信息。"""
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            return
        for it in job.get("items") or []:
            if it.get("key") == item_key:
                it["status"] = status
                if error is not None:
                    it["error"] = error
                if error_detail is not None:
                    it["error_detail"] = error_detail
                break
    _persist_jobs()


def _find_item(job: dict, key: str) -> dict | None:
    """在 job.items 里按 key 找子项（batch 的 key=pid）；无则 None。调用方自行持锁。"""
    for it in job.get("items") or []:
        if it.get("key") == key:
            return it
    return None


def _job_finish_locked(job: dict, *, status: str, error: str | None = None):
    """写入任务终态；调用方必须持有 JOBS_LOCK。"""
    job["status"] = status
    if error is not None:
        job["error"] = error
    job["finished_at"] = datetime.now().timestamp()
    job["current"] = None


def _job_finish(job_id: str, *, status: str = "done", error: str | None = None):
    """收尾任务：置终态、记完成时间、清空 current。"""
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            return
        _job_finish_locked(job, status=status, error=error)
    _persist_jobs(force=True)  # 终态强制落盘（最关键）


def _job_public_view(job: dict) -> dict:
    """剔除 _ 前缀的内部键，返回可安全 JSON 化的任务视图。"""
    # deepcopy 避免给历史 Logo 任务补错误详情时意外修改共享 JOBS。
    view = copy.deepcopy({k: v for k, v in job.items() if not k.startswith("_")})
    if job.get("engine") == "collage":
        for result in view.get("results") or []:
            result["warnings"] = [
                _collage_public_event(event) for event in (result.get("warnings") or [])
            ]
        for item in view.get("items") or []:
            if isinstance(item.get("error_detail"), dict):
                item["error_detail"] = _collage_error_detail(item["error_detail"])
    if job.get("kind") == "logo":
        _logo_enrich_public_view(job, view)
    return view


def _collage_public_event(event: dict) -> dict:
    """Expose only stable diagnostic fields from adapter/provider events."""
    allowed = ("stage", "code", "retryable", "message", "step_id", "fallback")
    source = event if isinstance(event, dict) else {}
    return {key: source[key] for key in allowed if key in source}


def _collage_error_detail(event: dict | None) -> dict:
    source = event if isinstance(event, dict) else {}
    return {
        "stage": str(source.get("stage") or "variant"),
        "code": str(source.get("code") or "variant_failed"),
        "retryable": bool(source.get("retryable", False)),
        "message": str(source.get("message") or "模板方案生成失败")[:500],
    }


def _collage_manifest_error_detail(manifest: TemplateRunManifest) -> dict:
    event = manifest.warnings[-1] if manifest.warnings else {}
    return _collage_error_detail(event)


def _parse_collage_request(data: dict, project_ids: tuple[str, ...]) -> tuple[GenerationRequest, dict]:
    collage = data.get("collage")
    if not isinstance(collage, dict):
        raise APIError("collage 参数必须是对象", 400)

    random_mode = collage.get("random") is True
    if random_mode:
        # 随机模板：每次只接受单个项目（多项目各自截图数不同，无法共用一个模板）。
        # 调用方（前端/CLI）需逐项目分别发起请求，失败互不影响。
        if len(project_ids) != 1:
            raise APIError("随机模板生成需逐个项目提交，不支持一次多个", 400)
        product = _resolve_product(project_ids[0])
        if product is None:
            raise APIError("项目不存在", 404)
        n_shots = sum(1 for page in product.get("pages", []) if page.get("screenshot"))
        template_id = collage_adapter.pick_random_template(n_shots)
        if not template_id:
            raise APIError("截图数量不足，没有可用的随机模板", 400)
        raw_pages = None
    else:
        template_id = str(collage.get("template_id") or "").strip()
        if not template_id:
            raise APIError("缺少 collage.template_id", 400)
        raw_pages = collage.get("source_pages", data.get("source_pages"))

    try:
        template = collage_adapter.load_template_by_id(template_id)
        template = collage_adapter.require_toolflow_template(template)
    except ValueError as exc:
        raise APIError(str(exc), 400) from exc
    need = collage_adapter.template_need(template)
    designer = template.get("engine") == "designer_ai"
    if random_mode:
        # 手写模板不接受前端指定的 source_pages，固定取前 need 张。
        # 设计台模板按各项目实际有图的页循环补齐，不在这里写死 1..need。
        source_pages = None if designer else tuple(range(1, need + 1))
    else:
        if not isinstance(raw_pages, list) or not raw_pages:
            raise APIError("collage.source_pages 必须是非空数组", 400)
        try:
            source_pages = tuple(int(value) for value in raw_pages)
        except (TypeError, ValueError) as exc:
            raise APIError("collage.source_pages 必须是整数数组", 400) from exc
        if any(value <= 0 for value in source_pages) or len(set(source_pages)) != len(source_pages):
            raise APIError("collage.source_pages 必须为不重复的正整数", 400)
        if designer:
            if len(source_pages) > need:
                raise APIError(f"模板需要 {need} 张截图", 400)
        elif len(source_pages) != need:
            raise APIError(f"模板需要 {need} 张截图", 400)
    try:
        variants = int(data.get("variants") or 1)
    except (TypeError, ValueError) as exc:
        raise APIError("方案数必须是整数", 400) from exc
    if not 1 <= variants <= 3:
        raise APIError("方案数必须在 1~3 之间", 400)
    options = collage.get("options") or {}
    if not isinstance(options, dict):
        raise APIError("collage.options 必须是对象", 400)

    source_pages_by_project = None
    if designer:
        absent: list[str] = []
        empty: list[str] = []
        resolved: dict[str, tuple[int, ...]] = {}
        requested = None if random_mode else source_pages
        for product_id in project_ids:
            product = _resolve_product(product_id)
            if product is None:
                absent.append(product_id)
                continue
            try:
                resolved[product_id] = collage_adapter.resolve_designer_source_pages(
                    product, requested, need,
                )
            except ValueError:
                empty.append(product_id)
        if absent:
            status = 404 if len(absent) == len(project_ids) else 400
            raise APIError("项目不存在：" + "、".join(absent), status)
        if empty:
            raise APIError("项目没有可用截图：" + "、".join(empty), 400)
        source_pages = resolved[project_ids[0]]
        source_pages_by_project = {pid: list(pages) for pid, pages in resolved.items()}
    else:
        incompatible = []
        for product_id in project_ids:
            product = _resolve_product(product_id)
            pages = {page.get("index"): page for page in (product or {}).get("pages", [])}
            if product is None or any(not pages.get(index) or not pages[index].get("screenshot") for index in source_pages):
                incompatible.append(product_id)
        if incompatible:
            raise APIError("部分项目不满足模板截图要求", 400, {"incompatible": incompatible})
    request_options = {"template_id": template_id, "options": copy.deepcopy(options)}
    if source_pages_by_project is not None:
        request_options["source_pages_by_project"] = source_pages_by_project
    request_contract = GenerationRequest(
        engine="collage", product_id=project_ids[0], variants=variants,
        source_pages=source_pages,
        options=request_options,
    )
    return request_contract, template


def register_collage_job(
    request_contract: GenerationRequest, project_ids: tuple[str, ...], kind: str,
) -> str:
    if kind not in {"single", "batch"} or not project_ids:
        raise ValueError("collage job kind/project_ids 无效")
    template_id = request_contract.options["template_id"]
    if kind == "single":
        items = [
            {"key": f"v{variant}", "name": f"方案 {variant}", "status": "queued",
             "total": 1, "done": 0, "ok_count": 0, "fail_count": 0}
            for variant in range(1, request_contract.variants + 1)
        ]
    else:
        items = [
            {"key": pid, "name": pid, "status": "queued", "total": request_contract.variants,
             "done": 0, "ok_count": 0, "fail_count": 0}
            for pid in project_ids
        ]
    job_id = uuid.uuid4().hex[:12]
    job = {
        "id": job_id, "kind": kind, "mode": "batch" if kind == "batch" else None,
        "engine": "collage", "status": "queued", "created_at": datetime.now().timestamp(),
        "finished_at": None, "error": None, "current": None,
        "project_id": project_ids[0] if kind == "single" else None,
        "project_ids": list(project_ids), "template_id": template_id,
        "source_pages": list(request_contract.source_pages), "variants": request_contract.variants,
        "total": len(project_ids) * request_contract.variants, "done": 0,
        "items": items, "results": [],
        "targets": [
            {"product_id": pid, "variant": variant, "page_index": None, "batch_stamp": None}
            for pid in project_ids for variant in range(1, request_contract.variants + 1)
        ],
        "_collage_options": copy.deepcopy(request_contract.options.get("options") or {}),
        "_designer_source_pages": copy.deepcopy(
            request_contract.options.get("source_pages_by_project") or {}
        ),
        "_variants": request_contract.variants,
        "_stop_event": threading.Event() if kind == "batch" else None,
        "_stop_reason": None,
    }
    _register_job(job)
    return job_id


def run_collage_job(job_id: str) -> None:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            return
        job["status"] = "running"
        project_ids = tuple(job["project_ids"])
        template_id = job["template_id"]
        source_pages = tuple(job["source_pages"])
        designer_pages = copy.deepcopy(job.get("_designer_source_pages") or {})
        variants = int(job["variants"])
        options = copy.deepcopy(job.get("_collage_options") or {})
        initial_stop = job.get("_stop_event")
        initial_reason = job.get("_stop_reason")
    if initial_stop is not None and initial_stop.is_set():
        _job_finish(job_id, status="canceled" if initial_reason == "cancel" else "paused")
        return
    try:
        template = collage_adapter.load_template_by_id(template_id)
        batch_stamp = datetime.now().strftime("%Y%m%d_%H%M%S%f")
        completed = []
        stopped = False
        for product_id in project_ids:
            with JOBS_LOCK:
                current_job = JOBS[job_id]
                stop_event = current_job.get("_stop_event")
                if stop_event is not None and stop_event.is_set():
                    stopped = True
                    break
                prior_item = next((entry for entry in current_job["items"] if entry["key"] == product_id), None)
                if (
                    prior_item is not None
                    and int(prior_item.get("done") or 0) >= int(prior_item.get("total") or variants)
                ):
                    continue
                current_job["current"] = {"name": product_id, "done": 0, "total": variants}
                item = next((entry for entry in current_job["items"] if entry["key"] == product_id), None)
                if item is not None:
                    item["status"] = "running"
                for target in current_job["targets"]:
                    if target["product_id"] == product_id:
                        target["batch_stamp"] = batch_stamp
            product = _resolve_product(product_id)
            assigned = designer_pages.get(product_id)
            product_source_pages = tuple(assigned) if assigned else source_pages
            manifests = collage_adapter.run_template_batch(
                product, template, product_source_pages, batch_stamp, variants, options,
            )
            for manifest in manifests:
                result = {**manifest.to_dict(), "artifact_count": len(manifest.artifacts)}
                completed.append(result)
                with JOBS_LOCK:
                    current_job = JOBS[job_id]
                    current_job["results"].append(result)
                    current_job["done"] += 1
                    current_job["template_sha256"] = manifest.template_sha256
                    current_job["template_label"] = manifest.template_metadata.get("label")
                    key = f"v{manifest.variant}" if current_job["kind"] == "single" else product_id
                    item = next((entry for entry in current_job["items"] if entry["key"] == key), None)
                    if item is not None:
                        item["done"] += 1
                        count_key = "ok_count" if manifest.status == "done" else "fail_count"
                        item[count_key] += 1
                        if manifest.status == "error":
                            detail = _collage_manifest_error_detail(manifest)
                            item["error"] = detail["message"]
                            item["error_detail"] = detail
                        if item["done"] >= item["total"]:
                            item["status"] = "error" if item.get("fail_count") else "done"
                        else:
                            item["status"] = "running"
                    current_job["current"]["done"] += 1
        if stopped:
            with JOBS_LOCK:
                reason = JOBS[job_id].get("_stop_reason")
            _job_finish(job_id, status="canceled" if reason == "cancel" else "paused")
            return
        successes = sum(1 for result in completed if result["status"] == "done")
        with JOBS_LOCK:
            current_job = JOBS[job_id]
            current_job["status"] = "done" if successes else "error"
            current_job["error"] = None if successes else "所有模板方案生成失败"
            current_job["current"] = None
            current_job["finished_at"] = datetime.now().timestamp()
    except Exception as exc:  # noqa: BLE001 - job boundary sanitizes the public error.
        with JOBS_LOCK:
            current_job = JOBS[job_id]
            current_job["status"] = "error"
            current_job["error"] = f"{type(exc).__name__}: {exc}"
            current_job["current"] = None
            current_job["finished_at"] = datetime.now().timestamp()
    _persist_jobs(force=True)


def _collage_run_from_manifest(manifest: TemplateRunManifest) -> dict:
    """Resolve one retry/rerun unit from its archived manifest and template."""
    if not isinstance(manifest, TemplateRunManifest):
        raise ValueError("模板结果 manifest 无效")
    stored = read_manifest(
        config.OUTPUT_DIR / manifest.product_id / "collage" /
        manifest.batch_stamp / f"v{manifest.variant}" / "meta.json"
    )
    snapshot = read_template_snapshot(
        manifest.product_id, manifest.batch_stamp, manifest.variant,
    )
    if stored is None or snapshot is None:
        raise ValueError("模板结果快照不存在")
    return {
        "product_id": stored.product_id,
        "origin_batch": stored.batch_stamp,
        "variant": stored.variant,
        "source_pages": list(stored.source_pages),
        "options": copy.deepcopy(stored.options),
        "template": snapshot,
        "template_id": stored.template_id,
        "template_label": stored.template_metadata.get("label") or stored.template_id,
    }


def _start_collage_retry_runs(runs: list[dict], *, reason: str = "retry") -> str:
    """Register a collage variant job; every execution writes a fresh batch."""
    if not runs:
        raise ValueError("没有可执行的模板方案")
    job_id = uuid.uuid4().hex[:12]
    items = []
    targets = []
    for index, run in enumerate(runs, start=1):
        key = f"{run['product_id']}:v{run['variant']}:{index}"
        items.append({
            "key": key, "name": f"{run['product_id']} · 方案 {run['variant']}",
            "status": "queued", "total": 1, "done": 0,
            "ok_count": 0, "fail_count": 0,
        })
        targets.append({
            "product_id": run["product_id"], "variant": run["variant"],
            "page_index": None, "batch_stamp": None,
        })
        run["_item_key"] = key
    first = runs[0]
    _register_job({
        "id": job_id, "kind": "retry", "engine": "collage", "retry": True,
        "retry_scope": "variant", "reason": reason, "status": "queued",
        "created_at": datetime.now().timestamp(), "finished_at": None,
        "error": None, "current": None, "total": len(runs), "done": 0,
        "project_id": first["product_id"] if len({run["product_id"] for run in runs}) == 1 else None,
        "project_ids": list(dict.fromkeys(run["product_id"] for run in runs)),
        "template_id": first["template_id"], "template_label": first["template_label"],
        "items": items, "targets": targets, "results": [],
        "_collage_runs": copy.deepcopy(runs),
    })
    threading.Thread(target=run_collage_retry_job, args=(job_id,), daemon=True).start()
    return job_id


def run_collage_retry_job(job_id: str) -> None:
    """Run selected collage variants into one new immutable batch directory."""
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            return
        job["status"] = "running"
        runs = copy.deepcopy(job.get("_collage_runs") or [])
    batch_stamp = datetime.now().strftime("%Y%m%d_%H%M%S%f")
    successes = 0
    for index, run in enumerate(runs):
        product = _resolve_product(run["product_id"])
        item_key = run["_item_key"]
        if product is None:
            manifest = None
            detail = _collage_error_detail({
                "stage": "preflight", "code": "project_not_found",
                "retryable": False, "message": "项目不存在",
            })
        else:
            try:
                manifest = collage_adapter.run_template_variant(
                    product, run["template"], tuple(run["source_pages"]), batch_stamp,
                    int(run["variant"]), copy.deepcopy(run["options"]),
                )
            except Exception as exc:  # Variant boundary archives structured failure.
                try:
                    manifest = collage_adapter.archive_failed_variant(
                        product, run["template"], tuple(run["source_pages"]), batch_stamp,
                        int(run["variant"]), copy.deepcopy(run["options"]), exc,
                    )
                except Exception as archive_exc:
                    manifest = None
                    detail = _collage_error_detail({
                        "stage": "archive", "code": "archive_failed",
                        "retryable": False, "message": str(archive_exc),
                    })
            if manifest is not None:
                detail = _collage_manifest_error_detail(manifest) if manifest.status == "error" else None
        with JOBS_LOCK:
            current = JOBS[job_id]
            current["done"] += 1
            current["targets"][index]["batch_stamp"] = batch_stamp
            item = _find_item(current, item_key)
            if manifest is not None:
                result = {**manifest.to_dict(), "artifact_count": len(manifest.artifacts)}
                current["results"].append(result)
                is_done = manifest.status == "done"
            else:
                result = {
                    "product_id": run["product_id"], "engine": "collage",
                    "batch_stamp": batch_stamp, "variant": run["variant"],
                    "status": "error", "warnings": [detail], "artifacts": [],
                }
                current["results"].append(result)
                is_done = False
            if item is not None:
                item["done"] = 1
                item["ok_count" if is_done else "fail_count"] = 1
                item["status"] = "done" if is_done else "error"
                if detail is not None:
                    item["error"] = detail["message"]
                    item["error_detail"] = detail
            if is_done:
                successes += 1
    with JOBS_LOCK:
        current = JOBS[job_id]
        current["status"] = "done" if successes else "error"
        current["error"] = None if successes else "所有模板方案生成失败"
        current["finished_at"] = datetime.now().timestamp()
        current["current"] = None
    _persist_jobs(force=True)


def _start_designer_page_retry(
    product_id: str,
    batch_stamp: str,
    variant: int,
    position: int,
    template_id: str,
    template_label: str,
) -> str:
    """登记设计台单页重试。执行时覆盖原批次里的这一张，不新开批次。"""
    job_id = uuid.uuid4().hex[:12]
    _register_job({
        "id": job_id, "kind": "retry", "engine": "collage", "retry": True,
        "retry_scope": "page", "reason": "designer_page", "status": "queued",
        "created_at": datetime.now().timestamp(), "finished_at": None,
        "error": None, "current": None, "total": 1, "done": 0,
        "project_id": product_id, "project_ids": [product_id],
        "template_id": template_id, "template_label": template_label,
        "items": [{
            "key": f"{product_id}:v{variant}:p{position}",
            "name": f"{product_id} · 方案 {variant} · 成图 {position}",
            "status": "queued", "total": 1, "done": 0,
            "ok_count": 0, "fail_count": 0,
        }],
        "targets": [{
            "product_id": product_id, "variant": variant,
            "page_index": position, "batch_stamp": batch_stamp,
        }],
        "results": [],
        "_designer_page_retry": {
            "product_id": product_id,
            "batch_stamp": batch_stamp,
            "variant": variant,
            "position": position,
        },
    })
    threading.Thread(target=run_designer_page_retry_job, args=(job_id,), daemon=True).start()
    return job_id


def run_designer_page_retry_job(job_id: str) -> None:
    """重跑设计台的一页并原位覆盖。失败时不改原图。"""
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            return
        spec = copy.deepcopy(job.get("_designer_page_retry") or {})
        job["status"] = "running"
    product = _resolve_product(spec.get("product_id"))
    rel_path = None
    rel_paths = []
    error = None
    try:
        if product is None:
            raise ValueError("项目不存在")
        rel_paths = collage_adapter.retry_designer_page(
            product, spec["batch_stamp"], int(spec["variant"]), int(spec["position"]),
        )
        rel_path = rel_paths[0] if rel_paths else None
    except Exception as exc:  # noqa: BLE001 - 任务边界只保留可展示的错误。
        error = f"{type(exc).__name__}: {exc}"
    with JOBS_LOCK:
        current = JOBS[job_id]
        current["done"] = 1
        current["status"] = "done" if error is None else "error"
        current["error"] = error
        current["finished_at"] = datetime.now().timestamp()
        current["current"] = None
        current["targets"][0]["batch_stamp"] = spec.get("batch_stamp")
        item = current["items"][0]
        item["done"] = 1
        item["status"] = current["status"]
        item["ok_count" if error is None else "fail_count"] = 1
        if error is not None:
            item["error"] = error
        current["results"].append({
            "ok": error is None,
            "rel_path": rel_path,
            "rel_paths": rel_paths if error is None else [],
            "engine": "collage",
            "batch_stamp": spec.get("batch_stamp"),
            "variant": spec.get("variant"),
            "position": spec.get("position"),
            "status": current["status"],
            "error": error,
        })
    _persist_jobs(force=True)


def _start_collage_request(data: dict, project_ids: tuple[str, ...], kind: str) -> str:
    request_contract, _template = _parse_collage_request(data, project_ids)
    job_id = register_collage_job(request_contract, project_ids, kind)
    threading.Thread(target=run_collage_job, args=(job_id,), daemon=True).start()
    return job_id


# ---------- 上传项目存储（小白产品主流程） ----------
# 项目持久化为 uploads/<project_id>/ 下的原图 + meta.json
# 落盘真相源已抽到 core.project_store，Web 端与本地脚本（飞书导入）共用同一份。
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
    # App 描述（输入）与模特场景覆盖（theme）的字段正名 + 软迁移：
    # - 新项目：description 存 App 描述；theme（若有）是「用户手动指定的模特场景」，
    #   保留为高优先级覆盖，透传给模特链路。
    # - 旧项目：description 缺失、整段 App 描述存在 theme 里 → 把 theme 当 description
    #   读入（软迁移，不写盘），且不再把它当模特场景覆盖（长文不该当场景）。
    description = (proj.get("description") or "").strip()
    theme = (proj.get("theme") or "").strip()
    if description:
        product["description"] = description
        if theme:
            product["theme"] = theme
    elif theme:
        product["description"] = theme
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
    # 产品画像：项目 meta 已缓存的 profile 透传给下游模特/贴纸链路，
    # 使即时调整（换模特/重试等）这类「不走主流程 _get_ai_theme」的入口
    # 也能命中 corner_motif 主题；未缓存时留空，仍走关键词/默认兜底。
    prof = proj.get("profile")
    if prof:
        product["profile"] = prof
    return product


def _color_family_is_auto(color_family) -> bool:
    """color_family 是否为「未显式指定」（auto）。None/空串/'auto' 都算 auto。"""
    if color_family is None:
        return True
    return str(color_family).strip().lower() in ("", "auto")


def _dedup_picker(pool: list):
    """返回一个「逐次产出、套间尽力去重」的取值函数。

    每次调用先在未用尽的副本内随机取一个并移除；副本用尽后重新灌满整池
    （池比套数小时自然回绕、允许重复）。空池始终返回 None。用 random.choice
    保持「唯一含 tuple 的 choice 即布局抽取」不变式（布局池含 tuple 配对，
    其余池为纯 str/int，测试 monkeypatch 依赖此区分）。
    """
    remaining: list = []

    def _pick():
        nonlocal remaining
        if not pool:
            return None
        if not remaining:
            remaining = list(pool)
        choice = random.choice(remaining)
        remaining.remove(choice)
        return choice

    return _pick


def _pick_variant_styles(variants: int, *, layout_choices: list, valid_ids: set,
                         pages: list[dict], text_style_pool: list[str],
                         font_pool: list[str], bg_prompt_pool: list[str],
                         frame_style_pool: list[str] | None = None,
                         background_source: str | None,
                         forced_text_style: str | None,
                         forced_font: str | None,
                         forced_frame_style: str | None = None,
                         color_family,
                         grade_id: str | None = None,
                         headline_mode: str | None = None,
                         forced_title_style: str | None = None) -> list[dict]:
    """为一个项目的 variants 套图各自挑一套随机化维度。

    返回长度=variants 的列表，每项：{layout_id, layout_id_by_page,
    text_style_id, font_id, frame_style_id, bg_prompt_id, palette_index}。

    规则：请求显式指定的维度全套沿用——文字样式/字体/边框样式经 forced_* 传入
    非空即全套沿用；布局/背景描述的「显式」由调用方把候选池收窄成单元素表达；配色
    显式（color_family 非 auto）→ 全套 resolve_palette_index（命名色系逐套同值）。
    未显式（auto）的维度逐套随机、套间尽力去重（池比套数小时回绕、允许重复）。
    布局命中 tuple 配对时按页交替（起始成员随机翻转），与旧 _run_batch_job 一致。
    背景描述仅 background_source=="ai" 时随机，否则 None。

    标题维度（headline_mode / forced_title_style）——闸门语义，不同于其它维度：
      - headline_mode != "ai_artword"（开关关 / 缺省）：全套 headline_mode="pil"、
        title_style_id=None，等于现状纯 PIL 标题，零漂移。
      - headline_mode == "ai_artword"（开关开）：逐套按 title_gen 的加权池
        HEADLINE_MODE_WEIGHTED_POOL 抽（池内只有 ai_artword）→ 整批恒 ai_artword，
        普通标题（pil）不参与随机。forced_title_style 非空则全套沿用该艺术字风格，
        否则逐套从 valid_style_ids() 随机抽一个（风格仍多样）。
    """
    layout_pick = _dedup_picker(layout_choices)
    text_pick = _dedup_picker(text_style_pool)
    font_pick = _dedup_picker(font_pool)
    # 边框样式不再随机（未指定即 "auto" 跟随背景），故不建 frame_pick；frame_style_pool
    # 仅保留签名兼容。
    bg_pick = _dedup_picker(bg_prompt_pool)
    pal_pick = _dedup_picker(list(range(len(generator.BACKGROUND_PALETTES))))
    # 明度基调（bg_lightness）：宏观轴，等概率随机（含默认 bright，零回归）。仅 AI 背景
    # 时有意义（upload 背景不走 build_background_prompt 的明度片段）；调度器有偏好则收窄。
    from core.prompt_builder import BG_LIGHTNESS_IDS
    lightness_pick = _dedup_picker(list(BG_LIGHTNESS_IDS))
    # 光纹理方向（bg_light_texture）：宏观轴，等概率随机（含默认 none，零回归）。仅 AI 背景
    # 时有意义；调度器有偏好则收窄。
    from core.prompt_builder import BG_LIGHT_TEXTURE_IDS
    light_texture_pick = _dedup_picker(list(BG_LIGHT_TEXTURE_IDS))
    # 规则图案铺底（bg_pattern）：宏观轴，按**加权池**随机——none（无图案）占 ~50%，6 个图案档
    # 合计 ~50%（详见 prompt_builder.BG_PATTERN_WEIGHTED_POOL 注释）。刻意不在 BG_PATTERN_IDS 上
    # 等概率（否则 none 仅 1/7、图案几乎每套必带）。仅 AI 背景时有意义；调度器有偏好则收窄（子集
    # 走等概率，偏好即显式意图，不再叠加 none 权重）。
    from core.prompt_builder import BG_PATTERN_IDS, BG_PATTERN_WEIGHTED_POOL
    pattern_pick = _dedup_picker(list(BG_PATTERN_WEIGHTED_POOL))
    cf_auto = _color_family_is_auto(color_family)

    # 标题维度：仅开关开（headline_mode=="ai_artword"）时逐套按加权池抽（池内只有
    # ai_artword，恒中）；开关关恒 pil（零漂移）。未指定风格时逐套从库里随机抽一个风格。
    from core import title_gen
    headline_on = (headline_mode or "").strip() == "ai_artword"
    headline_mode_pick = _dedup_picker(list(title_gen.HEADLINE_MODE_WEIGHTED_POOL))
    title_style_pick = _dedup_picker(title_gen.valid_style_ids())
    forced_title_style_norm = (forced_title_style or "").strip() or None

    page_indexes = [p["index"] for p in pages]
    out: list[dict] = []
    for variant in range(variants):
        # 布局：从候选池逐套抽（去重）。按抽中元素的容器类型分流：
        #   list  = 固定序列 → 逐页 seq[i % len]，不翻转、方向照序列原样；
        #   tuple = 二元交替对 → 按页 i % 2 交替，起始成员随机翻转；
        #   str   = 单布局 → 全页同布局。
        # 候选池收窄为单元素即表达「显式沿用」。
        choice = layout_pick()
        if isinstance(choice, list):
            layout_id = choice[0]
            layout_id_by_page = {
                idx: choice[i % len(choice)] for i, idx in enumerate(page_indexes)
            }
        elif isinstance(choice, tuple):
            members = list(choice)
            if random.random() < 0.5:
                members.reverse()
            layout_id = members[0]
            layout_id_by_page = {
                idx: members[i % 2] for i, idx in enumerate(page_indexes)
            }
        else:
            layout_id = choice
            layout_id_by_page = None

        # 各自由维度取值走「显式 > 调度器收窄子集 > 兜底全池随机」三级决策链：
        #   - forced_* / 命名色系（显式）永远最优先，早于调度器；
        #   - 否则问 scheduler.resolve_dimension(dim, layout_id, grade_id)：返回非 None
        #     子集 → 用该子集建临时 picker 抽（收窄到「好看的子集」内随机）；
        #   - 返回 None（无偏好）→ 沿用外层全池 picker（去重随机，零漂移）。
        # layout_id 用该套已抽定的代表布局（tuple 则首成员），作为 resolve_dimension 的键。
        def _pick_dim(dim: str, full_pick, pool):
            sub = scheduler.resolve_dimension(dim, layout_id, grade_id)
            if sub:
                return _dedup_picker(sub)()
            return full_pick()

        # 文字样式/字体：显式（forced_*）则全套沿用，否则走三级决策链。
        text_style_id = forced_text_style or _pick_dim("text_style", text_pick, text_style_pool)
        font_id = forced_font or _pick_dim("font", font_pick, font_pool)
        # 边框样式：显式沿用 → 调度器有偏好则在其子集内抽 → 否则维持 "auto"（无偏好零漂移）。
        if forced_frame_style:
            frame_style_id = forced_frame_style
        else:
            frame_sub = scheduler.resolve_dimension("frame_style", layout_id, grade_id)
            frame_style_id = _dedup_picker(frame_sub)() if frame_sub else "auto"
        # 背景描述：仅 AI 背景时随机；upload 背景不需要。走三级决策链。
        bg_prompt_id = (
            _pick_dim("bg_prompt", bg_pick, bg_prompt_pool)
            if background_source == "ai" else None
        )
        # 明度基调：仅 AI 背景时随机（含默认 bright，零回归）；调度器有偏好则在其子集内
        # 抽，否则等概率全池随机。upload 背景不走 build_background_prompt 明度片段 → None。
        bg_lightness = (
            _pick_dim("bg_lightness", lightness_pick, list(BG_LIGHTNESS_IDS))
            if background_source == "ai" else None
        )
        # 光纹理方向：仅 AI 背景时随机（含默认 none，零回归）；调度器有偏好则在其子集内抽。
        bg_light_texture = (
            _pick_dim("bg_light_texture", light_texture_pick, list(BG_LIGHT_TEXTURE_IDS))
            if background_source == "ai" else None
        )
        # 规则图案铺底：仅 AI 背景时随机（含默认 none，零回归）；调度器有偏好则在其子集内抽。
        bg_pattern = (
            _pick_dim("bg_pattern", pattern_pick, list(BG_PATTERN_IDS))
            if background_source == "ai" else None
        )
        # 配色：显式命名色系 → 全套同值；auto → 调度器收窄子集 > 全池去重随机。
        if not cf_auto:
            palette_index = generator.resolve_palette_index(variant, color_family)
        else:
            pal_sub = scheduler.resolve_dimension("palette", layout_id, grade_id)
            if pal_sub:
                # palette 子集里的 id 是配色索引字符串（源自 config），转回 int 供 picker。
                palette_index = _dedup_picker([int(p) for p in pal_sub])()
            else:
                palette_index = pal_pick()
        # 标题维度：开关开才逐套抽（池内只有 ai_artword，恒中）；开关关恒 pil（现状
        # 路径，零漂移）。未显式指定风格时逐套随机风格；指定了风格则全套沿用它。
        if headline_on:
            v_headline_mode = headline_mode_pick()
            if v_headline_mode == "ai_artword":
                v_title_style_id = forced_title_style_norm or title_style_pick()
            else:
                v_title_style_id = None
        else:
            v_headline_mode = "pil"
            v_title_style_id = None
        out.append({
            "layout_id": layout_id,
            "layout_id_by_page": layout_id_by_page,
            "text_style_id": text_style_id,
            "font_id": font_id,
            "frame_style_id": frame_style_id,
            "bg_prompt_id": bg_prompt_id,
            "bg_lightness": bg_lightness,
            "bg_light_texture": bg_light_texture,
            "bg_pattern": bg_pattern,
            "palette_index": palette_index,
            "headline_mode": v_headline_mode,
            "title_style_id": v_title_style_id,
        })
    return out


def _generate_product_images(product: dict, variants: int, page_indexes: list[int],
                             batch_stamp: str, model: str | None = None,
                             color_family: str | None = None, layout_id: str | None = None,
                             layout_id_by_page: dict[int, str] | None = None,
                             background_source: str | None = None,
                             page_overrides: dict | None = None,
                             text_style_id: str | None = None,
                             model_spec_id: str | None = None,
                             model_backend_id: str | None = None,
                             bg_prompt_id: str | None = None,
                             frame_style_id: str | None = None,
                             sticker_style_id: str | None = None,
                             font_id: str | None = None,
                             headline_mode: str | None = None,
                             title_style_id: str | None = None,
                             variant_styles: list[dict] | None = None,
                             grade=None,
                             page_plans: dict | None = None,
                             on_result=None,
                             concurrency: int | None = None,
                             should_stop=None,
                             skip_variants: set[int] | None = None) -> list[dict]:
    """对单个 product 逐方案逐页生成图片，返回结果列表。

    每生成一张图调用一次 on_result(res)（若提供），供调用方累加进度。
    行为与原 _run_job 内核一致：variant 外层、page 内层，调用
    generator.generate_single 并写失败库。批量线程可复用本函数。

    concurrency：项目内「同时生成几张图」的上限，None 时取
    config.PROJECT_PAGE_CONCURRENCY。设 1 退回逐张串行（与旧行为完全一致）。
    并发只在本函数内的页级展开；单张图内部的模特生成仍被全局
    MODEL_GEN_CONCURRENCY 统一卡住，故总 API 并发不会被放大。
    on_result 与失败库写入均为线程安全，可在并发回调中直接使用。

    headline_mode / title_style_id：标题维度。前者 "ai_artword" 走 AI 艺术字标题，
    缺省 / None / 非法值由 generate_single 内部归一为 "pil"（现状纯 PIL 渲染，零漂移）；
    后者为艺术字风格 id，仅 ai_artword 时生效。本函数只做透传，不参与逐套随机。

    layout_id_by_page：可选的「按页布局」映射 {page_index: layout_id}。批量导入用它
    实现「手机位置上下错开」（奇偶页吸顶/吸底交替）。某页缺映射或整参为 None 时，
    该页回落到统一的 layout_id（单项目/重试路径不传此参，行为零变化）。
    """
    pages = [p for p in product["pages"] if p["index"] in page_indexes]

    # 跨页延伸接收（方案 B）：接收页要拿到「上一页 layout_id + 上一页截图」才能在
    # 左缘纯算重建上一页那部右溢手机的右半。按页索引 index→screenshot 建一次查表，
    # 供 _do_one 取 index-1 页的截图（并发安全，只读页元数据，不读产物）。
    shot_by_index = {p["index"]: p.get("screenshot") for p in product["pages"]}

    # 任务清单：variant 外层、page 内层（保持原顺序语义）。每个 variant 各自
    # 预分配一套模特参考（同性别页内随机不重复），并发前算好、并发中只读。
    # variant_styles 提供时，逐套覆盖 layout/text_style/font/bg_prompt/palette_index；
    # 否则回落现有标量参数 + resolve_palette_index（单项目/重试路径零漂移）。
    tasks: list[tuple] = []
    # 本项目「跨套已用」模特集合：让后续套尽量避开前面套已用的模特，缓解多套撞脸。
    # 池被去重耗尽（used 覆盖全池）时清空重开一轮，保证不因去重而抽不出/报错。
    used_refs: set[str] = set()
    for variant in range(variants):
        vs = variant_styles[variant] if variant_styles else None
        if vs is not None:
            palette_index = vs["palette_index"]
            v_layout_id = vs["layout_id"]
            v_layout_by_page = vs["layout_id_by_page"]
            v_text_style_id = vs["text_style_id"]
            v_font_id = vs["font_id"]
            v_bg_prompt_id = vs["bg_prompt_id"]
            # 边框样式：variant_styles 提供则逐套覆盖，缺键（旧结构）回落标量参数。
            v_frame_style_id = vs.get("frame_style_id", frame_style_id)
            # 明度基调：variant_styles 提供则逐套覆盖，缺键（旧结构/重试路径）回落 None。
            v_bg_lightness = vs.get("bg_lightness")
            v_bg_light_texture = vs.get("bg_light_texture")
            v_bg_pattern = vs.get("bg_pattern")
            # 标题维度：variant_styles 提供则逐套覆盖（加权池抽出的混合模式 + 逐套风格），
            # 缺键（旧结构/重试路径）回落标量入参（headline_mode / title_style_id），零漂移。
            v_headline_mode = vs.get("headline_mode", headline_mode)
            v_title_style_id = vs.get("title_style_id", title_style_id)
        else:
            palette_index = generator.resolve_palette_index(variant, color_family)
            v_layout_id = layout_id
            v_layout_by_page = layout_id_by_page
            v_text_style_id = text_style_id
            v_font_id = font_id
            v_bg_prompt_id = bg_prompt_id
            v_frame_style_id = frame_style_id
            v_bg_lightness = None
            v_bg_light_texture = None
            v_bg_pattern = None
            v_headline_mode = headline_mode
            v_title_style_id = title_style_id
        # 若已用集合把本套需要的性别池全覆盖，则清空重开一轮（避免去重耗尽）。
        page_idxs = [p["index"] for p in pages]
        genders = {generator._gender_for_index(i) for i in page_idxs}
        if genders and all(
            used_refs.issuperset(generator._model_refs(g)) and generator._model_refs(g)
            for g in genders
        ):
            used_refs.clear()
        model_ref_alloc = generator.allocate_model_refs(page_idxs, used=used_refs)
        for page in pages:
            tasks.append((variant, palette_index, model_ref_alloc, page,
                          v_layout_id, v_layout_by_page, v_text_style_id,
                          v_font_id, v_bg_prompt_id, v_frame_style_id, v_bg_lightness,
                          v_bg_light_texture, v_bg_pattern,
                          v_headline_mode, v_title_style_id))

    def _do_one(task: tuple) -> dict:
        (variant, palette_index, model_ref_alloc, page,
         v_layout_id, v_layout_by_page, v_text_style_id,
         v_font_id, v_bg_prompt_id, v_frame_style_id, v_bg_lightness,
         v_bg_light_texture, v_bg_pattern,
         v_headline_mode, v_title_style_id) = task
        # 本页 override：实时请求优先，缺省回落持久化的 page["overrides"]。
        req_ov = (page_overrides or {}).get(str(page["index"]))
        eff_ov = req_ov if req_ov is not None else page.get("overrides")
        # 本页布局：按页映射优先（批量错开），缺省回落该套 layout_id。
        page_layout_id = (v_layout_by_page or {}).get(page["index"], v_layout_id)
        # 跨页延伸接收：把「上一页(index-1) 的 layout_id + 截图」透传给 generate_single。
        # 本页布局若声明 phone_extends_from_prev 且上一页布局声明 phone_extends_next，
        # 编排层才据此在左缘重建接续半边；否则这些参数被忽略（普通页零影响）。上一页
        # 布局同样取按页映射（延伸对靠序列排到相邻页），缺省回落该套 layout_id。
        prev_idx = page["index"] - 1
        prev_layout_id = (v_layout_by_page or {}).get(prev_idx, v_layout_id)
        prev_shot = shot_by_index.get(prev_idx)
        res = generator.generate_single(
            product, page, variant=variant,
            model=model, batch_stamp=batch_stamp,
            palette_index=palette_index,
            color_family=color_family,
            layout_id=page_layout_id,
            background_source=background_source,
            overrides=eff_ov,
            text_style_id=v_text_style_id,
            model_spec_id=model_spec_id,
            model_backend_id=model_backend_id,
            bg_prompt_id=v_bg_prompt_id,
            frame_style_id=v_frame_style_id,
            bg_lightness=v_bg_lightness,
            bg_light_texture=v_bg_light_texture,
            bg_pattern=v_bg_pattern,
            model_ref_override=model_ref_alloc.get(page["index"]),
            sticker_style_id=sticker_style_id,
            font_id=v_font_id,
            # 标题维度：逐套取值（variant_styles 提供则为加权池抽出的混合模式 + 逐套
            # 风格；否则回落标量入参）。None 时交由 generate_single 归一成默认 "pil"。
            headline_mode=v_headline_mode or "pil",
            title_style_id=v_title_style_id,
            page_plan=(page_plans or {}).get(page["index"]),
            grade=grade,
            prev_extend_layout_id=prev_layout_id,
            prev_extend_shot=prev_shot,
            prev_extend_page_index=prev_idx,
        )
        _sync_result_to_failures_store(
            product["id"], res, batch_stamp=batch_stamp
        )
        return res

    workers = concurrency if concurrency is not None else config.PROJECT_PAGE_CONCURRENCY
    workers = max(1, min(int(workers), len(tasks))) if tasks else 1

    if workers <= 1:
        # 串行路径：与改造前逐张生成行为完全一致。
        results: list[dict] = []
        for task in tasks:
            res = _do_one(task)
            results.append(res)
            if on_result is not None:
                on_result(res)
        return results

    # 并发路径：页级线程池。on_result 按「完成顺序」触发（即时进度），但返回的
    # results 必须保持「提交顺序」——variant 外层、page 内层。画廊依赖此顺序做
    # 「新1 新2 新3 新4」对应，故按任务下标回填，不能用 as_completed 的到达序。
    # 异常语义与串行路径一致：generate_single 抛异常向上传播（不吞成失败结果），
    # 由 _run_batch_job 兜底把该项目标记 error。生成失败的「正常」结果是 {ok:False}，
    # 只有意外异常才走这里。
    ordered: list[dict | None] = [None] * len(tasks)
    with ThreadPoolExecutor(max_workers=workers,
                            thread_name_prefix="page-gen") as ex:
        future_idx = {ex.submit(_do_one, t): i for i, t in enumerate(tasks)}
        for fut in as_completed(future_idx):
            i = future_idx[fut]
            res = fut.result()  # 异常在此重抛；with 退出会等待在途任务后向上传播
            ordered[i] = res
            if on_result is not None:
                on_result(res)
    return [r for r in ordered if r is not None]


def _run_job(job_id: str, product: dict, variants: int, page_indexes: list[int],
             model: str | None = None, color_family: str | None = None,
             layout_id: str | None = None, background_source: str | None = None,
             page_overrides: dict | None = None, text_style_id: str | None = None,
             model_spec_id: str | None = None, model_backend_id: str | None = None,
             bg_prompt_id: str | None = None, frame_style_id: str | None = None,
             sticker_style_id: str | None = None, font_id: str | None = None,
             headline_mode: str | None = None, title_style_id: str | None = None):
    """后台线程：逐页逐方案生成，更新进度。product 为已就绪的产品结构。

    page_overrides：{页号(str): {显隐设置}}，来自实时 UI；某页缺省时回落该页
    持久化的 product page["overrides"]。一键生成 = 两者皆空 = 零漂移。
    """
    try:
        pages = [p for p in product["pages"] if p["index"] in page_indexes]
        page_count = len(pages)
        total = page_count * variants
        # 本次生成的批次号：同批所有图共用，使画廊把它们归到一起并严格按
        # (方案号→图序) 排列，保证「新1 新2 新3 新4」的上下对应不被打乱。
        batch_stamp = datetime.now().strftime("%Y%m%d_%H%M%S%f")

        # 统一进度视图：单产品任务的子项按「方案」拆，每个方案 page_count 张。
        # variants==1 时仍是一个子项，任务中心展示一致。
        items = [
            {
                "key": f"v{v + 1}",
                "name": f"方案 {v + 1}" if variants > 1 else "生成",
                "status": "running",
                "total": page_count,
                "done": 0,
                "ok_count": 0,
                "fail_count": 0,
            }
            for v in range(variants)
        ]

        with JOBS_LOCK:
            # batch_stamp / color_family 是单产品画廊与即时进度条沿用的旧字段，保留。
            JOBS[job_id].update(
                batch_stamp=batch_stamp, color_family=color_family,
            )
            # 回填 targets：single 任务一次提交共用同一 batch_stamp，把所有
            # batch_stamp is None 的目标图位补成真实 stamp（前端据此归组防重复）。
            for tgt in JOBS[job_id].get("targets") or []:
                if tgt.get("batch_stamp") is None:
                    tgt["batch_stamp"] = batch_stamp
        _job_progress_init(job_id, total=total, items=items)
        name = product.get("name") or product.get("id") or "生成"
        _job_set_current(job_id, {"name": name, "total": total, "done": 0})

        def _on_result(res):
            # results 仍保留供画廊/即时进度条用；统一进度走 helper（按方案号归子项）。
            with JOBS_LOCK:
                JOBS[job_id]["results"].append(res)
            v = res.get("variant")
            item_key = f"v{int(v)}" if v else None
            _job_on_result(job_id, res, item_key=item_key)

        # 单项目多套：把 auto 维度（未显式指定）逐套随机、套间尽力去重，让每套各不
        # 相同；请求显式指定的维度全套沿用（显式布局/背景 → 候选池收窄成单元素；
        # 显式文字样式/字体 → 走 forced_*；显式命名色系 → 全套同配色）。variants==1
        # 时不构造 variant_styles，走原标量路径，行为零漂移。
        variant_styles = None
        if variants > 1:
            from core.text_style import list_text_styles as _lts
            from core.bg_prompt import list_bg_prompts as _lbp
            from core.fonts import valid_font_ids as _vfi
            from core.layouts import list_layouts as _ll
            # 单项目布局池：显式指定则收窄成 [layout_id]，否则交调度器产出
            # （单项目无 grade，传 None → 不做 grade 排除；空配置下等价含单布局 + 布局套）。
            layout_choices = (
                [layout_id] if layout_id else scheduler.resolve_layout_pool(None)
            )
            text_style_pool = [t["id"] for t in _lts()]
            font_pool = _vfi()
            # 背景描述池：显式指定则收窄成单元素，否则全部；仅 AI 背景时随机。
            bg_prompt_pool = (
                [bg_prompt_id] if bg_prompt_id else [b["id"] for b in _lbp()]
            )
            variant_styles = _pick_variant_styles(
                variants,
                layout_choices=layout_choices,
                valid_ids={l["id"] for l in _ll()},
                pages=pages,
                text_style_pool=text_style_pool,
                font_pool=font_pool,
                bg_prompt_pool=bg_prompt_pool,
                background_source=background_source,
                forced_text_style=text_style_id,
                forced_font=font_id,
                color_family=color_family,
                grade_id=None,
                headline_mode=headline_mode,
                forced_title_style=title_style_id,
            )

        _generate_product_images(
            product, variants, page_indexes, batch_stamp,
            model=model, color_family=color_family, layout_id=layout_id,
            background_source=background_source, page_overrides=page_overrides,
            text_style_id=text_style_id,
            model_spec_id=model_spec_id,
            model_backend_id=model_backend_id,
            bg_prompt_id=bg_prompt_id,
            frame_style_id=frame_style_id,
            sticker_style_id=sticker_style_id,
            font_id=font_id,
            headline_mode=headline_mode,
            title_style_id=title_style_id,
            variant_styles=variant_styles,
            on_result=_on_result,
        )

        for it in items:
            _job_set_item_status(job_id, it["key"], "done")
        _job_finish(job_id, status="done")
    except Exception as e:  # noqa: BLE001
        # 任何兜底失败都把任务标记为 error，避免前端卡在 running
        import traceback
        traceback.print_exc()
        _job_finish(job_id, status="error", error=f"{type(e).__name__}: {e}")


def _incomplete_pages(meta: dict) -> list[str]:
    """返回项目 meta 里「标题为空或图片缺失」的页描述，供生成期跳过判定 + 飞书文案。

    空判定：title 去首尾空白后为空串，或该页 file（截图文件名）为空。按项目 meta 判，
    不依赖 _project_to_product 的磁盘解析——「有没有给这一页配图/标题」是数据层事实，
    磁盘文件缺失属另一类损坏，会在生成时以普通失败暴露。返回空列表表示项目完整。
    """
    bad: list[str] = []
    for p in meta.get("pages") or []:
        idx = p.get("index")
        no_title = not str(p.get("title") or "").strip()
        no_shot = not str(p.get("file") or "").strip()
        if not (no_title or no_shot):
            continue
        reasons = []
        if no_title:
            reasons.append("标题为空")
        if no_shot:
            reasons.append("图片缺失")
        bad.append(f"第{idx}页{'、'.join(reasons)}")
    return bad


# ==========================================================================
# Logo 任务（kind: "logo"）——子进程编排 / 事件消费 / 归档
# ==========================================================================
# Logo / 启动图生成能力在相邻的 chatgpt-image 仓库以子进程运行，本项目只负责调度
# 与归档（见 core/logo_jobs.py、core/logo_runtime.py）。这里把 logo 任务接入统一
# JOBS 机制：对外仍是标准 kind/status/total/done/current/items 结构，每个
# project_id × variant 是一个 item，阶段 queued/logo_generating/splash_generating/
# completed/failed/cancelled。Flask 请求线程只负责登记任务 + 起后台线程，绝不在请求
# 线程等待 bridge 完成。

# bridge 的 stage 事件 → item 阶段的映射（其余原样透传）。
_LOGO_STAGE_MAP = {
    "logo_generating": "logo_generating",
    "splash_generating": "splash_generating",
}

_LOGO_THEMES = {"cartoon", "beauty", "fruit", "word"}
_LOGO_MODES = {"direct", "llm", "img2img"}
_LOGO_DEFAULT_THEME = "cartoon"
_LOGO_DEFAULT_MODE = "direct"


def _logo_item_key(project_id: str, variant: int) -> str:
    """item key：project_id × variant 唯一，用 __vN 拼接（与 bridge 的 slug 同构）。"""
    return f"{project_id}__v{variant}"


def _logo_error_detail(evt: dict) -> dict:
    """把 bridge 的失败事件整理成可持久化、可供任务中心回溯的结构化信息。"""
    err = evt.get("error") if isinstance(evt.get("error"), dict) else {}
    logo_status = evt.get("logo_status") or "unknown"
    splash_status = evt.get("splash_status") or "unknown"
    message = err.get("message") or "Logo 或启动图生成失败"
    if "LLM prompt" in message or "Prompt 生成" in message:
        stage = "prompt_generation"
    elif logo_status == "failed":
        stage = "logo_generation"
    elif splash_status == "failed":
        stage = "splash_generation"
    else:
        stage = "unknown"
    detail = {
        "stage": stage,
        "code": err.get("code") or "unknown_error",
        "message": message,
        "retryable": bool(err.get("retryable", False)),
        "logo_status": logo_status,
        "splash_status": splash_status,
        "occurred_at": evt.get("ts"),
        "theme": evt.get("theme"),
        "mode": evt.get("mode"),
    }
    http_match = re.search(r"HTTP\s+(\d{3})", message, re.IGNORECASE)
    if http_match:
        detail["http_status"] = int(http_match.group(1))
    # 图片供应商会把 OpenAI 风格错误 JSON 放在异常文本尾部；只提取诊断字段，
    # 原始 message 仍完整保留，确保 request id 等证据不丢失。
    json_start = message.find('{"error"')
    if json_start >= 0:
        try:
            provider_error = json.loads(message[json_start:]).get("error", {})
        except (json.JSONDecodeError, AttributeError):
            provider_error = {}
        if isinstance(provider_error, dict):
            if provider_error.get("code"):
                detail["provider_code"] = provider_error["code"]
            if provider_error.get("type"):
                detail["provider_error_type"] = provider_error["type"]
            if provider_error.get("message"):
                detail["provider_message"] = provider_error["message"]
    request_match = re.search(r"request id:\s*([^\s)]+)", message, re.IGNORECASE)
    if request_match:
        detail["provider_request_id"] = request_match.group(1)
    quota_match = re.search(r"剩余额度:\s*[＄$]?\s*([-+]?\d+(?:\.\d+)?)", message)
    if quota_match:
        detail["remaining_quota"] = quota_match.group(1)

    provider_code = detail.get("provider_code")
    if provider_code == "insufficient_user_quota":
        detail["resolution_hint"] = "供应商账户额度不足；充值或切换有余额的供应商凭据后再重试。"
    elif stage == "prompt_generation":
        detail["diagnostic_note"] = (
            "该历史任务只记录到 Prompt 生成重试耗尽；旧版 bridge 未保存每次 LLM 请求的"
            "底层异常，因此无法从现有记录确定是鉴权、模型配置、网络还是服务端响应问题。"
        )
        detail["resolution_hint"] = "检查文本 LLM/Vertex 的凭据、项目、区域和模型配置后重试。"
    return detail


def _logo_result_items(job_id: str, job: dict) -> list[dict]:
    """读取 Logo 结果项；磁盘原始结果优先，兼容曾被简化过的历史 JOBS 快照。"""
    try:
        result_path = logo_runtime.job_dir(job_id) / "result.json"
        disk_result = logo_jobs.read_result(result_path)
    except (OSError, ValueError):
        disk_result = None
    result = disk_result if isinstance(disk_result, dict) else job.get("_logo_result")
    items = result.get("items") if isinstance(result, dict) else None
    return items if isinstance(items, list) else []


def _logo_enrich_public_view(job: dict, view: dict) -> None:
    """给 Logo 任务公开视图补齐详细失败记录，并兼容已有历史任务。"""
    result_by_key = {}
    event_time_by_key = {}
    try:
        job_dir = logo_runtime.job_dir(str(job.get("id") or ""))
        events_path = job_dir / "events.jsonl"
        available_logs = {
            name: f"{name}.log" for name in ("stdout", "stderr")
            if (job_dir / f"{name}.log").is_file()
        }
        if available_logs:
            view["diagnostic_logs"] = available_logs
        events, _ = logo_jobs.read_events(events_path)
        for evt in events:
            if not isinstance(evt, dict) or evt.get("type") != "item_completed":
                continue
            pid, variant = evt.get("project_id"), evt.get("variant")
            if pid is not None and variant is not None:
                event_time_by_key[_logo_item_key(str(pid), int(variant))] = evt.get("ts")
    except (OSError, ValueError):
        pass
    for result_item in _logo_result_items(str(job.get("id") or ""), job):
        if not isinstance(result_item, dict):
            continue
        pid, variant = result_item.get("project_id"), result_item.get("variant")
        if pid is not None and variant is not None:
            result_by_key[_logo_item_key(str(pid), int(variant))] = result_item

    failures = []
    for item in view.get("items") or []:
        if not isinstance(item, dict) or item.get("status") not in ("error", "failed"):
            continue
        source = result_by_key.get(item.get("key"))
        if source:
            detail = _logo_error_detail(source)
            detail["occurred_at"] = detail.get("occurred_at") or event_time_by_key.get(item.get("key"))
            item["error"] = detail["message"]
            item["error_detail"] = detail
        elif not isinstance(item.get("error_detail"), dict):
            item["error_detail"] = {
                "stage": "unknown", "code": "unknown_error",
                "message": item.get("error") or "生成失败", "retryable": False,
                "logo_status": "unknown", "splash_status": "unknown",
                "occurred_at": None,
            }
        failures.append(item["error_detail"])

    if failures:
        codes = sorted({
            str(f.get("provider_code") or f.get("code") or "unknown_error")
            for f in failures
        })
        view["failure_summary"] = {
            "failed": len(failures),
            "codes": codes,
            "primary_message": failures[0].get("message") or "生成失败",
        }
        if view.get("status") == "error":
            view["error"] = (
                f"所有 {len(failures)} 个方案生成失败；"
                f"首要原因：{failures[0].get('message') or '未知原因'}"
            )


def start_logo_job(job_id: str, items: list[dict]) -> None:
    """登记一个 logo 任务并起后台线程跑 bridge。

    调用方（Flask 端点）应先构造好 items（每项含 project_id/variant/app_name/
    description/theme/mode 等 bridge 所需字段）。本函数：
    1. 先 validate_runtime()——部署不完整时直接抛 LogoRuntimeError，不登记任务、不起线程。
    2. 登记 JOBS[job_id]（kind=logo，逐项 queued），起 daemon 线程调 _run_logo_job。
    """
    logo_runtime.validate_runtime()  # 部署不全 → 抛错，调用方转可读错误，不建任务

    job_items = []
    for it in items:
        pid = it.get("project_id")
        variant = it.get("variant")
        job_items.append({
            "key": _logo_item_key(pid, int(variant)),
            "name": it.get("app_name") or pid,
            "status": "queued",
            "total": 1,
            "done": 0,
            "ok_count": 0,
            "fail_count": 0,
        })

    job = {
        "id": job_id,
        "kind": "logo",
        "status": "queued",
        "created_at": datetime.now().timestamp(),
        "finished_at": None,
        "error": None,
        "total": len(items),
        "done": 0,
        "current": None,
        "items": job_items,
        "_logo_items": items,          # 原始 bridge items（重试要用）
        "_cancel_event": threading.Event(),  # 运行时对象，_jsonable 会跳过
    }
    _register_job(job)

    t = threading.Thread(target=_run_logo_job, args=(job_id,), daemon=True)
    t.start()


def _run_logo_job(job_id: str) -> None:
    """后台线程：跑 logo bridge、消费事件更新 item 阶段、收尾归档。异常兜底 error 终态。"""
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            return
        items = list(job.get("_logo_items") or [])
        cancel_event = job.get("_cancel_event")
        job["status"] = "running"
    _persist_jobs(force=True)

    def on_event(evt: dict) -> None:
        """bridge 事件 → JOBS item 阶段。绝不解析中文 stdout，只认结构化事件。"""
        etype = evt.get("type")
        pid = evt.get("project_id")
        variant = evt.get("variant")
        if pid is None or variant is None:
            return  # job 级事件（job_started/completed/cancelled）不改 item
        key = _logo_item_key(pid, int(variant))
        if etype == "item_started":
            _job_set_item_status(job_id, key, "logo_generating")
        elif etype == "stage":
            mapped = _LOGO_STAGE_MAP.get(evt.get("stage"))
            if mapped:
                _job_set_item_status(job_id, key, mapped)
        elif etype == "item_completed":
            logo_ok = evt.get("logo_status") == "success"
            splash_ok = evt.get("splash_status") == "success"
            if logo_ok and splash_ok:
                _job_set_item_status(job_id, key, "completed")
                _job_on_result(job_id, {"ok": True}, item_key=key)
            else:
                detail = _logo_error_detail(evt)
                _job_set_item_status(
                    job_id, key, "failed", error=detail["message"],
                    error_detail=detail,
                )
                _job_on_result(job_id, {"ok": False}, item_key=key)

    def should_cancel() -> bool:
        return bool(cancel_event and cancel_event.is_set())

    try:
        summary = logo_jobs.run_job(
            job_id, items, on_event=on_event, should_cancel=should_cancel,
        )
    except logo_runtime.LogoRuntimeError as e:
        _job_finish(job_id, status="error", error=str(e))
        return
    except Exception as e:  # noqa: BLE001 兜底：任何异常都收敛成 error 终态
        logger.exception("logo 任务异常：%s", job_id)
        _job_finish(job_id, status="error", error=f"{type(e).__name__}: {e}")
        return

    # 收尾：把 run_job summary 落到 job（归档清单供前端/下载用），定终态。
    with JOBS_LOCK:
        j = JOBS.get(job_id)
        if j is not None:
            j["_logo_result"] = summary.get("result")
            # 只公开任务目录内的文件名，不暴露服务器绝对路径。
            j["diagnostic_logs"] = {
                "stdout": "stdout.log" if summary.get("stdout_log") else None,
                "stderr": "stderr.log" if summary.get("stderr_log") else None,
            }
            # archived: {pid: {variant: meta}} → 前端可读的扁平列表。
            archived_list = []
            for pid, variants in (summary.get("archived") or {}).items():
                for variant, meta in variants.items():
                    archived_list.append(meta)
            j["archived"] = archived_list
    status = summary.get("status")
    if status in ("cancelled", "timeout"):
        _job_finish(job_id, status="canceled")
    elif status == "failed":
        result_items = summary.get("result", {}).get("items", []) if isinstance(summary.get("result"), dict) else []
        failure_messages = [
            it.get("error", {}).get("message") for it in result_items
            if isinstance(it, dict) and isinstance(it.get("error"), dict)
            and it.get("error", {}).get("message")
        ]
        primary = failure_messages[0] if failure_messages else "未知原因"
        _job_finish(
            job_id, status="error",
            error=f"所有 {len(items)} 个方案生成失败；首要原因：{primary}",
        )
    else:  # completed / partial 都算任务正常收尾（部分失败在 items 里体现）
        _job_finish(job_id, status="done")


def _run_batch_job(batch_id: str):
    """后台线程：托管串行生成。逐个项目调用 _generate_product_images，
    每个项目随机选一个布局（该项目 4 张图共用），on_result 累加批量级进度。

    跨项目串行（控成本/配额）；项目内页级并发由 _generate_product_images 内部完成。
    单项目失败只更新该子项状态，不中断整批；外层兜底保留已累计进度。
    进度统一通过 _job_* helper 写入标准 schema，任务中心据此展示。
    """
    from core.layouts import list_layouts
    from core.text_style import list_text_styles
    from core.bg_prompt import list_bg_prompts
    from core.fonts import valid_font_ids
    from core.frame_style import list_frame_styles

    job = JOBS[batch_id]
    variants = job["_variants"]
    model = job["_model"]
    color_family = job["_color_family"]
    model_spec_id = job.get("_model_spec")
    model_backend_id = job.get("_model_backend")
    frame_style_id = job.get("_frame_style")
    # 人像策略级别：批量显式选值（可能 None）；每项目再按 meta 回落，见下方循环。
    job_grade_id = job.get("_grade")
    # 标题维度：headline_mode 是「闸门」——"ai_artword" 时 _pick_variant_styles 逐套按
    # 加权池抽 pil/ai_artword（一批里混合出现），其余归一 pil（全套现状纯 PIL，零漂移）。
    # title_style_id 为显式指定的艺术字风格，命中 ai_artword 的套沿用它，空则逐套随机风格。
    # 缺键（130 落盘恢复的旧任务）→ None → 归一 pil。
    headline_mode = job.get("_headline_mode")
    title_style_id = job.get("_title_style")
    layout_ids = [l["id"] for l in list_layouts()]
    # valid_ids：注册表内全部合法布局 id，仅供下方 _pick_variant_styles 做成员校验。
    # 布局候选池本身（单布局 + 布局套 + 布局序列的组织，及 grade 剔除）已下沉调度器，
    # 不在此拼装；错开/交替/跨页序列等造型规则的数据源见 scheduler_config.json。
    valid_ids = set(layout_ids)
    # 布局候选池改由调度器产出，是唯一真源：resolve_layout_pool 已含「单布局(str) +
    # 布局套(tuple, 二元交替) + 布局序列(list, 逐页固定顺序)」，并按该任务 grade 的
    # exclude_layouts 统一剔除（单布局命中即剔、套/序列含被禁成员整条剔）、set_only
    # 布局只在套/序列内出现。117 已把 BATCH_LAYOUT_PAIRS、SEQUENCES 的数据迁进
    # scheduler_config.json（layout_sets / layout_sequences）；常量保留仅作兼容/测试引用。
    layout_choices: list[object] = scheduler.resolve_layout_pool(job_grade_id)
    # 布局显式强制：请求指定了 layout → 收窄候选池成单元素，_pick_variant_styles
    # 全套沿用该布局（与单图 _run_job 同款）；空 → 维持上面的完整候选池随机。
    forced_layout = job.get("_layout")
    if forced_layout and forced_layout in valid_ids:
        layout_choices = [forced_layout]
    # 批量导入的「初始化设置随机」：布局、文字样式、背景描述各自逐项目随机
    # （同一项目 4 张图共用一套）。请求显式指定文字样式时全批沿用，否则随机。
    text_style_pool = [t["id"] for t in list_text_styles()]
    bg_prompt_pool = [b["id"] for b in list_bg_prompts()]
    # 背景描述显式强制：请求指定了 bg_prompt → 收窄成单元素全套沿用（仅 AI 背景生效，
    # upload 背景该维度本就为 None）；空 → 维持完整池随机。
    forced_bg_prompt = job.get("_bg_prompt")
    if forced_bg_prompt and forced_bg_prompt in set(bg_prompt_pool):
        bg_prompt_pool = [forced_bg_prompt]
    forced_text_style = job.get("_text_style")
    # 字体维度：与 text_style 平级独立随机。请求显式指定则全批沿用，否则逐项目
    # 在字体库内随机；空字体库 → font_pool 为 [] → 选出 None → 不注入（零漂移）。
    font_pool = valid_font_ids()
    forced_font = job.get("_font_id")
    # 边框样式维度：与 font 平级独立随机。请求显式指定则全批沿用，否则逐套在
    # 全部边框预设内随机去重（含彩色机身）。空池 → 选出 None → 回退默认（零漂移）。
    frame_style_pool = [f["id"] for f in list_frame_styles()]
    forced_frame_style = job.get("_frame_style")

    # 统一进度视图：批量任务的子项按「项目」拆，每个 item.key=pid。预构建一遍，
    # 任务中心从一开始就能列出全部项目（含待生成态），不依赖执行进度。
    # 续跑（resume 重起本线程）时：已 done 的子项整条保留（连同其 done/ok/fail 计数），
    # 循环里靠 [1] 的 done 跳过逻辑不重做；其余子项（error/skipped/queued/running）重置为
    # queued 以重跑（显式 _skip_pids 的项目仍会在循环里被再次跳过）。首次运行时 job 无
    # 既有 items，全部走 fresh queued 分支，行为零漂移。
    project_ids = job["project_ids"]
    with JOBS_LOCK:
        prev_items = {
            it.get("key"): it for it in (JOBS[batch_id].get("items") or [])
        }
    metas: dict[str, dict | None] = {}
    items: list[dict] = []
    grand_total = 0
    done_so_far = 0
    for pid in project_ids:
        meta = _load_project(pid)
        metas[pid] = meta
        if meta:
            product = _project_to_product(meta)
            name = product.get("name", pid)
            cnt = len(product["pages"]) * variants
        else:
            name = pid
            cnt = 0
        grand_total += cnt
        prev = prev_items.get(pid)
        if prev and prev.get("status") in ("done", "paused"):
            # 续跑：已完成子项整条保留（连同 done/ok/fail 计数），循环靠只挑 queued 天然
            # 不重做；paused 子项（行级暂停留下的）也整条保留其 paused 状态，重起线程后
            # 不被误当 queued 重跑——只有 resume_item 端点显式置回 queued 的那个才会跑。
            items.append(dict(prev))
            done_so_far += int(prev.get("done") or 0)
        else:
            items.append({
                "key": pid, "name": name, "status": "queued",
                "total": cnt, "done": 0, "ok_count": 0, "fail_count": 0,
            })

    _job_progress_init(batch_id, total=grand_total, items=items)
    # _job_progress_init 把 done 归零；续跑时把已完成图数补回，进度条不倒退。
    if done_so_far:
        with JOBS_LOCK:
            j = JOBS.get(batch_id)
            if j is not None:
                j["done"] = done_so_far
        _persist_jobs()

    # 生成期跳过的项目（标题/图片为空）：整批跑完统一发一条飞书告警。
    skipped_hits: list[str] = []

    try:
        # 多趟状态扫描调度（替代单趟 for）：每趟从 items 里按 project_ids 顺序挑下一个
        # status=="queued" 的项目跑，跑完回到趟首重扫。这样「行级暂停」= 把该项目行置
        # paused（本趟及后续趟都跳过它，先跑别的），「行级继续」= 置回 queued（下一趟自然
        # 被捡起重排）。done/error/skipped 状态天然不再被选中；paused 亦被跳过。
        while True:
            # 任务级停止检查：pause/cancel 端点 set 了 _stop_event → 整任务停，跳出循环，
            # 循环后按 _stop_reason 定终态（paused/canceled）。已在跑的当前项目会先跑完
            # 4 张图（不留半套脏图），本趟结束回到这里才被拦下。
            ev = JOBS[batch_id].get("_stop_event")
            if ev is not None and ev.is_set():
                break

            # 挑下一个待生成项目：按 project_ids 顺序取第一个 queued（保证确定性）。
            # paused / done / error / skipped 均不入选；无 queued → 本轮调度结束。
            with JOBS_LOCK:
                j = JOBS.get(batch_id)
                items_now = (j.get("items") if j else None) or []
                status_by = {it.get("key"): it.get("status") for it in items_now}
            pid = next(
                (p for p in project_ids if status_by.get(p) == "queued"), None
            )
            if pid is None:
                break

            # 显式跳过：skip_item 端点把 pid 加进 _skip_pids → 扫描到它时置 skipped、
            # 从 total 扣该项目图数、清其 targets（复用 128 建立的持锁扣减模式）。
            with JOBS_LOCK:
                j = JOBS.get(batch_id)
                skip = (j.get("_skip_pids") if j else None) or set()
                do_skip = pid in skip
            if do_skip:
                meta = metas.get(pid)
                skip_total = len(meta.get("pages") or []) * variants if meta else 0
                _job_set_item_status(batch_id, pid, "skipped")
                with JOBS_LOCK:
                    j = JOBS.get(batch_id)
                    if j is not None:
                        j["total"] = max(0, (j.get("total") or 0) - skip_total)
                        j["targets"] = [
                            t for t in (j.get("targets") or [])
                            if t.get("product_id") != pid
                        ]
                _persist_jobs()
                continue

            meta = metas.get(pid)
            if meta is None:
                _job_set_item_status(batch_id, pid, "error", error="项目不存在")
                continue

            # 生成期完整性校验：任一页标题为空或图片缺失 → 跳过整个项目，不生成任何图。
            # 按项目 meta 判（在 _project_to_product 之前，避免磁盘解析噪声）。该 pid 子项
            # 置 error（前端红字显示原因），并把它的图片数从 job.total 扣除、清掉其 targets
            # 占位，使进度条能到满、前端不再预铺其在途空行。
            bad = _incomplete_pages(meta)
            if bad:
                reason = "；".join(bad)
                pname = meta.get("name") or pid
                skip_total = len(meta.get("pages") or []) * variants
                _job_set_item_status(
                    batch_id, pid, "error", error=f"已跳过（不完整）：{reason}"
                )
                skipped_hits.append(f"pid={pid} 名「{pname}」：{reason}")
                with JOBS_LOCK:
                    j = JOBS.get(batch_id)
                    if j is not None:
                        j["total"] = max(0, (j.get("total") or 0) - skip_total)
                        j["targets"] = [
                            t for t in (j.get("targets") or [])
                            if t.get("product_id") != pid
                        ]
                _persist_jobs()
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
            # 每套(variant)各自随机化 layout/text_style/font/bg_prompt/配色，套间尽力
            # 去重：把「逐项目只随机一次」下沉到套级，让三套各不相同。请求显式指定的
            # 维度全套沿用（forced_* / 命名色系）；auto 维度逐套去重随机。布局候选池
            # 仍是「单布局 + BATCH_LAYOUT_PAIRS 配对」，命中配对时按页交替。
            variant_styles = _pick_variant_styles(
                variants,
                layout_choices=layout_choices,
                valid_ids=valid_ids,
                pages=product["pages"],
                text_style_pool=text_style_pool,
                font_pool=font_pool,
                frame_style_pool=frame_style_pool,
                bg_prompt_pool=bg_prompt_pool,
                background_source=background_source,
                forced_text_style=forced_text_style,
                forced_font=forced_font,
                forced_frame_style=forced_frame_style,
                color_family=color_family,
                grade_id=job_grade_id,
                headline_mode=headline_mode,
                forced_title_style=title_style_id,
            )
            # 批量不强制下发默认 override，回落项目页自身设置：page_overrides=None
            # 让 _generate_product_images 内部 eff_ov 走回落分支，读项目页持久化的
            # page["overrides"]（建项目时已写入默认）。这样「项目设了什么、批量就
            # 生成什么」，某页开启的标题等设置不再被默认 off 强制覆盖。
            page_overrides = None
            batch_stamp = datetime.now().strftime("%Y%m%d_%H%M%S%f")

            # 回填 targets：把本项目（pid）名下所有 batch_stamp is None 的目标图位
            # 补成刚生成的真实 stamp。持 JOBS_LOCK 保证与前端读取并发安全。
            with JOBS_LOCK:
                for tgt in JOBS[batch_id].get("targets") or []:
                    if tgt.get("product_id") == pid and tgt.get("batch_stamp") is None:
                        tgt["batch_stamp"] = batch_stamp
            _persist_jobs()

            # 人像策略级别：批量显式 _grade > 项目 meta["grade"] > 默认 8。
            # 在并发之前对本项目跑一次 planner，产出 {page_index: PagePlan}，各页据此
            # 执行（none 跳过 / replace 复用已定位框 / corner 外放）。planner 异常时
            # 回落旧逻辑（grade/page_plans 皆 None），仅本项目降级、不中断整批。
            try:
                from core.grade import get_grade
                from core.grade_planner import plan_pages
                eff_grade = get_grade(job_grade_id if job_grade_id else meta.get("grade"))
                # 199 清理：config.get_client() 已删除；plan_pages 的 client 形参
                # 一路下沉到 photo_locator.locate_largest_embedded_photo 已是弃用死参数
                # （194 迁移后该函数改走 analyze_with_fallback，传入值被忽略），故直接传 None。
                page_plans = plan_pages(eff_grade, product["pages"], None)
            except Exception as exc:  # noqa: BLE001
                logger.warning(f"项目 {pid} 级别规划失败，回落旧逻辑: {exc}")
                eff_grade = None
                page_plans = None

            _job_set_item_status(batch_id, pid, "running")
            _job_set_current(batch_id, {
                "id": pid, "name": name, "total": total, "done": 0,
            })

            try:
                # 跨项目仍串行（控成本/配额）；项目内页级并发由本函数内部完成。
                _generate_product_images(
                    product, variants, page_indexes, batch_stamp,
                    model=model, color_family=color_family,
                    background_source=background_source,
                    page_overrides=page_overrides,
                    model_spec_id=model_spec_id,
                    model_backend_id=model_backend_id,
                    frame_style_id=frame_style_id,
                    headline_mode=headline_mode,
                    title_style_id=title_style_id,
                    variant_styles=variant_styles,
                    grade=eff_grade,
                    page_plans=page_plans,
                    on_result=lambda res, _pid=pid: _job_on_result(
                        batch_id, res, item_key=_pid
                    ),
                )
            except Exception as exc:  # noqa: BLE001
                import traceback
                traceback.print_exc()
                _job_set_item_status(
                    batch_id, pid, "error",
                    error=f"{type(exc).__name__}: {exc}",
                )
                continue

            _job_set_item_status(batch_id, pid, "done")

        # 跳过项目飞书告警（整批一条汇总）：标题/图片为空需人工补录，故播报。
        # send 绝不外抛，放收尾处不影响任务终态。
        if skipped_hits:
            lines = "\n".join(f"- {h}" for h in skipped_hits)
            feishu_notify.send(
                f"⚠️ 批量生成：{len(skipped_hits)} 个项目因标题/图片为空被跳过，"
                f"请人工检查补录\n{lines}"
            )

        # 通知期间任务仍可接受 pause/cancel，因此必须在通知完成后读取最新控制状态，
        # 并在同一把锁内完成判定与终态提交，避免 accepted 控制被旧的 done 覆盖。
        with JOBS_LOCK:
            job = JOBS.get(batch_id)
            if job is None:
                return
            ev = job.get("_stop_event")
            if ev is not None and ev.is_set():
                reason = job.get("_stop_reason")
                finish_status = "canceled" if reason == "cancel" else "paused"
            else:
                items_now = job.get("items") or []
                has_paused = any(it.get("status") == "paused" for it in items_now)
                finish_status = "paused" if has_paused else "done"
            _job_finish_locked(job, status=finish_status)
        _persist_jobs(force=True)
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        _job_finish(batch_id, status="error", error=f"{type(e).__name__}: {e}")


def _run_retry_job(job_id: str, product: dict, page_index: int, variant_index: int,
                   model: str | None = None, batch_stamp: str | None = None,
                   color_family: str | None = None,
                   layout_id: str | None = None, background_source: str | None = None,
                   page_overrides: dict | None = None, text_style_id: str | None = None,
                   model_spec_id: str | None = None, model_backend_id: str | None = None,
                   bg_prompt_id: str | None = None, frame_style_id: str | None = None,
                   font_id: str | None = None):
    """后台线程：重试单张图（先删旧图，再按同图序/方案号生成）。

    batch_stamp 传入原图批次号，使重试生成的新图原位替换、不改变行内位置。
    """
    # item key 与 single 一致的规则，任务中心按此归子项。
    item_key = f"p{page_index}_v{variant_index + 1}"
    try:
        page = next((p for p in product["pages"] if p["index"] == page_index), None)
        if not page:
            raise ValueError(f"未找到图序 {page_index}")

        page_name = page.get("page") or page.get("title") or f"图{page_index}"
        _job_progress_init(job_id, total=1, items=[{
            "key": item_key,
            "name": page_name,
            "status": "running",
            "total": 1,
            "done": 0,
            "ok_count": 0,
            "fail_count": 0,
        }])
        _job_set_current(job_id, {"name": page_name, "total": 1, "done": 0})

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
            text_style_id=text_style_id,
            model_spec_id=model_spec_id,
            model_backend_id=model_backend_id,
            bg_prompt_id=bg_prompt_id,
            frame_style_id=frame_style_id,
            font_id=font_id,
        )
        _sync_result_to_failures_store(
            product["id"], res, batch_stamp=batch_stamp
        )
        # results 仍保留供画廊读取；统一进度经 helper 累计。
        with JOBS_LOCK:
            JOBS[job_id]["results"].append(res)
        _job_on_result(job_id, res, item_key=item_key)
        if res.get("ok"):
            _job_set_item_status(job_id, item_key, "done")
            _job_finish(job_id, status="done")
        else:
            _job_set_item_status(job_id, item_key, "error",
                                 error=res.get("error") or "生成失败")
            _job_finish(job_id, status="error",
                        error=res.get("error") or "生成失败")
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        _job_set_item_status(job_id, item_key, "error",
                             error=f"{type(e).__name__}: {e}")
        _job_finish(job_id, status="error", error=f"{type(e).__name__}: {e}")


def _resolve_product(product_id: str) -> dict | None:
    """在上传项目中查找产品结构。"""
    if not product_id:
        return None
    proj = _load_project(product_id)
    if proj:
        return _project_to_product(proj)
    return None


def _run_bg_regen_set_job(job_id: str, product: dict, page_indexes: list[int],
                          variant_index: int, model: str | None, batch_stamp: str,
                          bg_prompt_id: str | None = None,
                          bg_fragment: str | None = None):
    """后台线程：行级重生背景。AI 只产一张新背景，换图全程纯 PIL。

    流程：① 用本行第 1 页的 meta 上下文调一次 AI 生成新背景字节；② 把这张写进
    本行每页的 __bg_user.png 覆盖层（4 张共享同一张）；③ 每页跑 recompose_single
    (background_source="upload") 纯本地重合成，手机/模特/文字层原样复用、零漂移。

    bg_prompt_id / bg_fragment 为本行手动指定的背景描述：bg_fragment（自定义文本）优先，
    其次 bg_prompt_id（池内条目）；都为空时回落第 1 页 meta 的原背景描述。

    相比旧实现（每页重跑完整 generate_single 管线）：AI 调用 4→1，模特绝不重生。
    """
    from core import layers_store as ls
    try:
        pages_by_idx = {p["index"]: p for p in product["pages"]}
        # 有效页：既在请求页序里、又能定位到 page 定义。
        valid_idx = [pidx for pidx in page_indexes if pidx in pages_by_idx]
        total = len(valid_idx)
        with JOBS_LOCK:
            JOBS[job_id].update(status="running", total=total, done=0, results=[])

        if not valid_idx:
            with JOBS_LOCK:
                JOBS[job_id]["status"] = "done"
                JOBS[job_id]["finished_at"] = datetime.now().timestamp()
            return

        def _rel(pidx: int) -> str:
            return (f"{product['id']}/{product['id']}_p{pidx}"
                    f"_v{variant_index + 1}_{batch_stamp}.png")

        # 1) AI 生成一张新背景：用第 1 页的 meta 上下文（palette/布局/背景描述）。
        #    手动指定的背景描述（bg_fragment / bg_prompt_id）覆盖 meta 里的旧描述。
        first_idx = valid_idx[0]
        first_meta = ls.read_meta(_rel(first_idx))
        bg_res = generator.generate_bg_image_bytes(
            product, pages_by_idx[first_idx], meta=first_meta, model=model,
            bg_prompt_id=bg_prompt_id, bg_fragment=bg_fragment,
        )
        if not bg_res.get("ok"):
            # 背景生成失败：整行标失败，逐页写失败库便于画廊显示重试。
            for pidx in valid_idx:
                res = {
                    "ok": False, "page_index": pidx, "variant": variant_index + 1,
                    "batch_stamp": batch_stamp,
                    "error": bg_res.get("error") or "背景生成失败",
                    "reason": bg_res.get("reason"), "blocked": bg_res.get("blocked"),
                }
                _sync_result_to_failures_store(product["id"], res, batch_stamp=batch_stamp)
                with JOBS_LOCK:
                    JOBS[job_id]["results"].append(res)
                    JOBS[job_id]["done"] += 1
            with JOBS_LOCK:
                JOBS[job_id]["status"] = "done"
                JOBS[job_id]["finished_at"] = datetime.now().timestamp()
            return

        bg_data = bg_res["data"]

        # 2)+3) 逐页：写 __bg_user.png 覆盖层 → 纯本地 recompose（共享同一张背景）。
        for pidx in valid_idx:
            rel = _rel(pidx)
            stem = ls._stem(rel)
            if not ls.has_layers(product["id"], stem):
                res = {
                    "ok": False, "page_index": pidx, "variant": variant_index + 1,
                    "batch_stamp": batch_stamp, "error": "NO_LAYERS",
                    "detail": "该图无持久化图层，无法本地换背景，请用「重试」重新生成",
                }
                _sync_result_to_failures_store(product["id"], res, batch_stamp=batch_stamp)
                with JOBS_LOCK:
                    JOBS[job_id]["results"].append(res)
                    JOBS[job_id]["done"] += 1
                continue

            ls.save_layer_bytes(ls.bg_user_path(product["id"], stem), bg_data)
            res = generator.recompose_single(
                rel, product["id"], {"background_source": "upload"},
            )
            # recompose 只返回 {ok, rel_path}；补齐失败库/前端所需的定位字段。
            res.setdefault("page_index", pidx)
            res.setdefault("variant", variant_index + 1)
            res.setdefault("batch_stamp", batch_stamp)
            _sync_result_to_failures_store(product["id"], res, batch_stamp=batch_stamp)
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


def _run_model_regen_job(job_id: str, product: dict, rel_path: str,
                         ref_paths: list[str], model: str | None,
                         tmp_ref: str | None):
    """后台线程：即时调整「换模特」。AI 按产品主题现生成一张白底模特 → 覆盖模特图层 →
    纯 PIL recompose 原位换图。

    流程：① generate_corner_model_single（白底临时图）；② save_layer_copy 覆盖
    __model.png；③ 删旧 __model_crop.png（强制编辑器重算预览）；④ meta 写回
    model_is_user_upload=False / show_model=True / model_box=None（重抽回预设位，
    避免旧自定义框套新人物宽高比错位）；⑤ recompose_single 纯本地重合成。

    上传参考图（tmp_ref）只作 AI 参考、不直贴，用完即删。
    """
    from core import layers_store as ls
    pid = product["id"]
    stem = ls._stem(rel_path)
    try:
        with JOBS_LOCK:
            JOBS[job_id].update(status="running", total=1, done=0, results=[])

        meta = ls.load_meta(pid, stem) or {}
        page = {"index": meta.get("page_index", 1)}

        gen_path = generator.generate_corner_model_single(
            product, page, ref_paths, model=model,
        )
        if not gen_path:
            with JOBS_LOCK:
                JOBS[job_id]["status"] = "error"
                JOBS[job_id]["error"] = "模特生成失败：AI 未返回图片"
                JOBS[job_id]["finished_at"] = datetime.now().timestamp()
            return

        # 覆盖模特图层（白底）；recompose 贴图时按 model_is_user_upload=False 走抠图分支。
        ls.save_layer_copy(ls.model_path(pid, stem), gen_path)
        # 删旧裁剪预览，强制编辑器下次重算（新人物）。
        crop = ls.model_crop_path(pid, stem)
        if crop.exists():
            try:
                crop.unlink()
            except OSError:
                pass
        meta.update({
            "model_is_user_upload": False,
            "show_model": True,
            "model_box": None,  # 重抽回预设位（新人物宽高比可能变，旧框会错位）
            "model_ai_fallback": False,  # AI 现生成模特成功覆盖 → 不再是回退态，清零角标
        })
        ls.save_meta(pid, stem, meta)

        res = generator.recompose_single(rel_path, pid, {"show_model": "on"})
        res.setdefault("page_index", meta.get("page_index"))
        res.setdefault("variant", meta.get("variant"))
        res.setdefault("batch_stamp", meta.get("batch_stamp"))
        if res.get("ok"):
            # cache-buster：原位换图后 rel_path 不变，用 mtime 强制前端刷新。
            try:
                res["mtime"] = int((config.OUTPUT_DIR / rel_path).stat().st_mtime)
            except OSError:
                pass
        with JOBS_LOCK:
            JOBS[job_id]["results"].append(res)
            JOBS[job_id]["done"] = 1
            if res.get("ok"):
                JOBS[job_id]["status"] = "done"
            else:
                JOBS[job_id]["status"] = "error"
                JOBS[job_id]["error"] = res.get("detail") or res.get("error") or "重合成失败"
            JOBS[job_id]["finished_at"] = datetime.now().timestamp()
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "error"
            JOBS[job_id]["error"] = f"{type(e).__name__}: {e}"
            JOBS[job_id]["finished_at"] = datetime.now().timestamp()
    finally:
        # 临时上传参考图用完即删。
        if tmp_ref:
            try:
                Path(tmp_ref).unlink()
            except OSError:
                pass


def _run_headline_regen_job(job_id: str, product_id: str, rel_path: str,
                            title_style: str | None, model: str | None):
    """后台线程：即时调整「换成 AI 艺术字标题 / 换风格」。现调 AI 生成艺术字图层 →
    落盘 → 更新 meta → 纯 PIL recompose 贴回（regen_ai_headline 内部收敛全部逻辑）。

    幂等复用：同一风格且图层在时 regen_ai_headline 跳过生成、只重贴。job 结果含原位
    换好的 rel_path + mtime（cache-buster），仿 _run_model_regen_job。
    """
    from core import layers_store as ls
    try:
        with JOBS_LOCK:
            JOBS[job_id].update(status="running", total=1, done=0, results=[])

        res = generator.regen_ai_headline(
            rel_path, product_id, title_style_id=title_style, model=model,
        )
        stem = ls._stem(rel_path)
        meta = ls.load_meta(product_id, stem) or {}
        res.setdefault("page_index", meta.get("page_index"))
        res.setdefault("variant", meta.get("variant"))
        res.setdefault("batch_stamp", meta.get("batch_stamp"))
        if res.get("ok"):
            try:
                res["mtime"] = int((config.OUTPUT_DIR / rel_path).stat().st_mtime)
            except OSError:
                pass
        with JOBS_LOCK:
            JOBS[job_id]["results"].append(res)
            JOBS[job_id]["done"] = 1
            if res.get("ok"):
                JOBS[job_id]["status"] = "done"
            else:
                JOBS[job_id]["status"] = "error"
                JOBS[job_id]["error"] = res.get("detail") or res.get("error") or "生成失败"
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
    return render_template(
        "index.html",
        model=config.IMAGE_MODEL,
        models=config.AVAILABLE_IMAGE_MODELS,
        default_model=config.IMAGE_MODEL,
        asset_version=_asset_version(),
        canvas_width=config.CANVAS_WIDTH,
        canvas_height=config.CANVAS_HEIGHT,
    )


# ---------- 单张出图测试页 ----------
# 用途：验证 bg_prompt / prompt_builder 等改动的真实出图效果，只出一张。
# 图片与 title 全部写死，直调 generator.generate_single（与 scratch/test_generation.py
# 同款范式），不走项目/画廊/失败库那套。前端点一次按钮 → 后台线程出一张 → 轮询展示。

# 写死的测试输入：手机截图 + 标题。改这里即可换测试素材。
_TEST_SCREENSHOT = str(config.BASE_DIR / "inputImages" / "555.png")
_TEST_TITLE = "Track your daily habits"


@app.route("/test")
def test_page():
    """单张出图测试页：走批量随机路径，只出一张，回显本次命中的随机参数。"""
    from core.grade import list_grades, DEFAULT_GRADE_ID
    return render_template(
        "test.html",
        models=config.AVAILABLE_IMAGE_MODELS,
        default_model=config.IMAGE_MODEL,
        screenshot_exists=Path(_TEST_SCREENSHOT).exists(),
        screenshot_path=_TEST_SCREENSHOT,
        title=_TEST_TITLE,
        pools=_test_random_pools(),
        grades=list_grades(),
        default_grade=DEFAULT_GRADE_ID,
    )


def _test_random_pools() -> list[dict]:
    """铺给测试页展示的「随机抽取来源」：每个维度的候选池大小 + 前几个 id。

    只是让页面说明白「这些值是从哪随机来的、池子多大」，具体命中值在点生成后
    由 job.picked 回显。与 _test_random_params 用的是同一批池子。
    """
    from core.layouts import list_layouts
    from core.text_style import list_text_styles
    from core.bg_prompt import list_bg_prompts
    from core.fonts import valid_font_ids
    from core.frame_style import list_frame_styles

    def _row(label, ids):
        ids = list(ids)
        sample = "、".join(ids[:6]) + ("…" if len(ids) > 6 else "")
        return {"label": label, "count": len(ids), "sample": sample or "（空）"}

    return [
        _row("布局 layout", [l["id"] for l in list_layouts()]),
        _row("文字样式 text_style", [t["id"] for t in list_text_styles()]),
        _row("字体 font", valid_font_ids()),
        _row("边框 frame_style", [f["id"] for f in list_frame_styles()]),
        _row("背景池 bg_prompt", [b["id"] for b in list_bg_prompts()]),
    ]


@app.route("/test_screenshot")
def test_screenshot():
    """预览写死的测试截图（在 outputs 之外，单独 serve）。"""
    p = Path(_TEST_SCREENSHOT)
    if not p.exists():
        abort(404)
    return send_file(str(p))


@app.route("/api/test_generate", methods=["POST"])
def api_test_generate():
    """写死单张生成：构造最小 product/page，后台线程调 generate_single。

    返回 {job_id}；前端按 job_id 轮询 /api/test_job。可选传 model 覆盖模型，
    其余维度（layout/text_style/bg_prompt 等）全部留空走各自默认，方便看
    改动后的默认效果。
    """
    if not Path(_TEST_SCREENSHOT).exists():
        raise APIError(f"测试截图不存在：{_TEST_SCREENSHOT}", 400)

    data = request.get_json(silent=True) or {}
    model = config.resolve_model(data.get("model")) if data.get("model") else None
    # 人像策略级别：与批量同款解析。空则留 None，由线程 get_grade(None) 回落默认 8。
    grade_id = (data.get("grade") or "").strip() or None
    # 突破式内嵌开关（半身人像冲出内嵌框顶）：独立手动路径，默认关闭。
    breakout = bool(data.get("breakout"))
    # 本地图模式：跳过生图、从模特库随机挑一张当人像素材，仅用于肉眼看版式。
    # 测试页默认开启（缺省 True），避免误触真实生图。
    breakout_local = bool(data.get("breakout_local", True))
    # 标题维度：只认 "ai_artword"，其余（含空/非法值）一律归一 "pil"（现状路径），
    # 与主生成端点同款解析。title_style 空 → None（交 resolve_title_style 回落库 default）。
    headline_mode = (
        "ai_artword" if (data.get("headline_mode") or "").strip() == "ai_artword" else "pil"
    )
    title_style = (data.get("title_style") or "").strip() or None

    # 复刻批量：layout / text_style / font / bg_prompt 逐次随机抽（同批量线程的池子
    # 与规则），出一张就是「批量里随机命中的一种组合」。抽出的值随 job 存下供回显。
    picked = _test_random_params()

    # 最小 product/page 结构：字段对齐 _project_to_product 产出的形状。
    product = {
        "id": "_test",
        "name": "测试",
        "intro": "测试单张出图",
        "type": "App",
        "pages": [],
    }
    page = {
        "index": 1,
        "page": "测试页",
        "title": _TEST_TITLE,
        "screenshot": _TEST_SCREENSHOT,
    }
    product["pages"] = [page]

    job_id = uuid.uuid4().hex[:12]
    _register_job({
        "id": job_id,
        "kind": "test",
        "mode": "test",
        "created_at": datetime.now().timestamp(),
        "status": "queued",
        "result": None,
        "finished_at": None,
        "error": None,
        # 本次随机命中的参数：公开视图（不带 _ 前缀）→ 前端轮询可回显。
        "picked": picked,
        "_product": product,
        "_page": page,
        "_model": model,
        "_picked": picked,
        "_grade": grade_id,
        "_breakout": breakout,
        "_breakout_local": breakout_local,
        "_headline_mode": headline_mode,
        "_title_style": title_style,
    })

    t = threading.Thread(target=_run_test_job, args=(job_id,), daemon=True)
    t.start()
    return jsonify({"job_id": job_id})


def _test_random_params() -> dict:
    """按批量线程 _run_batch_job 的同款池子与规则，随机抽一套生成参数。

    返回 {layout_id, text_style_id, font_id, bg_prompt_id}。测试页固定单张、
    AI 背景，故不涉及布局配对（by_page 错开）与本地上传背景。
    """
    from core.layouts import list_layouts
    from core.text_style import list_text_styles
    from core.bg_prompt import list_bg_prompts
    from core.fonts import valid_font_ids

    layout_pool = [l["id"] for l in list_layouts()]
    text_style_pool = [t["id"] for t in list_text_styles()]
    bg_prompt_pool = [b["id"] for b in list_bg_prompts()]
    font_pool = valid_font_ids()
    return {
        "layout_id": random.choice(layout_pool) if layout_pool else None,
        "text_style_id": random.choice(text_style_pool) if text_style_pool else None,
        "font_id": random.choice(font_pool) if font_pool else None,
        "bg_prompt_id": random.choice(bg_prompt_pool) if bg_prompt_pool else None,
        # 边框跟随背景（与主生成路径一致），不随机。
        "frame_style_id": "auto",
    }


def _run_test_job(job_id: str):
    """后台线程：按随机命中的参数出一张。异常兜底为 error 终态。"""
    job = JOBS.get(job_id)
    if job is None:
        return
    with JOBS_LOCK:
        job["status"] = "running"
    try:
        picked = job["_picked"]
        batch_stamp = datetime.now().strftime("%Y%m%d_%H%M%S%f")
        product = job["_product"]
        page = job["_page"]

        # 人像策略级别：与批量同款——并发前跑一次 planner 产出本页 PagePlan，
        # generate_single 据此执行（none 跳过 / replace 复用框 / corner 外放）。
        # 空级别 → get_grade(None) 回落默认 8（每页外放，与旧测试行为等价，零回归）。
        # planner 异常时回落旧启发式（grade/page_plan 皆 None），仅本次降级、不中断。
        try:
            from core.grade import get_grade
            from core.grade_planner import plan_pages
            eff_grade = get_grade(job.get("_grade"))
            # 199 清理：同上，config.get_client() 已删除，client 是弃用死参数，传 None。
            page_plans = plan_pages(eff_grade, product["pages"], None)
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"单张测试级别规划失败，回落旧逻辑: {exc}")
            eff_grade = None
            page_plans = None

        res = generator.generate_single(
            product=product,
            page=page,
            variant=0,
            model=job["_model"],
            batch_stamp=batch_stamp,
            layout_id=picked.get("layout_id"),
            text_style_id=picked.get("text_style_id"),
            font_id=picked.get("font_id"),
            bg_prompt_id=picked.get("bg_prompt_id"),
            frame_style_id=picked.get("frame_style_id"),
            grade=eff_grade,
            page_plan=(page_plans or {}).get(page["index"]),
            breakout=job.get("_breakout", False),
            breakout_local=job.get("_breakout_local", True),
            # 标题维度：缺键 → 归一 pil（旧任务/落盘恢复零漂移）。
            headline_mode=job.get("_headline_mode") or "pil",
            title_style_id=job.get("_title_style"),
        )
        with JOBS_LOCK:
            job["result"] = res
            job["status"] = "done" if res.get("ok") else "error"
            if not res.get("ok"):
                job["error"] = res.get("error") or "生成失败"
            job["finished_at"] = datetime.now().timestamp()
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        with JOBS_LOCK:
            job["status"] = "error"
            job["error"] = f"{type(e).__name__}: {e}"
            job["finished_at"] = datetime.now().timestamp()


@app.route("/api/test_job/<job_id>")
def api_test_job(job_id):
    """轮询单张测试任务：剔除 _ 前缀内部键。"""
    job = JOBS.get(job_id)
    if job is None or job.get("mode") != "test":
        return jsonify({"error": "not found"}), 404
    return jsonify(_job_public_view(job))


def _asset_version() -> int:
    """以静态文件最新修改时间作为版本号，避免浏览器缓存旧的 JS/CSS。"""
    static_dir = Path(app.static_folder or "static")
    latest = 0.0
    for name in ("app.js", "style.css"):
        f = static_dir / name
        if f.exists():
            latest = max(latest, f.stat().st_mtime)
    return int(latest)


@app.route("/api/layouts")
def api_layouts():
    """返回可选布局列表 [{id, label}, ...]，第一项为默认布局。"""
    from core.layouts import list_layouts
    return jsonify({"layouts": list_layouts()})


@app.route("/api/text_styles")
def api_text_styles():
    """返回可选文字样式预设列表 [{id, label}, ...]，第一项为默认。"""
    from core.text_style import list_text_styles
    return jsonify({"text_styles": list_text_styles()})


@app.route("/api/fonts")
def api_fonts():
    """返回字体库里可选的具体字体 [{id, label}, ...]，按 font_id 排序。

    仓库 assets/fonts/ 为空时返回 []，前端下拉只保留「随机 / AI」两项。
    具体字体作为最高优先级 override 由前端经 font_id 字段下传（见 plan 28/30）。
    """
    from core.fonts import list_fonts
    return jsonify({"fonts": list_fonts()})


@app.route("/api/model_specs")
def api_model_specs():
    """返回可选模特预设列表 [{id, label}, ...]，第一项为默认。"""
    from core.model_spec import list_model_specs
    return jsonify({"model_specs": list_model_specs()})


@app.route("/api/model_backends")
def api_model_backends():
    """返回可选模特生成后端列表 [{id, label}, ...]，第一项为默认。"""
    from core.model_backend import list_model_backends
    return jsonify({"model_backends": list_model_backends()})


@app.route("/api/frame_styles")
def api_frame_styles():
    """返回可选截图边框样式列表 [{id, label}, ...]，第一项为默认（黑色细边框）。"""
    from core.frame_style import list_frame_styles
    return jsonify({"frame_styles": list_frame_styles()})


@app.route("/api/title_styles")
def api_title_styles():
    """返回可选 AI 艺术字标题风格列表 [{id, label}, ...]，第一项为库 default。

    仅在生成面板开启「AI 艺术字标题」时用到；headline_mode=pil 时前端不下传风格。
    """
    from core.title_gen import load_style_library, style_default
    lib = load_style_library()
    default_id = style_default()
    ids = [default_id] + [k for k in lib.keys() if k != default_id]
    return jsonify({
        "title_styles": [
            {"id": sid, "label": lib[sid].get("label_cn") or sid} for sid in ids
        ],
        "default": default_id,
    })


@app.route("/api/grades")
def api_grades():
    """返回可选人像策略级别列表 [{id, label}, ...]，顺序即配置声明顺序（5/6/7/8）。"""
    from core.grade import list_grades
    return jsonify({"grades": list_grades()})


@app.route("/api/bg_prompts")
def api_bg_prompts():
    """返回背景 prompt 池 [{id, label, source}, ...]，内置在前、用户在后，第一项为默认。"""
    from core.bg_prompt import list_bg_prompts
    return jsonify({"bg_prompts": list_bg_prompts()})


@app.route("/api/bg_prompts/infer", methods=["POST"])
def api_bg_prompts_infer():
    """上传一张背景图样本 → 多模态反推出 {label, fragment} → 追加进背景 prompt 池。

    语义：上传图只是「风格样本」，反推产生描述片段入池，下拉选中后仍由 AI 重生背景；
    与 background_source=upload（上传图直接当成品贴底）是两条独立链路。
    """
    from core.bg_prompt import add_user_bg_prompt
    from core.bg_prompt_infer import infer_bg_prompt

    bf = request.files.get("bg")
    if not bf or not bf.filename:
        raise APIError("未收到背景文件", 400)
    ext = Path(secure_filename(bf.filename)).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise APIError(f"背景格式不支持：{ext}", 400)

    # 落盘到临时文件供多模态读取；用完即删。
    import tempfile
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tf:
            tf.write(bf.read())
            tmp = tf.name
        try:
            inferred = infer_bg_prompt(tmp)
        except RuntimeError as e:
            raise APIError(f"背景图反推失败：{e}", 502)
        try:
            item = add_user_bg_prompt(inferred["label"], inferred["fragment"])
        except ValueError as e:
            raise APIError(f"入池失败：{e}", 400)
    finally:
        if tmp:
            try:
                Path(tmp).unlink()
            except OSError:
                pass

    return jsonify({"ok": True, "item": item})


@app.route("/api/bg_prompts/infer_bulk", methods=["POST"])
def api_bg_prompts_infer_bulk():
    """批量上传背景图样本 → 逐张多模态反推 {label, fragment} → 全部入池。

    与单张 /infer 同语义，只是一次收多张：每张独立反推、独立计成败，
    单张失败不影响其余张。返回成功入池条目 + 每张的逐项结果（含失败原因）。
    """
    import tempfile
    from core.bg_prompt import add_user_bg_prompt
    from core.bg_prompt_infer import infer_bg_prompt

    files = request.files.getlist("bg")
    if not files:
        raise APIError("未收到任何背景文件", 400)

    created = []
    results = []
    for bf in files:
        name = bf.filename or "(未命名)"
        if not bf.filename:
            results.append({"filename": name, "ok": False, "error": "空文件名"})
            continue
        ext = Path(secure_filename(bf.filename)).suffix.lower()
        if ext not in ALLOWED_EXT:
            results.append({"filename": name, "ok": False, "error": f"格式不支持：{ext}"})
            continue

        tmp = None
        try:
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tf:
                tf.write(bf.read())
                tmp = tf.name
            inferred = infer_bg_prompt(tmp)
            item = add_user_bg_prompt(inferred["label"], inferred["fragment"])
            created.append(item)
            results.append({"filename": name, "ok": True, "item": item})
        except (RuntimeError, ValueError) as e:
            results.append({"filename": name, "ok": False, "error": str(e)})
        finally:
            if tmp:
                try:
                    Path(tmp).unlink()
                except OSError:
                    pass

    return jsonify({
        "ok": True,
        "created": created,
        "count": len(created),
        "total": len(files),
        "results": results,
    })


@app.route("/api/bg_prompts/full")
def api_bg_prompts_full():
    """返回背景 prompt 池（带 fragment），供管理页编辑。"""
    from core.bg_prompt import list_bg_prompts_full
    return jsonify({"bg_prompts": list_bg_prompts_full()})


@app.route("/api/bg_prompts/add", methods=["POST"])
def api_bg_prompts_add():
    """管理页手动新增一条用户背景描述。"""
    from core.bg_prompt import add_user_bg_prompt
    data = request.get_json(force=True)
    try:
        item = add_user_bg_prompt(data.get("label") or "", data.get("fragment") or "")
    except ValueError as e:
        raise APIError(str(e), 400)
    return jsonify({"ok": True, "item": item})


@app.route("/api/bg_prompts/bulk", methods=["POST"])
def api_bg_prompts_bulk():
    """批量导入：粘贴多行 `label | fragment` 文本，一次原子入池。"""
    from core.bg_prompt import parse_bulk_text, add_user_bg_prompts_bulk
    data = request.get_json(force=True)
    items = parse_bulk_text(data.get("text") or "")
    if not items:
        raise APIError("未解析到任何条目（每行格式：label | fragment）", 400)
    created = add_user_bg_prompts_bulk(items)
    return jsonify({"ok": True, "created": created, "count": len(created)})


@app.route("/api/bg_prompts/update", methods=["POST"])
def api_bg_prompts_update():
    """管理页编辑一条用户条目（内置不可改）。"""
    from core.bg_prompt import update_user_bg_prompt
    data = request.get_json(force=True)
    try:
        item = update_user_bg_prompt(
            (data.get("id") or "").strip(),
            data.get("label") or "", data.get("fragment") or "",
        )
    except ValueError as e:
        raise APIError(str(e), 400)
    return jsonify({"ok": True, "item": item})


@app.route("/api/bg_prompts/delete", methods=["POST"])
def api_bg_prompts_delete():
    """管理页删除一条用户条目（内置不可删）。"""
    from core.bg_prompt import delete_user_bg_prompt
    data = request.get_json(force=True)
    try:
        ok = delete_user_bg_prompt((data.get("id") or "").strip())
    except ValueError as e:
        raise APIError(str(e), 400)
    if not ok:
        raise APIError("未找到该背景描述", 404)
    return jsonify({"ok": True})


@app.route("/api/bg_prompts/preview", methods=["POST"])
def api_bg_prompts_preview():
    """生成预览：用所选 fragment 跑一张纯 AI 背景底图（不贴手机/模特/文字）。

    可传 id（取池中片段）或直接传 fragment 文本；两者皆缺回退默认片段。
    """
    from core.bg_prompt import get_bg_fragment
    data = request.get_json(force=True)
    bg_id = (data.get("id") or "").strip()
    fragment = (data.get("fragment") or "").strip()
    if not fragment:
        fragment = get_bg_fragment(bg_id or None)
    model = (data.get("model") or "").strip() or None
    force = bool(data.get("force"))
    # 明度 / 光纹理：前端不传即 None → 后端随机；传了非法值（不在 IDS 内）也回退 None
    # （防脏输入，不报错），交由 preview_bg_prompt 内部随机兜底。
    from core.prompt_builder import BG_LIGHTNESS_IDS, BG_LIGHT_TEXTURE_IDS, BG_PATTERN_IDS
    bg_lightness = (data.get("bg_lightness") or "").strip() or None
    if bg_lightness not in BG_LIGHTNESS_IDS:
        bg_lightness = None
    bg_light_texture = (data.get("bg_light_texture") or "").strip() or None
    if bg_light_texture not in BG_LIGHT_TEXTURE_IDS:
        bg_light_texture = None
    bg_pattern = (data.get("bg_pattern") or "").strip() or None
    if bg_pattern not in BG_PATTERN_IDS:
        bg_pattern = None
    res = generator.preview_bg_prompt(
        fragment, model=model, force=force,
        bg_lightness=bg_lightness, bg_light_texture=bg_light_texture,
        bg_pattern=bg_pattern,
    )
    if not res.get("ok"):
        raise APIError(res.get("error") or "预览生成失败", 502, payload=res)
    return jsonify(res)


@app.route("/bg-prompts")
def bg_prompts_admin_page():
    """背景描述池管理页：增删改 + 批量导入 + 生成预览。"""
    return render_template(
        "bg_prompts.html",
        models=config.AVAILABLE_IMAGE_MODELS,
        default_model=config.IMAGE_MODEL,
        asset_version=_asset_version(),
    )


@app.route("/api/generate", methods=["POST"])
def api_generate():
    data = request.get_json(force=True)
    engine = str(data.get("engine") or "standard").strip().lower()
    if engine == "collage":
        product_id = str(data.get("product_id") or "").strip()
        if not product_id:
            raise APIError("缺少 product_id", 400)
        job_id = _start_collage_request(data, (product_id,), "single")
        return jsonify({"job_id": job_id})
    if engine != "standard":
        raise APIError("engine 必须是 standard 或 collage", 400)
    product_id = data.get("product_id")
    try:
        variants = max(1, min(int(data.get("variants", 1)), 3))
    except (TypeError, ValueError):
        variants = 1
    page_indexes = data.get("pages")
    model = config.resolve_model(data.get("model"))
    color_family = (data.get("color_family") or "auto").strip() or "auto"
    layout_id = (data.get("layout") or "").strip() or None
    text_style_id = (data.get("text_style") or "").strip() or None
    model_spec_id = (data.get("model_spec") or "").strip() or None
    model_backend_id = (data.get("model_backend") or "").strip() or None
    bg_prompt_id = (data.get("bg_prompt") or "").strip() or None
    frame_style_id = (data.get("frame_style") or "").strip() or None
    # 字体维度：与 text_style 平级；非空才注入 TextStyle，缺省不动（零漂移）。
    font_id = (data.get("font_id") or "").strip() or None
    # 贴纸风格人工覆盖：人工指定优先级最高，缺省由 generate_single 内部回落
    # ai_theme["sticker_style"] → 库 default（resolve_sticker_style）。
    sticker_style_id = (data.get("sticker_style") or "").strip() or None
    # 标题维度：headline_mode 只认 "ai_artword"，其它一切（缺省/空/非法）回落 "pil"
    # （现状纯 PIL 渲染标题）。title_style 为艺术字风格 id，缺省 None → 由
    # core.title_gen.resolve_title_style 回落库 default，仅 ai_artword 时生效。
    headline_mode = (
        "ai_artword"
        if (data.get("headline_mode") or "").strip() == "ai_artword" else "pil"
    )
    title_style_id = (data.get("title_style") or "").strip() or None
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
        "kind": "single",
        # 任务中心展示用：创建时间 + 当前子项 + 子项清单（统一 schema）。
        "created_at": datetime.now().timestamp(),
        "current": None,
        "items": [],
        # 目标图位：提交瞬间还没 batch_stamp（要等线程 running 才生成），先按
        # page_indexes × variants 铺满、batch_stamp=None，线程内生成 stamp 后回填。
        # 前端靠 targets 归组显示「整套在途」占位、防重复。
        "targets": [
            {
                "product_id": product["id"],
                "variant": v,
                "page_index": pidx,
                "batch_stamp": None,
            }
            for v in range(1, variants + 1)
            for pidx in page_indexes
        ],
        "product_id": product["id"],
        "product_name": product.get("name") or product["id"],
        "status": "queued",
        "total": 0,
        "done": 0,
        "results": [],
        "finished_at": None,
        "error": None,
        "model": model,
        "color_family": color_family,
        "layout": layout_id,
        "text_style": text_style_id,
        "background_source": background_source,
        "page_overrides": page_overrides,
        "model_spec": model_spec_id,
        "model_backend": model_backend_id,
        "bg_prompt": bg_prompt_id,
        "frame_style": frame_style_id,
        "sticker_style": sticker_style_id,
        "font_id": font_id,
        "headline_mode": headline_mode,
        "title_style": title_style_id,
    })

    t = threading.Thread(
        target=_run_job,
        args=(job_id, product, variants, page_indexes, model, color_family,
              layout_id, background_source, page_overrides, text_style_id,
              model_spec_id, model_backend_id, bg_prompt_id, frame_style_id,
              sticker_style_id, font_id, headline_mode, title_style_id),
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
    parts = Path(rel_path).parts
    if len(parts) > 1 and parts[1] == "collage":
        raise APIError("模板结果不支持单图重试，请整套重新生成", 400)
    req_model = (data.get("model") or "").strip()
    if not req_model:
        raise APIError("请指定 model（使用页面顶部当前所选模型）", 400)
    model = config.resolve_model(req_model)
    color_family = (data.get("color_family") or "auto").strip() or "auto"
    layout_id = (data.get("layout") or "").strip() or None
    text_style_id = (data.get("text_style") or "").strip() or None
    model_spec_id = (data.get("model_spec") or "").strip() or None
    model_backend_id = (data.get("model_backend") or "").strip() or None
    bg_prompt_id = (data.get("bg_prompt") or "").strip() or None
    frame_style_id = (data.get("frame_style") or "").strip() or None
    font_id = (data.get("font_id") or "").strip() or None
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
        # 升格为任务中心正式任务：与 single/batch 同级的统一 schema 字段。
        "kind": "retry",
        "created_at": datetime.now().timestamp(),
        "current": None,
        "items": [],
        "finished_at": None,
        "targets": [{
            "product_id": product["id"],
            "variant": variant,
            "page_index": page_index,
            "batch_stamp": batch_stamp,
        }],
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
        "text_style": text_style_id,
        "model_spec": model_spec_id,
        "model_backend": model_backend_id,
        "bg_prompt": bg_prompt_id,
        "background_source": background_source,
        "font_id": font_id,
    })

    t = threading.Thread(
        target=_run_retry_job,
        args=(job_id, product, page_index, variant - 1, model, batch_stamp, color_family,
              layout_id, background_source, page_overrides, text_style_id, model_spec_id,
              model_backend_id, bg_prompt_id, frame_style_id, font_id),
        daemon=True,
    )
    t.start()

    return jsonify({"job_id": job_id, "model": model})


@app.route("/api/task/<job_id>/retry_failed", methods=["POST"])
def api_task_retry_failed(job_id):
    """一键重试某任务里的所有失败图位。

    从目标 job 的 results（ok=False 项携带 page_index/variant/batch_stamp）定位失败
    图位，缺 batch_stamp 时回落 targets 按 (pid, variant, page_index) 补齐。对每个失败
    图位复用已改造的 _run_retry_job 起一个独立的 kind:"retry" 正式任务（含统一 schema
    + 单元素 targets），用同一 batch_stamp 生成 → 原位替换，不新写生成路径。

    返回形状（前端 plan 06 约定）：{"job_ids": [...], "job_id": <第一个>}。前端按
    job_id / job_ids 逐个 trackJob。全部图位跑独立 retry 任务，可并发。

    边界：job 不存在 → 404；无失败图位（全 ok）→ 400 且不新建任务；某图位对应产品
    已删除 → 跳过该图位、不崩线程；全部被跳过 → 400。
    """
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            raise APIError("任务不存在", 404)
        if job.get("engine") == "collage":
            collage_job = copy.deepcopy(job)
        else:
            collage_job = None
        # 锁内快照需要的字段，避免后续跑生成逻辑时长期持锁。
        results = list(job.get("results") or [])
        targets = [dict(t) for t in (job.get("targets") or [])]
        job_product_id = job.get("product_id")

        # 生成参数：single/retry 存明文键，batch 存 _ 前缀私有键，两者都兜。
        def _pget(pub: str, priv: str | None = None):
            v = job.get(pub)
            if v is not None:
                return v
            return job.get(priv) if priv else None

        model = _pget("model", "_model")
        color_family = _pget("color_family", "_color_family")
        layout_id = _pget("layout", "_layout")
        background_source = _pget("background_source", "_background_source") or "ai"
        text_style_id = _pget("text_style", "_text_style")
        model_spec_id = _pget("model_spec", "_model_spec")
        model_backend_id = _pget("model_backend", "_model_backend")
        bg_prompt_id = _pget("bg_prompt", "_bg_prompt")
        frame_style_id = _pget("frame_style", "_frame_style")
        font_id = _pget("font_id", "_font_id")
        page_overrides = job.get("page_overrides") or {}

    if collage_job is not None:
        runs = []
        for payload in collage_job.get("results") or []:
            if payload.get("status") != "error":
                continue
            try:
                manifest = TemplateRunManifest.from_dict(payload)
                if not _collage_manifest_error_detail(manifest)["retryable"]:
                    continue
                runs.append(_collage_run_from_manifest(manifest))
            except (TypeError, ValueError):
                continue
        if not runs:
            raise APIError("无可重试的模板失败方案", 400)
        new_id = _start_collage_retry_runs(runs, reason="retry_failed")
        return jsonify({"job_ids": [new_id], "job_id": new_id})

    # retry 端点强制要求合法 model；None 时 resolve_model 回落默认模型。
    model = config.resolve_model(model)

    # 定位失败图位：优先用 results 里 ok=False 项携带的坐标；缺 batch_stamp 回落 targets。
    failed: list[dict] = []
    seen: set = set()
    for res in results:
        if res.get("ok"):
            continue
        page_index = res.get("page_index")
        variant = res.get("variant")  # 1-based，与画廊/targets 一致
        if page_index is None or variant is None:
            continue
        batch_stamp = res.get("batch_stamp")
        pid = res.get("product_id") or job_product_id
        if batch_stamp is None:
            for t in targets:
                if (t.get("product_id") == pid
                        and t.get("variant") == variant
                        and t.get("page_index") == page_index):
                    batch_stamp = t.get("batch_stamp")
                    break
        key = (pid, variant, page_index, batch_stamp)
        if key in seen:
            continue
        seen.add(key)
        failed.append({
            "product_id": pid,
            "variant": variant,
            "page_index": page_index,
            "batch_stamp": batch_stamp,
        })

    if not failed:
        raise APIError("无失败图位可重试", 400)

    # 逐个失败图位起独立 retry 任务，复用 _run_retry_job（同 batch_stamp 原位替换）。
    job_ids: list[str] = []
    for f in failed:
        product = _resolve_product(f["product_id"])
        if not product:
            continue  # 产品已删除：跳过该图位，不崩线程
        variant = f["variant"]        # 1-based
        page_index = f["page_index"]
        batch_stamp = f["batch_stamp"]

        new_id = uuid.uuid4().hex[:12]
        _register_job({
            "id": new_id,
            # 与 /api/retry 完全同构的统一 schema（升格为任务中心正式任务）。
            "kind": "retry",
            "created_at": datetime.now().timestamp(),
            "current": None,
            "items": [],
            "finished_at": None,
            "targets": [{
                "product_id": product["id"],
                "variant": variant,
                "page_index": page_index,
                "batch_stamp": batch_stamp,
            }],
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
            "text_style": text_style_id,
            "model_spec": model_spec_id,
            "model_backend": model_backend_id,
            "bg_prompt": bg_prompt_id,
            "background_source": background_source,
            "font_id": font_id,
        })
        t = threading.Thread(
            target=_run_retry_job,
            args=(new_id, product, page_index, variant - 1, model, batch_stamp,
                  color_family, layout_id, background_source, page_overrides,
                  text_style_id, model_spec_id, model_backend_id, bg_prompt_id,
                  frame_style_id, font_id),
            daemon=True,
        )
        t.start()
        job_ids.append(new_id)

    if not job_ids:
        # 有失败图位但对应产品全被删除：不建空任务。
        raise APIError("无可重试的失败图位（产品可能已删除）", 400)

    return jsonify({"job_ids": job_ids, "job_id": job_ids[0]})


# ---------- 任务控制：暂停 / 取消 / 删除（项目边界生效，见 plan 131）----------
# pause/cancel 只对 batch 有意义（它才有多项目边界可停）；设信号后真正转终态要等
# 当前项目跑完，前端轮询看到。delete 只删 JOBS 记录，绝不动 outputs 图片/failures.json。
_TERMINAL_STATUSES = ("done", "error", "interrupted", "canceled", "paused")


@app.route("/api/task/<job_id>/pause", methods=["POST"])
def api_task_pause(job_id):
    """暂停任务：设停止信号，当前项目跑完后线程转 paused。

    job 不存在 → 404；非 batch → 400（单产品/retry 无项目边界可停）；
    非 running/queued → 400（只能暂停在跑的）。即时返回 pausing，真正 paused 靠轮询。
    """
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            raise APIError("任务不存在", 404)
        if job.get("kind") != "batch":
            raise APIError("该任务不支持暂停", 400)
        if job.get("status") not in ("running", "queued"):
            raise APIError("仅运行中的任务可暂停", 400)
        job["_stop_reason"] = "pause"
        ev = job.get("_stop_event")
        if ev is not None:
            ev.set()
    _persist_jobs()
    return jsonify({"ok": True, "status": "pausing"})


@app.route("/api/task/<job_id>/cancel", methods=["POST"])
def api_task_cancel(job_id):
    """取消任务：设停止信号，当前项目跑完后线程转 canceled。

    job 不存在 → 404；非 batch → 400。对 running/queued 设信号等边界；对已 paused
    的任务允许直接 cancel（无线程在跑 → 直接置终态 canceled + 落盘）。
    其它终态（done/error/interrupted/canceled）→ 400。
    """
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            raise APIError("任务不存在", 404)
        if job.get("kind") != "batch":
            raise APIError("该任务不支持取消", 400)
        status = job.get("status")
        if status == "paused":
            # 已暂停：线程已退出，直接置终态。
            direct_finish = True
        elif status in ("running", "queued"):
            direct_finish = False
        else:
            raise APIError("该任务已结束，无法取消", 400)
        job["_stop_reason"] = "cancel"
        ev = job.get("_stop_event")
        if ev is not None:
            ev.set()
    if direct_finish:
        _job_finish(job_id, status="canceled")  # 内部 force 落盘
        return jsonify({"ok": True, "status": "canceled"})
    _persist_jobs()
    return jsonify({"ok": True, "status": "canceling"})


@app.route("/api/task/<job_id>/delete", methods=["POST"])
def api_task_delete(job_id):
    """删除任务记录：仅终态可删（running/queued → 400，提示先暂停或取消）。

    只从 JOBS pop 并落盘，绝不删 outputs 图片 / failures.json。
    """
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            raise APIError("任务不存在", 404)
        if job.get("status") not in _TERMINAL_STATUSES:
            raise APIError("运行中的任务不能删除，请先暂停或取消", 400)
        JOBS.pop(job_id, None)
    _persist_jobs(force=True)
    return jsonify({"ok": True})


@app.route("/api/task/<job_id>/resume", methods=["POST"])
def api_task_resume(job_id):
    """续跑任务：从 paused/interrupted 状态重起线程，只跑剩余（非 done）项目。

    仅 paused/interrupted 可续；其它状态 → 400。interrupted 是进程重启后 130 恢复来的、
    没有活线程，但 130 已保证私有生成参数落盘/恢复，故仍可直接续跑。若历史任务确实缺
    必需私有参数（老版本落盘）→ 400。重置为 queued、新建未 set 的 _stop_event、清
    _stop_reason/finished_at/current，起新线程；_run_batch_job 靠 done 跳过逻辑天然只
    跑剩余项目，无需改造入参。
    """
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            raise APIError("任务不存在", 404)
        if job.get("kind") != "batch":
            raise APIError("该任务不支持续跑", 400)
        if job.get("status") not in ("paused", "interrupted"):
            raise APIError("仅暂停 / 中断的任务可续跑", 400)
        # 续跑必需的私有生成参数（130 已保证落盘/恢复）；老版本落盘可能缺失。
        if job.get("_variants") is None or "project_ids" not in job:
            raise APIError("任务参数缺失，无法续跑", 400)
        job["status"] = "queued"
        job["_stop_event"] = threading.Event()
        job["_stop_reason"] = None
        job["finished_at"] = None
        job["current"] = None
    _persist_jobs(force=True)

    runner = run_collage_job if JOBS[job_id].get("engine") == "collage" else _run_batch_job
    t = threading.Thread(target=runner, args=(job_id,), daemon=True)
    t.start()
    return jsonify({"ok": True, "status": "queued"})


@app.route("/api/task/<job_id>/skip_item", methods=["POST"])
def api_task_skip_item(job_id):
    """把某项目（pid）排除出后续生成：加入 job 的 _skip_pids 集合。

    body: {"pid": "..."}。已 done → 400（无法跳过）；正在跑（== current.id）→ 200 但提示
    「将在当前项目完成后生效」（项目边界语义，不硬杀）；未跑 → 200 立即生效（循环到它时跳）。
    """
    data = request.get_json(force=True) or {}
    pid = (data.get("pid") or "").strip()
    if not pid:
        raise APIError("缺少 pid", 400)
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            raise APIError("任务不存在", 404)
        if job.get("kind") != "batch":
            raise APIError("该任务不支持跳过项目", 400)
        it = _find_item(job, pid)
        if it and it.get("status") == "done":
            raise APIError("该项目已完成，无法跳过", 400)
        skip = job.get("_skip_pids")
        if not isinstance(skip, set):
            skip = set()
            job["_skip_pids"] = skip
        skip.add(pid)
        cur = job.get("current")
        running_now = bool(isinstance(cur, dict) and cur.get("id") == pid)
    _persist_jobs()
    if running_now:
        return jsonify({"ok": True, "status": "pending",
                        "message": "将在当前项目完成后生效"})
    return jsonify({"ok": True, "status": "skipped"})


@app.route("/api/task/<job_id>/pause_item", methods=["POST"])
def api_task_pause_item(job_id):
    """行级暂停：把某项目（pid）行置 paused → 调度扫描跳过它，先跑别的项目。

    body: {"pid": "..."}。区别于 skip_item（永久排除、扣 total）：paused 是可恢复的，
    total/targets 不动。已 done → 400；正在跑（== current.id）→ 200 但提示会先跑完当前项目
    （项目边界语义，不硬杀在途图）；queued → 200 立即生效（本趟/后续趟扫描跳过）。
    仅 batch 任务、且任务未终态时可暂停项目行（终态任务的行改状态无意义）。
    """
    data = request.get_json(force=True) or {}
    pid = (data.get("pid") or "").strip()
    if not pid:
        raise APIError("缺少 pid", 400)
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            raise APIError("任务不存在", 404)
        if job.get("kind") != "batch":
            raise APIError("该任务不支持暂停项目", 400)
        if job.get("status") in _TERMINAL_STATUSES:
            raise APIError("任务已结束，无法暂停项目", 400)
        it = _find_item(job, pid)
        if it is None:
            raise APIError("项目不存在于该任务", 404)
        st = it.get("status")
        if st == "done":
            raise APIError("该项目已完成，无法暂停", 400)
        if st == "skipped":
            raise APIError("该项目已跳过，无法暂停", 400)
        cur = job.get("current")
        running_now = bool(isinstance(cur, dict) and cur.get("id") == pid)
        # 正在跑的项目不硬杀：仍先跑完当前 4 张，跑完后由调度置 done（不进 paused）。
        # queued 项目：立即置 paused，本趟/后续趟扫描不再选中。
        if not running_now:
            it["status"] = "paused"
    _persist_jobs()
    if running_now:
        return jsonify({"ok": True, "status": "pending",
                        "message": "将在当前项目完成后生效"})
    return jsonify({"ok": True, "status": "paused"})


@app.route("/api/task/<job_id>/resume_item", methods=["POST"])
def api_task_resume_item(job_id):
    """行级继续：把某 paused 项目行置回 queued → 重新排回队列等待生成。

    body: {"pid": "..."}。仅对 paused 行有效（非 paused → 400）。
    - 若任务线程还活着（status running/queued）→ 只改状态，下一趟扫描自动捡起，即时返回；
    - 若任务已终态（其它项目跑完、线程已退出，任务多半是 paused/interrupted）→ 复用续跑
      机制重起线程，_run_batch_job 只会跑这个刚置回 queued 的项目（其余 done 不重做）。
    """
    data = request.get_json(force=True) or {}
    pid = (data.get("pid") or "").strip()
    if not pid:
        raise APIError("缺少 pid", 400)
    need_thread = False
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            raise APIError("任务不存在", 404)
        if job.get("kind") != "batch":
            raise APIError("该任务不支持继续项目", 400)
        it = _find_item(job, pid)
        if it is None:
            raise APIError("项目不存在于该任务", 404)
        if it.get("status") != "paused":
            raise APIError("仅暂停的项目可继续", 400)
        it["status"] = "queued"
        status = job.get("status")
        if status in _TERMINAL_STATUSES:
            # 线程已退出：需重起。校验续跑必需的私有生成参数（老版本落盘可能缺失）。
            if job.get("_variants") is None or "project_ids" not in job:
                it["status"] = "paused"  # 回滚，避免留下无人处理的 queued 行
                raise APIError("任务参数缺失，无法继续", 400)
            job["status"] = "queued"
            job["_stop_event"] = threading.Event()
            job["_stop_reason"] = None
            job["finished_at"] = None
            job["current"] = None
            need_thread = True
    _persist_jobs(force=True)
    if need_thread:
        t = threading.Thread(target=_run_batch_job, args=(job_id,), daemon=True)
        t.start()
    return jsonify({"ok": True, "status": "queued"})


@app.route("/api/recompose", methods=["POST"])
def api_recompose():
    """纯本地重合成：用持久化图层 + 新参数原位重画，零 AI、同步返回。

    与 /api/retry 区分：retry 重跑整张含 AI（开 job 线程异步）；recompose 只跑
    本地 PIL（同步、近乎即时）。免 AI 项（布局/文字/模特/副标题/贴纸）走此路由。
    """
    data = request.get_json(force=True)
    product_id = (data.get("product_id") or "").strip()
    rel_path = (data.get("rel_path") or "").strip()
    if not product_id or not rel_path:
        raise APIError("参数不完整", 400)
    # 越权防护：rel_path 必须属于该产品。
    if not rel_path.startswith(f"{product_id}/"):
        raise APIError("非法路径", 403)
    if _safe_output_path(rel_path) is None:
        raise APIError("非法路径", 403)

    # 只透传 recompose 认得的免 AI 参数；None/缺省由 recompose_single 回落 meta。
    params = {
        "layout_id": (data.get("layout") or "").strip() or None,
        "text_style_id": (data.get("text_style") or "").strip() or None,
        "font_id": (data.get("font_id") or "").strip() or None,
        "model_spec_id": (data.get("model_spec") or "").strip() or None,
        "frame_style_id": (data.get("frame_style") or "").strip() or None,
        "stickers": data.get("stickers"),
        "headline": data.get("headline"),
        # 背景源（ai/upload）：upload 但覆盖层缺失时 recompose 内部回退 ai。
        "background_source": (data.get("background_source") or "").strip() or None,
        # 模特三态：on/off/""（空=沿用 meta）。
        "show_model": data.get("show_model"),
        # 背景描述：recompose 走纯 PIL 不重生背景，bg_prompt_id 仅用于快照一致性
        # 回填（下次初值）；要据新描述重画背景属 AI 范畴，走 /api/retry。
        "bg_prompt_id": (data.get("bg_prompt") or "").strip() or None,
        # 标题类型「转普通 PIL」：仅认 "pil"（即时、纯 PIL）。转艺术字/换风格须现调 AI，
        # 走 /api/recompose/headline_regen（异步 job），不经此路由。其它值/缺省 → None
        # → recompose_single 不干预、meta.headline_mode 天然保留。
        "headline_mode": (
            "pil" if (data.get("headline_mode") or "").strip() == "pil" else None
        ),
    }
    if data.get("title") is not None:
        params["title"] = data.get("title")
    # 模特自由定位框（前端拖拽/缩放）：{x_frac,y_frac,w_frac} 或省略（None=回落 meta/预设）。
    mb = data.get("model_box")
    if isinstance(mb, dict):
        params["model_box"] = mb
    # 截图自由定位框（前端拖拽/缩放）：{x_frac,y_frac,w_frac} 或省略（None=回落 meta/布局默认）。
    ab = data.get("app_box")
    if isinstance(ab, dict):
        params["app_box"] = ab
    # 文字位置覆盖（前端拖拽文字标记）：{x_frac,y_frac} 或省略（None=回落 meta/布局默认 band）。
    tp = data.get("text_pos")
    if isinstance(tp, dict):
        params["text_pos"] = tp
    # 贴纸位置数组（贴纸编辑器拖拽/缩放/增删）：[{index,type?,x_frac,y_frac,w_frac}]。
    # 缺省（None）→ recompose 回落 meta.stickers 原样合成。
    sa = data.get("stickers_array")
    if isinstance(sa, list):
        params["stickers_array"] = sa

    res = generator.recompose_single(rel_path, product_id, params)
    if not res.get("ok"):
        raise APIError(res.get("detail") or res.get("error") or "重合成失败", 400, payload=res)
    return jsonify(res)


@app.route("/api/recompose/bg", methods=["POST"])
def api_recompose_bg():
    """即时调整：只接本地背景文件，落盘成独立覆盖层 __bg_user.png，不重画。

    成功后前端再发一次普通 /api/recompose（background_source=upload）换图。
    零 AI、纯文件落盘。
    """
    from core import layers_store as ls

    product_id = (request.form.get("product_id") or "").strip()
    rel_path = (request.form.get("rel_path") or "").strip()
    if not product_id or not rel_path:
        raise APIError("参数不完整", 400)
    # 越权防护：与 /api/recompose 同款——rel_path 必须属于该产品且不越界。
    if not rel_path.startswith(f"{product_id}/"):
        raise APIError("非法路径", 403)
    if _safe_output_path(rel_path) is None:
        raise APIError("非法路径", 403)

    bf = request.files.get("bg")
    if not bf or not bf.filename:
        raise APIError("未收到背景文件", 400)
    ext = Path(secure_filename(bf.filename)).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise APIError(f"背景格式不支持：{ext}", 400)

    stem = ls._stem(rel_path)
    ls.save_layer_bytes(ls.bg_user_path(product_id, stem), bf.read())
    return jsonify({"ok": True})


def _row_outputs(product_id: str, batch_stamp: str, variant: int) -> list[dict]:
    """取某一行（同 batch + 同 variant）已落盘的产出，按图序升序。"""
    rows = [
        it for it in _list_outputs(product_id)
        if it.get("batch") == batch_stamp and it.get("variant") == variant
    ]
    rows.sort(key=lambda x: (x.get("page_index") or 0))
    return rows


@app.route("/api/recompose/model_box")
def api_recompose_model_box():
    """返回某图当前模特框占画布的比例 {x_frac,y_frac,w_frac,model_ar}，供前端拖拽编辑器初值。

    几何全留后端（与 _paste_corner_model 同一套：去白底/抠图+裁留白），并生成「裁剪后人物」
    预览图供编辑器 1:1 显示，保证所见即所得。无模特图层时 has_model=false。
    """
    from core import layers_store as ls
    from core.image_utils import model_box_from_dims, ensure_model_crop_preview
    from core.model_spec import get_model_spec
    import config as _cfg

    product_id = (request.args.get("product_id") or "").strip()
    rel_path = (request.args.get("rel_path") or "").strip()
    if not product_id or not rel_path:
        raise APIError("参数不完整", 400)
    if not rel_path.startswith(f"{product_id}/"):
        raise APIError("非法路径", 403)
    if _safe_output_path(rel_path) is None:
        raise APIError("非法路径", 403)

    stem = ls._stem(rel_path)
    model_layer = ls.model_path(product_id, stem)
    if not model_layer.exists():
        return jsonify({"ok": True, "has_model": False})

    meta = ls.load_meta(product_id, stem) or {}
    model_is_user_upload = bool(meta.get("model_is_user_upload"))
    model_spec = get_model_spec(meta.get("model_spec_id"))
    # 已有自由定位框 → 用它（编辑器复原上次拖拽）；否则按预设算当前框。
    mb = meta.get("model_box")
    if isinstance(mb, dict) and all(
        mb.get(k) is not None for k in ("x_frac", "y_frac", "w_frac")
    ):
        import dataclasses
        try:
            model_spec = dataclasses.replace(
                model_spec, x_frac=float(mb["x_frac"]),
                y_frac=float(mb["y_frac"]), w_frac=float(mb["w_frac"]),
            )
        except (TypeError, ValueError):
            pass

    # 生成/复用「最终裁剪后人物」预览图（缓存，避免每次点击都重抠图卡住），拿其尺寸。
    crop_layer = ls.model_crop_path(product_id, stem)
    dims = ensure_model_crop_preview(str(model_layer), crop_layer,
                                     model_is_user_upload=model_is_user_upload)
    if not dims:
        return jsonify({"ok": True, "has_model": True, "box": None})
    mw, mh = dims
    # 画布尺寸用归一化画布（与最终合成一致），不是背景层原始尺寸 → 垂直位置才对齐。
    box = model_box_from_dims(_cfg.CANVAS_WIDTH, _cfg.CANVAS_HEIGHT, mw, mh, model_spec)
    if box is None:
        return jsonify({"ok": True, "has_model": True, "box": None})

    model_rel = f"{product_id}/_layers/{crop_layer.name}"
    # 画布尺寸下传：编辑器据此把舞台锁到与 _normalize_canvas 完全一致的宽高比，
    # 并对背景图做 cover 裁切，使框选所见即 recompose 所得（修复旧图宽高比不符导致的
    # 模特大小/垂直位置漂移）。box 的 *_frac 全相对该归一化画布。
    return jsonify({"ok": True, "has_model": True, "box": box,
                    "model_rel": model_rel,
                    "canvas_w": _cfg.CANVAS_WIDTH, "canvas_h": _cfg.CANVAS_HEIGHT})


@app.route("/api/recompose/app_box")
def api_recompose_app_box():
    """返回某图当前截图框占画布的比例 {x_frac,y_frac,w_frac,app_ar}，供前端拖拽编辑器初值。

    几何全留后端（app_box_from_dims，与 _composite_app_layer 同一套）。截图层直接给前端显示
    （无需抠图预览，比模特简单）。无 __app.png 图层时 has_app=false。
    """
    from core import layers_store as ls
    from core.image_utils import app_box_from_dims
    from core.layouts import get_layout, resolve_headline_center
    from PIL import Image as _Image
    import config as _cfg

    product_id = (request.args.get("product_id") or "").strip()
    rel_path = (request.args.get("rel_path") or "").strip()
    if not product_id or not rel_path:
        raise APIError("参数不完整", 400)
    if not rel_path.startswith(f"{product_id}/"):
        raise APIError("非法路径", 403)
    if _safe_output_path(rel_path) is None:
        raise APIError("非法路径", 403)

    stem = ls._stem(rel_path)
    app_layer = ls.app_path(product_id, stem)
    if not app_layer.exists():
        return jsonify({"ok": True, "has_app": False})

    try:
        with _Image.open(app_layer) as im:
            aw, ah = im.size
    except OSError:
        return jsonify({"ok": True, "has_app": True, "box": None})

    meta = ls.load_meta(product_id, stem) or {}
    # 已有自由定位框 → 用它（编辑器复原上次拖拽）；否则按当前布局算默认框。
    layout = get_layout(meta.get("layout_id"))
    ab = meta.get("app_box")
    if isinstance(ab, dict) and all(
        ab.get(k) is not None for k in ("x_frac", "y_frac", "w_frac")
    ):
        try:
            box = {
                "x_frac": float(ab["x_frac"]),
                "y_frac": float(ab["y_frac"]),
                "w_frac": float(ab["w_frac"]),
                "app_ar": (ah / aw) if aw else 0.0,
                "angle": float(ab.get("angle") or 0.0),
            }
        except (TypeError, ValueError):
            box = app_box_from_dims(_cfg.CANVAS_WIDTH, _cfg.CANVAS_HEIGHT,
                                    aw, ah, layout)
    else:
        box = app_box_from_dims(_cfg.CANVAS_WIDTH, _cfg.CANVAS_HEIGHT,
                                aw, ah, layout)

    # 无自由 angle 时，把布局自带倾斜（phone_rotation，PIL 逆时针为正）转成
    # CSS 顺时针约定（取负）填进 box.angle，让编辑器初值与布局默认倾斜一致。
    if isinstance(box, dict) and box.get("angle") is None:
        try:
            box["angle"] = -float(layout.phone_rotation(int(meta.get("palette_index", 0))))
        except Exception:  # noqa: BLE001
            box["angle"] = 0.0

    # 文字中心点（plan 22 统一为中心点语义）：meta.text_pos 优先复原上次拖拽，
    # 缺省回落 resolve_headline_center 的空位带选点（与渲染路径同一真源，保证编辑器
    # 文字标记初值与出图落点一致）。不传 block_h，仅按空位带选中点。
    tp = meta.get("text_pos")
    if isinstance(tp, dict) and tp.get("x_frac") is not None and tp.get("y_frac") is not None:
        try:
            text_pos = {"x_frac": float(tp["x_frac"]), "y_frac": float(tp["y_frac"])}
        except (TypeError, ValueError):
            text_pos = None
    else:
        text_pos = None
    if text_pos is None:
        try:
            frame = layout.app_frame((_cfg.CANVAS_WIDTH, _cfg.CANVAS_HEIGHT), (aw, ah))
            cx, cy = resolve_headline_center(
                (_cfg.CANVAS_WIDTH, _cfg.CANVAS_HEIGHT), frame
            )
            text_pos = {"x_frac": cx / _cfg.CANVAS_WIDTH, "y_frac": cy / _cfg.CANVAS_HEIGHT}
        except Exception:  # noqa: BLE001
            text_pos = {"x_frac": 0.5, "y_frac": 0.12}

    app_rel = f"{product_id}/_layers/{app_layer.name}"
    # 标题文字：供前端文字标记显示真实内容（而非「✍ 文字」占位）。缺省空串。
    title = meta.get("title") or ""
    return jsonify({"ok": True, "has_app": True, "box": box,
                    "app_rel": app_rel, "text_pos": text_pos, "title": title,
                    "canvas_w": _cfg.CANVAS_WIDTH, "canvas_h": _cfg.CANVAS_HEIGHT})


@app.route("/api/recompose/headline_preview")
def api_recompose_headline_preview():
    """把某图标题渲染成「带真实样式的透明文字图」（base64 PNG）+ 几何，供截图编辑器
    所见即所得地拖拽。纯 PIL、零 AI。无标题/无图层 → has_title=false（前端回落占位）。"""
    product_id = (request.args.get("product_id") or "").strip()
    rel_path = (request.args.get("rel_path") or "").strip()
    if not product_id or not rel_path:
        raise APIError("参数不完整", 400)
    if not rel_path.startswith(f"{product_id}/"):
        raise APIError("非法路径", 403)
    if _safe_output_path(rel_path) is None:
        raise APIError("非法路径", 403)

    res = generator.render_headline_preview(rel_path, product_id)
    if not res.get("ok"):
        raise APIError(res.get("detail") or res.get("error") or "渲染失败", 500)
    return jsonify(res)


@app.route("/api/recompose/app_box_apply", methods=["POST"])
def api_recompose_app_box_apply():
    """批量套用：把一个截图框一键应用到用户勾选的多张图，逐张纯 PIL 重画（零 AI、同步）。

    入参 {product_id, rel_paths:[...], app_box:{x_frac,y_frac,w_frac}}。每张独立越权校验，
    非法路径标 ok:false 不中断其余。其余参数缺省回落各自 meta（模特/文字/贴纸原样保留）。
    """
    data = request.get_json(force=True)
    product_id = (data.get("product_id") or "").strip()
    rel_paths = data.get("rel_paths")
    app_box = data.get("app_box")
    if not product_id:
        raise APIError("参数不完整", 400)
    if not isinstance(rel_paths, list) or not rel_paths:
        raise APIError("rel_paths 须为非空列表", 400)
    if not (isinstance(app_box, dict) and all(
        app_box.get(k) is not None for k in ("x_frac", "y_frac", "w_frac")
    )):
        raise APIError("app_box 须含 x_frac/y_frac/w_frac", 400)

    results = []
    for rel_path in rel_paths:
        rel = (rel_path or "").strip() if isinstance(rel_path, str) else ""
        # 独立越权校验：非法路径标错不中断其余。
        if not rel or not rel.startswith(f"{product_id}/") \
                or _safe_output_path(rel) is None:
            results.append({"rel_path": rel_path, "ok": False, "error": "非法路径"})
            continue
        res = generator.recompose_single(rel, product_id, {"app_box": app_box})
        if res.get("ok"):
            try:
                mtime = int((config.OUTPUT_DIR / rel).stat().st_mtime)
            except OSError:
                mtime = None
            results.append({"rel_path": rel, "ok": True, "mtime": mtime})
        else:
            results.append({"rel_path": rel, "ok": False,
                            "error": res.get("detail") or res.get("error") or "重合成失败"})

    return jsonify({"ok": True, "results": results})


def _validate_sticker_rel(product_id: str, rel_path: str):
    """贴纸端点共用的越权防护：rel_path 必须属于该产品且不越界。非法时 raise APIError。"""
    if not product_id or not rel_path:
        raise APIError("参数不完整", 400)
    if not rel_path.startswith(f"{product_id}/"):
        raise APIError("非法路径", 403)
    if _safe_output_path(rel_path) is None:
        raise APIError("非法路径", 403)


@app.route("/api/recompose/stickers")
def api_recompose_stickers():
    """返回某图贴纸列表 + 位置 + 预览路径 + 画布尺寸 + 主题快捷主体，供前端贴纸编辑器初值。

    每条 {index,subject,label,x_frac,y_frac,w_frac,angle,sticker_ar,sticker_rel}；缺图层的条目跳过。
    无贴纸返回 stickers=[]（编辑器显示「输入主体 + 新增」）。几何全留后端（sticker_box_from_dims）。
    theme_suggestions 来自 meta.ai_theme.theme_stickers，供「快捷标签」一键填充。
    """
    from core import layers_store as ls
    from core.image_utils import sticker_box_from_dims
    from PIL import Image as _Image
    import config as _cfg

    product_id = (request.args.get("product_id") or "").strip()
    rel_path = (request.args.get("rel_path") or "").strip()
    _validate_sticker_rel(product_id, rel_path)

    stem = ls._stem(rel_path)
    meta = ls.load_meta(product_id, stem) or {}
    specs = meta.get("stickers") or []
    out = []
    for s in specs:
        if not isinstance(s, dict) or s.get("index") is None:
            continue
        idx = int(s["index"])
        layer = ls.sticker_path(product_id, stem, idx)
        if not layer.exists():
            continue
        try:
            with _Image.open(layer) as im:
                sw, sh = im.size
        except OSError:
            continue
        box = sticker_box_from_dims(_cfg.CANVAS_WIDTH, _cfg.CANVAS_HEIGHT, sw, sh, s)
        if box is None:
            continue
        box["sticker_rel"] = f"{product_id}/_layers/{layer.name}"
        out.append(box)

    # 主题快捷主体：从 ai_theme 取 [{subject,label}, ...]（自由主体）。
    theme_suggestions = []
    raw_theme = ((meta.get("ai_theme") or {}).get("theme_stickers")) or []
    for item in raw_theme:
        if isinstance(item, dict) and item.get("subject"):
            theme_suggestions.append({
                "subject": str(item["subject"]).strip(),
                "label": str(item.get("label") or item["subject"]).strip(),
            })

    return jsonify({"ok": True, "stickers": out,
                    "theme_suggestions": theme_suggestions,
                    "show_stickers": bool(meta.get("show_stickers", True)),
                    "canvas_w": _cfg.CANVAS_WIDTH, "canvas_h": _cfg.CANVAS_HEIGHT})


@app.route("/api/recompose/stickers/add", methods=["POST"])
def api_recompose_stickers_add():
    """同步生成一张新贴纸（Gemini 绿底→抠图），落盘图层 + 追加 meta.stickers，重画该图。

    body: {product_id, rel_path, subject, label?}。subject 为自由主体文本（中/英）或预设
    type id；label 为中文标签（缺省回退 subject）。返回新增的 box（含 index/sticker_rel）。
    生成失败返回 502，前端据此提示。
    """
    from core import layers_store as ls
    from core.image_utils import (
        sticker_box_from_dims, compute_initial_sticker_specs, _calc_app_frame,
    )
    from core.layouts import get_layout
    from core.sticker_gen import generate_sticker_bytes, sanitize_subject
    from PIL import Image as _Image
    import config as _cfg

    data = request.get_json(force=True)
    product_id = (data.get("product_id") or "").strip()
    rel_path = (data.get("rel_path") or "").strip()
    _validate_sticker_rel(product_id, rel_path)
    # 兼容旧入参名 sticker_type；优先 subject。
    raw_subject = (data.get("subject") or data.get("sticker_type") or "").strip()
    if not raw_subject:
        raise APIError("请填写贴纸主体（如「蜥蜴」或 a cute lizard）", 400)
    subject = sanitize_subject(raw_subject)
    label = (str(data.get("label") or "").strip() or raw_subject)[:24]

    stem = ls._stem(rel_path)
    if not ls.has_layers(product_id, stem):
        raise APIError("该图无持久化图层，无法新增贴纸", 400)

    # 贴纸风格：人工覆盖（请求 sticker_style）> 原图 meta.ai_theme 的 LLM 选择 > 库默认。
    # 在生成前算好，保证「重新生成时人工指定风格生效」（非法值已在 resolve 内回落）。
    from core.sticker_gen import resolve_sticker_style
    meta = ls.load_meta(product_id, stem) or {}
    style_override = (str(data.get("sticker_style") or "").strip() or None)
    style_id = resolve_sticker_style(meta.get("ai_theme"), style_override)

    # 同步生成（几秒）。前端按钮转 loading。
    sb = generate_sticker_bytes(subject, style_id=style_id)
    if not sb:
        raise APIError("贴纸生成失败，请重试", 502)

    idx = ls.next_sticker_index(product_id, stem)
    ls.save_layer_bytes(ls.sticker_path(product_id, stem, idx), sb)

    # 初始位置：复用槽位算法（按现有贴纸数错位），start_index=idx。
    layout_obj = get_layout(meta.get("layout_id"))
    # 模特显隐：show_model 优先，老快照缺该字段时回退 force_corner_overlay。
    model_present = bool(meta.get("show_model", meta.get("force_corner_overlay", True)))
    app_frame = None
    app_layer = ls.app_path(product_id, stem)
    if app_layer.exists():
        try:
            with _Image.open(app_layer) as _a:
                app_frame = _calc_app_frame(
                    (_cfg.CANVAS_WIDTH, _cfg.CANVAS_HEIGHT), _a.size,
                    layout=layout_obj,
                )
        except OSError:
            app_frame = None
    # 已有贴纸中心（画布绝对像素），供新增避开已占角。
    occupied = []
    for _st in (meta.get("stickers") or []):
        try:
            _half = float(_st.get("w_frac", 0.0)) * _cfg.CANVAS_WIDTH / 2.0
            occupied.append((
                float(_st.get("x_frac", 0.0)) * _cfg.CANVAS_WIDTH + _half,
                float(_st.get("y_frac", 0.0)) * _cfg.CANVAS_HEIGHT + _half,
            ))
        except (TypeError, ValueError):
            continue
    new_specs = compute_initial_sticker_specs(
        [{"subject": subject, "label": label}],
        _cfg.CANVAS_WIDTH, _cfg.CANVAS_HEIGHT, app_frame,
        int(meta.get("variant", 1)) - 1, meta.get("page_index", 1),
        layout=layout_obj, start_index=idx, model_present=model_present,
        product_id=product_id, stem=stem, occupied_centers=occupied,
    )
    if not new_specs:
        try:
            ls.sticker_path(product_id, stem, idx).unlink(missing_ok=True)
        except OSError:
            pass
        raise APIError("四角贴纸位已满，无法新增", 400)
    spec = new_specs[0]
    stickers = list(meta.get("stickers") or [])
    stickers.append(spec)
    meta["stickers"] = stickers
    meta["show_stickers"] = True
    ls.save_meta(product_id, stem, meta)

    # 重画（纯 PIL，把新贴纸合成进图）。
    res = generator.recompose_single(rel_path, product_id, {"stickers": "on"})
    if not res.get("ok"):
        raise APIError(res.get("detail") or res.get("error") or "重合成失败", 400)

    with _Image.open(ls.sticker_path(product_id, stem, idx)) as im:
        sw, sh = im.size
    box = sticker_box_from_dims(_cfg.CANVAS_WIDTH, _cfg.CANVAS_HEIGHT, sw, sh, spec)
    box["sticker_rel"] = f"{product_id}/_layers/{ls.sticker_path(product_id, stem, idx).name}"
    return jsonify({"ok": True, "sticker": box})


@app.route("/api/recompose/stickers/upload", methods=["POST"])
def api_recompose_stickers_upload():
    """上传本地图片作为新贴纸：不抠图，原样落盘图层 + 追加 meta.stickers，重画该图。

    multipart：{product_id, rel_path, sticker(file), label?}。与 add 同构，区别是
    不走 Gemini 生成与抠图——上传图直接转 RGBA PNG（若本身带透明则裁掉透明留白）。
    位置复用 compute_initial_sticker_specs 的槽位算法。返回新增 box（含 index/sticker_rel）。
    """
    from core import layers_store as ls
    from core.image_utils import (
        sticker_box_from_dims, compute_initial_sticker_specs, _calc_app_frame,
    )
    from core.layouts import get_layout
    from PIL import Image as _Image
    import io as _io
    import config as _cfg

    product_id = (request.form.get("product_id") or "").strip()
    rel_path = (request.form.get("rel_path") or "").strip()
    _validate_sticker_rel(product_id, rel_path)
    label = (str(request.form.get("label") or "").strip() or "本地贴纸")[:24]

    sf = request.files.get("sticker")
    if not sf or not sf.filename:
        raise APIError("未收到贴纸文件", 400)
    ext = Path(secure_filename(sf.filename)).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise APIError(f"贴纸格式不支持：{ext}", 400)

    stem = ls._stem(rel_path)
    if not ls.has_layers(product_id, stem):
        raise APIError("该图无持久化图层，无法新增贴纸", 400)

    # 上传图 → RGBA PNG；自带透明则裁掉透明留白（不做抠图）。
    try:
        with _Image.open(_io.BytesIO(sf.read())) as raw:
            sticker_im = raw.convert("RGBA")
    except OSError:
        raise APIError("贴纸文件无法解析为图片", 400)
    bbox = sticker_im.getbbox()
    if bbox:
        sticker_im = sticker_im.crop(bbox)
    buf = _io.BytesIO()
    sticker_im.save(buf, format="PNG")
    sb = buf.getvalue()

    idx = ls.next_sticker_index(product_id, stem)
    ls.save_layer_bytes(ls.sticker_path(product_id, stem, idx), sb)

    # 初始位置：按布局优先级槽位取位（续号 idx）。
    meta = ls.load_meta(product_id, stem) or {}
    layout_obj = get_layout(meta.get("layout_id"))
    # 模特显隐：show_model 优先，老快照缺该字段时回退 force_corner_overlay。
    model_present = bool(meta.get("show_model", meta.get("force_corner_overlay", True)))
    app_frame = None
    app_layer = ls.app_path(product_id, stem)
    if app_layer.exists():
        try:
            with _Image.open(app_layer) as _a:
                app_frame = _calc_app_frame(
                    (_cfg.CANVAS_WIDTH, _cfg.CANVAS_HEIGHT), _a.size,
                    layout=layout_obj,
                )
        except OSError:
            app_frame = None
    # 已有贴纸的中心（画布绝对像素），供新增贴纸避开已占的角。
    # 中心 ≈ 左上 (x_frac,y_frac) + 半个宽（宽=w_frac*画布宽，高按同比例近似取正方形）。
    occupied = []
    for _st in (meta.get("stickers") or []):
        try:
            _wf = float(_st.get("w_frac", 0.0))
            _half = _wf * _cfg.CANVAS_WIDTH / 2.0
            _ocx = float(_st.get("x_frac", 0.0)) * _cfg.CANVAS_WIDTH + _half
            _ocy = float(_st.get("y_frac", 0.0)) * _cfg.CANVAS_HEIGHT + _half
            occupied.append((_ocx, _ocy))
        except (TypeError, ValueError):
            continue
    new_specs = compute_initial_sticker_specs(
        [{"subject": "", "label": label}],
        _cfg.CANVAS_WIDTH, _cfg.CANVAS_HEIGHT, app_frame,
        int(meta.get("variant", 1)) - 1, meta.get("page_index", 1),
        layout=layout_obj, start_index=idx, model_present=model_present,
        occupied_centers=occupied,
    )
    if not new_specs:
        # 四角已被已有贴纸占满 → 无空位，删掉刚存的图层并提示。
        try:
            ls.sticker_path(product_id, stem, idx).unlink(missing_ok=True)
        except OSError:
            pass
        raise APIError("四角贴纸位已满，无法新增", 400)
    spec = new_specs[0]
    stickers = list(meta.get("stickers") or [])
    stickers.append(spec)
    meta["stickers"] = stickers
    meta["show_stickers"] = True
    ls.save_meta(product_id, stem, meta)

    res = generator.recompose_single(rel_path, product_id, {"stickers": "on"})
    if not res.get("ok"):
        raise APIError(res.get("detail") or res.get("error") or "重合成失败", 400)

    with _Image.open(ls.sticker_path(product_id, stem, idx)) as im:
        sw, sh = im.size
    box = sticker_box_from_dims(_cfg.CANVAS_WIDTH, _cfg.CANVAS_HEIGHT, sw, sh, spec)
    box["sticker_rel"] = f"{product_id}/_layers/{ls.sticker_path(product_id, stem, idx).name}"
    return jsonify({"ok": True, "sticker": box})


@app.route("/api/recompose/stickers/<int:index>", methods=["DELETE"])
def api_recompose_stickers_delete(index):
    """删除指定 index 贴纸：删图层 + 从 meta.stickers 移除，重画该图。

    product_id/rel_path 走 query 参数（DELETE 无 body 约定）。幂等：图层缺失不报错。
    """
    from core import layers_store as ls

    product_id = (request.args.get("product_id") or "").strip()
    rel_path = (request.args.get("rel_path") or "").strip()
    _validate_sticker_rel(product_id, rel_path)

    stem = ls._stem(rel_path)
    ls.delete_sticker(product_id, stem, index)
    meta = ls.load_meta(product_id, stem) or {}
    stickers = [s for s in (meta.get("stickers") or [])
                if not (isinstance(s, dict) and int(s.get("index", -1)) == index)]
    meta["stickers"] = stickers
    ls.save_meta(product_id, stem, meta)

    res = generator.recompose_single(rel_path, product_id, {"stickers": "on"})
    if not res.get("ok"):
        raise APIError(res.get("detail") or res.get("error") or "重合成失败", 400)
    return jsonify({"ok": True})


@app.route("/api/recompose/bg_set", methods=["POST"])
def api_recompose_bg_set():
    """行级本地背景：一张背景套用到一整行（同 batch+variant）的 4 张，零 AI、同步。

    把同一份字节写为该行每个 stem 的 __bg_user.png，再对每张
    recompose_single(background_source="upload")（其余参数回落各自 meta，保留布局/模特）。
    """
    from core import layers_store as ls

    product_id = (request.form.get("product_id") or "").strip()
    batch_stamp = (request.form.get("batch_stamp") or "").strip()
    try:
        variant = int(request.form.get("variant"))
    except (TypeError, ValueError):
        raise APIError("方案号无效", 400)
    if not product_id or not batch_stamp:
        raise APIError("参数不完整", 400)

    bf = request.files.get("bg")
    if not bf or not bf.filename:
        raise APIError("未收到背景文件", 400)
    ext = Path(secure_filename(bf.filename)).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise APIError(f"背景格式不支持：{ext}", 400)
    data = bf.read()

    rows = _row_outputs(product_id, batch_stamp, variant)
    if not rows:
        raise APIError("该行无可用产出", 404)

    count = 0
    for it in rows:
        rel = it["rel_path"]
        stem = ls._stem(rel)
        if not ls.has_layers(product_id, stem):
            continue  # 无图层的图跳过，不报错
        ls.save_layer_bytes(ls.bg_user_path(product_id, stem), data)
        res = generator.recompose_single(rel, product_id, {"background_source": "upload"})
        if res.get("ok"):
            count += 1
    return jsonify({"ok": True, "count": count})


@app.route("/api/recompose/bg_regen", methods=["POST"])
def api_recompose_bg_regen():
    """行级 AI 重生背景：删该行背景缓存后顺序重跑 4 页，4 张共享同一张新 AI 背景。

    缓存键 bg_{stamp}_v{variant+1}[_layout] 不含页序：第 1 张生成新背景写缓存，
    后 3 张命中缓存复用 → 天然共享。异步 job，前端轮询 /api/job/<id>。
    """
    data = request.get_json(force=True)
    product_id = (data.get("product_id") or "").strip()
    batch_stamp = (data.get("batch_stamp") or "").strip()
    req_model = (data.get("model") or "").strip()
    # 行级背景描述覆盖：bg_fragment（自定义文本）优先，其次 bg_prompt_id（池内条目）；
    # 二者都空 → 后端回落原 meta.bg_prompt_id（与旧行为一致）。
    bg_prompt_id = (data.get("bg_prompt_id") or "").strip() or None
    bg_fragment = (data.get("bg_fragment") or "").strip() or None
    try:
        variant = int(data.get("variant"))
    except (TypeError, ValueError):
        raise APIError("方案号无效", 400)
    if not product_id or not batch_stamp:
        raise APIError("参数不完整", 400)
    if not req_model:
        raise APIError("请指定 model（使用页面顶部当前所选模型）", 400)
    model = config.resolve_model(req_model)

    product = _resolve_product(product_id)
    if not product:
        raise APIError("未找到产品", 404)

    rows = _row_outputs(product_id, batch_stamp, variant)
    if not rows:
        raise APIError("该行无可用产出", 404)
    page_indexes = [it["page_index"] for it in rows if it.get("page_index")]

    job_id = uuid.uuid4().hex[:12]
    _register_job({
        "id": job_id, "product_id": product_id, "status": "queued",
        "total": len(page_indexes), "done": 0, "results": [], "error": None,
        "model": model, "bg_regen": True, "variant": variant,
        "batch_stamp": batch_stamp,
    })

    t = threading.Thread(
        target=_run_bg_regen_set_job,
        args=(job_id, product, page_indexes, variant - 1, model, batch_stamp),
        kwargs={"bg_prompt_id": bg_prompt_id, "bg_fragment": bg_fragment},
        daemon=True,
    )
    t.start()
    return jsonify({"job_id": job_id, "model": model})


@app.route("/api/recompose/model_regen", methods=["POST"])
def api_recompose_model_regen():
    """即时调整「换模特」：AI 按产品主题现生成一张模特 → 抠图 → 覆盖模特图层 → recompose。

    三种入口收敛到此（multipart）：
    - 重新生成（无上传文件）：用现有 __model.png 作 AI 参考；
    - 上传参考图（带 ref 文件）：上传图作 AI 参考（仍走 AI 生成+抠图，不直贴）。

    异步 job，前端轮询 /api/job/<id>。job 结果含原位换好的 rel_path + mtime。
    """
    from core import layers_store as ls

    product_id = (request.form.get("product_id") or "").strip()
    rel_path = (request.form.get("rel_path") or "").strip()
    req_model = (request.form.get("model") or "").strip()
    if not product_id or not rel_path:
        raise APIError("参数不完整", 400)
    # 越权防护：与其它 recompose 端点同款。
    if not rel_path.startswith(f"{product_id}/"):
        raise APIError("非法路径", 403)
    if _safe_output_path(rel_path) is None:
        raise APIError("非法路径", 403)
    if not req_model:
        raise APIError("请指定 model（使用页面顶部当前所选模型）", 400)
    model = config.resolve_model(req_model)

    product = _resolve_product(product_id)
    if not product:
        raise APIError("未找到产品", 404)

    stem = ls._stem(rel_path)

    # 参考图：上传文件优先（落临时文件），否则用现有模特图层。
    tmp_ref: str | None = None
    rf = request.files.get("ref")
    if rf and rf.filename:
        ext = Path(secure_filename(rf.filename)).suffix.lower()
        if ext not in ALLOWED_EXT:
            raise APIError(f"参考图格式不支持：{ext}", 400)
        tmp_dir = config.OUTPUT_DIR / "_model_regen_tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        tmp_ref = str(tmp_dir / f"{uuid.uuid4().hex}{ext}")
        rf.save(tmp_ref)
        ref_paths = [tmp_ref]
    else:
        model_layer = ls.model_path(product_id, stem)
        if not model_layer.exists():
            raise APIError("该图无模特图层可作参考，请上传一张参考图", 400)
        ref_paths = [str(model_layer)]

    job_id = uuid.uuid4().hex[:12]
    _register_job({
        "id": job_id, "product_id": product_id, "status": "queued",
        "total": 1, "done": 0, "results": [], "error": None,
        "model": model, "model_regen": True,
    })
    t = threading.Thread(
        target=_run_model_regen_job,
        args=(job_id, product, rel_path, ref_paths, model, tmp_ref),
        daemon=True,
    )
    t.start()
    return jsonify({"job_id": job_id, "model": model})


@app.route("/api/recompose/headline_regen", methods=["POST"])
def api_recompose_headline_regen():
    """即时调整「换成 AI 艺术字标题 / 换风格」：现调 AI 生成艺术字图层 → 更新 meta →
    纯 PIL recompose 贴回。异步 job，前端轮询 /api/job/<id>。

    与 /api/recompose（转普通 PIL、即时）分工：本路由专管「须现调 AI」的方向。
    入参 JSON：product_id / rel_path / title_style（空=库默认风格）/ model。
    """
    data = request.get_json(force=True)
    product_id = (data.get("product_id") or "").strip()
    rel_path = (data.get("rel_path") or "").strip()
    title_style = (data.get("title_style") or "").strip() or None
    req_model = (data.get("model") or "").strip()
    if not product_id or not rel_path:
        raise APIError("参数不完整", 400)
    # 越权防护：与其它 recompose 端点同款。
    if not rel_path.startswith(f"{product_id}/"):
        raise APIError("非法路径", 403)
    if _safe_output_path(rel_path) is None:
        raise APIError("非法路径", 403)
    if not req_model:
        raise APIError("请指定 model（使用页面顶部当前所选模型）", 400)
    model = config.resolve_model(req_model)

    job_id = uuid.uuid4().hex[:12]
    _register_job({
        "id": job_id, "product_id": product_id, "status": "queued",
        "total": 1, "done": 0, "results": [], "error": None,
        "model": model, "headline_regen": True,
    })
    t = threading.Thread(
        target=_run_headline_regen_job,
        args=(job_id, product_id, rel_path, title_style, model),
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
    titles_map, package_map = batch_import_mod.parse_titles_text(titles_text)
    grouped = batch_import_mod.group_files_by_project(rel_paths, titles_map, package_map)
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

    titles_map, package_map = batch_import_mod.parse_titles_text(titles_text)
    grouped = batch_import_mod.group_files_by_project(rel_paths, titles_map, package_map)
    if not grouped["projects"]:
        return jsonify({"error": "未找到可导入的项目"}), 400

    created = []
    for plan in grouped["projects"]:
        meta = _create_project_from_plan(plan, path_to_file)
        created.append(meta)

    return jsonify({"projects": created, "warnings": grouped["warnings"]})


# ── 飞书手动导入 ─────────────────────────────────────────────────────────────
# 手动触发「飞书表格 → 本地项目导入 + 触发生成」，复用定时导入同一条 run() 流程。
# 单飞（single-flight）：进程内同一时刻只允许一次导入在跑，跑完才准下一次——
# 既防止用户重复点击并发拉起两条流水线（会与去重台账 / 生成队列争抢），
# 也让前端能据 running 状态禁用按钮。状态纯内存，进程重启即归零（导入本身幂等，
# 台账去重保证重启后再点不会重复建项目）。
_FEISHU_IMPORT_STATE: dict = {
    "running": False,
    "started_at": None,
    "finished_at": None,
    "result": None,   # run() 汇总 dict（成功时）
    "error": None,    # 失败原因字符串（异常时）
    # 进度：run() 的 on_progress 回调实时写入（持锁）。前端据此画进度条。
    #   phase: reading|processing|generating|done|error
    #   total/done: 待处理行数 / 已完成行数（processing 阶段有效）
    #   new/failed/slogan_skipped/skipped: 累计计数；last: 最近一行简报
    "progress": None,
}
_FEISHU_IMPORT_LOCK = threading.Lock()


def _run_feishu_import_job():
    """后台线程体：跑 feishu_import.run() 并产出报告，结束后翻回 running=False。

    run() 自身对单行做错误隔离；这里兜住整体级异常，写进 state.error 供前端展示。
    报告推送（本地日志 + 飞书）复用定时导入的同一函数，行为与自动导入一致。
    """
    from scripts import feishu_import
    from core import feishu_import_scheduler

    def _on_progress(p: dict) -> None:
        """run() 回调：把进度快照写进 state（持锁），供 /status 轮询读取。"""
        with _FEISHU_IMPORT_LOCK:
            _FEISHU_IMPORT_STATE["progress"] = p

    try:
        stats = feishu_import.run(dry_run=False, limit=None, on_progress=_on_progress)
        with _FEISHU_IMPORT_LOCK:
            _FEISHU_IMPORT_STATE["result"] = stats
        try:
            feishu_import_scheduler._report(stats)
        except Exception:  # noqa: BLE001 — 报告推送是旁路，失败绝不影响导入结果。
            logger.warning("飞书手动导入报告推送失败（忽略）", exc_info=True)
    except Exception as e:  # noqa: BLE001 — run() 整体级异常兜底，写入 state。
        logger.error("飞书手动导入失败", exc_info=True)
        with _FEISHU_IMPORT_LOCK:
            _FEISHU_IMPORT_STATE["error"] = str(e) or e.__class__.__name__
    finally:
        with _FEISHU_IMPORT_LOCK:
            _FEISHU_IMPORT_STATE["running"] = False
            _FEISHU_IMPORT_STATE["finished_at"] = datetime.now().timestamp()


@app.route("/api/feishu_import", methods=["POST"])
def api_feishu_import():
    """手动触发飞书导入。单飞：已有导入在跑则拒绝（409），否则起后台线程立即返回。"""
    with _FEISHU_IMPORT_LOCK:
        if _FEISHU_IMPORT_STATE["running"]:
            return jsonify({"error": "已有一次飞书导入正在进行，请等其完成后再试。"}), 409
        _FEISHU_IMPORT_STATE.update(
            running=True,
            started_at=datetime.now().timestamp(),
            finished_at=None,
            result=None,
            error=None,
            progress=None,
        )
    t = threading.Thread(target=_run_feishu_import_job, daemon=True)
    t.start()
    return jsonify({"running": True})


@app.route("/api/feishu_import/status")
def api_feishu_import_status():
    """轮询飞书导入状态：供前端禁用/恢复按钮、导入完成后刷新项目列表。"""
    with _FEISHU_IMPORT_LOCK:
        return jsonify(dict(_FEISHU_IMPORT_STATE))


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
    engine = str(data.get("engine") or "standard").strip().lower()
    if engine == "collage":
        batch_id = _start_collage_request(data, tuple(project_ids), "batch")
        return jsonify({"batch_job_id": batch_id})
    if engine != "standard":
        raise APIError("engine 必须是 standard 或 collage", 400)

    variants = int(data.get("variants") or 1)
    model = config.resolve_model(data.get("model")) if data.get("model") else None
    color_family = data.get("color_family")
    text_style_id = (data.get("text_style") or "").strip() or None
    font_id = (data.get("font_id") or "").strip() or None
    model_spec_id = (data.get("model_spec") or "").strip() or None
    model_backend_id = (data.get("model_backend") or "").strip() or None
    frame_style_id = (data.get("frame_style") or "").strip() or None
    # 布局 / 背景描述：批量新增的可选强制维度。非空 → 线程内把对应候选池收窄成
    # 单元素（与单图 _run_job 同款），使 _pick_variant_styles 全套沿用；空 → 恒随机。
    layout_id = (data.get("layout") or "").strip() or None
    bg_prompt_id = (data.get("bg_prompt") or "").strip() or None
    # 人像策略级别：批量显式选值优先；空则留 None，由线程按项目 meta 回落默认 8。
    grade_id = (data.get("grade") or "").strip() or None
    # 标题维度：与单图端点同款归一（只认 "ai_artword"，其余回落 "pil"），全批沿用，
    # 不参与逐套随机。title_style 空 → None → 由 title_gen 回落库 default。
    headline_mode = (
        "ai_artword"
        if (data.get("headline_mode") or "").strip() == "ai_artword" else "pil"
    )
    title_style_id = (data.get("title_style") or "").strip() or None

    # 预扫描：仅对可加载的项目累加图片总数；项目数按请求清单计。
    # 同时按 pages × variants 铺出 targets（batch_stamp=None），线程内每个项目
    # 生成 stamp 后按 pid 回填。可加载项目已能拿到 pages → 铺全 page_index。
    total_images = 0
    targets: list[dict] = []
    for pid in project_ids:
        meta = _load_project(pid)
        if meta:
            pages = meta["pages"]
            total_images += len(pages) * variants
            for v in range(1, variants + 1):
                for pg in pages:
                    targets.append({
                        "product_id": pid,
                        "variant": v,
                        "page_index": pg["index"],
                        "batch_stamp": None,
                    })

    batch_id = uuid.uuid4().hex[:12]
    _register_job({
        "id": batch_id,
        "kind": "batch",
        # 旧字段 mode 保留：兼容仍按 mode=="batch" 过滤的 /api/batch_job 等路由。
        "mode": "batch",
        "status": "queued",
        # 创建时间戳：供任务中心按发起先后倒序排列、显示提交时间。
        "created_at": datetime.now().timestamp(),
        "project_ids": list(project_ids),
        # 统一进度视图字段（执行线程 _run_batch_job 用 helper 填充）。
        "total": total_images,
        "done": 0,
        "current": None,
        "items": [],
        # 目标图位：提交瞬间铺满所选可加载项目的 pages × variants、batch_stamp=None，
        # 线程内每个项目生成 stamp 后持锁回填属于该 pid 的项。前端据此归组防重复。
        "targets": targets,
        "finished_at": None,
        "error": None,
        # 内部生成参数：仅供线程读取，公开 JSON 不暴露（_ 前缀过滤）。
        "_variants": variants,
        "_model": model,
        "_color_family": color_family,
        "_text_style": text_style_id,
        "_font_id": font_id,
        "_model_spec": model_spec_id,
        "_model_backend": model_backend_id,
        "_frame_style": frame_style_id,
        "_layout": layout_id,
        "_bg_prompt": bg_prompt_id,
        "_grade": grade_id,
        "_headline_mode": headline_mode,
        "_title_style": title_style_id,
        # 停止信号：暂停/取消端点 set 它，_run_batch_job 在项目边界检查。
        # 130 的落盘已约定剔除该键；restore 回来的任务是 interrupted 终态、不会再跑，
        # 无 event 也无妨。_stop_reason 由端点写入（"pause"/"cancel"），循环据此定终态。
        "_stop_event": threading.Event(),
        "_stop_reason": None,
    })

    t = threading.Thread(target=_run_batch_job, args=(batch_id,), daemon=True)
    t.start()

    return jsonify({"batch_job_id": batch_id})


@app.get("/api/collage/templates")
def api_collage_templates():
    return jsonify({"templates": collage_adapter.list_templates()})


@app.get("/template-availability")
def template_availability_page():
    """控制哪些 collage 模板可以进入工具流和自动生成。"""
    return render_template("template_availability.html")


@app.get("/api/collage/template-availability")
def api_template_availability():
    return jsonify({"templates": collage_adapter.list_template_availability()})


@app.post("/api/collage/template-availability/<template_id>")
def api_set_template_availability(template_id: str):
    data = request.get_json(force=True, silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("enabled"), bool):
        raise APIError("enabled 必须是布尔值", 400)
    try:
        result = collage_adapter.set_toolflow_enabled(template_id, data["enabled"])
    except ValueError as exc:
        raise APIError(str(exc), 400) from exc
    return jsonify(result)


@app.get("/api/collage/templates/<template_id>/previews/<int:index>")
def api_collage_template_preview(template_id: str, index: int):
    try:
        path = collage_adapter.resolve_preview_file(
            template_id, index, require_toolflow=True,
        )
    except ValueError:
        abort(404)
    return send_file(path, conditional=True)


@app.post("/api/collage/rerun")
def api_collage_rerun():
    """Rerun one archived collage set from its immutable template snapshot."""
    data = request.get_json(force=True)
    product_id = str(data.get("product_id") or "").strip()
    batch_stamp = str(data.get("batch") or "").strip()
    if not product_id or not batch_stamp or data.get("use_snapshot") is not True:
        raise APIError("整套重跑必须指定原结果并使用模板快照", 400)
    try:
        variant = int(data.get("variant"))
    except (TypeError, ValueError):
        raise APIError("方案号无效", 400)
    manifest = read_manifest(
        config.OUTPUT_DIR / product_id / "collage" / batch_stamp /
        f"v{variant}" / "meta.json"
    )
    if manifest is None or manifest.product_id != product_id:
        raise APIError("模板结果不存在", 404)
    if _resolve_product(product_id) is None:
        raise APIError("项目不存在", 404)
    try:
        run = _collage_run_from_manifest(manifest)
    except ValueError as exc:
        raise APIError(str(exc), 400) from exc
    job_id = _start_collage_retry_runs([run], reason="snapshot_rerun")
    return jsonify({"job_id": job_id})


@app.post("/api/collage/retry_page")
def api_collage_retry_page():
    """重试设计台成图的一页，成功后覆盖原批次里的这一张。"""
    data = request.get_json(force=True)
    product_id = str(data.get("product_id") or "").strip()
    batch_stamp = str(data.get("batch") or "").strip()
    if not product_id or not batch_stamp:
        raise APIError("单张重试必须指定项目和批次", 400)
    try:
        variant = int(data.get("variant"))
        position = int(data.get("position"))
    except (TypeError, ValueError):
        raise APIError("方案号或页码无效", 400)
    if position < 1:
        raise APIError("页码无效", 400)
    if _resolve_product(product_id) is None:
        raise APIError("项目不存在", 404)
    manifest = read_manifest(
        config.OUTPUT_DIR / product_id / "collage" / batch_stamp /
        f"v{variant}" / "meta.json"
    )
    if manifest is None or manifest.product_id != product_id:
        raise APIError("模板结果不存在", 404)
    if not any(item.position == position for item in manifest.artifacts):
        raise APIError("这一张成图不存在", 404)
    snapshot = read_template_snapshot(product_id, batch_stamp, variant)
    if not isinstance(snapshot, dict) or snapshot.get("engine") != "designer_ai":
        raise APIError("只有设计台模板可以单张重试", 400)
    job_id = _start_designer_page_retry(
        product_id, batch_stamp, variant, position,
        manifest.template_id,
        manifest.template_metadata.get("label") or manifest.template_id,
    )
    return jsonify({"job_id": job_id})


@app.route("/api/logo/batch_generate", methods=["POST"])
def api_logo_batch_generate():
    """批量生成 Logo：接收 project_ids 和批量默认值，启动 logo 任务。

    参数优先级：项目参数（meta.logo.theme/mode/requirement）> 本次批量参数 > 系统默认。
    请求只接收：
    - project_ids: 项目 ID 列表
    - variants: 方案数（默认 1）
    - theme: 批量默认主题（项目未设时用此值）
    - mode: 批量默认模式（项目未设时用此值）
    每个方案固定生成 Logo + 启动图，确保可进入选定、下载和上包流程。

    不接受客户端传入 prompt、文件路径或任意 bridge 命令。
    立即返回 job_id，前端按此轮询任务状态。
    """
    from core.project_store import load_logo_meta, list_logo_versions

    data = request.get_json(force=True)
    project_ids = data.get("project_ids") or []
    if not project_ids:
        raise APIError("未选择任何项目", 400)

    # 批量默认值（项目未设时回落）
    variants = data.get("variants")
    if variants is None:
        variants = 1
    else:
        try:
            variants = int(variants)
        except (TypeError, ValueError):
            raise APIError("方案数必须是整数", 400)

    if variants < 1 or variants > 10:
        raise APIError("方案数必须在 1~10 之间", 400)

    batch_theme = (data.get("theme") or _LOGO_DEFAULT_THEME).strip()
    batch_mode = (data.get("mode") or _LOGO_DEFAULT_MODE).strip()
    batch_include_name = data.get("include_name", True)
    batch_include_description = data.get("include_product_description", True)
    if not isinstance(batch_include_name, bool) or not isinstance(batch_include_description, bool):
        raise APIError("include_name/include_product_description 必须是布尔值", 400)
    if batch_theme not in _LOGO_THEMES:
        raise APIError(f"theme 无效，可选：{', '.join(sorted(_LOGO_THEMES))}", 400)
    if batch_mode not in _LOGO_MODES:
        raise APIError(f"mode 无效，可选：{', '.join(sorted(_LOGO_MODES))}", 400)

    # 构建 bridge items：从项目 meta 读取 APP 名、描述、Logo 要求
    items = []
    for pid in project_ids:
        proj = _load_project(pid)
        if not proj:
            logger.warning(f"Logo 批量生成跳过不存在项目: {pid}")
            continue

        logo_meta = load_logo_meta(pid)

        # 从项目 meta 提取 APP 名和描述
        app_name = proj.get("name", "")
        description = proj.get("description", "")

        # 参数优先级：项目级 > 批量级 > 本服务默认。
        saved_theme = logo_meta.get("theme")
        saved_mode = logo_meta.get("mode")
        theme = saved_theme if saved_theme in _LOGO_THEMES else batch_theme
        mode = saved_mode if saved_mode in _LOGO_MODES else batch_mode
        requirement = logo_meta.get("requirement", "")
        include_name = logo_meta.get("include_name", batch_include_name)
        include_product_description = logo_meta.get("include_product_description", batch_include_description)

        # 版本号必须追加，避免再次生成时覆盖已归档的 v1/v2 等历史方案。
        existing_versions = list_logo_versions(pid)
        next_variant = max((entry["variant"] for entry in existing_versions), default=0) + 1

        # 每个项目生成 N 个方案
        for v in range(next_variant, next_variant + variants):
            items.append({
                "project_id": pid,
                "variant": v,
                "app_name": app_name,
                "description": description,
                "logo_requirement": requirement,
                "theme": theme,
                "mode": mode,
                "splash": True,
                "include_name": bool(include_name),
                "include_product_description": bool(include_product_description),
            })

    if not items:
        raise APIError("没有有效项目可生成", 400)

    # 生成 job_id 并启动任务
    job_id = uuid.uuid4().hex[:12]
    try:
        start_logo_job(job_id, items)
    except logo_runtime.LogoRuntimeError as e:
        raise APIError(str(e), 503)

    return jsonify({"job_id": job_id})


@app.route("/api/logo/job/<job_id>")
def api_logo_job(job_id):
    """轮询 Logo 任务进度。"""
    job = JOBS.get(job_id)
    if job is None or job.get("kind") != "logo":
        return jsonify({"error": "not found"}), 404
    return jsonify(_job_public_view(job))


@app.route("/api/logo/project/<pid>/select", methods=["POST"])
def api_logo_select(pid):
    """确认选中某项目的某个 Logo 版本。

    校验：版本必须存在且含完整产物（logo.png + splash.png）。
    幂等：重选同版本不报错。
    """
    from core.project_store import select_logo_variant

    data = request.get_json(force=True)
    variant_raw = data.get("variant")
    if variant_raw is None:
        raise APIError("缺少 variant 参数", 400)
    try:
        variant = int(variant_raw)
    except (TypeError, ValueError):
        raise APIError("variant 无效", 400)

    if variant < 1:
        raise APIError("variant 必须 >= 1", 400)

    success = select_logo_variant(pid, variant)
    if not success:
        raise APIError("选择失败：版本不存在或产物不完整（需同时有 logo.png 和 splash.png）", 404)

    return jsonify({"ok": True, "selected_variant": variant})


@app.route("/api/logo/project/<pid>/clear_selection", methods=["POST"])
def api_logo_clear_selection(pid):
    """撤销项目的 Logo 选择。幂等：无选中时返回成功。"""
    from core.project_store import clear_logo_selection

    success = clear_logo_selection(pid)
    if not success:
        raise APIError("项目不存在", 404)

    return jsonify({"ok": True})


@app.route("/api/logo/project/<pid>/retry", methods=["POST"])
def api_logo_retry(pid):
    """仅重试失败方案：从上次任务结果提取 retryable 失败项，重新生成。

    需要上次任务的 job_id，从 JOBS[job_id]["_logo_result"] 提取 result，
    调用 logo_jobs.retry_failed_items 构建新 items。
    """
    from core.project_store import load_logo_meta

    data = request.get_json(force=True)
    last_job_id = (data.get("job_id") or "").strip()
    if not last_job_id:
        raise APIError("缺少 job_id 参数", 400)

    # 从 JOBS 读取上次任务的 result
    with JOBS_LOCK:
        last_job = JOBS.get(last_job_id)
        if not last_job or last_job.get("kind") != "logo":
            raise APIError("找不到指定的 Logo 任务", 404)
        result = last_job.get("_logo_result")
        original_items = list(last_job.get("_logo_items") or [])

    if not result:
        raise APIError("该任务没有可读结果", 400)

    # 提取可重试失败项
    retry_items = logo_jobs.retry_failed_items(last_job_id, result, original_items)
    if not retry_items:
        raise APIError("没有可重试的失败方案", 400)

    # 只保留属于本项目的 items
    retry_items = [it for it in retry_items if it.get("project_id") == pid]
    if not retry_items:
        raise APIError("该项目没有可重试的失败方案", 400)

    # 启动新任务
    job_id = uuid.uuid4().hex[:12]
    try:
        start_logo_job(job_id, retry_items)
    except logo_runtime.LogoRuntimeError as e:
        raise APIError(str(e), 503)

    return jsonify({"job_id": job_id})


@app.route("/api/logo/project/<pid>/refine", methods=["POST"])
def api_logo_refine(pid):
    """以某个现有 Logo 为参考图执行二次优化，并作为新版本生成 Logo + 启动图。"""
    from PIL import Image
    from core.project_store import load_logo_meta, list_logo_versions, _logo_version_dir

    proj = _load_project(pid)
    if not proj:
        raise APIError("未找到项目", 404)

    data = request.get_json(force=True) or {}
    try:
        source_variant = int(data.get("variant"))
    except (TypeError, ValueError):
        raise APIError("variant 无效", 400)
    if source_variant < 1:
        raise APIError("variant 必须 >= 1", 400)

    instruction = data.get("instruction", "")
    if not isinstance(instruction, str):
        raise APIError("修改要求必须是字符串", 400)
    instruction = instruction.strip()
    if len(instruction) > 2000:
        raise APIError("修改要求不能超过 2000 字符", 400)

    source_logo = _logo_version_dir(pid, source_variant) / "logo.png"
    if not source_logo.is_file():
        raise APIError("源 Logo 文件不存在", 404)
    try:
        with Image.open(source_logo) as img:
            img.verify()
    except Exception:
        raise APIError("源 Logo 文件损坏", 400)

    versions = list_logo_versions(pid)
    next_variant = max((entry["variant"] for entry in versions), default=0) + 1
    source_meta = next(
        (entry.get("meta", {}) for entry in versions if entry["variant"] == source_variant),
        {},
    )
    logo_meta = load_logo_meta(pid)
    theme = source_meta.get("theme") or logo_meta.get("theme") or _LOGO_DEFAULT_THEME
    if theme not in _LOGO_THEMES:
        theme = _LOGO_DEFAULT_THEME

    item = {
        "project_id": pid,
        "variant": next_variant,
        "app_name": proj.get("name", "") or pid,
        "description": proj.get("description", ""),
        "logo_requirement": logo_meta.get("requirement", ""),
        "theme": theme,
        "mode": "edit",
        "splash": True,
        "source_variant": source_variant,
        "reference_logo_path": str(source_logo.resolve()),
        "edit_instruction": instruction,
        "include_name": bool(logo_meta.get("include_name", True)),
        "include_product_description": bool(logo_meta.get("include_product_description", True)),
    }

    job_id = uuid.uuid4().hex[:12]
    try:
        start_logo_job(job_id, [item])
    except logo_runtime.LogoRuntimeError as e:
        raise APIError(str(e), 503)

    return jsonify({
        "job_id": job_id,
        "source_variant": source_variant,
        "variant": next_variant,
    })


@app.route("/api/logo/project/<pid>/options", methods=["POST"])
def api_logo_options(pid):
    """保存单个项目的 Logo 类型、画像要求及文案开关。"""
    from core.project_store import load_logo_meta, save_logo_meta

    data = request.get_json(force=True) or {}
    theme = data.get("theme")
    mode = data.get("mode")
    if theme is not None and theme not in _LOGO_THEMES:
        raise APIError(f"theme 无效，可选：{', '.join(sorted(_LOGO_THEMES))}", 400)
    if mode is not None and mode not in _LOGO_MODES:
        raise APIError(f"mode 无效，可选：{', '.join(sorted(_LOGO_MODES))}", 400)
    requirement = data.get("requirement")
    if requirement is not None and (not isinstance(requirement, str) or len(requirement) > 2000):
        raise APIError("Logo 要求必须是 2000 字符以内的字符串", 400)
    for key in ("include_name", "include_product_description"):
        if key in data and not isinstance(data[key], bool):
            raise APIError(f"{key} 必须是布尔值", 400)
    logo = load_logo_meta(pid)
    if theme is None:
        logo.pop("theme", None)
    else:
        logo["theme"] = theme
    if mode is None:
        logo.pop("mode", None)
    else:
        logo["mode"] = mode
    if requirement is not None:
        logo["requirement"] = requirement.strip()
    for key in ("include_name", "include_product_description"):
        if key in data:
            if data[key] is None:
                logo.pop(key, None)
            else:
                logo[key] = data[key]
    if not save_logo_meta(pid, logo):
        raise APIError("未找到项目", 404)
    return jsonify({"ok": True})


@app.route("/api/logo/project/<pid>/splash_edit", methods=["GET", "POST"])
def api_logo_splash_edit(pid):
    """保存/读取启动图编辑参数。

    GET: 返回已保存的编辑参数（x/y/width_ratio/corner_ratio/shadow）
    POST: 保存编辑参数到 splash_edit.json，不触发 AI 生成。

    重新合成由前端调用独立端点（需走 bridge 的本地合成能力）。
    """
    from core.project_store import load_splash_edit, save_splash_edit

    variant_raw = request.args.get("variant") if request.method == "GET" else request.get_json(force=True).get("variant")
    if variant_raw is None:
        raise APIError("缺少 variant 参数", 400)
    try:
        variant = int(variant_raw)
    except (TypeError, ValueError):
        raise APIError("variant 无效", 400)

    if request.method == "GET":
        edit_params = load_splash_edit(pid, variant)
        if edit_params is None:
            # 返回默认值（未编辑过）
            edit_params = {
                "x": 0.5,
                "y": 0.5,
                "width_ratio": 0.75,
                "corner_ratio": 0.1,
                "shadow": True,
            }
        return jsonify({"ok": True, "params": edit_params})

    # POST：保存编辑参数
    data = request.get_json(force=True)
    edit_params = {
        "x": data.get("x", 0.5),
        "y": data.get("y", 0.5),
        "width_ratio": data.get("width_ratio", 0.75),
        "corner_ratio": data.get("corner_ratio", 0.1),
        "shadow": data.get("shadow", True),
    }

    success = save_splash_edit(pid, variant, edit_params)
    if not success:
        raise APIError("保存失败：版本目录不存在或参数无效", 400)

    return jsonify({"ok": True, "params": edit_params})


@app.route("/api/batch_job/<batch_id>")
def api_batch_job(batch_id):
    """轮询批量任务进度。剔除 _ 前缀的内部键，不向前端暴露生成参数。"""
    job = JOBS.get(batch_id)
    if job is None or job.get("mode") != "batch":
        return jsonify({"error": "not found"}), 404
    return jsonify(_job_public_view(job))


@app.route("/api/batch_jobs")
def api_batch_jobs():
    """任务中心：返回批量、单产品、重试与 Logo 任务，按创建时间倒序。

    剔除 _ 前缀内部键；同时给出运行中数量，供前端徽标显示。
    所有任务共用统一 schema，前端按 kind 区分标签即可。
    """
    with JOBS_LOCK:
        # 凡带 created_at（统一 schema 任务）的都纳入任务中心。
        # 即时重试 / 换背景等内部小任务不带 created_at，自然不进列表。
        center_jobs = [
            j for j in JOBS.values()
            if j.get("kind") in ("batch", "single", "retry", "logo")
        ]
    center_jobs.sort(key=lambda j: j.get("created_at", 0), reverse=True)
    jobs = [_job_public_view(j) for j in center_jobs]
    running = sum(1 for j in jobs if j.get("status") in ("queued", "running"))
    return jsonify({"jobs": jobs, "running": running})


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
        # 写入与批量生成一致的「五项全关」默认 override，使项目页 UI 显示、
        # 批量生成、单项目重生成三者一致（见 BATCH_DEFAULT_PAGE_OVERRIDE）。
        pages.append({
            "index": saved, "page": f"图{saved}", "title": title,
            "file": filename, "overrides": dict(BATCH_DEFAULT_PAGE_OVERRIDE),
        })

    now_ts = datetime.now().timestamp()  # float timestamp，与 /api/upload 一致
    meta: dict = {
        "id": pid,
        "name": plan["name"],
        "type": "App",
        "created": now_ts,
        "updated": now_ts,
        "pages": pages,
    }
    # 包名（过审状态飞书同步的匹配键）：非空时写入 meta，与 create_project 同口径。
    pkg = (plan.get("package_name") or "").strip()
    if pkg:
        meta["package_name"] = pkg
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
    # App 描述（输入，新字段名）：本次请求优先，缺省回落旧值（更新项目时不丢）。
    # 向后兼容：表单可能仍用旧字段名 theme 提交 App 描述 → 当 description 收下。
    description = (request.form.get("description") or "").strip()
    if not description:
        description = (request.form.get("theme") or "").strip()
    if not description and existing:
        description = (existing.get("description") or existing.get("theme") or "").strip()
    if description:
        proj["description"] = description
    # 模特场景覆盖（可选，高优先级口子）：仅当显式以 scene_override 提交时保留。
    scene_override = (request.form.get("scene_override") or "").strip()
    if not scene_override and existing:
        # 旧项目里 theme 若是「短场景」而非整段描述，仍按场景覆盖继承（启发式：与
        # description 不同且较短）。整段 App 描述不会落到这里（已作 description）。
        old_theme = (existing.get("theme") or "").strip()
        if old_theme and old_theme != description and len(old_theme) <= 60:
            scene_override = old_theme
    if scene_override:
        proj["theme"] = scene_override
    if global_bg:
        proj["background_global"] = global_bg
    if global_model:
        proj["model_global"] = global_model
    # 保留由 /profile 端点单独持久化的字段（grade / package_name / profile）：
    # /api/upload 每次重建整个 meta 并整体覆盖写盘，若不显式回落这些字段，
    # 保存/生成前的一次 upload 会静默清空级别、包名与产品画像。
    if existing:
        if existing.get("grade") is not None:
            proj["grade"] = existing.get("grade")
        if existing.get("package_name"):
            proj["package_name"] = existing.get("package_name")
        if existing.get("profile"):
            proj["profile"] = existing.get("profile")
    _save_project(proj)
    return jsonify({"ok": True, "project": proj})


@app.route("/api/project/<pid>")
def api_project(pid):
    proj = _load_project(pid)
    if not proj:
        raise APIError("未找到项目", 404)
    return jsonify(proj)


@app.route("/api/project/<pid>/profile", methods=["GET", "POST"])
def api_project_profile(pid):
    """产品画像查看 / 重生成 / 手动编辑。

    - GET：返回已缓存的 profile（meta.profile）；不存在则按描述现派生一份并写盘。
    - POST：regenerate=1 → 据当前 App 描述重新派生；否则按表单字段手动覆盖
      （positioning / in_screen_scene / corner_motif / mood_tone / key_motifs[JSON]），
      写回 meta.profile。
    任何派生失败回落 None，不阻塞（前端据此提示「画像不可用，沿用兜底规则」）。
    """
    from core.product_profile import derive_profile, has_real_description

    proj = _load_project(pid)
    if not proj:
        raise APIError("未找到项目", 404)

    def _derive(proj_dict):
        """派生画像。193 迁移：derive_profile 底层改走统一文本理解入口
        （core.ai_providers.fallback.analyze_with_fallback），不再需要
        `config.get_client()`；provider 侧凭据缺失/全部失败时 derive_profile
        自身回落 None（不抛 500），这里不再额外做一次 GCP client 预检。"""
        return derive_profile(_project_to_product(proj_dict))

    if request.method == "GET":
        profile = proj.get("profile")
        if not profile and has_real_description(_project_to_product(proj)):
            profile = _derive(proj)
            if profile:
                proj["profile"] = profile
                _save_project(proj)
        return jsonify({
            "ok": True,
            "profile": profile,
            "package_name": proj.get("package_name", ""),
        })

    # POST
    if (request.form.get("regenerate") or "").strip() in ("1", "true", "yes"):
        if not has_real_description(_project_to_product(proj)):
            raise APIError("请先填写 App 描述，再生成产品画像", 400)
        profile = _derive(proj)
        if not profile:
            raise APIError("画像派生失败（AI 服务暂不可用），请稍后再试", 502)
        proj["profile"] = profile
        _save_project(proj)
        return jsonify({"ok": True, "profile": profile})

    # 手动覆盖：以现有 profile 为基底，仅覆盖前端提交的字段。
    profile = dict(proj.get("profile") or {})
    for key in ("positioning", "in_screen_scene", "corner_motif", "mood_tone"):
        if key in request.form:
            profile[key] = (request.form.get(key) or "").strip()
    if "key_motifs" in request.form:
        from core.product_profile import _normalize_motifs
        try:
            raw = json.loads(request.form.get("key_motifs") or "[]")
        except ValueError:
            raise APIError("key_motifs 不是合法 JSON", 400)
        profile["key_motifs"] = _normalize_motifs(raw)
    # 默认级别持久化到项目 meta 顶层（与 profile 平级）；空值存 None，
    # 读时 get_grade(None) 回落 "8"，存量项目行为不变。
    if "grade" in request.form:
        proj["grade"] = (request.form.get("grade") or "").strip() or None
    # 包名（过审状态飞书同步的匹配键）：空串也写，允许清空。
    if "package_name" in request.form:
        proj["package_name"] = (request.form.get("package_name") or "").strip()
    proj["profile"] = profile
    _save_project(proj)
    return jsonify({"ok": True, "profile": profile})


# ---------- Logo API（项目详情与列表） ----------
# Logo 与商店图是项目的两种资产，元数据在项目 meta.json 的不同字段（logo / pages）。
# Logo 版本归档到 outputs/<pid>/logo/v<N>/，每版本独立目录；选中版本记在
# meta["logo"]["selected_variant"]。数据层见 core/project_store 的 Logo 系列接口。

@app.route("/api/logo/projects")
def api_logo_projects():
    """列出所有项目的 Logo 基础信息，支持名称搜索与状态筛选。

    返回字段：项目基础信息（id/name/description）、Logo 要求、方案状态汇总、
    选中版本、可展示的安全资源 URL（logo/splash）。

    查询参数：
    - q: 项目名称搜索（大小写不敏感）
    - status: 筛选状态（has_generated/has_selected/no_logo）
    """
    q = (request.args.get("q") or "").strip().lower()
    status_filter = (request.args.get("status") or "").strip()

    from core.project_store import load_logo_meta, list_logo_versions, get_selected_logo_variant

    projects = []
    for proj in _list_projects():
        pid = proj["id"]

        # 名称搜索
        if q and q not in proj.get("name", "").lower():
            continue

        logo_meta = load_logo_meta(pid)
        versions = list_logo_versions(pid)
        selected_variant = get_selected_logo_variant(pid)

        # 状态筛选
        has_versions = len(versions) > 0
        has_selected = selected_variant is not None
        if status_filter == "has_generated" and not has_versions:
            continue
        if status_filter == "has_selected" and not has_selected:
            continue
        if status_filter == "no_logo" and has_versions:
            continue

        # 构建版本汇总（不返回完整 meta，只返回前端需要的摘要）
        version_summaries = []
        for v in versions:
            variant = v["variant"]
            status = v["status"]
            files = v.get("files", {})

            # 构建安全资源 URL（rel_path 形式，前端拼 /outputs/）
            logo_url = None
            splash_url = None
            if "logo" in files:
                logo_url = f"{pid}/logo/v{variant}/logo.png"
            if "splash" in files:
                splash_url = f"{pid}/logo/v{variant}/splash.png"

            version_summaries.append({
                "variant": variant,
                "status": status,
                "logo_url": logo_url,
                "splash_url": splash_url,
                "created_at": v.get("meta", {}).get("created_at"),
            })

        projects.append({
            "id": pid,
            "created": proj.get("created"),
            "name": proj.get("name", ""),
            "description": proj.get("description", ""),
            "logo_requirement": logo_meta.get("requirement", ""),
            "theme": logo_meta.get("theme", ""),
            "mode": logo_meta.get("mode", ""),
            "selected_variant": selected_variant,
            "versions": version_summaries,
            "has_logo": has_versions,
        })

    return jsonify({"projects": projects})


@app.route("/api/logo/project/<pid>")
def api_logo_project(pid):
    """获取单个项目的 Logo 完整信息。

    返回：项目基础信息、Logo 元数据、所有版本详情（含生成参数/prompt/状态）。
    """
    from core.project_store import load_logo_meta, list_logo_versions, get_selected_logo_variant

    proj = _load_project(pid)
    if not proj:
        raise APIError("未找到项目", 404)

    logo_meta = load_logo_meta(pid)
    versions = list_logo_versions(pid)
    selected_variant = get_selected_logo_variant(pid)

    # Logo 阶段失败时不会产生版本目录，因此不能只靠 versions 判断是否可重试。
    # 从持久化任务中恢复该项目最近一次含 retryable 失败项的 job_id。
    retry_job_id = None
    with JOBS_LOCK:
        logo_jobs_for_project = sorted(
            (
                job for job in JOBS.values()
                if job.get("kind") == "logo"
                and any(it.get("project_id") == pid for it in (job.get("_logo_items") or []))
            ),
            key=lambda job: job.get("created_at") or 0,
            reverse=True,
        )
        for job in logo_jobs_for_project:
            result = job.get("_logo_result")
            original_items = list(job.get("_logo_items") or [])
            retry_items = logo_jobs.retry_failed_items(job.get("id", ""), result, original_items)
            if retry_items and any(it.get("project_id") == pid for it in retry_items):
                retry_job_id = job.get("id")
                break

    # 为每个版本构建完整信息（含生成参数、prompt、资源 URL）
    version_details = []
    for v in versions:
        variant = v["variant"]
        meta = v.get("meta", {})
        files = v.get("files", {})

        # 构建安全资源 URL
        logo_url = f"{pid}/logo/v{variant}/logo.png" if "logo" in files else None
        splash_url = f"{pid}/logo/v{variant}/splash.png" if "splash" in files else None

        version_details.append({
            "variant": variant,
            "status": v["status"],
            "logo_url": logo_url,
            "splash_url": splash_url,
            "created_at": meta.get("created_at"),
            "job_id": meta.get("job_id"),
            "app_name": meta.get("app_name", ""),
            "theme": meta.get("theme", ""),
            "mode": meta.get("mode", ""),
            "logo_status": meta.get("logo_status"),
            "splash_status": meta.get("splash_status"),
            "logo_prompt": meta.get("logo_prompt", ""),
            "splash_prompt_variant": meta.get("splash_prompt_variant", ""),
            "source_variant": meta.get("source_variant"),
            "edit_instruction": meta.get("edit_instruction", ""),
            "error": v.get("version_record", {}).get("error"),
        })

    return jsonify({
        "ok": True,
        "project": {
            "id": pid,
            "name": proj.get("name", ""),
            "description": proj.get("description", ""),
        },
        "logo": {
            "requirement": logo_meta.get("requirement", ""),
            "theme": logo_meta.get("theme", ""),
            "mode": logo_meta.get("mode", ""),
            "include_name": logo_meta.get("include_name"),
            "include_product_description": logo_meta.get("include_product_description"),
            "selected_variant": selected_variant,
            "retry_job_id": retry_job_id,
            "versions": version_details,
        },
    })


@app.route("/api/project/<pid>/slogans", methods=["POST"])
def api_project_slogans(pid):
    """据 App 描述 + 项目截图，一键生成英文标题并回填各页 title（落盘）。

    复用飞书导入同款链路 core.feishu_import.slogan.generate（多模态，N=截图张数、
    顺序对应；3 词 / 16 字符 / 首动词去重 / neutral 调性等规则全在 slogan 模块内）。

    - 无 App 描述 → 400（先填描述，否则只凭截图生成泛化废话）。
    - 无任何截图 → 400（slogan 按截图逐张出稿，"有截图"是天然前提）。
    - LLM 不可用时 slogan.generate 回落空串、绝不抛，端点照常 200（前端填空即可）。
    """
    from core.feishu_import import slogan

    proj = _load_project(pid)
    if not proj:
        raise APIError("未找到项目", 404)

    # 直接查真实 App 描述（description/theme 软迁移后落到 product["description"]）；
    # 不用 has_real_description——它把 intro(=项目名) 也算描述，只有名字也会放行。
    product = _project_to_product(proj)
    description = (product.get("description") or "").strip()
    if not description:
        raise APIError("请先填写 App 描述，再生成标题", 400)

    # 收集有截图的页（按序），读 bytes 供多模态；无截图页不参与。
    pdir = _project_dir(pid)
    shot_pages = []  # [(page_dict, bytes), ...]，顺序即生成顺序
    for pg in proj.get("pages", []):
        fname = pg.get("file")
        if not fname:
            continue
        fpath = pdir / fname
        if fpath.exists():
            shot_pages.append((pg, fpath.read_bytes()))
    if not shot_pages:
        raise APIError("请先上传截图，再生成标题", 400)

    shots_bytes = [b for _, b in shot_pages]
    titles = slogan.generate(description, shots_bytes, len(shot_pages))

    # 按序回填到有截图页的 title（缺位补空串），落盘。
    out_pages = []
    for k, (pg, _) in enumerate(shot_pages):
        t = titles[k] if k < len(titles) else ""
        pg["title"] = t
        out_pages.append({"index": pg.get("index"), "title": t})
    _save_project(proj)
    return jsonify({"ok": True, "pages": out_pages})


def _delete_one_project(pid: str) -> None:
    """删除单个上传项目（原图 + 生成结果），并按需反删飞书导入台账。

    单项目删除端点与批量删除端点共用此内核，确保飞书台账反删这类关键行为不遗漏。
    若该项目由飞书导入（meta 记了 feishu 键），一并按稳定键从导入去重台账移除对应
    记录，让飞书表里那一行日后可被重新导入（多条同键时用 record_id 收窄，见
    core.feishu_import.ledger.remove_for_project）。
    """
    import shutil
    pdir = _project_dir(pid)
    # 删目录前先读 meta 拿飞书键（删完就读不到了）。
    meta = _load_project(pid)
    if pdir.exists():
        shutil.rmtree(pdir, ignore_errors=True)
    odir = config.OUTPUT_DIR / pid
    if odir.exists():
        shutil.rmtree(odir, ignore_errors=True)
    if meta and isinstance(meta.get("feishu"), dict):
        from core.feishu_import.ledger import remove_for_project
        remove_for_project(meta["feishu"])


@app.route("/api/project/<pid>/delete", methods=["POST"])
def api_project_delete(pid):
    """删除整个上传项目（原图 + 生成结果）。见 _delete_one_project。"""
    _delete_one_project(pid)
    return jsonify({"ok": True})


@app.route("/api/projects/batch_delete", methods=["POST"])
def api_projects_batch_delete():
    """批量删除多个上传项目。

    接收 {project_ids: [...]}，逐个复用 _delete_one_project 删除；单个失败不中断
    其余，返回 {ok, deleted, failed}，failed 为 [{id, error}, ...] 供前端提示。
    """
    data = request.get_json(silent=True) or {}
    project_ids = data.get("project_ids") or []
    if not project_ids:
        return jsonify({"error": "未选择任何项目"}), 400

    deleted, failed = [], []
    for pid in project_ids:
        try:
            _delete_one_project(pid)
            deleted.append(pid)
        except Exception as e:  # 单个失败不影响其余项目
            logger.exception("批量删除项目失败: %s", pid)
            failed.append({"id": pid, "error": str(e)})
    return jsonify({"ok": True, "deleted": deleted, "failed": failed})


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
    """把某产品的生成图打包成 ZIP 下载。

    过滤粒度：product_id > batch_stamp（某一次生成）> variant（该批次内某一套方案）。
    传了 variant 时只打包「同 batch + 同 variant」的那一套（batch 里可能有多套方案）。
    """
    product_id = request.args.get("product_id", "")
    batch_stamp = request.args.get("batch_stamp", "")
    engine = request.args.get("engine", "standard")
    if engine not in {"standard", "collage"}:
        raise APIError("生成引擎无效", 400)
    variant_raw = request.args.get("variant", "")
    variant = None
    if variant_raw:
        try:
            variant = int(variant_raw)
        except ValueError:
            raise APIError("方案号无效", 400)
    items = [
        it for it in _list_outputs(product_id or None)
        if it.get("engine", "standard") == engine
    ]
    if not items:
        raise APIError("没有可下载的图片", 404)

    # 如果指定了批次号，过滤该批次的图片
    if batch_stamp:
        items = [it for it in items if it.get("batch") == batch_stamp]
    # 进一步按方案号收窄到「一套」（需与 batch_stamp 配合，否则各批 variant 会混）
    if variant is not None:
        items = [it for it in items if it.get("variant") == variant]

    if not items:
        raise APIError("该批次下没有可下载的图片", 404)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for it in items:
            full = _safe_output_path(it["rel_path"])
            if full and full.exists():
                # 每一行（单套 variant）内重命名为 en{页序}.png（en1/en2/en3/en4）。
                page = it.get("position") or it.get("page_index")
                if not page:
                    arcname = it["filename"]  # 页序缺失退回原名
                elif variant is not None:
                    arcname = f"en{page}.png"  # 单套下载：平铺
                else:
                    # 整批含多套，各套放子目录避免 en 重名碰撞
                    arcname = f"v{it.get('variant')}/en{page}.png"
                zf.write(full, arcname=arcname)
    buf.seek(0)
    label = product_id or "all"
    if batch_stamp:
        label = f"{label}_{batch_stamp}"
        if variant is not None:
            label = f"{label}_v{variant}"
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
    parts = Path(rel_path).parts
    if len(parts) > 1 and parts[1] == "collage":
        if len(parts) != 5 or not re.fullmatch(r"v\d+", parts[3]):
            raise APIError("非法路径", 403)
        artifact = manifest_artifact_for_path(parts[0], rel_path)
        if artifact is None:
            raise APIError("文件不属于有效模板结果", 403)
        try:
            variant = int(parts[3][1:])
        except (ValueError, IndexError):
            raise APIError("非法路径", 403)
        if not delete_template_variant(parts[0], parts[2], variant):
            raise APIError("删除模板结果失败", 500)
        return jsonify({"ok": True, "rel_path": rel_path, "deleted_variant": True})
    try:
        full.unlink()
        # 联动清理该图的重合成图层 + meta，避免 _layers/ 无限增长。
        from core.layers_store import delete_layers
        delete_layers(rel_path)
        return jsonify({"ok": True, "rel_path": rel_path})
    except OSError as e:
        raise APIError(str(e), 500)


@app.route("/api/clear", methods=["POST"])
def api_clear():
    """清空指定产品（或全部）的生成图与失败记录；清空后不再从 logs 恢复旧失败。

    可选 batch_stamp 收窄到某一次生成；再配合 variant 收窄到该批次内的某一套方案。
    variant 必须与 batch_stamp 同时给出（否则各批同号方案会被误清）。
    """
    data = request.get_json(force=True)
    product_id = data.get("product_id") or None
    batch_stamp = data.get("batch_stamp") or None
    engine = data.get("engine") or "standard"
    if engine not in {"standard", "collage"}:
        raise APIError("生成引擎无效", 400)
    variant = None
    if data.get("variant") not in (None, ""):
        try:
            variant = int(data["variant"])
        except (TypeError, ValueError):
            raise APIError("方案号无效", 400)
        if not batch_stamp:
            raise APIError("按方案清空须同时指定批次", 400)

    removed = 0
    if product_id:
        removed = _clear_product_gallery(product_id, batch_stamp=batch_stamp,
                                         variant=variant, engine=engine)
    else:
        if config.OUTPUT_DIR.is_dir():
            for d in config.OUTPUT_DIR.iterdir():
                if d.is_dir() and not d.name.startswith("_"):
                    removed += _clear_product_gallery(
                        d.name, batch_stamp=batch_stamp, variant=variant,
                        engine=engine)

    return jsonify({"ok": True, "removed": removed})


@app.route("/api/logo/project/<pid>/download")
def api_logo_download(pid):
    """下载单项目的 Logo 素材包（ZIP），仅包含已确认版本的两张素材。

    查询参数：
    - variant: 指定版本号（可选，默认使用选中版本）

    ZIP 内固定命名：Logo/icon.png、Logo/splash.png
    未选中版本时返回 404。
    """
    from core.project_store import get_selected_logo_variant, _logo_version_dir

    variant_raw = request.args.get("variant")
    if variant_raw:
        try:
            variant = int(variant_raw)
        except ValueError:
            raise APIError("版本号无效", 400)
    else:
        variant = get_selected_logo_variant(pid)
        if variant is None:
            raise APIError("该项目未选中任何 Logo 版本", 404)

    # 校验版本目录与产物文件存在
    vdir = _logo_version_dir(pid, variant)
    logo_path = vdir / "logo.png"
    splash_path = vdir / "splash.png"

    if not logo_path.is_file():
        raise APIError("Logo 文件不存在", 404)
    if not splash_path.is_file():
        raise APIError("启动图文件不存在", 404)

    # 构建 ZIP
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(logo_path, arcname="Logo/icon.png")
        zf.write(splash_path, arcname="Logo/splash.png")

    buf.seek(0)
    proj = _load_project(pid)
    label = proj.get("name", pid) if proj else pid
    return send_file(
        buf,
        mimetype="application/zip",
        as_attachment=True,
        download_name=f"Logo_{label}_v{variant}.zip",
    )


@app.route("/outputs/<path:rel_path>")
def serve_output(rel_path):
    """提供生成结果图片访问（含 Logo 资源）。

    安全校验：
    - 商店图：outputs/<pid>/*.png
    - Logo 资源：outputs/<pid>/logo/v<N>/{logo.png,splash.png}

    只允许白名单 PNG 文件，防止目录穿越。
    """
    full = _safe_output_path(rel_path)
    if full is None:
        raise APIError("禁止访问", 403)

    # 路径必须命中三种显式白名单之一：标准平铺图、Logo、manifest 内模板图。
    parts = Path(rel_path).parts
    if len(parts) == 2:
        pass
    elif len(parts) >= 3 and parts[1] == "logo":
        # Logo 路径：<pid>/logo/v<N>/{logo,splash}.png
        if len(parts) != 4:
            raise APIError("非法路径", 403)  # 路径深度不对
        if not re.fullmatch(r"v\d+", parts[2]):
            raise APIError("非法路径", 403)  # 非 v<N> 格式
        if parts[3] not in ("logo.png", "splash.png"):
            raise APIError("非法路径", 403)  # 文件名不在白名单
    elif len(parts) >= 3 and parts[1] == "collage":
        if len(parts) != 5 or not re.fullmatch(r"v\d+", parts[3]):
            raise APIError("非法路径", 403)
        if manifest_artifact_for_path(parts[0], rel_path) is None:
            raise APIError("文件不属于有效模板结果", 403)
    else:
        raise APIError("非法路径", 403)

    if not full.exists() or full.suffix.lower() != ".png":
        raise APIError("文件不存在", 404)
    return send_from_directory(config.OUTPUT_DIR, rel_path)


# ---------- 选套接口（生成器 Tab：确认 / 撤销 / 查询选定） ----------
# 数据层见 core/project_store 的 load/save/clear_selection；本层只做参数校验、
# 越权/存在性校验，落盘真相源由 project_store 串行化保证。
@app.route("/api/selection/confirm", methods=["POST"])
def api_selection_confirm():
    """确认选定某 App 的一套（batch + variant）。

    接收 {product_id, batch, variant}，校验参数非空、且该 batch+variant 的图
    确实存在于 outputs/<product_id>/（用 _list_outputs 过滤），再 save_selection。
    submit_date 缺省 = 今天（由 save_selection 处理）。
    """
    data = request.get_json(force=True)
    product_id = (data.get("product_id") or "").strip()
    batch = (str(data.get("batch") or "")).strip()
    variant_raw = data.get("variant")
    engine = data.get("engine") or "standard"
    if engine not in {"standard", "collage"}:
        raise APIError("生成引擎无效", 400)
    if not product_id or not batch or variant_raw is None:
        raise APIError("参数不完整", 400)
    try:
        variant = int(variant_raw)
    except (TypeError, ValueError):
        raise APIError("variant 无效", 400)

    # 存在性校验：该套图必须真在 outputs 里，避免选中不存在的批次/方案。
    matched = [
        it for it in _list_outputs(product_id)
        if it.get("batch") == batch and it.get("variant") == variant
        and it.get("engine", "standard") == engine
    ]
    if not matched:
        raise APIError("该套图不存在，无法选定", 404)

    old_sel = load_selection(product_id)
    selection = save_selection(product_id, batch, variant, engine=engine)
    # 采用计数：仅当本次确认的 (batch+variant) 与旧选套不同才计数（幂等，反复点同一套
    # 不重复 +1）。计数 + 阈值报警全程吞异常，绝不阻断确认选套。
    try:
        changed = not (
            old_sel and str(old_sel.get("batch") or "") == batch
            and old_sel.get("variant") == variant
            and old_sel.get("engine", "standard") == engine
        )
        if changed:
            _record_adoption_and_alert(matched)
    except Exception as e:  # noqa: BLE001 — 计数/报警是旁路，不应影响确认
        logger.warning(f"模特采用计数/报警失败（已忽略）：{type(e).__name__}: {e}")
    return jsonify({"ok": True, "selection": selection})


def _record_adoption_and_alert(matched: list[dict]) -> None:
    """对选中那套里的库存模特去重 +1，并在某性别池可用比例跌破阈值时报飞书。

    - 从 matched 各页 recompose_meta 取 model_ref，仅保留属于库存池的路径 → 去重 → +1；
    - 计数后按性别池分别算「可用数/总数」，任一池 < 20% 且上次不在阈值下 → 报飞书一次，
      回升到 >= 20% 时重置状态（跨阈值只报一次，防刷屏）。
    """
    from core import model_usage
    from core.model_blacklist import blacklisted_refs
    from core.prompt_builder import _model_refs

    pool_by_gender = {g: set(_model_refs(g)) for g in ("female", "male")}
    all_pool = pool_by_gender["female"] | pool_by_gender["male"]
    used = {
        (it.get("recompose_meta") or {}).get("model_ref")
        for it in matched
    }
    stock_used = {p for p in used if p and p in all_pool}
    if stock_used:
        model_usage.record_adoption(list(stock_used))

    # 阈值报警：per-gender 可用比例 = (总数 - 不可用) / 总数，不可用 = 采用耗尽 ∪ 审核黑名单。
    threshold = 0.20
    unavailable = model_usage.exhausted_refs() | blacklisted_refs()
    alert_state = model_usage.load_alert_state()
    low_pools: list[str] = []
    for gender, pool in pool_by_gender.items():
        total = len(pool)
        if total == 0:
            continue
        avail = len(pool - unavailable)
        ratio = avail / total
        below = ratio < threshold
        was_below = alert_state.get(gender) == "below"
        if below and not was_below:
            low_pools.append(f"{gender}：可用 {avail}/{total}（{ratio:.0%}）")
        if below != was_below:
            model_usage.set_alert_state(gender, below)
    if low_pools:
        from core import feishu_notify

        feishu_notify.send(
            "⚠️ 模特池可用比例告警：以下性别池可用模特已低于 "
            f"{threshold:.0%}，请及时补充素材：\n" + "\n".join(low_pools)
        )


@app.route("/api/selection/clear", methods=["POST"])
def api_selection_clear():
    """撤销某 App 的选定（重新选择）。接收 {product_id}。"""
    data = request.get_json(force=True)
    product_id = (data.get("product_id") or "").strip()
    if not product_id:
        raise APIError("参数不完整", 400)
    clear_selection(product_id)
    return jsonify({"ok": True})


@app.route("/api/selection")
def api_selection_get():
    """查询某 App 当前选定（打开画廊判定是否进完成态）。

    query 参数 product_id；未选定返回 selection=null。
    selection 里的 review（plan 110 贯通）随 load_selection 整份带出，前端读它展示徽标。
    """
    product_id = (request.args.get("product_id") or "").strip()
    if not product_id:
        raise APIError("参数不完整", 400)
    return jsonify({"ok": True, "selection": load_selection(product_id)})


@app.route("/api/review/sync", methods=["POST"])
def api_review_sync():
    """手动触发飞书过审状态同步：读上包任务表、按包名写回本地 selection.review。

    成功返回 {ok, updated, matched, skipped, unknown_raw}。飞书凭证 / 网络异常时
    捕获并返回 502 + 明确错误信息（不 500）；sync_all 只在命中时写、异常在拉表阶段
    抛出，天然不动已有 review。
    """
    from core import review_sync

    try:
        stats = review_sync.sync_all()
    except Exception as e:
        logger.error(f"飞书过审同步失败: {e}", exc_info=True)
        raise APIError(f"飞书过审同步失败：{e}", 502)
    return jsonify({"ok": True, **stats})


_REVIEW_STATS_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _review_stats_date_param(raw: str | None, name: str) -> str | None:
    """校验可选查询参数 from / to，必须为 YYYY-MM-DD。"""
    if raw is None or raw == "":
        return None
    if not _REVIEW_STATS_DATE_RE.fullmatch(raw):
        raise APIError(f"{name} 必须是 YYYY-MM-DD 格式", 400)
    try:
        date.fromisoformat(raw)
    except ValueError as exc:
        raise APIError(f"{name} 日期无效", 400) from exc
    return raw


@app.route("/api/review_stats", methods=["GET"])
def api_review_stats():
    """只读过审率统计：扫本地选套聚合，不触发飞书同步。"""
    from core import review_stats

    date_from = _review_stats_date_param(request.args.get("from"), "from")
    date_to = _review_stats_date_param(request.args.get("to"), "to")
    if date_from and date_to and date_from > date_to:
        raise APIError("from 不能晚于 to", 400)

    samples, skipped = review_stats.collect_samples(date_from=date_from, date_to=date_to)
    agg = review_stats.aggregate(samples)
    return jsonify({
        "ok": True,
        **agg,
        "total": len(samples),
        "skipped": skipped,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    })


@app.route("/api/usage_stats", methods=["GET"])
def api_usage_stats():
    """同步用量缓存后按日期返回中转站调用和套图数量。"""
    from core import usage_stats

    date_from = _review_stats_date_param(request.args.get("from"), "from")
    date_to = _review_stats_date_param(request.args.get("to"), "to")
    if date_from and date_to and date_from > date_to:
        raise APIError("from 不能晚于 to", 400)

    usage_stats.sync()
    body = usage_stats.query(date_from=date_from, date_to=date_to)
    return jsonify({"ok": True, **body})


# ==================== 上包 Tab（提包团队）====================
# 只读已选定的包：按提审日期分组列出、按 App 名/全局检索、批量压缩下载。
# 数据真相源：project_store.list_selections（done:true 的选套）+ _list_outputs
# 定位命中 batch+variant 的那组图。下载时每张压到 <1M，outputs/ 原图不动。
def _selection_output_items(product_id: str, sel: dict) -> list[dict]:
    """取某 App 选中那套图，按标准页序或模板产物位置升序。"""
    batch = str(sel.get("batch") or "")
    engine = sel.get("engine", "standard")
    if engine not in {"standard", "collage"}:
        return []
    variant = sel.get("variant")
    try:
        variant = int(variant)
    except (TypeError, ValueError):
        return []
    matched = [
        it for it in _list_outputs(product_id)
        if it.get("batch") == batch and it.get("variant") == variant
        and it.get("engine", "standard") == engine
    ]
    matched.sort(key=lambda x: (x.get("position") or x.get("page_index") or 0))
    return matched


def _app_name_of(product_id: str) -> str:
    """取 App 名（项目 meta.name），缺省回落 product_id。"""
    proj = _load_project(product_id)
    if proj and proj.get("name"):
        return str(proj["name"])
    return product_id


def _app_package_of(product_id: str) -> str:
    """取 App 包名（项目 meta.package_name），缺省空串（存量兼容）。"""
    proj = _load_project(product_id)
    if proj and proj.get("package_name"):
        return str(proj["package_name"])
    return ""


def _uploader_logo_variant(product_id: str) -> int | None:
    """返回该 App「已确认且完整」的 Logo 版本号，否则 None。

    「可下载」的判定标准（与 /api/uploader/download 的 logo 分支一致）：
    - 项目已选中某个 Logo 版本（get_selected_logo_variant 非 None）；
    - 且该版本目录下 logo.png 与 splash.png 两张素材都存在。
    历史无 Logo 数据的项目、只生成未确认、或部分失败缺素材的版本，均平稳回落 None，
    绝不把未确认 / 不完整的 Logo 纳入上包检索或批量下载。
    """
    from core.project_store import get_selected_logo_variant, _logo_version_dir

    variant = get_selected_logo_variant(product_id)
    if variant is None:
        return None
    vdir = _logo_version_dir(product_id, variant)
    if (vdir / "logo.png").is_file() and (vdir / "splash.png").is_file():
        return variant
    return None


def _uploader_logo_date(product_id: str) -> str:
    """返回已选 Logo 的本地日期，供 Logo-only 项目上包分组使用。"""
    from core.project_store import load_logo_meta

    logo = load_logo_meta(product_id)
    variant = logo.get("selected_variant")
    record = (logo.get("versions") or {}).get(str(variant), {}) if variant else {}
    ts = record.get("selected_at") if isinstance(record, dict) else None
    if isinstance(ts, (int, float)):
        return datetime.fromtimestamp(ts).date().isoformat()
    proj = _load_project(product_id)
    created = proj.get("created") if proj else None
    if isinstance(created, (int, float)):
        return datetime.fromtimestamp(created).date().isoformat()
    return ""


def _uploader_asset_flags(product_id: str, store_confirmed: bool | None = None) -> dict:
    """汇总某 App 在上包页可下载的资产类型（商店图恒有，Logo 视确认情况）。

    返回 {store_confirmed, logo_confirmed, logo_variant, assets}，
    assets 是可下载资产类型列表（["store"] 或 ["store", "logo"]）。
    store_confirmed 与 logo_confirmed 独立计算，允许只确认 Logo 的项目出现在 Logo 资产筛选中。
    """
    logo_variant = _uploader_logo_variant(product_id)
    if store_confirmed is None:
        # 保持内部旧调用方兼容；列表/搜索接口会显式传入真实状态。
        store_confirmed = True
    assets = ["store"]
    if logo_variant is not None:
        assets.append("logo")
    return {
        "store_confirmed": store_confirmed,
        "logo_confirmed": logo_variant is not None,
        "logo_variant": logo_variant,
        "assets": assets,
    }


@app.route("/api/uploader/list")
def api_uploader_list():
    """列出所有已选定的包，按提审日期分组。

    返回 {ok, groups:[{date, apps:[{product_id, name, batch, variant, count, review}]}]}，
    date 组按 submit_date 倒序（list_selections 已倒序，此处保持稳定顺序）。
    review 来自 selection（plan 110/111），前端据此展示过审徽标。
    """
    grouped: dict[str, list[dict]] = {}
    order: list[str] = []
    entries: dict[str, dict] = {sel["product_id"]: sel for sel in list_selections()}
    # Logo 已选定但商店图尚未选定的项目也进入数据源；切到 Logo 筛选后可下载。
    for proj in _list_projects():
        pid = proj.get("id")
        if pid and pid not in entries and _uploader_logo_variant(pid) is not None:
            entries[pid] = {"product_id": pid, "submit_date": _uploader_logo_date(pid), "batch": None,
                            "variant": None, "review": None, "done": False}
    for sel in entries.values():
        pid = sel["product_id"]
        date = sel.get("submit_date") or ""
        count = len(_selection_output_items(pid, sel))
        entry = {
            "product_id": pid,
            "name": _app_name_of(pid),
            "package_name": _app_package_of(pid),
            "batch": sel.get("batch"),
            "variant": sel.get("variant"),
            "count": count,
            "review": sel.get("review"),
            **_uploader_asset_flags(pid, store_confirmed=bool(sel.get("done"))),
        }
        if date not in grouped:
            grouped[date] = []
            order.append(date)
        grouped[date].append(entry)
    groups = [{"date": d, "apps": grouped[d]} for d in order]
    return jsonify({"ok": True, "groups": groups})


@app.route("/api/uploader/search")
def api_uploader_search():
    """在已选定包里按 App 名模糊检索；命中项附上该套图的相对路径列表。

    query 参数 q（空则返回全部已选定包）。返回
    {ok, results:[{product_id, name, submit_date, paths:[...]}]}。
    """
    q = (request.args.get("q") or "").strip().lower()
    results = []
    entries: dict[str, dict] = {sel["product_id"]: sel for sel in list_selections()}
    for proj in _list_projects():
        pid = proj.get("id")
        if pid and pid not in entries and _uploader_logo_variant(pid) is not None:
            entries[pid] = {"product_id": pid, "submit_date": _uploader_logo_date(pid), "review": None}
    for sel in entries.values():
        pid = sel["product_id"]
        name = _app_name_of(pid)
        if q and q not in name.lower() and q not in pid.lower():
            continue
        items = _selection_output_items(pid, sel)
        results.append({
            "product_id": pid,
            "name": name,
            "package_name": _app_package_of(pid),
            "submit_date": sel.get("submit_date"),
            "paths": [it["rel_path"] for it in items],
            **_uploader_asset_flags(pid, store_confirmed=bool(sel.get("done"))),
        })
    return jsonify({"ok": True, "results": results})


@app.route("/api/uploader/download", methods=["POST"])
def api_uploader_download():
    """批量下载多个 App 的选中素材，返回 zip。

    接收 {product_ids:[...], assets: "store"|"logo"|"all"}（assets 省略时默认 "store"）：
    - store：每个 App 一个文件夹，套图压到 <1M 后按 page_index 升序命名 1.<ext>/2.<ext>/...
      （压缩过 = .jpg，原样 = .png）。**与历史行为完全一致**，商店图直接铺在 App 文件夹根。
    - logo：只收「已确认且完整」的 Logo（跳过未确认 / 部分失败缺素材的 App），
      每个 App 一个文件夹，内固定 Logo/icon.png + Logo/splash.png。
    - all：同时收商店图与 Logo，为避免 1.jpg 与 Logo 素材混在一起，商店图放
      <App名>/商店图/ 子目录、Logo 放 <App名>/Logo/ 子目录，目录分组清晰。

    outputs/ 原图不改动（商店图走内存压缩，Logo 直接读原文件写入 zip）。
    未确认 / 无匹配素材的 App 平稳跳过；一张都没写入则 404。
    """
    from core.image_export import compress_under
    from core.project_store import _logo_version_dir

    def _safe_folder(name: str) -> str:
        """清掉路径分隔符/控制字符但保留中文等可读字符，全空回落。"""
        cleaned = "".join(
            ch for ch in name
            if ch not in '/\\:*?"<>|' and ord(ch) >= 32
        ).strip().strip(".")
        return cleaned

    data = request.get_json(force=True)
    product_ids = data.get("product_ids") or []
    if not isinstance(product_ids, list) or not product_ids:
        raise APIError("product_ids 不能为空", 400)
    assets = (data.get("assets") or "store").strip().lower()
    if assets not in ("store", "logo", "all"):
        raise APIError("assets 取值须为 store / logo / all", 400)

    want_store = assets in ("store", "all")
    want_logo = assets in ("logo", "all")
    # all 模式为避免商店图与 Logo 素材混放，各自进子目录；单类型下载则直接铺在 App 根。
    store_prefix = "商店图/" if assets == "all" else ""

    buf = io.BytesIO()
    used_folders: dict[str, int] = {}
    wrote_any = False
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for pid in product_ids:
            pid = str(pid).strip()
            if not pid:
                continue
            sel = load_selection(pid)
            if want_store and (not sel or not sel.get("done")) and not want_logo:
                continue

            store_items = _selection_output_items(pid, sel) if want_store and sel else []
            logo_variant = _uploader_logo_variant(pid) if want_logo else None
            # 该 App 在本次下载模式下没有任何可写素材 → 跳过（不建空文件夹）。
            if not store_items and logo_variant is None:
                continue

            # 文件夹名 = App 名，清掉危险字符后兜底空名，重名加 _2/_3
            folder = _safe_folder(_app_name_of(pid)) or pid
            if folder in used_folders:
                used_folders[folder] += 1
                folder = f"{folder}_{used_folders[folder]}"
            else:
                used_folders[folder] = 1

            # 商店图：内存压缩到 <1M，不动 outputs/ 原图
            for seq, it in enumerate(store_items, start=1):
                full = _safe_output_path(it["rel_path"])
                if not full or not full.exists():
                    continue
                original = full.read_bytes()
                compressed = compress_under(original)
                # 压缩后为 JPEG 用 .jpg，原样返回（=PNG 原图）用 .png
                ext = ".png" if compressed == original else ".jpg"
                zf.writestr(f"{folder}/{store_prefix}{seq}{ext}", compressed)
                wrote_any = True

            # Logo：已确认且完整版本的两张素材，固定命名 Logo/icon.png、Logo/splash.png
            if logo_variant is not None:
                vdir = _logo_version_dir(pid, logo_variant)
                logo_path = vdir / "logo.png"
                splash_path = vdir / "splash.png"
                if logo_path.is_file() and splash_path.is_file():
                    zf.write(logo_path, arcname=f"{folder}/Logo/icon.png")
                    zf.write(splash_path, arcname=f"{folder}/Logo/splash.png")
                    wrote_any = True

    if not wrote_any:
        raise APIError("没有可下载的已选定素材", 404)

    buf.seek(0)
    return send_file(
        buf, mimetype="application/zip", as_attachment=True,
        download_name="uploader_selected.zip",
    )


if __name__ == "__main__":
    print(f"模型: {config.IMAGE_MODEL}")
    print("访问 http://0.0.0.0:5001 (局域网内可通过本机 IP 访问)")
    # debug=True 下 werkzeug reloader 会跑「监督进程 + 干活进程」两个进程：
    #   监督进程 WERKZEUG_RUN_MAIN 未设置(None)、干活进程为 "true"。
    # start_scheduler 在 app.run 之前调用，两个进程都会执行到，若不守卫则各起一个调度线程
    #   → 到点各跑一次 → 飞书播报 / 导入翻倍。故只在干活进程(=="true")起调度器。
    # 本文件写死 debug=True(reloader 必开)，用 =="true" 即可；将来若改 debug=False，
    #   需同步把此判断放开（那时 WERKZEUG_RUN_MAIN 恒为 None，单进程应直接起）。
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        # 定时任务的【唯一启动点】：新增定时任务时在本守卫块内加一行 start_xxx_scheduler()
        # 即可，切勿在别处调 start（否则 reloader 双进程会翻倍，详见 docs/定时任务规范.md）。
        # 启动恢复：把上次落盘的任务重灌进 JOBS，仍 running/queued 的改判 interrupted。
        # 必须在本守卫内（同调度器同款理由：避免 reloader 监督进程重复加载/覆盖）。
        # 中转站页面覆盖同样只在干活进程打补丁，监督进程打了也不对外服务。
        from core.ai_providers.relay_overrides import bootstrap
        bootstrap()
        _restore_jobs()
        # 起过审状态定时同步守护线程（默认开启，env REVIEW_SYNC_TIME 缺省 23:00）
        from core.review_scheduler import start_scheduler
        start_scheduler()
        # 用量统计每天同步一次（默认 23:10，env USAGE_STATS_TIME 可关）
        from core.usage_scheduler import start_scheduler as start_usage_scheduler
        start_usage_scheduler()
        # 飞书导入不再随进程启动：只走 Web 手动触发 / CLI（scripts/feishu_import.py）。
    app.run(host="0.0.0.0", port=5001, debug=True, threaded=True)
