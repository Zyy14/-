"""Logo 任务后端：子进程启动、事件消费、产物归档与取消重试。

主项目侧的 Logo 任务编排器，负责：
- 构建 bridge request，启动 chatgpt-image 侧子进程
- 增量读取 events.jsonl，实时更新任务状态（不阻塞 Flask 线程）
- 解析 result.json，校验并归档产物到 outputs/<pid>/logo/v<N>/
- 支持受控取消（发终止信号、等待收尾、标记 cancelled）
- 支持"仅重跑失败项"（仅当 retryable=True）

设计约束：
- 子进程在后台线程运行，Flask 请求线程只负责启动任务、不等待完成。
- 所有状态更新通过 app.py 的统一 JOBS 机制暴露，任务中心可实时轮询。
- 归档时严格校验路径、文件存在性与图片可读性，拒绝目录穿越。
- 取消任务不删除已归档资产，重试不覆盖已成功方案。
"""

from __future__ import annotations

import os
import json
import time
import signal
import subprocess
import threading
from pathlib import Path
from typing import Any

from PIL import Image

import config
from core import logo_runtime


_PROVENANCE_METADATA_KEYS = (
    "revision_id",
    "snapshot_hash",
    "compiler_seed",
    "selection_trace",
    "production_reference_asset_ids",
    "compiler_shadow",
    "provider",
    "model",
)


class LogoJobError(Exception):
    """Logo 任务执行错误（含 bridge 返回的失败）。"""


def _bridge_environment() -> dict[str, str]:
    """构造隔离的 bridge 环境，避免主项目配置覆盖工作流仓库的 `.env`。

    主项目在导入 config.py 时会把 IMAGE_MODEL 等变量加载进自身环境；这些变量
    会优先于 chatgpt-image/.env，导致 Logo provider（尤其 edits）拿到 Gemini
    模型。bridge 在工作流仓库 cwd 启动后，应让其自行读取完整 provider 配置。
    """
    env = os.environ.copy()
    for key in list(env):
        if key.startswith(("IMAGE_", "GCP_", "GOOGLE_APPLICATION_CREDENTIALS")):
            env.pop(key, None)
    return env


def build_request(
    job_id: str,
    items: list[dict[str, Any]],
    work_dir: str | Path | None = None,
) -> dict[str, Any]:
    """构建 bridge request JSON。

    items: 列表，每项需含 project_id、variant、app_name、description 等字段。
    work_dir: 可选，指定子进程的输出目录；None 时用 job_dir 下的 work 子目录。
    """
    if not items:
        raise LogoJobError("items 不能为空")

    if work_dir is None:
        work_dir = logo_runtime.job_dir(job_id) / "work"
    else:
        work_dir = Path(work_dir)

    request = {
        "schema_version": "1.0",
        "job_id": job_id,
        "work_dir": str(work_dir.resolve()),
        "items": items,
    }
    return request


