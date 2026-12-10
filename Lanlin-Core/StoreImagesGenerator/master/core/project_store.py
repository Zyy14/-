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
                   package_name=None, grade=None, feishu=None,
                   generation_engine=None, collage_template_id=None) -> dict:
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
      feishu      可选，飞书导入来源键 dict {record_id, doc_token, package_name, name}；
                  非空时写入 meta["feishu"]，供删除项目时算稳定键反查并从导入去重
                  台账移除（见 core.feishu_import.ledger.remove_for_project）。仅保留其中
                  非空字段；全空 / None 时不写该键（非飞书导入的项目）
      generation_engine 可选，"collage" 表示该项目走模板生成（collage_adapter）而非
                  默认按级别生成；非空时写入 meta["generation_engine"]，空 / None 时
                  不写该键（存量兼容，读方回落标准生成）
      collage_template_id 可选，配合 generation_engine="collage" 使用，记录导入期
                  随机抽中的具体模板 id，供后续 Web 端排查；非空时写入
                  meta["collage_template_id"]，空 / None 时不写该键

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
    if generation_engine and str(generation_engine).strip():
        meta["generation_engine"] = str(generation_engine).strip()
    if collage_template_id and str(collage_template_id).strip():
        meta["collage_template_id"] = str(collage_template_id).strip()
    if isinstance(feishu, dict):
        # 只保留非空字段；有任一非空才写 meta["feishu"]。
        kept = {k: str(v).strip() for k, v in feishu.items()
                if v and str(v).strip()}
        if kept:
            meta["feishu"] = kept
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
        if not isinstance(data, dict):
            return None
        if data.get("batch") is not None and "engine" not in data:
            data["engine"] = "standard"
        return data
    except (json.JSONDecodeError, OSError):
        return None


