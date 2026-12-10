#!/usr/bin/env python3
"""Logo bridge：无飞书、JSON 文件协议，复用 logo_workflow 核心生成能力。

被主项目（StoreImagesGenerator）以子进程 + 文件协议安全调用，不复制工作流代码、
不读写任何飞书表、不依赖全局 _feishu。

用法：
    python logo_bridge.py --request <abs> --events <abs> --result <abs>

三个参数都是绝对路径：
- --request  输入请求 JSON（schema 见 REQUEST SCHEMA）
- --events   输出事件流 JSONL（每行一个事件，见 EVENT SCHEMA）
- --result   输出最终 manifest JSON（见 RESULT SCHEMA）

退出码：
- 0   job 完成（含部分 item 失败——单项失败不影响整体退出码）
- 2   request 非法 / 无法解析（已尽量写出结构化失败 result）
- 3   内部错误（已尽量写出结构化失败 result）

============================ REQUEST SCHEMA ============================
{
  "schema_version": "1.0",
  "job_id": "job_xxx",
  "work_dir": "/abs/受控目录",          # 可选；缺省用 request 文件所在目录
  "provider": "openai_official",        # 可选，默认 openai_official
  "size": "1024x1024",                  # 可选，默认 1024x1024
  "splash_provider": "openai_images_edits",  # 可选
  "items": [
    {
      "project_id": "proj_001",
      "variant": 1,                     # 正整数
      "app_name": "MyApp",
      "description": "任务管理 App",      # 可选
      "logo_requirement": "卡通猫吉祥物",  # 可选
      "theme": "cartoon",               # cartoon/beauty/fruit/word
      "mode": "direct",                 # direct/llm/img2img
      "splash": true                    # 可选，默认 true；是否同时出启动图
      "include_name": true,             # 可选，是否在 Logo 中带 App 名
      "include_product_description": true # 可选，是否加入产品描述
    }
  ]
}

============================ EVENT SCHEMA =============================
每行一个 JSON：
{
  "schema_version": "1.0",
  "ts": "2026-08-11T12:34:56.789012Z",  # UTC ISO8601
  "job_id": "job_xxx",
  "type": "job_started" | "item_started" | "stage"
         | "item_completed" | "job_completed" | "job_cancelled",
  ...type-specific fields...
}
失败事件的 error 字段：{"code": str, "message": str, "retryable": bool}

============================ RESULT SCHEMA ===========================
{
  "schema_version": "1.0",
  "job_id": "job_xxx",
  "generated_at": "...Z",
  "work_dir": "/abs/...",
  "status": "completed" | "invalid_request" | "internal_error",
  "error": {...},                       # 仅整体失败时
  "items": [
    {
      "project_id": "proj_001",
      "variant": 1,
      "app_name": "MyApp",
      "theme": "cartoon",
      "logo_status": "success" | "failed" | "skipped",
      "splash_status": "success" | "failed" | "skipped",
      "logo_path": "/abs/....png",       # 相对 work_dir 之外的越权路径一律不写
      "logo_prompt": "...",
      "splash_path": "/abs/....png",
      "splash_prompt_variant": "clean_gradient",
      "metadata": {...},                 # 可安全持久化的生成元数据
      "error": {...}                     # 仅有失败阶段时
    }
  ]
}
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

# 让 chatgpt-image 根目录可导入
_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def _load_logo_workflow():
    """按文件路径显式加载 logo_workflow.py。

    仓库里存在数据目录 `logo_workflow/`（含空 __init__.py），会在 `import logo_workflow`
    时抢占同名，导致拿到空包而非 `logo_workflow.py` 模块。既有代码只把 logo_workflow.py
    当子进程调用、从不 import，故一直没暴露。这里用 spec_from_file_location 精确加载 .py，
    绕开包遮蔽，且不改动那个数据目录。
    """
    import importlib.util

    # 缓存单例：同一进程内复用同一模块对象，测试对其 monkeypatch（如替换
    # ImageGenerator）才能被 process_item 看到。
    cached = sys.modules.get("_logo_workflow_impl")
    if cached is not None:
        return cached

    mod_path = _ROOT / "logo_workflow.py"
    spec = importlib.util.spec_from_file_location("_logo_workflow_impl", mod_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


SCHEMA_VERSION = "1.0"

# 退出码
EXIT_OK = 0
EXIT_INVALID_REQUEST = 2
EXIT_INTERNAL_ERROR = 3

_VALID_THEMES = ("cartoon", "beauty", "fruit", "word")
_VALID_MODES = ("direct", "llm", "img2img", "edit")


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


# ──────────────────────────────────────────────────────────────────────────
# 事件 / result 写出
# ──────────────────────────────────────────────────────────────────────────

class EventWriter:
    """向 events.jsonl 追加事件。每条一行、立即 flush，供上游增量读取。"""

    def __init__(self, events_path: Path, job_id: str) -> None:
        self._path = events_path
        self._job_id = job_id
        # 打开即清空（不追加历史），保证一次 job 一份干净事件流
        self._fh = events_path.open("w", encoding="utf-8")

    def emit(self, event_type: str, **fields) -> None:
        record = {
            "schema_version": SCHEMA_VERSION,
            "ts": _utcnow(),
            "job_id": self._job_id,
            "type": event_type,
        }
        record.update(fields)
        self._fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._fh.flush()
        os.fsync(self._fh.fileno())

    def close(self) -> None:
        try:
            self._fh.close()
        except Exception:
            pass


def _write_result(result_path: Path, result: dict) -> None:
    """原子写出 result.json（先写临时文件再 rename）。"""
    tmp = result_path.with_suffix(result_path.suffix + ".tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, result_path)


def _err(code: str, message: str, retryable: bool) -> dict:
    return {"code": code, "message": message, "retryable": retryable}


# ──────────────────────────────────────────────────────────────────────────
# request 校验
# ──────────────────────────────────────────────────────────────────────────

def validate_request(req: object) -> str:
    """严格校验 request schema。返回错误信息字符串；合法返回 ""。"""
    if not isinstance(req, dict):
        return "request 必须是 JSON object"
    if req.get("schema_version") != SCHEMA_VERSION:
        return f"不支持的 schema_version：{req.get('schema_version')!r}（期望 {SCHEMA_VERSION!r}）"
    job_id = req.get("job_id")
    if not isinstance(job_id, str) or not job_id:
        return "job_id 必须是非空字符串"

    items = req.get("items")
    if not isinstance(items, list) or not items:
        return "items 必须是非空列表"

    seen: set[tuple[str, int]] = set()
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            return f"items[{i}] 必须是 object"
        for field in ("project_id", "variant", "app_name", "theme", "mode"):
            if field not in item:
                return f"items[{i}] 缺少必填字段 {field!r}"

        project_id = item["project_id"]
        if not isinstance(project_id, str) or not project_id:
            return f"items[{i}].project_id 必须是非空字符串"

        variant = item["variant"]
        if not isinstance(variant, int) or isinstance(variant, bool) or variant < 1:
            return f"items[{i}].variant 必须是 >=1 的整数"

        app_name = item["app_name"]
        if not isinstance(app_name, str) or not app_name:
            return f"items[{i}].app_name 必须是非空字符串"

        if item["theme"] not in _VALID_THEMES:
            return f"items[{i}].theme 不支持：{item['theme']!r}（可选 {_VALID_THEMES}）"
        if item["mode"] not in _VALID_MODES:
            return f"items[{i}].mode 不支持：{item['mode']!r}（可选 {_VALID_MODES}）"

        if item["mode"] == "edit":
            source = item.get("reference_logo_path")
            if not isinstance(source, str) or not source:
                return f"items[{i}].reference_logo_path 在 edit 模式下必须是非空字符串"
            if not Path(source).is_absolute() or not Path(source).is_file():
                return f"items[{i}].reference_logo_path 必须是存在的绝对文件路径"
            instruction = item.get("edit_instruction", "")
            if not isinstance(instruction, str) or len(instruction) > 2000:
                return f"items[{i}].edit_instruction 必须是 2000 字符以内的字符串"

        key = (project_id, int(variant))
        if key in seen:
            return f"items[{i}] 重复的 (project_id={project_id!r}, variant={variant})"
        seen.add(key)

    return ""


# ──────────────────────────────────────────────────────────────────────────
# 受控 work_dir / 路径映射
# ──────────────────────────────────────────────────────────────────────────

def resolve_work_dir(req: dict, request_path: Path) -> Path:
    """确定受控 work_dir：request.work_dir 优先，否则 request 文件所在目录。"""
    raw = req.get("work_dir")
    base = Path(raw).resolve() if raw else request_path.resolve().parent
    base.mkdir(parents=True, exist_ok=True)
    return base


def _item_slug(project_id: str, variant: int) -> str:
    """把 (project_id, variant) 映射成稳定、文件系统安全的子目录名。

    避免同名 App 的产物错配：目录名由 project_id + variant 决定，不用 app_name。
    只保留字母/数字/下划线/连字符，其余替换为下划线。
    """
    safe_pid = "".join(c if (c.isalnum() or c in "_-") else "_" for c in project_id)
    return f"{safe_pid}__v{variant}"


def _ensure_within(base: Path, target: Path) -> bool:
    """target 必须落在 base 之内（含 base 本身）。防目录穿越。"""
    base_r = base.resolve()
    target_r = target.resolve()
    return target_r == base_r or base_r in target_r.parents


# ──────────────────────────────────────────────────────────────────────────
# 主流程
# ──────────────────────────────────────────────────────────────────────────

def process_item(
    item: dict,
    item_dir: Path,
    work_dir: Path,
    provider: str,
    size: str,
    splash_provider: str | None,
    events: EventWriter,
) -> dict:
    """处理单个 item：出 Logo（→ 可选出启动图）。单项异常被捕获成结构化错误，不外抛。"""
    # 按文件路径加载 workflow 核心（绕开同名数据目录遮蔽），失败可归到 item error
    lw = _load_logo_workflow()

    project_id = item["project_id"]
    variant = int(item["variant"])
    app_name = item["app_name"]
    theme = item["theme"]
    mode = item["mode"]
    description = item.get("description", "") or ""
    logo_requirement = item.get("logo_requirement", "") or ""
    want_splash = item.get("splash", True)

    out: dict = {
        "project_id": project_id,
        "variant": variant,
        "app_name": app_name,
        "theme": theme,
        "mode": mode,
        "logo_status": "failed",
        "splash_status": "skipped",
        "metadata": {},
    }

    item_dir.mkdir(parents=True, exist_ok=True)

    # ── 阶段 1：Logo ────────────────────────────────────────────────────────
    events.emit("stage", project_id=project_id, variant=variant, stage="logo_generating")
    try:
        if mode == "edit":
            logo_result = lw.edit_logo_programmatic(
                project_id=project_id,
                variant=variant,
                app_name=app_name,
                theme=theme,
                work_dir=item_dir,
                reference_logo_path=item["reference_logo_path"],
                edit_instruction=item.get("edit_instruction", ""),
                provider="openai_images_edits",
                size=size,
            )
        else:
            logo_result = lw.generate_logo_programmatic(
                project_id=project_id,
                variant=variant,
                app_name=app_name,
                theme=theme,
                mode=mode,
                work_dir=item_dir,
                description=description,
                logo_requirement=logo_requirement,
                provider=provider,
                size=size,
                include_name=item.get("include_name", True),
                include_product_description=item.get("include_product_description", True),
            )
    except Exception as e:  # noqa: BLE001 — 单项失败不阻塞其它 item
        out["error"] = _err("logo_generation_failed", f"{type(e).__name__}: {e}", retryable=True)
        return out

    logo_path = Path(logo_result["path"])
    if not _ensure_within(work_dir, logo_path) or not logo_path.is_file():
        out["error"] = _err(
            "logo_generation_failed",
            f"Logo 文件未落在受控目录或不存在：{logo_path}",
            retryable=False,
        )
        return out

    out["logo_status"] = "success"
    out["logo_path"] = str(logo_path)
    out["logo_prompt"] = logo_result["prompt"]
    out["metadata"] = {
        "logo_id": logo_result["logo_id"],
        "base_prompt": logo_result.get("base_prompt", ""),
        "style_id": logo_result.get("style_id", ""),
        "style_name": logo_result.get("style_name", ""),
        "provider": provider,
        "size": size,
    }
    if mode == "edit":
        out["metadata"]["source_variant"] = item.get("source_variant")
        out["metadata"]["edit_instruction"] = logo_result.get("edit_instruction", "")

    # ── 阶段 2：启动图（可选）───────────────────────────────────────────────
    if not want_splash:
        return out

    events.emit("stage", project_id=project_id, variant=variant, stage="splash_generating")
    try:
        splash_path = lw.generate_splash_programmatic(
            logo_result=logo_result,
            theme=theme,
            work_dir=item_dir,
            provider=splash_provider,
        )
    except Exception as e:  # noqa: BLE001
        out["splash_status"] = "failed"
        out["error"] = _err("splash_generation_failed", f"{type(e).__name__}: {e}", retryable=True)
        return out

    if splash_path is None or not _ensure_within(work_dir, Path(splash_path)) or not Path(splash_path).is_file():
        out["splash_status"] = "failed"
        out["error"] = _err(
            "splash_generation_failed",
            "启动图未生成或未落在受控目录",
            retryable=True,
        )
        return out

    out["splash_status"] = "success"
    out["splash_path"] = str(splash_path)
    return out


def run(request_path: Path, events_path: Path, result_path: Path) -> int:
    """执行一次 job。返回进程退出码。"""
    # 读 + 解析 request
    try:
        raw = request_path.read_text(encoding="utf-8")
        req = json.loads(raw)
    except FileNotFoundError:
        _write_result(result_path, {
            "schema_version": SCHEMA_VERSION,
            "job_id": "",
            "generated_at": _utcnow(),
            "status": "invalid_request",
            "error": _err("schema_invalid", f"request 文件不存在：{request_path}", retryable=False),
            "items": [],
        })
        return EXIT_INVALID_REQUEST
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        _write_result(result_path, {
            "schema_version": SCHEMA_VERSION,
            "job_id": "",
            "generated_at": _utcnow(),
            "status": "invalid_request",
            "error": _err("schema_invalid", f"request 不是合法 JSON：{e}", retryable=False),
            "items": [],
        })
        return EXIT_INVALID_REQUEST

    # 校验 schema
    err_msg = validate_request(req)
    if err_msg:
        _write_result(result_path, {
            "schema_version": SCHEMA_VERSION,
            "job_id": req.get("job_id", "") if isinstance(req, dict) else "",
            "generated_at": _utcnow(),
            "status": "invalid_request",
            "error": _err("schema_invalid", err_msg, retryable=False),
            "items": [],
        })
        return EXIT_INVALID_REQUEST

    job_id = req["job_id"]
    provider = req.get("provider") or "openai_official"
    size = req.get("size") or "1024x1024"
    splash_provider = req.get("splash_provider")

    try:
        work_dir = resolve_work_dir(req, request_path)
    except Exception as e:  # noqa: BLE001
        _write_result(result_path, {
            "schema_version": SCHEMA_VERSION,
            "job_id": job_id,
            "generated_at": _utcnow(),
            "status": "internal_error",
            "error": _err("internal_error", f"无法准备 work_dir：{e}", retryable=False),
            "items": [],
        })
        return EXIT_INTERNAL_ERROR

    events = EventWriter(events_path, job_id)
    result_items: list[dict] = []
    try:
        events.emit("job_started", work_dir=str(work_dir), total=len(req["items"]))

        for item in req["items"]:
            project_id = item["project_id"]
            variant = int(item["variant"])
            events.emit("item_started", project_id=project_id, variant=variant)

            item_dir = work_dir / _item_slug(project_id, variant)
            # 不覆盖已有 job 产物：目录已存在且非空视为冲突，标记失败不重跑
            if item_dir.exists() and any(item_dir.iterdir()):
                out = {
                    "project_id": project_id,
                    "variant": variant,
                    "app_name": item.get("app_name", ""),
                    "theme": item.get("theme", ""),
                    "mode": item.get("mode", ""),
                    "logo_status": "skipped",
                    "splash_status": "skipped",
                    "metadata": {},
                    "error": _err(
                        "work_dir_conflict",
                        f"item 目录已存在且非空，拒绝覆盖：{item_dir}",
                        retryable=False,
                    ),
                }
            else:
                out = process_item(
                    item, item_dir, work_dir, provider, size, splash_provider, events,
                )

            result_items.append(out)
            events.emit(
                "item_completed",
                project_id=project_id,
                variant=variant,
                logo_status=out.get("logo_status"),
                splash_status=out.get("splash_status"),
                error=out.get("error"),
            )

        result = {
            "schema_version": SCHEMA_VERSION,
            "job_id": job_id,
            "generated_at": _utcnow(),
            "work_dir": str(work_dir),
            "status": "completed",
            "items": result_items,
        }
        _write_result(result_path, result)
        succeeded = sum(1 for it in result_items if it.get("logo_status") == "success")
        events.emit(
            "job_completed",
            total=len(result_items),
            succeeded=succeeded,
            failed=len(result_items) - succeeded,
        )
        return EXIT_OK

    except KeyboardInterrupt:
        # 受控终止：尽量写出已完成部分，标记 job_cancelled
        result = {
            "schema_version": SCHEMA_VERSION,
            "job_id": job_id,
            "generated_at": _utcnow(),
            "work_dir": str(work_dir),
            "status": "cancelled",
            "items": result_items,
        }
        _write_result(result_path, result)
        events.emit("job_cancelled", completed=len(result_items))
        return EXIT_OK
    except Exception as e:  # noqa: BLE001 — 兜底：写结构化内部错误
        tb = traceback.format_exc()
        result = {
            "schema_version": SCHEMA_VERSION,
            "job_id": job_id,
            "generated_at": _utcnow(),
            "work_dir": str(work_dir),
            "status": "internal_error",
            "error": _err("internal_error", f"{type(e).__name__}: {e}\n{tb}", retryable=False),
            "items": result_items,
        }
        _write_result(result_path, result)
        try:
            events.emit("job_completed", total=len(result_items), error=result["error"])
        except Exception:
            pass
        return EXIT_INTERNAL_ERROR
    finally:
        events.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Logo bridge：无飞书 JSON 文件协议生成入口")
    parser.add_argument("--request", required=True, help="输入请求 JSON 的绝对路径")
    parser.add_argument("--events", required=True, help="输出事件流 JSONL 的绝对路径")
    parser.add_argument("--result", required=True, help="输出最终 manifest JSON 的绝对路径")
    args = parser.parse_args(argv)
    return run(Path(args.request), Path(args.events), Path(args.result))


if __name__ == "__main__":
    sys.exit(main())