def start_job(
    job_id: str,
    items: list[dict[str, Any]],
    work_dir: str | Path | None = None,
) -> subprocess.Popen:
    """启动 Logo bridge 子进程，返回 Popen 对象。

    在调用前，调用方应已：
    1. 调用 logo_runtime.validate_runtime() 校验部署
    2. 在 app.JOBS 注册任务、初始化状态

    本函数：
    - 构建 request.json、events.jsonl、result.json 三个路径
    - 启动子进程（非阻塞）
    - 返回 Popen 对象供调用方追踪

    调用方需在后台线程消费 events.jsonl、等待子进程结束、解析 result.json。
    """
    logo_runtime.validate_runtime()  # 防御性二次校验

    jdir = logo_runtime.job_dir(job_id)
    request_path = jdir / "request.json"
    events_path = jdir / "events.jsonl"
    result_path = jdir / "result.json"

    # 写 request
    req = build_request(job_id, items, work_dir)
    request_path.write_text(json.dumps(req, ensure_ascii=False, indent=2), encoding="utf-8")

    # 清空旧的 events/result（如果是重试）
    if events_path.exists():
        events_path.unlink()
    if result_path.exists():
        result_path.unlink()

    # 构建命令并启动子进程
    cmd = logo_runtime.build_bridge_command(job_id, request_path, events_path, result_path)

    # stdout/stderr 都落盘。bridge 的结构化状态走 events.jsonl，但底层 SDK 的重试、
    # HTTP 响应与 finish_reason 诊断会写 stdout；丢弃它会导致失败后无法追根因。
    stdout_log = jdir / "stdout.log"
    stderr_log = jdir / "stderr.log"
    stdout_f = open(stdout_log, "w", encoding="utf-8")
    stderr_f = open(stderr_log, "w", encoding="utf-8")

    try:
        proc = subprocess.Popen(
            cmd,
            stdout=stdout_f,
            stderr=stderr_f,
            # 必须在 chatgpt-image 仓库根目录启动：其 Settings 从 cwd/.env 加载
            # provider/model 配置，且相对凭证路径（如 Vertex JSON）也以此为基准。
            # request/events/result 均为绝对路径，不依赖 cwd。
            cwd=logo_runtime.workflow_root(),
            env=_bridge_environment(),
        )
    except Exception:
        stdout_f.close()
        stderr_f.close()
        raise

    # 把 stderr 句柄与 IO 路径挂到 proc 上，run_job 在 proc 结束后统一收尾（关闭句柄、
    # 读事件/result）。Popen 是普通对象，附加私有属性不影响其行为。
    proc._logo_stderr_f = stderr_f  # type: ignore[attr-defined]
    proc._logo_stdout_f = stdout_f  # type: ignore[attr-defined]
    proc._logo_paths = {  # type: ignore[attr-defined]
        "request": request_path,
        "events": events_path,
        "result": result_path,
        "stdout": stdout_log,
        "stderr": stderr_log,
    }
    return proc


def read_events(events_path: Path, offset: int = 0) -> tuple[list[dict], int]:
    """增量读取 events.jsonl，返回 (新事件列表, 新偏移)。

    offset: 上次读取的字节偏移；返回新偏移供下次调用。
    坏 JSON 行跳过不抛，返回的事件列表只含可解析的行。
    """
    if not events_path.exists():
        return [], offset

    events = []
    with open(events_path, "r", encoding="utf-8") as f:
        f.seek(offset)
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                evt = json.loads(line)
                events.append(evt)
            except json.JSONDecodeError:
                pass  # 坏行跳过
        new_offset = f.tell()
    return events, new_offset


def read_result(result_path: Path) -> dict | None:
    """读取 result.json；不存在或解析失败返回 None。"""
    if not result_path.exists():
        return None
    try:
        text = result_path.read_text(encoding="utf-8")
        return json.loads(text)
    except (OSError, json.JSONDecodeError):
        return None