def save_selection(product_id: str, batch, variant, submit_date=None,
                   engine: str = "standard") -> dict:
    """在锁内写入选套记录，返回写入的 dict。

    submit_date 缺省 = 今天（date.isoformat()），供上包 Tab 按日期分组。
    batch + variant 唯一定位选中那套五图；done 固定 True 表示已确认选定。
    """
    if submit_date is None:
        submit_date = date.today().isoformat()
    if engine not in {"standard", "collage"}:
        raise ValueError("engine 必须是 standard 或 collage")
    record = {
        "engine": engine,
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


def ensure_review(product_id: str, review: dict) -> dict:
    """写入过审结果。已有选套则并入；没有选套时只落一份 {"review": ...}，不虚构选套。"""
    with _selection_lock(product_id):
        record = load_selection(product_id)
        record = dict(record) if record else {}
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


def _scan_selections(*, done_only: bool) -> list[dict]:
    out: list[dict] = []
    if not config.OUTPUT_DIR.exists():
        return out
    for d in config.OUTPUT_DIR.iterdir():
        if not d.is_dir():
            continue
        sel = load_selection(d.name)
        if not sel:
            continue
        if done_only and not sel.get("done"):
            continue
        sel = dict(sel)
        sel["product_id"] = d.name
        out.append(sel)
    out.sort(key=lambda x: x.get("submit_date") or "", reverse=True)
    return out


def list_selections() -> list[dict]:
    """扫描 OUTPUT_DIR 下所有 App，收集 done:true 的选套记录。

    每条附上 product_id，按 submit_date 倒序返回，供上包 Tab 按日期分组。
    """
    return _scan_selections(done_only=True)


def list_selection_records() -> list[dict]:
    """全部选套文件，含只剩 review、当前未选套的记录。"""
    return _scan_selections(done_only=False)


# ---------- Logo 元数据与选择持久化（Logo 是项目第二种资产） ----------
# Logo 元数据挂在项目 meta.json 的 "logo" 字段，向后兼容历史无该字段的项目。
# Logo 产物归档到 outputs/<pid>/logo/v<N>/{logo.png, splash.png, meta.json}，
# 每个版本独立目录。选中方案记在项目 meta["logo"]["selected_variant"]。

# 项目级锁：复用五图 selection 的按 product_id 分锁机制（项目与产物在
# OUTPUT_DIR 按 pid 分区，一项目一锁足够保护并发读-改-写）。
_PROJECT_LOCKS: dict[str, threading.Lock] = {}
_PROJECT_LOCKS_GUARD = threading.Lock()


def _project_lock(pid: str) -> threading.Lock:
    """返回项目专用写锁（懒创建，全局守卫保证唯一）。"""
    with _PROJECT_LOCKS_GUARD:
        lock = _PROJECT_LOCKS.get(pid)
        if lock is None:
            lock = threading.Lock()
            _PROJECT_LOCKS[pid] = lock
        return lock


def load_logo_meta(pid: str) -> dict:
    """读项目的 Logo 元数据；历史无 logo 字段返回空 dict（向后兼容）。

    返回的 dict 可含：
    - requirement: 用户填写的产品要求文本
    - theme: 项目级 theme 覆盖（如未设则生成时用 bridge 默认）
    - mode: 项目级 mode 覆盖
    - selected_variant: 选中的版本号（int），None 表示未选
    - include_name/include_product_description: 是否将项目名/产品描述加入 Logo prompt
    - versions: {variant: summary_dict}，记录各版本状态（generated/partial/failed/selected/superseded）
    - updated: 最后更新时间戳

    不存在或损坏返回空 {}。
    """
    proj = _load_project(pid)
    if not proj or not isinstance(proj.get("logo"), dict):
        return {}
    return dict(proj["logo"])


def save_logo_meta(pid: str, logo_data: dict) -> bool:
    """在锁内更新项目 meta.json 的 logo 字段，返回成功与否。

    logo_data 会完整替换 meta["logo"]（调用方需先 load 再 merge）。
    项目不存在返回 False。
    """
    with _project_lock(pid):
        proj = _load_project(pid)
        if not proj:
            return False
        proj["logo"] = dict(logo_data)
        proj["updated"] = datetime.now().timestamp()
        try:
            _save_project(proj)
            return True
        except OSError:
            return False


def update_logo_requirement(pid: str, requirement: str) -> bool:
    """更新项目的 Logo 产品要求文本（在锁内读-改-写）。

    空串视为清除。项目不存在返回 False。
    """
    with _project_lock(pid):
        proj = _load_project(pid)
        if not proj:
            return False
        logo = proj.get("logo", {})
        if not isinstance(logo, dict):
            logo = {}
        logo["requirement"] = requirement.strip() if requirement else ""
        logo["updated"] = datetime.now().timestamp()
        proj["logo"] = logo
        proj["updated"] = datetime.now().timestamp()
        try:
            _save_project(proj)
            return True
        except OSError:
            return False


def set_logo_overrides(pid: str, theme: str | None = None, mode: str | None = None) -> bool:
    """设置项目级 Logo theme/mode 覆盖（在锁内读-改-写）。

    None 表示不改该字段；空串表示清除覆盖（生成时用 bridge 默认）。
    项目不存在返回 False。
    """
    with _project_lock(pid):
        proj = _load_project(pid)
        if not proj:
            return False
        logo = proj.get("logo", {})
        if not isinstance(logo, dict):
            logo = {}
        if theme is not None:
            logo["theme"] = theme.strip() if theme else ""
        if mode is not None:
            logo["mode"] = mode.strip() if mode else ""
        logo["updated"] = datetime.now().timestamp()
        proj["logo"] = logo
        proj["updated"] = datetime.now().timestamp()
        try:
            _save_project(proj)
            return True
        except OSError:
            return False


def set_logo_options(
    pid: str,
    *,
    theme: str | None = None,
    mode: str | None = None,
    requirement: str | None = None,
    include_name: bool | None = None,
    include_product_description: bool | None = None,
) -> bool:
    """更新项目级 Logo 选项；None 表示不修改，布尔值可显式保存 False。"""
    with _project_lock(pid):
        proj = _load_project(pid)
        if not proj:
            return False
        logo = proj.get("logo", {})
        if not isinstance(logo, dict):
            logo = {}
        if theme is not None:
            logo["theme"] = str(theme).strip()
        if mode is not None:
            logo["mode"] = str(mode).strip()
        if requirement is not None:
            logo["requirement"] = str(requirement).strip()
        if include_name is not None:
            logo["include_name"] = bool(include_name)
        if include_product_description is not None:
            logo["include_product_description"] = bool(include_product_description)
        logo["updated"] = datetime.now().timestamp()
        proj["logo"] = logo
        proj["updated"] = datetime.now().timestamp()
        try:
            _save_project(proj)
            return True
        except OSError:
            return False


def _logo_version_dir(pid: str, variant: int) -> Path:
    """返回 Logo 版本目录：outputs/<pid>/logo/v<N>/"""
    return config.OUTPUT_DIR / pid / "logo" / f"v{variant}"


def _validate_logo_version(pid: str, variant: int) -> bool:
    """校验版本是否存在且含完整产物（logo.png + splash.png 同时存在）。

    Logo 是必产物；splash 也要求存在（与生成时 splash 可选不同，选择时要求完整）。
    任一文件缺失或不可读返回 False。
    """
    vdir = _logo_version_dir(pid, variant)
    logo_path = vdir / "logo.png"
    splash_path = vdir / "splash.png"
    if not logo_path.is_file() or not splash_path.is_file():
        return False
    # 确保可被 Pillow 打开（防损坏文件）
    from PIL import Image
    try:
        with Image.open(logo_path):
            pass
        with Image.open(splash_path):
            pass
        return True
    except Exception:  # noqa: BLE001
        return False


def select_logo_variant(pid: str, variant: int) -> bool:
    """选中 Logo 版本（在锁内校验完整性 + 更新状态）。

    校验 logo.png + splash.png 同时存在且可读；通过后：
    - 更新 meta["logo"]["selected_variant"] = variant
    - 更新该版本状态为 "selected"，旧选中版本（若有）改为 "superseded"
    - 重选同版本幂等（状态不变）

    版本不存在或产物不完整返回 False。
    """
    if variant < 1:
        return False

    with _project_lock(pid):
        # 校验版本完整性
        if not _validate_logo_version(pid, variant):
            return False

        proj = _load_project(pid)
        if not proj:
            return False

        logo = proj.get("logo", {})
        if not isinstance(logo, dict):
            logo = {}

        old_selected = logo.get("selected_variant")
        versions = logo.get("versions", {})
        if not isinstance(versions, dict):
            versions = {}

        # 旧选中版本改 superseded（重选同版本时跳过）
        if old_selected is not None and old_selected != variant:
            old_key = str(old_selected)
            if old_key in versions and isinstance(versions[old_key], dict):
                versions[old_key]["status"] = "superseded"

        # 新选中版本标记 selected
        new_key = str(variant)
        if new_key not in versions or not isinstance(versions[new_key], dict):
            versions[new_key] = {}
        versions[new_key]["status"] = "selected"
        versions[new_key]["selected_at"] = datetime.now().timestamp()

        logo["selected_variant"] = variant
        logo["versions"] = versions
        logo["updated"] = datetime.now().timestamp()
        proj["logo"] = logo
        proj["updated"] = datetime.now().timestamp()

        try:
            _save_project(proj)
            return True
        except OSError:
            return False


def clear_logo_selection(pid: str) -> bool:
    """撤销 Logo 选择（在锁内），已选版本状态改回 generated。

    无选中时幂等返回 True。项目不存在返回 False。
    """
    with _project_lock(pid):
        proj = _load_project(pid)
        if not proj:
            return False

        logo = proj.get("logo", {})
        if not isinstance(logo, dict):
            return True  # 无 logo 元数据 = 无选中

        old_selected = logo.get("selected_variant")
        if old_selected is None:
            return True  # 幂等

        versions = logo.get("versions", {})
        if isinstance(versions, dict):
            old_key = str(old_selected)
            if old_key in versions and isinstance(versions[old_key], dict):
                # 状态回退：selected → generated（假设已归档版本默认是 generated）
                if versions[old_key].get("status") == "selected":
                    versions[old_key]["status"] = "generated"
            logo["versions"] = versions

        logo["selected_variant"] = None
        logo["updated"] = datetime.now().timestamp()
        proj["logo"] = logo
        proj["updated"] = datetime.now().timestamp()

        try:
            _save_project(proj)
            return True
        except OSError:
            return False


def get_selected_logo_variant(pid: str) -> int | None:
    """读当前选中的 Logo 版本号；未选或项目不存在返回 None。"""
    logo = load_logo_meta(pid)
    sel = logo.get("selected_variant")
    return sel if isinstance(sel, int) and sel >= 1 else None


def save_splash_edit(pid: str, variant: int, edit_params: dict) -> bool:
    """保存启动图编辑参数（在锁内，写入版本目录的 splash_edit.json）。

    edit_params 至少包含：x, y, width_ratio, corner_ratio, shadow（归一化坐标 + 范围校验）。
    版本目录不存在返回 False。
    """
    vdir = _logo_version_dir(pid, variant)
    if not vdir.exists():
        return False

    # 范围校验：归一化坐标 [0, 1]，ratio 正数
    try:
        x = float(edit_params.get("x", 0))
        y = float(edit_params.get("y", 0))
        width_ratio = float(edit_params.get("width_ratio", 1.0))
        corner_ratio = float(edit_params.get("corner_ratio", 0))
        shadow = bool(edit_params.get("shadow", False))

        if not (0 <= x <= 1 and 0 <= y <= 1):
            return False
        if width_ratio <= 0 or width_ratio > 2:  # 允许超出画布但不能无限大
            return False
        if corner_ratio < 0 or corner_ratio > 1:
            return False
    except (TypeError, ValueError):
        return False

    edit_data = {
        "x": x,
        "y": y,
        "width_ratio": width_ratio,
        "corner_ratio": corner_ratio,
        "shadow": shadow,
        "updated": datetime.now().timestamp(),
    }

    with _project_lock(pid):
        edit_path = vdir / "splash_edit.json"
        try:
            edit_path.write_text(
                json.dumps(edit_data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            return True
        except OSError:
            return False


def load_splash_edit(pid: str, variant: int) -> dict | None:
    """读启动图编辑参数；文件不存在或损坏返回 None。"""
    vdir = _logo_version_dir(pid, variant)
    edit_path = vdir / "splash_edit.json"
    if not edit_path.exists():
        return None
    try:
        data = json.loads(edit_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, OSError):
        return None


def record_logo_version(
    pid: str,
    variant: int,
    status: str,
    error: dict | None = None,
) -> bool:
    """记录 Logo 版本状态（在锁内，写入 meta["logo"]["versions"]）。

    status: generated | partial | failed | selected | superseded
    error: 失败时的错误元数据 {code, message, retryable}

    项目不存在返回 False。
    """
    valid_statuses = {"generated", "partial", "failed", "selected", "superseded"}
    if status not in valid_statuses:
        return False

    with _project_lock(pid):
        proj = _load_project(pid)
        if not proj:
            return False

        logo = proj.get("logo", {})
        if not isinstance(logo, dict):
            logo = {}

        versions = logo.get("versions", {})
        if not isinstance(versions, dict):
            versions = {}

        key = str(variant)
        if key not in versions or not isinstance(versions[key], dict):
            versions[key] = {}

        versions[key]["status"] = status
        versions[key]["updated"] = datetime.now().timestamp()
        if error and isinstance(error, dict):
            versions[key]["error"] = dict(error)
        elif "error" in versions[key]:
            # 成功时清除旧错误
            del versions[key]["error"]

        logo["versions"] = versions
        logo["updated"] = datetime.now().timestamp()
        proj["logo"] = logo
        proj["updated"] = datetime.now().timestamp()

        try:
            _save_project(proj)
            return True
        except OSError:
            return False


def list_logo_versions(pid: str) -> list[dict]:
    """列出项目的所有 Logo 版本（扫描 outputs/<pid>/logo/v*/ 目录）。

    返回列表，每项含 variant、status、files、meta（来自各版本 meta.json + versions 汇总）。
    按 variant 升序排列。
    """
    logo_dir = config.OUTPUT_DIR / pid / "logo"
    if not logo_dir.exists():
        return []

    logo_meta = load_logo_meta(pid)
    versions_meta = logo_meta.get("versions", {})
    if not isinstance(versions_meta, dict):
        versions_meta = {}

    out = []
    for vdir in sorted(logo_dir.iterdir()):
        if not vdir.is_dir() or not vdir.name.startswith("v"):
            continue
        try:
            variant = int(vdir.name[1:])
        except ValueError:
            continue

        meta_path = vdir / "meta.json"
        if not meta_path.exists():
            continue

        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue

        # 合并版本状态（meta.json 生成时写的 + versions 记录的状态）
        key = str(variant)
        version_record = versions_meta.get(key, {})
        if not isinstance(version_record, dict):
            version_record = {}

        status = version_record.get("status", "generated")  # 默认 generated

        out.append({
            "variant": variant,
            "status": status,
            "files": meta.get("files", {}),
            "meta": meta,
            "version_record": version_record,
        })

    out.sort(key=lambda x: x["variant"])
    return out
