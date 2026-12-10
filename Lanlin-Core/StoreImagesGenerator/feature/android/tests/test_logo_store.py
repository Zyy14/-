"""tests/test_logo_store.py：Logo 元数据与选择持久化单元测试。

覆盖 plan logo-04 验收：
- 向后兼容：历史无 logo 字段的项目读取返回空 {}，不报错。
- requirement / theme / mode 读写：在锁内更新，并发安全。
- 版本选择：必须校验 logo.png + splash.png 存在且可读，重选幂等。
- 启动图编辑参数：归一化坐标 + 范围校验，只保存参数不调模型。
- 版本状态：generated / partial / failed / selected / superseded，失败版本保留错误但不可选。
- 删除项目：复用既有 _delete_one_project 逻辑，Logo 目录一并清理。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image

import config
from core.project_store import (
    create_project,
    load_logo_meta,
    save_logo_meta,
    update_logo_requirement,
    set_logo_overrides,
    select_logo_variant,
    clear_logo_selection,
    get_selected_logo_variant,
    save_splash_edit,
    load_splash_edit,
    record_logo_version,
    list_logo_versions,
    _logo_version_dir,
    _load_project,
)


@pytest.fixture
def tmp_env(tmp_path, monkeypatch):
    """临时隔离上传与输出目录。"""
    uploads = tmp_path / "uploads"
    outputs = tmp_path / "outputs"
    uploads.mkdir()
    outputs.mkdir()
    monkeypatch.setattr(config, "UPLOADS_DIR", uploads)
    monkeypatch.setattr(config, "OUTPUT_DIR", outputs)
    return {"uploads": uploads, "outputs": outputs}


def _create_logo_version(pid: str, variant: int, has_splash: bool = True) -> Path:
    """辅助：创建假 Logo 版本目录 + 产物文件。"""
    vdir = _logo_version_dir(pid, variant)
    vdir.mkdir(parents=True, exist_ok=True)

    # 写假 PNG（1×1 透明图）
    logo_path = vdir / "logo.png"
    img = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    img.save(logo_path, "PNG")

    if has_splash:
        splash_path = vdir / "splash.png"
        img.save(splash_path, "PNG")

    # 写 meta.json（简化版）
    meta = {
        "job_id": f"job_{variant}",
        "project_id": pid,
        "variant": variant,
        "files": {
            "logo": str(logo_path),
            **({"splash": str(vdir / "splash.png")} if has_splash else {}),
        },
    }
    (vdir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return vdir


# ---- 向后兼容 ----

def test_load_logo_meta_no_field_returns_empty(tmp_env):
    """历史项目无 logo 字段时返回空 {}，不抛异常。"""
    proj = create_project("旧项目", [b"shot"], ["t"])
    pid = proj["id"]
    # meta 无 logo 键
    logo = load_logo_meta(pid)
    assert logo == {}


def test_load_logo_meta_missing_project_returns_empty(tmp_env):
    """项目不存在返回空 {}，不抛异常。"""
    assert load_logo_meta("ghost") == {}


def test_load_logo_meta_corrupt_project_returns_empty(tmp_env):
    """损坏 meta.json 返回空 {}，不抛异常。"""
    proj = create_project("损坏项目", [b"shot"], ["t"])
    pid = proj["id"]
    meta_path = config.UPLOADS_DIR / pid / "meta.json"
    meta_path.write_text("{not json", encoding="utf-8")
    assert load_logo_meta(pid) == {}


# ---- requirement / theme / mode 读写 ----

def test_update_logo_requirement(tmp_env):
    """更新 requirement，可往返读取。"""
    proj = create_project("项目A", [b"shot"], ["t"])
    pid = proj["id"]

    assert update_logo_requirement(pid, "我的产品要求文本")
    logo = load_logo_meta(pid)
    assert logo["requirement"] == "我的产品要求文本"
    assert "updated" in logo

    # 修改后更新
    assert update_logo_requirement(pid, "新要求")
    logo2 = load_logo_meta(pid)
    assert logo2["requirement"] == "新要求"
    assert logo2["updated"] >= logo["updated"]


def test_update_logo_requirement_strips_whitespace(tmp_env):
    """requirement 带空白时自动 strip。"""
    proj = create_project("项目B", [b"shot"], ["t"])
    pid = proj["id"]
    assert update_logo_requirement(pid, "  带空白  ")
    assert load_logo_meta(pid)["requirement"] == "带空白"


def test_update_logo_requirement_empty_clears(tmp_env):
    """传空串清除 requirement。"""
    proj = create_project("项目C", [b"shot"], ["t"])
    pid = proj["id"]
    update_logo_requirement(pid, "初始要求")
    assert update_logo_requirement(pid, "")
    assert load_logo_meta(pid)["requirement"] == ""


def test_update_logo_requirement_missing_project_returns_false(tmp_env):
    """项目不存在返回 False。"""
    assert not update_logo_requirement("nope", "要求")


def test_set_logo_overrides(tmp_env):
    """设置 theme/mode 覆盖，可往返读取。"""
    proj = create_project("项目D", [b"shot"], ["t"])
    pid = proj["id"]

    assert set_logo_overrides(pid, theme="tech", mode="gradient")
    logo = load_logo_meta(pid)
    assert logo["theme"] == "tech"
    assert logo["mode"] == "gradient"

    # 只改 mode
    assert set_logo_overrides(pid, mode="flat")
    logo2 = load_logo_meta(pid)
    assert logo2["theme"] == "tech"  # 保持
    assert logo2["mode"] == "flat"


def test_set_logo_overrides_empty_clears(tmp_env):
    """传空串清除覆盖。"""
    proj = create_project("项目E", [b"shot"], ["t"])
    pid = proj["id"]
    set_logo_overrides(pid, theme="tech")
    assert set_logo_overrides(pid, theme="")
    assert load_logo_meta(pid)["theme"] == ""


def test_set_logo_overrides_missing_project_returns_false(tmp_env):
    """项目不存在返回 False。"""
    assert not set_logo_overrides("ghost", theme="tech")


# ---- 版本选择 ----

def test_select_logo_variant_requires_both_files(tmp_env):
    """选择版本时必须 logo.png + splash.png 同时存在。"""
    proj = create_project("项目F", [b"shot"], ["t"])
    pid = proj["id"]

    # 只有 logo，无 splash
    _create_logo_version(pid, 1, has_splash=False)
    assert not select_logo_variant(pid, 1)

    # 两者都有
    _create_logo_version(pid, 2, has_splash=True)
    assert select_logo_variant(pid, 2)
    assert get_selected_logo_variant(pid) == 2


def test_select_logo_variant_validates_png_readable(tmp_env):
    """选择版本时校验 PNG 可被 Pillow 打开。"""
    proj = create_project("项目G", [b"shot"], ["t"])
    pid = proj["id"]

    vdir = _create_logo_version(pid, 1, has_splash=True)
    # 损坏 logo.png
    (vdir / "logo.png").write_bytes(b"not a png")
    assert not select_logo_variant(pid, 1)


def test_select_logo_variant_updates_status(tmp_env):
    """选中版本后状态改为 selected，旧选中改为 superseded。"""
    proj = create_project("项目H", [b"shot"], ["t"])
    pid = proj["id"]

    _create_logo_version(pid, 1, has_splash=True)
    _create_logo_version(pid, 2, has_splash=True)

    # 选 v1
    assert select_logo_variant(pid, 1)
    logo = load_logo_meta(pid)
    assert logo["selected_variant"] == 1
    assert logo["versions"]["1"]["status"] == "selected"

    # 改选 v2：v1 变 superseded
    assert select_logo_variant(pid, 2)
    logo2 = load_logo_meta(pid)
    assert logo2["selected_variant"] == 2
    assert logo2["versions"]["2"]["status"] == "selected"
    assert logo2["versions"]["1"]["status"] == "superseded"


def test_select_logo_variant_idempotent(tmp_env):
    """重选同版本幂等，状态不变。"""
    proj = create_project("项目I", [b"shot"], ["t"])
    pid = proj["id"]
    _create_logo_version(pid, 1, has_splash=True)

    assert select_logo_variant(pid, 1)
    logo1 = load_logo_meta(pid)
    assert select_logo_variant(pid, 1)
    logo2 = load_logo_meta(pid)
    assert logo2["selected_variant"] == 1
    assert logo2["versions"]["1"]["status"] == "selected"


def test_select_logo_variant_invalid_variant_returns_false(tmp_env):
    """variant < 1 返回 False。"""
    proj = create_project("项目J", [b"shot"], ["t"])
    pid = proj["id"]
    assert not select_logo_variant(pid, 0)
    assert not select_logo_variant(pid, -1)


def test_clear_logo_selection(tmp_env):
    """撤销选择后 selected_variant 为 None，版本状态回退 generated。"""
    proj = create_project("项目K", [b"shot"], ["t"])
    pid = proj["id"]
    _create_logo_version(pid, 1, has_splash=True)

    select_logo_variant(pid, 1)
    assert get_selected_logo_variant(pid) == 1

    assert clear_logo_selection(pid)
    assert get_selected_logo_variant(pid) is None
    logo = load_logo_meta(pid)
    assert logo["versions"]["1"]["status"] == "generated"


def test_clear_logo_selection_idempotent(tmp_env):
    """无选中时撤销幂等返回 True。"""
    proj = create_project("项目L", [b"shot"], ["t"])
    pid = proj["id"]
    assert clear_logo_selection(pid)
    assert get_selected_logo_variant(pid) is None


def test_get_selected_logo_variant_returns_none_when_not_selected(tmp_env):
    """未选中时返回 None。"""
    proj = create_project("项目M", [b"shot"], ["t"])
    pid = proj["id"]
    assert get_selected_logo_variant(pid) is None


# ---- 启动图编辑参数 ----

def test_save_splash_edit_validates_range(tmp_env):
    """启动图编辑参数范围校验：x/y ∈ [0,1]，width_ratio > 0，corner_ratio ∈ [0,1]。"""
    proj = create_project("项目N", [b"shot"], ["t"])
    pid = proj["id"]
    _create_logo_version(pid, 1, has_splash=True)

    # 合法参数
    assert save_splash_edit(pid, 1, {
        "x": 0.5, "y": 0.5, "width_ratio": 1.0, "corner_ratio": 0.1, "shadow": True
    })

    # x 越界
    assert not save_splash_edit(pid, 1, {
        "x": 1.5, "y": 0.5, "width_ratio": 1.0, "corner_ratio": 0.1, "shadow": False
    })

    # width_ratio 非正
    assert not save_splash_edit(pid, 1, {
        "x": 0.5, "y": 0.5, "width_ratio": 0, "corner_ratio": 0.1, "shadow": False
    })

    # corner_ratio > 1
    assert not save_splash_edit(pid, 1, {
        "x": 0.5, "y": 0.5, "width_ratio": 1.0, "corner_ratio": 1.5, "shadow": False
    })


def test_save_splash_edit_roundtrip(tmp_env):
    """启动图编辑参数可往返读取。"""
    proj = create_project("项目O", [b"shot"], ["t"])
    pid = proj["id"]
    _create_logo_version(pid, 1, has_splash=True)

    params = {
        "x": 0.3, "y": 0.4, "width_ratio": 1.2, "corner_ratio": 0.15, "shadow": True
    }
    assert save_splash_edit(pid, 1, params)

    loaded = load_splash_edit(pid, 1)
    assert loaded["x"] == 0.3
    assert loaded["y"] == 0.4
    assert loaded["width_ratio"] == 1.2
    assert loaded["corner_ratio"] == 0.15
    assert loaded["shadow"] is True
    assert "updated" in loaded


def test_save_splash_edit_missing_version_returns_false(tmp_env):
    """版本目录不存在返回 False。"""
    proj = create_project("项目P", [b"shot"], ["t"])
    pid = proj["id"]
    assert not save_splash_edit(pid, 999, {
        "x": 0.5, "y": 0.5, "width_ratio": 1.0, "corner_ratio": 0, "shadow": False
    })


def test_load_splash_edit_missing_returns_none(tmp_env):
    """splash_edit.json 不存在返回 None。"""
    proj = create_project("项目Q", [b"shot"], ["t"])
    pid = proj["id"]
    _create_logo_version(pid, 1, has_splash=True)
    assert load_splash_edit(pid, 1) is None


def test_load_splash_edit_corrupt_returns_none(tmp_env):
    """损坏 splash_edit.json 返回 None。"""
    proj = create_project("项目R", [b"shot"], ["t"])
    pid = proj["id"]
    vdir = _create_logo_version(pid, 1, has_splash=True)
    (vdir / "splash_edit.json").write_text("{bad json", encoding="utf-8")
    assert load_splash_edit(pid, 1) is None


# ---- 版本状态 ----

def test_record_logo_version_status(tmp_env):
    """记录版本状态（generated / partial / failed / selected / superseded）。"""
    proj = create_project("项目S", [b"shot"], ["t"])
    pid = proj["id"]

    assert record_logo_version(pid, 1, "generated")
    logo = load_logo_meta(pid)
    assert logo["versions"]["1"]["status"] == "generated"

    assert record_logo_version(pid, 1, "failed", error={"code": "timeout", "message": "超时", "retryable": True})
    logo2 = load_logo_meta(pid)
    assert logo2["versions"]["1"]["status"] == "failed"
    assert logo2["versions"]["1"]["error"]["retryable"] is True


def test_record_logo_version_invalid_status_returns_false(tmp_env):
    """非法状态返回 False。"""
    proj = create_project("项目T", [b"shot"], ["t"])
    pid = proj["id"]
    assert not record_logo_version(pid, 1, "invalid_status")


def test_record_logo_version_clears_error_on_success(tmp_env):
    """成功时清除旧错误。"""
    proj = create_project("项目U", [b"shot"], ["t"])
    pid = proj["id"]

    record_logo_version(pid, 1, "failed", error={"code": "err", "message": "失败"})
    logo1 = load_logo_meta(pid)
    assert "error" in logo1["versions"]["1"]

    record_logo_version(pid, 1, "generated")
    logo2 = load_logo_meta(pid)
    assert "error" not in logo2["versions"]["1"]


def test_list_logo_versions(tmp_env):
    """列出项目的所有 Logo 版本，按 variant 升序。"""
    proj = create_project("项目V", [b"shot"], ["t"])
    pid = proj["id"]

    _create_logo_version(pid, 2, has_splash=True)
    _create_logo_version(pid, 1, has_splash=True)
    record_logo_version(pid, 1, "generated")
    record_logo_version(pid, 2, "partial")

    versions = list_logo_versions(pid)
    assert len(versions) == 2
    assert versions[0]["variant"] == 1
    assert versions[0]["status"] == "generated"
    assert versions[1]["variant"] == 2
    assert versions[1]["status"] == "partial"


def test_list_logo_versions_empty_when_no_logo_dir(tmp_env):
    """无 logo 目录返回空列表。"""
    proj = create_project("项目W", [b"shot"], ["t"])
    pid = proj["id"]
    assert list_logo_versions(pid) == []


# ---- 删除项目清理 Logo ----

def test_delete_project_removes_logo_dir(tmp_env):
    """删除项目时 outputs/<pid>/logo/ 一并清理。"""
    from app import _delete_one_project

    proj = create_project("项目X", [b"shot"], ["t"])
    pid = proj["id"]
    vdir = _create_logo_version(pid, 1, has_splash=True)

    assert vdir.exists()
    _delete_one_project(pid)
    assert not vdir.exists()
    assert not (config.OUTPUT_DIR / pid).exists()


# ---- 并发安全（锁机制） ----

def test_concurrent_logo_meta_updates(tmp_env):
    """并发更新 Logo 元数据不丢失（按 pid 加锁串行化）。"""
    import threading

    proj = create_project("项目Y", [b"shot"], ["t"])
    pid = proj["id"]

    def update_req(text):
        update_logo_requirement(pid, text)

    threads = [threading.Thread(target=update_req, args=(f"要求{i}",)) for i in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # 最后一个写入胜出（不报错不丢数据）
    logo = load_logo_meta(pid)
    assert "requirement" in logo
    assert logo["requirement"].startswith("要求")