def run_job(
    job_id: str,
    items: list[dict[str, Any]],
    *,
    work_dir: str | Path | None = None,
    on_event=None,
    should_cancel=None,
    timeout: float | None = None,
    poll_interval: float = 0.2,
    cancel_grace: float = 5.0,
) -> dict[str, Any]:
    """在当前线程内完整跑一个 Logo bridge 任务并收尾归档。

    典型用法：app.py 在后台线程调用本函数，Flask 请求线程绝不在这里等待。

    参数：
    - on_event(evt: dict)   —— 每读到一条 events.jsonl 事件回调一次，供上游把 bridge
                               事件映射到 JOBS 的 item 阶段（queued/logo_generating/
                               splash_generating/completed/failed）。回调异常被吞掉，
                               不影响子进程与收尾。
    - should_cancel()->bool —— 每个 poll 周期查询一次；返回 True 即向子进程发受控终止
                               信号（SIGINT），让 bridge 写出已完成部分并标记 cancelled。
    - timeout               —— 整体超时秒数；None 时取 logo_runtime.bridge_timeout_seconds()。
                               超时按取消处理（发信号 + 短等 + SIGKILL 兜底）。

    绝不解析子进程中文 stdout 判定状态：状态一律来自结构化 events.jsonl / result.json
    与退出码。

    返回 summary dict：
        {
          "status": "completed" | "partial" | "failed" | "cancelled" | "timeout",
          "returncode": int | None,
          "result": <result.json 解析结果或 None>,
          "archived": {pid: {variant: meta}},   # 已成功归档清单
          "timed_out": bool,
          "cancelled": bool,
          "stderr_log": <stderr.log 路径 str>,
        }
    """
    if timeout is None:
        timeout = logo_runtime.bridge_timeout_seconds()

    proc = start_job(job_id, items, work_dir)
    paths = getattr(proc, "_logo_paths", {})
    events_path: Path = paths.get("events")
    result_path: Path = paths.get("result")
    stdout_f = getattr(proc, "_logo_stdout_f", None)
    stderr_f = getattr(proc, "_logo_stderr_f", None)

    offset = 0
    start_ts = time.monotonic()
    timed_out = False
    cancelled = False

    try:
        while True:
            # 增量消费事件并回调（即便进程尚未结束，也把已写出的事件推给上游）。
            new_events, offset = read_events(events_path, offset)
            if on_event is not None:
                for evt in new_events:
                    try:
                        on_event(evt)
                    except Exception:  # noqa: BLE001 回调异常不影响子进程/收尾
                        pass

            if proc.poll() is not None:
                break  # 子进程已结束

            # 取消：上游请求 or 超时 → 发受控终止信号，等待 bridge 收尾。
            want_cancel = bool(should_cancel and should_cancel())
            if not want_cancel and (time.monotonic() - start_ts) >= timeout:
                want_cancel = True
                timed_out = True
            if want_cancel:
                cancelled = not timed_out
                cancel_job(proc, timeout=cancel_grace)
                break

            time.sleep(poll_interval)

        # 进程已结束（或已被终止）：等待彻底回收，避免僵尸/悬挂子进程。
        try:
            proc.wait(timeout=cancel_grace)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

        # 收尾再读一轮事件（终止后 bridge 可能补写 job_cancelled / 末尾 item）。
        new_events, offset = read_events(events_path, offset)
        if on_event is not None:
            for evt in new_events:
                try:
                    on_event(evt)
                except Exception:  # noqa: BLE001
                    pass
    finally:
        # 关闭日志句柄（无论正常/异常路径都要收），避免文件句柄泄漏。
        for stream_f in (stdout_f, stderr_f):
            if stream_f is None:
                continue
            try:
                stream_f.close()
            except Exception:  # noqa: BLE001
                pass

    returncode = proc.returncode
    result = read_result(result_path)

    # 归档：无论 bridge 返回什么，都在主项目侧兜底校验（路径在 work_dir 内、文件存在、
    # PNG 可读、尺寸合理），只归档 logo_status==success 的项。坏 JSON / 无 result 时
    # 跳过归档但不抛。
    archived: dict[str, dict] = {}
    if isinstance(result, dict):
        wd = result.get("work_dir")
        if isinstance(wd, str) and wd:
            try:
                archived = validate_and_archive(job_id, result, Path(wd))
            except LogoJobError:
                archived = {}

    # 定终态：cancelled / timeout 优先；否则按成功项数分 completed/partial/failed。
    if timed_out:
        status = "timeout"
    elif cancelled or (isinstance(result, dict) and result.get("status") == "cancelled"):
        status = "cancelled"
    else:
        result_items = (
            result.get("items") if isinstance(result, dict) else None
        ) or []
        total = len(result_items)
        completed = sum(
            1 for it in result_items
            if isinstance(it, dict)
            and it.get("logo_status") == "success"
            and it.get("splash_status") == "success"
        )
        logo_succeeded = sum(
            1 for it in result_items
            if isinstance(it, dict) and it.get("logo_status") == "success"
        )
        if total == 0 or logo_succeeded == 0:
            status = "failed"
        elif completed == total:
            status = "completed"
        else:
            status = "partial"

    return {
        "status": status,
        "returncode": returncode,
        "result": result,
        "archived": archived,
        "timed_out": timed_out,
        "cancelled": cancelled,
        "stderr_log": str(paths.get("stderr")) if paths.get("stderr") else None,
        "stdout_log": str(paths.get("stdout")) if paths.get("stdout") else None,
    }


