"""上传项目的落盘真相源（与 Flask app 上下文解耦）。

Web 端（app.py）与本地脚本（如飞书导入）共用同一份建项目/读写项目逻辑，
保证两边落盘的目录结构与 meta.json 字段完全一致。

本模块只依赖 config（解析上传根目录）+ stdlib，不依赖 Flask 请求上下文，
可在无 app 环境直接调用 create_project。
"""
import json
import threading
import uuid
from pathlib import Path
from datetime import datetime, date

import config


# 批量导入/批量生成的每页默认 override：四类元素一律开启。
# 单一真相源——create_project / _create_project_from_plan 建页时写入 meta，
# _run_batch_job 生成时下发，二者引用同一份，避免两处各写一份导致默认值漂移。
# 语义（见 core/overrides.py）：stickers/headline 取 on/off；corner_model/
# screen_replace 取 auto/on/off，此处 "on" = 强制开启（非 auto 启发式）。
BATCH_DEFAULT_PAGE_OVERRIDE = {
    "stickers": "on",
    "corner_model": "on",
    "screen_replace": "on",
    "headline": "on",
}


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


def _suffix_of(item, default: str = ".png") -> str:
    """从 Path 后缀推断扩展名，bytes / 无后缀回落 default。"""
    if isinstance(item, Path):
        return item.suffix.lower() or default
    return default


def create_project(name, screenshots, titles, *, background=None, description=None,
                   package_name=None, grade=None) -> dict:
    """本地建一个上传项目（与 Web 端 _create_project_from_plan 结构一致）。

    参数
      name        项目名
      screenshots 截图序列，每个元素可为 bytes（直接写盘）或 Path（读后写）
      titles      每页标题文案序列，与 screenshots 按序对应；缺位留空串
      background  可选，项目全局背景，bytes 或 Path
      description 可选，App 描述原文；非空时写入 meta["description"]（与 Web 端
                  同名字段一致，是产品画像 / 背景派生的单一真相源）
      package_name 可选，App 包名（过审状态飞书同步的匹配键）；非空（strip 后）时
                  写入 meta["package_name"]，空 / None 时不写该键（存量兼容，读方回落空串）
      grade       可选，图片级别 id（"5"/"6"/"7"/"8"）；非空（strip 后）时写入
                  meta["grade"]，作为该项目批量生成的级别兜底（app 侧 eff_grade 回落链
                  见 app.py）。空 / None 时不写该键，下游 get_grade 回落默认 8 级
      grade        可选，图片级别 id（"5"/"6"/"7"/"8"）；非空（strip 后）时写入
                  meta["grade"]，作该项目批量生成的级别兜底；空 / None 时不写该键，
                  由生成期 get_grade 回落默认 8 级

    截图按顺序存为 src_1..src_N，每页 overrides 用 BATCH_DEFAULT_PAGE_OVERRIDE，
    meta 含 id/name/type/created/updated/pages；background 给定时存为
    bg_global<ext> 并写 background_global/background_source；description 非空时
    写入 meta["description"]。

    写完调 _save_project 并返回 meta。
    """
    pid = uuid.uuid4().hex[:10]
    proj_dir = _project_dir(pid)
    proj_dir.mkdir(parents=True, exist_ok=True)

    def _write(item, dest: Path):
        """把 bytes 直接写盘，或从 Path 读后写。"""
        if isinstance(item, (bytes, bytearray)):
            dest.write_bytes(bytes(item))
        else:
            dest.write_bytes(Path(item).read_bytes())

    pages = []
    for i, shot in enumerate(screenshots):
        idx = i + 1
        title = titles[i] if i < len(titles) else ""
        ext = _suffix_of(shot)
        filename = f"src_{idx}{ext}"
        _write(shot, proj_dir / filename)
        pages.append({
            "index": idx, "page": f"图{idx}", "title": title,
            "file": filename, "overrides": dict(BATCH_DEFAULT_PAGE_OVERRIDE),
        })

    now_ts = datetime.now().timestamp()
    meta: dict = {
        "id": pid,
        "name": name,
        "type": "App",
        "created": now_ts,
        "updated": now_ts,
        "pages": pages,
    }
    if description and str(description).strip():
        meta["description"] = str(description).strip()
    if package_name and str(package_name).strip():
        meta["package_name"] = str(package_name).strip()
    if grade and str(grade).strip():
        meta["grade"] = str(grade).strip()
    if background is not None:
        bg_ext = _suffix_of(background)
        bg_name = f"bg_global{bg_ext}"
        _write(background, proj_dir / bg_name)
        meta["background_global"] = bg_name
        meta["background_source"] = "upload"

    _save_project(meta)
    return meta


