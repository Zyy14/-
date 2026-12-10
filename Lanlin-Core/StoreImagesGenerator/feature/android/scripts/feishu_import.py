#!/usr/bin/env python3
"""飞书多维表格 → 本地上传项目导入流水线（编排层）。

把前四个 plan 的产物串成一条命令：
    读 bitable 行 → 去重过滤 → 逐行（错误隔离、并发 IMPORT_CONCURRENCY 路）读 docx
    抽名/描述、下载截图、生成 slogan → slogan 有空标题则整行跳过（不落盘、不记台账，
    下次重试）；全部达标才落盘建项目、记导入台账 → 全部导入完后把本次新建 pid 列表
    POST 给一直开着的本地服务进程的 /api/batch_generate（variants=3），由服务串行
    队列接手生成 → 控制台汇总。

为何走 HTTP 触发而非进程内直接生成：
    图片生成队列由服务进程独占（_run_batch_job 单线程串行，进度在服务内存 JOBS）。
    本 CLI 是独立短命进程，若自己调生成函数会与服务争资源、两边队列互不可见。故 CLI
    只负责落盘建项目，再用本地 HTTP 把 pid 列表交还服务进程，复用现成端点（服务端零改动）。

本脚本无飞书协议细节、无业务解析，只做：编排 + 导入去重台账 + 触发生成 + 控制台输出。
飞书侧只读。
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

# ── 路径自举：允许 `python scripts/feishu_import.py` 直接跑（把仓库根加进 sys.path）──
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import requests  # noqa: E402  （路径自举后再 import 业务依赖）

from core.feishu_import import client as feishu_client  # noqa: E402
from core.feishu_import import doc_parser, sheet_source, slogan  # noqa: E402
from core.feishu_import.client import FeishuError  # noqa: E402
from core.feishu_import.ledger import imported_keys, mark_imported, dedup_key  # noqa: E402
from core import project_store  # noqa: E402
from core import feishu_notify  # noqa: E402

logger = logging.getLogger("feishu_import")

# ── 模块顶部静态常量（写死，改代码即调，不做 CLI 参数）──────────────────────
# 本地服务地址：端口与 app.py 实际监听一致。app.py 末尾
#   app.run(host="0.0.0.0", port=5002, ...)   ← 从此处确认为 5002（非默认 5000）。
SERVICE_BASE_URL = "http://127.0.0.1:5002"
# 每项目生成几套，写死 3。
GENERATE_VARIANTS = 3
# 并发导入几行：每行独立走「读 docx → 下载截图 → 生成 slogan → 落盘」，用线程池
# 并发以压平 LLM / 网络 IO 等待。写死 3；台账并发写安全由 ledger / slogan 的模块锁保证。
IMPORT_CONCURRENCY = 3
# 触发生成接口超时（秒）：接口立即返回 batch_job_id，给足建连余量即可。
_TRIGGER_TIMEOUT = 15

# 数据源 wiki 入口：用户提供的飞书知识库链接，承载一张电子表格(sheet)「上架图-agent」。
# 解析链路：wiki node → resolve_wiki_node → sheet token → 读单元格。
# 表结构（plan 65）：A 列「APP 文档」=指向 wiki 文档的富文本链接；B 列「APP截图」=zip 附件。
SOURCE_WIKI_URL = "https://uag96dwdynp.feishu.cn/wiki/RBYPwo7OYiCfzKk7tZ1cAimYnac?from=from_copylink"

# 导入去重台账（record_id 集合）读/写在 core.feishu_import.ledger，删项目时 app.py
# 复用同一模块反删。本脚本只在导入成功时 mark_imported、跑前 load_imported 过滤。


# ── 数据源：从 wiki 入口读电子表格行 ─────────────────────────────────────────
def list_rows_from_sheet() -> list[dict]:
    """解析 wiki 入口 → 电子表格 → 逐数据行产出编排用 row。

    row = {record_id, docx_url(wiki 链接), zip_token, name_hint, package_name, grade,
    doc_token}。列位：A=文档 B=截图 C=包名 D=图片级别（几级图，"5"/"6"/"7"/"8"，
    空→默认 8）。sheet 无原生 record_id，用「sheet_token:行号」合成供追溯；去重 /
    删除的稳定键是 doc_token（回退包名 / 名字），见 ledger.dedup_key。
    """
    node_token = feishu_client.parse_wiki_url(SOURCE_WIKI_URL)
    if not node_token:
        raise FeishuError(f"无法从 wiki 链接解析 node_token: {SOURCE_WIKI_URL!r}")
    obj_type, sheet_token = feishu_client.resolve_wiki_node(node_token)
    if obj_type != "sheet":
        raise FeishuError(
            f"wiki 节点不是电子表格(实际 obj_type={obj_type!r})，本流程只支持 sheet 源。"
        )
    sheets = feishu_client.list_sheets(sheet_token)
    if not sheets:
        raise FeishuError(f"电子表格无任何工作表(sheet_token={sheet_token})")
    sheet_id = sheets[0]["sheet_id"]
    values = feishu_client.read_sheet_values(sheet_token, sheet_id)

    rows: list[dict] = []
    # 第 1 行是表头(APP 文档 | APP截图)，从第 2 行起为数据行。
    for idx, raw in enumerate(values[1:], start=2):
        if not isinstance(raw, list) or not raw:
            continue
        # 列位：A=文档 B=截图 C=包名 D=图片级别（几级图）。
        cell_doc = raw[0] if len(raw) > 0 else None
        cell_shot = raw[1] if len(raw) > 1 else None
        cell_pkg = raw[2] if len(raw) > 2 else None
        cell_grade = raw[3] if len(raw) > 3 else None
        docx_url = sheet_source.extract_cell_link(cell_doc)
        # 产品名取 A 列可见文本里的第一个英文单词（如「Pennye」省钱工具 → Pennye），
        # 而非整格文本；抽不到英文回落空串，后续再由 docx name 兜底。
        cell_text = sheet_source.cell_plain_text(cell_doc)
        name_hint = sheet_source.first_english_word(cell_text)
        attachments = sheet_source.extract_cell_attachments(cell_shot)
        zip_token = attachments[0]["file_token"] if attachments else ""
        # C 列包名、D 列图片级别；空 / 非法回落空串，下游按各自默认处理
        # （包名 → 读方回落空串；级别空 → 生成期回落默认 8 级）。
        package_name = sheet_source.extract_cell_package(cell_pkg)
        grade = sheet_source.extract_cell_grade(cell_grade)
        # 整行皆空（无文档链接也无附件）视为表尾空行，跳过。
        if not docx_url and not zip_token and not name_hint:
            continue
        # 文档 token：从 A 列 wiki/docx 链接解析出的稳定 id（每行必有、不随行漂移），
        # 作去重 / 删除的首选键。wiki 链接取 node_token、docx 直链取 document_id
        # （与 _process_row 的解析回退一致）；解析不到回落空串，dedup_key 再退到包名/名字。
        doc_token = (
            feishu_client.parse_wiki_url(docx_url)
            or feishu_client.parse_docx_url(docx_url)
        )
        rows.append({
            "record_id": f"{sheet_token}:{idx}",
            "docx_url": docx_url,
            "zip_token": zip_token,
            "name_hint": name_hint,
            "package_name": package_name,
            "grade": grade,
            "doc_token": doc_token,
        })
    return rows


# ── 截图获取（下载 zip → 解压取图，按文件名自然序）────────────────────────────
def _fetch_screenshots(zip_token: str) -> list[bytes]:
    """下载截图 zip 附件并解压成图片字节列表。zip_token 为空 / 下载失败回落空列表。"""
    if not zip_token:
        return []
    try:
        zip_bytes = feishu_client.download_media(zip_token)
    except FeishuError as e:
        logger.warning(f"截图 zip 下载失败: {zip_token}: {e}")
        return []
    return sheet_source.unpack_screenshots_zip(zip_bytes)


# ── 空标题检测 ────────────────────────────────────────────────────────────────
def _empty_titles(titles: list) -> list[int]:
    """返回空标题的页序号（1 基）。slogan.generate 缺位补空串、整体回落占位时会命中。

    空判定：去首尾空白后为空串。用于导入后判断是否发飞书告警。
    """
    return [i for i, t in enumerate(titles or [], start=1)
            if not str(t or "").strip()]


# ── 单行处理（错误隔离的最小单元）────────────────────────────────────────────
def _process_row(row: dict, *, dry_run: bool) -> dict:
    """处理一行，返回 {"status": "new"|"failed", "pid": str|None, "name": str,
    "n_shots": int, "error": str}。任何环节异常被捕获为 failed。"""
    record_id = row.get("record_id", "")
    # 产品名优先用 A 列单元格可见文本（比文档首标题可靠），回落 doc_parser 抽取的 name。
    name = row.get("name_hint", "") or ""
    try:
        # a. wiki 文档链接 → resolve_wiki_node → 读 docx → 抽 description
        description = ""
        wiki_url = row.get("docx_url", "")
        if wiki_url:
            node_token = feishu_client.parse_wiki_url(wiki_url)
            if node_token:
                # wiki 知识库节点：先解析成它承载的真实对象，再按 docx 读正文
                obj_type, obj_token = feishu_client.resolve_wiki_node(node_token)
                if obj_type != "docx":
                    raise FeishuError(f"文档节点非 docx(实际 {obj_type!r})，无法读取正文")
                docx_url = f"https://feishu.cn/docx/{obj_token}"
            else:
                # 非 wiki 节点：应为 docx/docs 直链，直接读取
                if not feishu_client.parse_docx_url(wiki_url):
                    raise FeishuError(f"无法从文档链接解析 docx: {wiki_url!r}")
                docx_url = wiki_url
            blocks = feishu_client.read_docx(docx_url)
            info = doc_parser.extract(blocks)
            description = info.get("description") or ""
            if not name:
                name = info.get("name") or ""

        # b. dry-run：下载并解压 zip 取真实张数（只读，不落盘、不写台账、不调 LLM）
        if dry_run:
            n_shots = len(_fetch_screenshots(row.get("zip_token", "")))
            return {
                "status": "new", "pid": None, "name": name,
                "n_shots": n_shots, "description": description,
                "package_name": row.get("package_name", ""),
                "grade": row.get("grade", ""),
                "error": "",
            }

        # b'. 正式：下载截图 zip → 解压取图
        screenshots = _fetch_screenshots(row.get("zip_token", ""))
        n_shots = len(screenshots)
        if n_shots == 0:
            raise FeishuError("该行无可用截图（zip 为空 / 下载失败 / 解压无图）")

        # c. 生成 slogan（N = 截图张数）
        titles = slogan.generate(description, screenshots, n_shots)
        empty_title_pages = _empty_titles(titles)

        # c'. slogan 是本流程最重要的产物：只要有任一页标题为空（LLM 不可用 / 调用
        #     异常回落占位、或重试耗尽仍缺位），就整行跳过——不落盘、不写台账。
        #     不记台账意味着下次跑 feishu_import 会重新处理这行（自动重试），直到某次
        #     slogan 全部生成成功才真正建项目。dry-run 不生成 slogan、不受此影响。
        if empty_title_pages and not dry_run:
            return {
                "status": "slogan_skipped", "pid": None, "name": name,
                "n_shots": n_shots, "empty_title_pages": empty_title_pages,
                "error": "",
            }

        # d. 落盘建项目（带上 App 描述原文 + C 列包名 + D 列图片级别），收集 pid。
        #    feishu 键写进 meta，供删项目时反删台账。name 用行的 name_hint（与去重
        #    过滤、后续删除匹配同源），而非 docx 解析出的展示名，保证键前后一致。
        feishu = {
            "record_id": record_id,
            "doc_token": row.get("doc_token", ""),
            "package_name": row.get("package_name", ""),
            "name": row.get("name_hint", ""),
        }
        meta = project_store.create_project(
            name or "未命名产品", screenshots, titles, description=description,
            package_name=row.get("package_name", ""),
            grade=row.get("grade", ""),
            feishu=feishu,
        )
        pid = meta.get("id")

        # e. 记台账（仅成功行）：结构化记录，去重键 = doc_token→包名→名字。
        mark_imported(feishu)
        return {
            "status": "new", "pid": pid, "name": name,
            "n_shots": n_shots, "error": "",
            "empty_title_pages": empty_title_pages,
        }
    except Exception as e:  # noqa: BLE001 — 单行任一环节失败只隔离该行。
        return {
            "status": "failed", "pid": None, "name": name,
            "n_shots": 0, "error": f"{type(e).__name__}: {e}",
        }


# ── 触发批量生成 ──────────────────────────────────────────────────────────────
def _trigger_batch_generate(pids: list[str]) -> str | None:
    """把本次新建 pid 列表 POST 给服务进程的 /api/batch_generate，返回 batch_job_id。

    连不上服务（ConnectionError 等）只告警，返回 None——不让整个导入失败。
    """
    if not pids:
        return None
    url = f"{SERVICE_BASE_URL}/api/batch_generate"
    try:
        resp = requests.post(
            url,
            json={"project_ids": pids, "variants": GENERATE_VARIANTS},
            timeout=_TRIGGER_TIMEOUT,
        )
        data = resp.json()
    except requests.exceptions.ConnectionError:
        print(
            f"⚠️  连不上本地服务 {SERVICE_BASE_URL}：服务未启动。"
            "已建项目可稍后在 Web 端手动批量生成。"
        )
        return None
    except Exception as e:  # noqa: BLE001 — 触发失败不让导入失败（项目已落盘、台账已记）。
        print(f"⚠️  触发批量生成失败（已建项目可稍后手动生成）: {e}")
        return None
    batch_id = (data or {}).get("batch_job_id")
    if not batch_id:
        print(f"⚠️  /api/batch_generate 未返回 batch_job_id: {data}")
        return None
    return batch_id


# ── 主编排 ────────────────────────────────────────────────────────────────────
def _row_key(row: dict) -> str:
    """算飞书行的去重稳定键。行用 name_hint 存英文名，需映射到 ledger 的 name 字段。"""
    return dedup_key({
        "doc_token": row.get("doc_token", ""),
        "package_name": row.get("package_name", ""),
        "name": row.get("name_hint", ""),
        "record_id": row.get("record_id", ""),
    })


def run(*, dry_run: bool = False, limit: int | None = None,
        on_progress=None) -> dict:
    """编排主流程。返回汇总 dict（供测试 / 调用方核对）。

    on_progress: 可选回调 fn(dict)。非空时在关键节点被调用，dict 形如
        {"phase": "reading"|"processing"|"generating"|"done", "total": N,
         "done": k, "new": .., "failed": .., "slogan_skipped": .., "skipped": ..,
         "last": "本行简报"}。供 Web 层落进内存状态做进度展示。
        CLI / 定时导入不传 → 无任何行为变化（纯打印保持原样）。回调异常被吞，不阻塞导入。
    """
    def _emit(phase: str, **extra) -> None:
        if not on_progress:
            return
        try:
            on_progress({"phase": phase, **extra})
        except Exception:  # noqa: BLE001 — 进度回调是旁路，失败绝不影响导入。
            logger.warning("进度回调失败（忽略）", exc_info=True)

    _emit("reading")
    print("解析 wiki 入口，读取电子表格...")
    try:
        rows = list_rows_from_sheet()
    except FeishuError as e:
        print(f"❌ 读取电子表格失败：{e}")
        print("   请检查 .env 中 FEISHU_APP_ID / FEISHU_APP_SECRET 是否配置正确，"
              "以及应用是否已开通 知识库/云文档/电子表格/媒体下载 只读权限。")
        _emit("error", message=str(e))
        return {"new": 0, "skipped": 0, "failed": 0, "slogan_skipped": 0,
                "new_pids": [], "batch_job_id": None, "failures": [],
                "slogan_skips": []}

    imported = imported_keys()
    pending = [r for r in rows
               if _row_key(r) and _row_key(r) not in imported]
    skipped = len(rows) - len(pending)
    if limit is not None and limit >= 0:
        pending = pending[:limit]

    print(f"共 {len(rows)} 行，已导入跳过 {skipped} 行，本次待处理 {len(pending)} 行"
          + (f"（--limit {limit}）" if limit is not None else "")
          + ("（--dry-run 预演）" if dry_run else ""))
    print()
    _emit("processing", total=len(pending), done=0,
          new=0, failed=0, slogan_skipped=0, skipped=skipped)

    new_pids: list[str] = []
    n_new = 0
    n_failed = 0
    n_slogan_skipped = 0
    failures: list[str] = []
    slogan_skips: list[str] = []  # slogan 有空标题被跳过的行，跑完统一发飞书播报。

    def _handle(idx: int, row: dict, result: dict) -> None:
        """处理单行结果：计数 + 打印。并发下按完成序调用（record= 前缀可追溯）。"""
        nonlocal n_new, n_failed, n_slogan_skipped
        rid = row.get("record_id", "")
        status = result["status"]
        if status == "new":
            n_new += 1
            if dry_run:
                desc = (result.get("description") or "").strip().replace("\n", " ")
                desc_brief = (desc[:40] + "…") if len(desc) > 40 else desc
                pkg = result.get("package_name") or "(无)"
                grade_brief = f"{result.get('grade')}级" if result.get("grade") else "默认8级"
                print(f"[{idx}/{len(pending)}] record={rid}　将建项目：名"
                      f"「{result['name'] or '未命名产品'}」截图 {result['n_shots']} 张"
                      f"  包名: {pkg}  级别: {grade_brief}  描述: {desc_brief or '(空)'}",
                      flush=True)
            else:
                if result["pid"]:
                    new_pids.append(result["pid"])
                print(f"[{idx}/{len(pending)}] record={rid}　✅ 新建项目 "
                      f"pid={result['pid']} 名「{result['name'] or '未命名产品'}」"
                      f"截图 {result['n_shots']} 张", flush=True)
        elif status == "slogan_skipped":
            n_slogan_skipped += 1
            empty_pages = result.get("empty_title_pages") or []
            pages_str = "、".join(f"第{p}页" for p in empty_pages)
            print(f"[{idx}/{len(pending)}] record={rid}　⏭️  slogan 有空标题跳过"
                  f"（{len(empty_pages)}/{result['n_shots']} 空：{pages_str}）"
                  f"，未建项目、未记台账，下次将重试", flush=True)
            slogan_skips.append(
                f"record={rid} 名「{result['name'] or '未命名产品'}」"
                f"：{len(empty_pages)}/{result['n_shots']} 空（{pages_str}）"
            )
        else:
            n_failed += 1
            failures.append(f"record={rid} 名「{result['name']}」：{result['error']}")
            print(f"[{idx}/{len(pending)}] record={rid}　❌ 失败：{result['error']}",
                  flush=True)

    # 并发处理各行：每行独立且错误隔离（_process_row 内捕获异常），台账并发写安全
    # 由 ledger / slogan 模块锁保证。用完成序（as_completed）打印，进度序号取提交序。
    with ThreadPoolExecutor(max_workers=IMPORT_CONCURRENCY) as pool:
        futures = {
            pool.submit(_process_row, row, dry_run=dry_run): (i, row)
            for i, row in enumerate(pending, start=1)
        }
        done = 0
        for fut in as_completed(futures):
            idx, row = futures[fut]
            result = fut.result()
            _handle(idx, row, result)
            done += 1
            rid = row.get("record_id", "")
            nm = result.get("name") or "未命名产品"
            st = result.get("status")
            mark = {"new": "✅", "slogan_skipped": "⏭️", "failed": "❌"}.get(st, "•")
            last = f"{mark} 「{nm}」" + ("" if st == "new" else f"（{st}）")
            _emit("processing", total=len(pending), done=done,
                  new=n_new, failed=n_failed, slogan_skipped=n_slogan_skipped,
                  skipped=skipped, last=last)

    # 导入跑完，触发批量生成（仅非 dry-run、且有新建项目时）。
    # 并发下 new_pids 为完成序，排序保证输出/提交稳定（生成本身与顺序无关）。
    new_pids.sort()
    batch_job_id = None
    if not dry_run and new_pids:
        print()
        print(f"触发批量生成（{len(new_pids)} 个项目 × {GENERATE_VARIANTS} 套）...")
        _emit("generating", total=len(pending), done=len(pending),
              new=n_new, failed=n_failed, slogan_skipped=n_slogan_skipped,
              skipped=skipped, new_pids_count=len(new_pids))
        batch_job_id = _trigger_batch_generate(new_pids)
        if batch_job_id:
            print(f"✅ 已提交，batch_job_id={batch_job_id}（在任务中心查看进度）")

    # ── 汇总 ──
    print()
    print("=" * 48)
    print(f"汇总：新建 {n_new}　跳过 {skipped}　slogan空跳过 {n_slogan_skipped}"
          f"　失败 {n_failed}")
    if failures:
        print("失败明细：")
        for f in failures:
            print(f"  - {f}")
    if slogan_skips:
        print("slogan 空标题跳过明细（未建项目，下次重试）：")
        for s in slogan_skips:
            print(f"  - {s}")
    if dry_run:
        print("（--dry-run：未落盘、未写台账、未触发生成）")
    elif batch_job_id:
        print(f"批量生成已触发：batch_job_id={batch_job_id}")
    elif new_pids:
        print("批量生成未触发（服务未启动），已建项目可稍后在 Web 端手动批量生成。")
    print("=" * 48)

    # ── slogan 跳过飞书播报（仅正式导入且有命中时）──
    # slogan 是最重要的产物：有任一页空标题即整行跳过、不建项目、不记台账，下次跑会
    # 自动重试。这里播报被跳过的行，让人工知道哪些行 slogan 反复失败、需检查文档/截图。
    if not dry_run and slogan_skips:
        lines = "\n".join(f"- {h}" for h in slogan_skips)
        feishu_notify.send(
            f"⏭️ 飞书导入：{len(slogan_skips)} 行因 slogan 生成失败（有空标题）被跳过，"
            f"未建项目，下次跑将重试；如反复失败请检查文档/截图\n{lines}"
        )

    _emit("done", total=len(pending), done=len(pending),
          new=n_new, failed=n_failed, slogan_skipped=n_slogan_skipped,
          skipped=skipped, batch_job_id=batch_job_id)

    return {
        "new": n_new, "skipped": skipped, "failed": n_failed,
        "slogan_skipped": n_slogan_skipped,
        "new_pids": new_pids, "batch_job_id": batch_job_id,
        "failures": failures,
        "slogan_skips": slogan_skips,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="从飞书多维表格批量导入产品并触发批量生成。"
    )
    ap.add_argument(
        "--dry-run", action="store_true",
        help="只读飞书 + 提取 + 打印将建哪些项目；不落盘、不写台账、不调 slogan LLM、不触发生成。",
    )
    ap.add_argument(
        "--limit", type=int, default=None, metavar="N",
        help="只处理前 N 个未导入行。",
    )
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    try:
        run(dry_run=args.dry_run, limit=args.limit)
    except KeyboardInterrupt:
        print("\n中断。")
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