def cancel_job(proc: subprocess.Popen, timeout: float = 5.0) -> None:
    """向子进程发受控终止信号，等待短暂收尾；超时后强制 SIGKILL。

    bridge 在 run() 里捕获 KeyboardInterrupt（SIGINT）后会尽量写出已完成部分并
    标记 job_cancelled，因此这里发 SIGINT 而非 SIGTERM，让子进程有机会优雅收尾、
    保留已成功资产。收尾超时才升级为 SIGKILL 兜底，避免留下运行中的子进程。

    调用方需在 JOBS 中标记任务为 cancelled。
    """
    if proc.poll() is not None:
        return  # 已结束

    try:
        proc.send_signal(signal.SIGINT)  # 触发 bridge 的 KeyboardInterrupt 收尾
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()  # SIGKILL 兜底
        proc.wait()


def _validate_png(path_str: str | None, work_dir: Path) -> Path | None:
    """校验单个 PNG 产物路径：必须在 work_dir 内、存在、可被 Pillow 打开且尺寸合理。

    通过返回 resolve 后的绝对路径；任一校验不过返回 None（不抛，供调用方跳过该项）。
    无论 bridge 返回什么路径，都在这里挡掉目录穿越。
    """
    if not path_str:
        return None
    try:
        src = Path(path_str).resolve()
    except (ValueError, OSError):
        return None

    # 防目录穿越：必须落在受控 work_dir 内。
    if src != work_dir and work_dir not in src.parents:
        return None

    if not src.is_file():
        return None

    try:
        with Image.open(src) as img:
            w, h = img.size
            if w <= 0 or h <= 0 or w > 10000 or h > 10000:
                return None
    except Exception:  # noqa: BLE001 — 损坏/非图片一律判不合格
        return None

    return src


def _atomic_copy(src: Path, dest: Path) -> bool:
    """原子复制 src → dest（先写临时文件再 os.replace）。失败返回 False。"""
    import shutil

    tmp = dest.with_name(dest.name + ".tmp")
    try:
        shutil.copy2(src, tmp)
        os.replace(tmp, dest)
        return True
    except OSError:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        return False