# ---------- 选套持久化（生成器 / 上包双 Tab 共享真相源） ----------
# UI 选定某 App 的一套五图后，把「选中哪套 + 提审日期 + 完成标记」落盘。
# 每 App 一份 outputs/<product_id>/selection.json，只存一条（选 1 套）。
# 仿 app.py 的 failures.json 按 App 加锁读-改-写模式：并发写同一 App 会相互
# 覆盖、损坏文件，故按 product_id 串行化 selection.json 写入。
_SELECTION_LOCKS: dict[str, threading.Lock] = {}
_SELECTION_LOCKS_GUARD = threading.Lock()


def _selection_lock(product_id: str) -> threading.Lock:
    """返回某 App 专用的选套写锁（懒创建，全局守卫保证唯一）。"""
    with _SELECTION_LOCKS_GUARD:
        lock = _SELECTION_LOCKS.get(product_id)
        if lock is None:
            lock = threading.Lock()
            _SELECTION_LOCKS[product_id] = lock
        return lock


def _selection_store_path(product_id: str) -> Path:
    return config.OUTPUT_DIR / product_id / "selection.json"


def load_selection(product_id: str) -> dict | None:
    """读该 App 的选套记录；文件不存在或解析失败返回 None（不抛异常）。"""
    path = _selection_store_path(product_id)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, OSError):
        return None


def save_selection(product_id: str, batch, variant, submit_date=None) -> dict:
    """在锁内写入选套记录，返回写入的 dict。

    submit_date 缺省 = 今天（date.isoformat()），供上包 Tab 按日期分组。
    batch + variant 唯一定位选中那套五图；done 固定 True 表示已确认选定。
    """
    if submit_date is None:
        submit_date = date.today().isoformat()
    record = {
        "batch": batch,
        "variant": variant,
        "submit_date": submit_date,
        "confirmed_at": datetime.now().isoformat(timespec="seconds"),
        "done": True,
    }
    with _selection_lock(product_id):
        path = _selection_store_path(product_id)
        # 重选不丢过审记录：并入已存在的 review（换 batch/variant 时保留过审历史）
        old = load_selection(product_id)
        if old and isinstance(old.get("review"), dict):
            record["review"] = old["review"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return record


def set_review(product_id: str, review: dict) -> dict | None:
    """把过审状态 review 并入现有选套记录并回写，返回更新后的完整 record。

    无 selection.json 时返回 None（没选定就没结果可挂，不建空壳）。
    供过审同步（plan 111）调用。
    """
    with _selection_lock(product_id):
        record = load_selection(product_id)
        if not record:
            return None
        record = dict(record)
        record["review"] = review
        path = _selection_store_path(product_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return record


def clear_selection(product_id: str) -> bool:
    """撤销选定（在锁内）；文件不存在也算成功返回 True。

    若记录含 review（过审历史），只清 batch/variant 等选定字段、保留 review 回写，
    文件继续存在；无 review 时维持原「unlink 整份删除」行为。
    """
    with _selection_lock(product_id):
        path = _selection_store_path(product_id)
        if not path.exists():
            return True
        record = load_selection(product_id)
        if record and isinstance(record.get("review"), dict):
            # 撤销只清选定层，保留过审记录
            try:
                path.write_text(
                    json.dumps(
                        {"review": record["review"]}, ensure_ascii=False, indent=2
                    ),
                    encoding="utf-8",
                )
                return True
            except OSError:
                return False
        try:
            path.unlink()
            return True
        except OSError:
            return False


def list_selections() -> list[dict]:
    """扫描 OUTPUT_DIR 下所有 App，收集 done:true 的选套记录。

    每条附上 product_id，按 submit_date 倒序返回，供上包 Tab 按日期分组。
    """
    out: list[dict] = []
    if not config.OUTPUT_DIR.exists():
        return out
    for d in config.OUTPUT_DIR.iterdir():
        if not d.is_dir():
            continue
        sel = load_selection(d.name)
        if sel and sel.get("done"):
            sel = dict(sel)
            sel["product_id"] = d.name
            out.append(sel)
    out.sort(key=lambda x: x.get("submit_date") or "", reverse=True)
    return out
