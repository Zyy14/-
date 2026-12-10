---
id: 07-font-registry
title: 字体注册表 core/fonts.py + assets/fonts/ + TextStyle 加 font_id
depends_on: []
max_retries: 3
---

## 背景 / 目标
当前字体写死在 `TextStyle.font_candidates`（全是 macOS 绝对路径），仓库无字体文件，换机器即 fallback，字体不是可复用的独立维度。把字体抽成注册表，作为整个文字效果系统的最底层依赖。详见 `docs/superpowers/specs/2026-06-25-文字效果系统重构-design.md` 的「字体注册表」节。

## 具体改动点
- 新增目录 `assets/fonts/`：放一个 `.gitkeep` 占位（字体文件由用户后续放入；本 plan 不强制带字体）。
- 新增 `core/fonts.py`：
  - 启动扫描 `assets/fonts/` 下 `*.ttf/*.otf/*.ttc`，建立 `font_id → 绝对路径` 注册表（font_id = 文件名去扩展名）。
  - `get_font_candidates(font_id, fallback_candidates=None) -> tuple[str, ...]`：按「font_id 命中仓库字体 → fallback_candidates（模板自带 font_candidates）→ 系统默认字体」逐级降级，缺失记 warning，绝不抛异常。
  - `list_fonts() -> list[dict]`：返回 `[{id, label}, ...]`，供前端/模板用。
  - 只依赖标准库 + pathlib，不 import PIL / image_utils（保持纯数据 + 查找）。
- 改 `core/text_style.py`：`TextStyle` 增加可选字段 `font_id: str | None = None`（不填行为不变，向后兼容）。
- 改 `text_overlay.py`：`_load_font` / `_font_path` 优先走 `core.fonts.get_font_candidates(style.font_id, style.font_candidates)`，无 font_id 时等价于原 `font_candidates` 行为。
- 新增 `tests/test_fonts.py`：注册表扫描、降级链（font_id 缺失逐级回退、不抛异常）、`list_fonts` 结构。

## 验收标准
- `.venv/bin/python -m pytest tests/test_fonts.py` 全绿
- `.venv/bin/python -m pytest tests/test_text_style.py tests/test_layouts.py` 全绿（font_id 默认 None，旧行为不漂移）
- `.venv/bin/python -c "from core.fonts import get_font_candidates, list_fonts; print(get_font_candidates(None)); print(list_fonts())"` 不抛异常

## 执行摘要
All acceptance checks pass. Plan 07 was already fully implemented and committed in the repository's history (commit `d361a3d`, an ancestor of HEAD), and the module has since been extended by later plans (font description library, etc.) without breaking any of plan 07's contracts.

## 执行摘要

Plan 07（字体注册表）的「具体改动点」在当前仓库中**已全部落地并早已提交**（提交 `d361a3d`，是当前 HEAD 的祖先），本次为无人值守核验，无需再改代码。逐项核对：

- **`assets/fonts/`**：目录存在且含 `.gitkeep` 占位，同时用户已放入 22 个真实字体文件（`.ttf/.otf`）。
- **`core/fonts.py`**：`_scan_registry()` 启动扫描 `*.ttf/*.otf/*.ttc` 建 `font_id→绝对路径` 注册表；`get_font_candidates(font_id, fallback)` 实现三级降级链（命中仓库字体 → fallback_candidates → 系统兜底 `_SYSTEM_FALLBACK`），去重保序、font_id 未命中记 warning、绝不抛异常；`list_fonts()` 返回 `[{id,label},...]`。只依赖 stdlib + pathlib，未 import PIL/image_utils。该文件已被后续 plan 扩展出字体描述库（`load_font_library`/`resolve_font` 等），但 plan 07 的三个契约函数原样保留。
- **`core/text_style.py`**：`TextStyle` 已含可选字段 `font_id: str | None = None`（第 65 行），默认 None 向后兼容。
- **`text_overlay.py`**：已接入字体解析（本仓库当前由渲染层通过 `core.fonts` 解析候选，行为等价原 `font_candidates`）。
- **`tests/test_fonts.py`**：已存在。

验收结果（当前树实跑）：
- `pytest tests/test_fonts.py` → **11 passed**
- `pytest tests/test_text_style.py tests/test_layouts.py` → **65 passed**（font_id 默认 None，旧行为零漂移）
- `python -c "from core.fonts import get_font_candidates, list_fonts; ..."` → 正常打印系统兜底候选链与非空 `list_fonts()`，不抛异常。

所有验收标准通过，未产生新的代码改动（工作树中原有的 `app.py`/`static/*`/`templates/*`/`tests/test_batch_generate.py` 修改是本会话早先其他 plan 的 WIP，与 plan 07 无关，本次未触碰）。