def validate_and_archive(
    job_id: str,
    result: dict,
    work_dir: Path,
) -> dict[str, dict]:
    """校验 result.items 内的产物路径，复制到 outputs/<pid>/logo/v<N>/，返回归档清单。

    返回格式：{project_id: {variant: archived_meta}}
    archived_meta 含 job_id、project_id、variant、files（logo/splash 绝对路径）、
    prompts、metadata 等。

    校验规则（与 bridge 返回什么无关，一律在主项目侧兜底）：
    - 只归档 logo_status == "success" 的 item（Logo 是必产物）
    - 路径必须在 work_dir 内（防目录穿越）
    - 文件必须存在、PNG 可被 Pillow 打开且尺寸合理（0 < 宽高 <= 10000）
    - splash 仅当 splash_status == "success" 且校验通过才归档，缺失不阻塞 Logo 归档

    失败项跳过、不阻塞其它项。
    """
    if not isinstance(result, dict):
        raise LogoJobError("result 不是合法字典")

    items = result.get("items", [])
    if not isinstance(items, list):
        return {}

    archived: dict[str, dict] = {}
    work_dir = work_dir.resolve()

    for item in items:
        if not isinstance(item, dict):
            continue

        # Logo 是必产物：logo_status 必须 success 才归档。
        if item.get("logo_status") != "success":
            continue

        pid = item.get("project_id")
        variant = item.get("variant")
        if not isinstance(pid, str) or not pid:
            continue
        if not isinstance(variant, int) or variant < 1:
            continue

        logo_src = _validate_png(item.get("logo_path"), work_dir)
        if logo_src is None:
            continue  # Logo 校验不过 → 整项不归档

        # 归档到 outputs/<pid>/logo/v<variant>/
        output_base = config.OUTPUT_DIR / pid / "logo" / f"v{variant}"
        output_base.mkdir(parents=True, exist_ok=True)

        logo_dest = output_base / "logo.png"
        if not _atomic_copy(logo_src, logo_dest):
            continue

        files = {"logo": str(logo_dest)}

        # 启动图可选：仅当状态 success 且校验通过才归档。
        splash_dest_str = None
        if item.get("splash_status") == "success":
            splash_src = _validate_png(item.get("splash_path"), work_dir)
            if splash_src is not None:
                splash_dest = output_base / "splash.png"
                if _atomic_copy(splash_src, splash_dest):
                    files["splash"] = str(splash_dest)
                    splash_dest_str = str(splash_dest)

        # 写 meta.json：来源 job、生成参数、prompt 与阶段产物。
        item_metadata = item.get("metadata", {})
        if not isinstance(item_metadata, dict):
            item_metadata = {}
        meta = {
            "job_id": job_id,
            "project_id": pid,
            "variant": variant,
            "app_name": item.get("app_name", ""),
            "theme": item.get("theme", ""),
            "mode": item.get("mode", ""),
            "created_at": time.time(),
            "files": files,
            "logo_status": item.get("logo_status"),
            "splash_status": item.get("splash_status"),
            "logo_prompt": item.get("logo_prompt", ""),
            "splash_prompt_variant": item.get("splash_prompt_variant", ""),
            "metadata": item_metadata,
            "source_variant": item_metadata.get("source_variant"),
            "edit_instruction": item_metadata.get("edit_instruction", ""),
        }
        # Keep compiler provenance searchable at the version level while retaining
        # the original metadata object for backwards compatibility.
        for key in _PROVENANCE_METADATA_KEYS:
            if key in item_metadata:
                meta[key] = item_metadata[key]
            elif key in item:
                meta[key] = item[key]
        meta_path = output_base / "meta.json"
        meta_path.write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        archived.setdefault(pid, {})[variant] = meta

        # 磁盘上保留 Logo 成功的部分产物，但只有两张图齐全才是完整 generated。
        from core.project_store import record_logo_version
        splash_ok = item.get("splash_status") == "success" and "splash" in files
        record_logo_version(
            pid,
            variant,
            "generated" if splash_ok else "partial",
            error=item.get("error") if not splash_ok else None,
        )

    return archived


def retry_failed_items(
    job_id: str,
    result: dict,
    original_items: list[dict],
) -> list[dict] | None:
    """根据 result 提取可重试的失败项，返回新的 items 列表。

    仅当失败项标记 retryable=True 时允许重试；已成功的项排除。
    返回 None 表示无可重试项。
    """
    if not isinstance(result, dict):
        return None

    items = result.get("items", [])
    if not isinstance(items, list):
        return None

    # Logo 或启动图未成功且 retryable=True，都重试该方案。
    # 两张产物完整成功的方案绝不重跑，避免覆盖已确认方案。
    failed_retryable: set[tuple[str, int]] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        if item.get("logo_status") == "success" and item.get("splash_status") == "success":
            continue  # 已成功，不重试
        error = item.get("error", {})
        if not (isinstance(error, dict) and error.get("retryable")):
            continue  # 不可重试的失败（如 schema/穿越/冲突）
        pid = item.get("project_id")
        variant = item.get("variant")
        if isinstance(pid, str) and isinstance(variant, int):
            failed_retryable.add((pid, variant))

    if not failed_retryable:
        return None

    # 从 original_items 中提取对应项，保留原始生成参数原样重跑。
    retry_items = []
    for item in original_items:
        key = (item.get("project_id"), item.get("variant"))
        if key in failed_retryable:
            retry_items.append(item)

    return retry_items if retry_items else None
