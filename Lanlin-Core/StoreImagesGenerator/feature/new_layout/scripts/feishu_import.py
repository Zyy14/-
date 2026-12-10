#!/usr/bin/env python3
"""飞书多维表格 → 本地上传项目导入流水线（编排层）。

把前四个 plan 的产物串成一条命令：
    读 bitable 行 → 去重过滤 → 逐行（错误隔离）读 docx 抽名/描述、下载截图、
    生成 slogan、落盘建项目、记导入台账 → 全部导入完后把本次新建 pid 列表 POST 给
    一直开着的本地服务进程的 /api/batch_generate（variants=3），由服务串行队列接手
    生成 → 控制台汇总。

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
from pathlib import Path

# ── 路径自举：允许 `python scripts/feishu_import.py` 直接跑（把仓库根加进 sys.path）──
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import requests  # noqa: E402  （路径自举后再 import 业务依赖）

from core.feishu_import import client as feishu_client  # noqa: E402
from core.feishu_import import doc_parser, sheet_source, slogan  # noqa: E402
from core.feishu_import.client import FeishuError  # noqa: E402
from core import project_store  # noqa: E402

logger = logging.getLogger("feishu_import")

# ── 模块顶部静态常量（写死，改代码即调，不做 CLI 参数）──────────────────────
# 本地服务地址：端口与 app.py 实际监听一致。app.py 末尾
#   app.run(host="0.0.0.0", port=5002, ...)   ← 从此处确认为 5002（非默认 5000）。
SERVICE_BASE_URL = "http://127.0.0.1:5002"
# 每项目生成几套，写死 3。
GENERATE_VARIANTS = 3
# 触发生成接口超时（秒）：接口立即返回 batch_job_id，给足建连余量即可。
_TRIGGER_TIMEOUT = 15

# 数据源 wiki 入口：用户提供的飞书知识库链接，承载一张电子表格(sheet)「上架图-agent」。
# 解析链路：wiki node → resolve_wiki_node → sheet token → 读单元格。
# 表结构（plan 65）：A 列「APP 文档」=指向 wiki 文档的富文本链接；B 列「APP截图」=zip 附件。
SOURCE_WIKI_URL = "https://uag96dwdynp.feishu.cn/wiki/KItQwk657iZf6kkxZjlcmmbynxg"

# 导入去重台账：已导入过的 record_id 集合（与 slogan 的动词台账独立）。运行期数据，不入 git。
IMPORTED_LEDGER = (
    Path(__file__).resolve().parent.parent
    / "core" / "feishu_import" / "_state" / "imported_records.json"
)


# ── 导入去重台账 ──────────────────────────────────────────────────────────────
def load_imported() -> set[str]:
    """读已导入 record_id 集合。缺失 / 损坏 / 非法结构回落空集。"""
    try:
        if not IMPORTED_LEDGER.exists():
            return set()
        data = json.loads(IMPORTED_LEDGER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    if not isinstance(data, list):
        return set()
    return {str(x) for x in data if isinstance(x, str) and x}


def mark_imported(record_id: str) -> None:
    """把一个 record_id 并入台账（去重、排序写回）。目录不存在则建。失败静默不抛。"""
    if not record_id:
        return
    merged = sorted(load_imported() | {str(record_id)})
    try:
        IMPORTED_LEDGER.parent.mkdir(parents=True, exist_ok=True)
        IMPORTED_LEDGER.write_text(
            json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError as e:  # noqa: BLE001 — 台账写失败不阻塞导入。
        logger.warning(f"写导入台账失败（忽略）: {record_id}: {e}")


# ── 数据源：从 wiki 入口读电子表格行 ─────────────────────────────────────────
def list_rows_from_sheet() -> list[dict]:
    """解析 wiki 入口 → 电子表格 → 逐数据行产出编排用 row。

    row = {record_id, docx_url(wiki 链接), zip_token, name_hint, package_name, grade}。
    列位：A=文档 B=截图 C=包名 D=图片级别（几级图，"5"/"6"/"7"/"8"，空→默认 8）。
    sheet 无原生 record_id，用「sheet_token:行号」合成，供去重台账用。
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
        rows.append({
            "record_id": f"{sheet_token}:{idx}",
            "docx_url": docx_url,
            "zip_token": zip_token,
            "name_hint": name_hint,
            "package_name": package_name,
            "grade": grade,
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

        # d. 落盘建项目（带上 App 描述原文 + C 列包名 + D 列图片级别），收集 pid
        meta = project_store.create_project(
            name or "未命名产品", screenshots, titles, description=description,
            package_name=row.get("package_name", ""),
            grade=row.get("grade", ""),
        )
        pid = meta.get("id")

        # e. 记台账（仅成功行）
        mark_imported(record_id)
        return {
            "status": "new", "pid": pid, "name": name,
            "n_shots": n_shots, "error": "",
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
def run(*, dry_run: bool = False, limit: int | None = None) -> dict:
    """编排主流程。返回汇总 dict（供测试 / 调用方核对）。"""
    print("解析 wiki 入口，读取电子表格...")
    try:
        rows = list_rows_from_sheet()
    except FeishuError as e:
        print(f"❌ 读取电子表格失败：{e}")
        print("   请检查 .env 中 FEISHU_APP_ID / FEISHU_APP_SECRET 是否配置正确，"
              "以及应用是否已开通 知识库/云文档/电子表格/媒体下载 只读权限。")
        return {"new": 0, "skipped": 0, "failed": 0, "new_pids": [],
                "batch_job_id": None, "failures": []}

    imported = load_imported()
    pending = [r for r in rows if r.get("record_id") and r["record_id"] not in imported]
    skipped = len(rows) - len(pending)
    if limit is not None and limit >= 0:
        pending = pending[:limit]

    print(f"共 {len(rows)} 行，已导入跳过 {skipped} 行，本次待处理 {len(pending)} 行"
          + (f"（--limit {limit}）" if limit is not None else "")
          + ("（--dry-run 预演）" if dry_run else ""))
    print()

    new_pids: list[str] = []
    n_new = 0
    n_failed = 0
    failures: list[str] = []

    for i, row in enumerate(pending, start=1):
        rid = row.get("record_id", "")
        print(f"[{i}/{len(pending)}] record={rid} ...", flush=True)
        result = _process_row(row, dry_run=dry_run)
        if result["status"] == "new":
            n_new += 1
            if dry_run:
                desc = (result.get("description") or "").strip().replace("\n", " ")
                desc_brief = (desc[:40] + "…") if len(desc) > 40 else desc
                pkg = result.get("package_name") or "(无)"
                grade_brief = f"{result.get('grade')}级" if result.get("grade") else "默认8级"
                print(f"    将建项目：名「{result['name'] or '未命名产品'}」"
                      f"截图 {result['n_shots']} 张  包名: {pkg}  级别: {grade_brief}"
                      f"  描述: {desc_brief or '(空)'}")
            else:
                if result["pid"]:
                    new_pids.append(result["pid"])
                print(f"    ✅ 新建项目 pid={result['pid']} "
                      f"名「{result['name'] or '未命名产品'}」截图 {result['n_shots']} 张")
        else:
            n_failed += 1
            failures.append(f"record={rid} 名「{result['name']}」：{result['error']}")
            print(f"    ❌ 失败：{result['error']}")

    # 导入跑完，触发批量生成（仅非 dry-run、且有新建项目时）。
    batch_job_id = None
    if not dry_run and new_pids:
        print()
        print(f"触发批量生成（{len(new_pids)} 个项目 × {GENERATE_VARIANTS} 套）...")
        batch_job_id = _trigger_batch_generate(new_pids)
        if batch_job_id:
            print(f"✅ 已提交，batch_job_id={batch_job_id}（在任务中心查看进度）")

    # ── 汇总 ──
    print()
    print("=" * 48)
    print(f"汇总：新建 {n_new}　跳过 {skipped}　失败 {n_failed}")
    if failures:
        print("失败明细：")
        for f in failures:
            print(f"  - {f}")
    if dry_run:
        print("（--dry-run：未落盘、未写台账、未触发生成）")
    elif batch_job_id:
        print(f"批量生成已触发：batch_job_id={batch_job_id}")
    elif new_pids:
        print("批量生成未触发（服务未启动），已建项目可稍后在 Web 端手动批量生成。")
    print("=" * 48)

    return {
        "new": n_new, "skipped": skipped, "failed": n_failed,
        "new_pids": new_pids, "batch_job_id": batch_job_id,
        "failures": failures,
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
