# GSC Verify Download Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Batch-download Google Search Console HTML verification files per BitBrowser window and rename them to `窗口名.html`.

**Architecture:** Self-contained `bitbrowser_window.py` for BitBrowser local API; main script `gsc_verify_download.py` drives Playwright over CDP, reads/writes `官网验证账号表.xlsx`, saves files to project root.

**Tech Stack:** Python 3, Playwright, openpyxl, urllib (BitBrowser API)

**Spec:** `docs/superpowers/specs/2026-09-03-gsc-verify-download-design.md`

## Global Constraints

- Do not import from `/Users/yangyuxin/Desktop/税务信息/`
- BitBrowser API: `http://127.0.0.1:54345`, list `page` from 0, `pageSize=50`
- Sequential: open → process → close → next
- Output files: project root `{窗口名}.html`
- Default: only process rows with empty 状态

---

### Task 1: bitbrowser_window.py

**Files:**
- Create: `bitbrowser_window.py`
- Test: smoke via `python bitbrowser_window.py --list` (needs BitBrowser running)

**Produces:**
- `get_profile_list() -> dict[str, str]`
- `ensure_window_port(window_name, ...) -> tuple[int, str]`
- `close_window(profile_id) -> bool`
- `set_logger(fn)`

- [ ] Copy/adapt reference BitBrowser helpers into project (no cross-folder import)
- [ ] Smoke: module imports cleanly

### Task 2: Excel + main orchestration

**Files:**
- Create: `gsc_verify_download.py`
- Create: `requirements.txt`

**Produces:**
- CLI: `--only WINDOW`, `--force`, `--limit N`
- Status values: `成功` / `已有` / `已验证` / `未登录` / `失败:...`

- [ ] Load rows from sheet 账号
- [ ] Sequential BitBrowser open/close
- [ ] Playwright GSC flow + download rename
- [ ] Write status back to Excel
- [ ] Logging to `logs/run.log`

### Task 3: Smoke verification

- [ ] `python -c "import bitbrowser_window; import gsc_verify_download"` (or run `--help`)
- [ ] Document run command for user
