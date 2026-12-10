#!/usr/bin/env python3
"""
企查查深度验证脚本
1. 查询公司工商登记信息（状态、英文名称、法人等）
2. 按规则判断公司是否存续/正常
3. 记录英文名称

【暂时停用】企查查 API 暂不使用；需要时把 QCC_ENABLED 改为 True。
"""

# 暂时不使用企查查 API
QCC_ENABLED = False

import json
import time
import urllib.request
from datetime import datetime
from pathlib import Path

import openpyxl

# ------------------------------------------------------------------ #
#  QCC MCP 客户端
# ------------------------------------------------------------------ #

QCC_URL = "https://agent.qcc.com/mcp/company/stream"
QCC_TOKEN = "Bearer MTZ0emRUI4ljIDtojWnnr9SUPwmjzNtYQkRtdgivaqrYVLpM"
HEADERS = {
    "Authorization": QCC_TOKEN,
    "Content-Type": "application/json",
    "Accept": "text/event-stream",
}


def qcc_call(method, params=None, timeout=30):
    req_id = int(time.time() * 1000) % 1000000
    req_data = json.dumps(
        {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
    ).encode()
    req = urllib.request.Request(QCC_URL, data=req_data, headers=HEADERS)
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
        body = resp.read().decode()
        for line in body.split("\n"):
            if line.startswith("data: "):
                data = json.loads(line[6:])
                if "result" in data:
                    return data["result"]
                elif "error" in data:
                    return {"error": data["error"]}
        return None
    except Exception as e:
        return {"error": str(e)}


def qcc_init():
    result = qcc_call(
        "initialize",
        {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "qcc-deep-verify", "version": "1.0"},
        },
    )
    if result and "error" not in result:
        qcc_call("notifications/initialized", {})
        return True
    return False


def get_company_registration(credit_code):
    """获取企业工商登记信息，返回解析后的 dict"""
    result = qcc_call(
        "tools/call",
        {
            "name": "get_company_registration_info",
            "arguments": {"searchKey": credit_code},
        },
    )
    if not result or "error" in result:
        return {"error": str(result.get("error", "未知错误")) if result else "无响应"}

    # 提取文本内容
    text = ""
    for item in result.get("content", []):
        if item.get("type") == "text":
            text += item.get("text", "")

    # 尝试 JSON 解析（QCC MCP 返回 JSON 格式数据）
    parsed = {}
    try:
        data = json.loads(text)
        parsed = {
            "reg_status": data.get("登记状态", data.get("regStatus", "")),
            "english_name": data.get("英文名", data.get("englishName", data.get("property3", ""))),
            "legal_person": data.get("法定代表人", data.get("legalPersonName", "")),
            "reg_capital": data.get("注册资本", data.get("regCapital", "")),
            "establish_date": data.get("成立日期", data.get("estiblishTime", "")),
            "reg_address": data.get("注册地址", data.get("regLocation", "")),
            "credit_code": data.get("统一社会信用代码", data.get("creditCode", "")),
            "company_type": data.get("企业类型", data.get("companyOrgType", "")),
            "business_scope": data.get("经营范围", data.get("businessScope", ""))[:200] if data.get("经营范围") else "",
            "raw_json": text[:800],
        }
    except json.JSONDecodeError:
        # 回退：纯文本正则解析
        import re
        parsed = {"raw_text": text[:500]}
        for field, pattern in [
            ("reg_status", r'(?:登记状态|企业状态|经营状态)[：:]\s*(\S+)'),
            ("english_name", r'(?:英文名|英文名称)[：:]\s*(\S+)'),
            ("legal_person", r'(?:法定代表人|法人)[：:]\s*(\S+)'),
            ("reg_capital", r'(?:注册资本)[：:]\s*(\S+)'),
            ("establish_date", r'(?:成立日期|成立时间)[：:]\s*(\S+)'),
            ("reg_address", r'(?:注册地址|住所)[：:]\s*(\S+)'),
            ("company_type", r'(?:企业类型|类型)[：:]\s*(\S+)'),
        ]:
            m = re.search(pattern, text)
            if m:
                parsed[field] = m.group(1)

    return parsed


# ------------------------------------------------------------------ #
#  判断逻辑
# ------------------------------------------------------------------ #

def judge_status(reg_info):
    """
    判断公司是否正常存续。
    返回: (状态标签, 是否可用, 英文名称)
    """
    status = reg_info.get("reg_status", "")
    english_name = reg_info.get("english_name", "")
    error = reg_info.get("error", "")

    if error:
        return f"API错误: {error[:50]}", False, ""

    # 存续/在业 → 正常
    if any(kw in status for kw in ["存续", "在业", "正常", "开业"]):
        return f"🟢 {status}", True, english_name

    # 注销
    if "注销" in status:
        return f"🔴 {status}(已注销)", False, ""

    # 吊销
    if "吊销" in status:
        return f"🔴 {status}(已吊销)", False, ""

    # 迁出
    if "迁出" in status:
        return f"🔴 {status}(已迁出)", False, ""

    # 停业/歇业
    if any(kw in status for kw in ["停业", "歇业", "关闭"]):
        return f"🔴 {status}", False, ""

    # 其他/未知
    if status:
        return f"⚠️ {status}(待确认)", False, ""
    else:
        return "⚠️ 状态未知", False, ""


# ------------------------------------------------------------------ #
#  主流程
# ------------------------------------------------------------------ #

def main():
    # 【暂时停用】企查查 API
    if not QCC_ENABLED:
        print("⏸ 企查查深度验证已暂时停用（qcc_deep_verify.QCC_ENABLED = False）")
        return

    import argparse

    parser = argparse.ArgumentParser(description="企查查深度验证（存续/英文名）")
    parser.add_argument(
        "--excel",
        required=True,
        help="待验证的 OCR 导出 Excel 路径（如 output/证件信息_xxxx.xlsx）",
    )
    args = parser.parse_args()

    base_dir = Path(__file__).parent
    excel_path = Path(args.excel)
    if not excel_path.is_absolute():
        excel_path = base_dir / excel_path

    if not excel_path.exists():
        print(f"❌ 文件不存在: {excel_path}")
        return

    print(f"读取 Excel: {excel_path}")
    wb = openpyxl.load_workbook(str(excel_path))
    ws = wb.active

    # 收集所有"可用"的公司
    companies = []
    for r in range(2, ws.max_row + 1):
        usable = str(ws.cell(r, 15).value or "")
        credit_code = str(ws.cell(r, 9).value or "").strip()
        company_name = str(ws.cell(r, 10).value or "").strip()
        person_name = str(ws.cell(r, 1).value or "").strip()

        if "可用" in usable and "不可用" not in usable and credit_code:
            companies.append({
                "row": r,
                "person_name": person_name,
                "credit_code": credit_code,
                "company_name": company_name,
            })

    print(f"需要深度验证的公司: {len(companies)}")
    print()

    # 初始化
    print("连接企查查 MCP...")
    if not qcc_init():
        print("❌ 初始化失败")
        return
    print("✅ 已连接")
    print()

    # 验证
    results = []
    active_count = 0
    inactive_count = 0
    error_count = 0

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    for i, c in enumerate(companies):
        idx = i + 1
        print(f"[{idx}/{len(companies)}] {c['credit_code'][:18]}... ", end="", flush=True)

        reg_info = get_company_registration(c["credit_code"])
        status_label, is_active, english_name = judge_status(reg_info)

        if is_active:
            active_count += 1
        elif "API错误" in status_label:
            error_count += 1
        else:
            inactive_count += 1

        print(f"{status_label}", end="")
        if english_name:
            print(f" | EN: {english_name[:40]}", end="")
        print()

        results.append({
            "row": c["row"],
            "person_name": c["person_name"],
            "credit_code": c["credit_code"],
            "company_name": c["company_name"],
            "reg_status": reg_info.get("reg_status", ""),
            "english_name": english_name,
            "legal_person": reg_info.get("legal_person", ""),
            "reg_capital": reg_info.get("reg_capital", ""),
            "establish_date": reg_info.get("establish_date", ""),
            "reg_address": reg_info.get("reg_address", ""),
            "company_type": reg_info.get("company_type", ""),
            "status_label": status_label,
            "is_active": is_active,
            "raw_text": reg_info.get("raw_text", ""),
        })

        # 速率限制
        if i % 5 == 4:
            time.sleep(0.5)

    # ---- 保存结果 ----
    output_json = base_dir / "output" / f"qcc_deep_verify_{timestamp}.json"
    with open(output_json, "w") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    # ---- 摘要 ----
    print()
    print("=" * 60)
    print("  企查查深度验证完成！")
    print("=" * 60)
    print(f"  总计:       {len(companies)}")
    print(f"  存续/在业:  {active_count}")
    print(f"  非存续:     {inactive_count}")
    print(f"  查询错误:   {error_count}")
    print(f"  结果文件:   {output_json}")
    print("=" * 60)

    # 非存续详情
    if inactive_count > 0:
        print()
        print("  非存续/异常详情：")
        for r in results:
            if not r["is_active"] and "API错误" not in r["status_label"]:
                print(f"    [{r['row']}] {r['company_name']}: {r['status_label']}")

    # 英文名称汇总
    with_english = [r for r in results if r["english_name"]]
    print()
    print(f"  有英文名称的公司: {len(with_english)}")
    for r in with_english[:10]:
        print(f"    {r['company_name']}: {r['english_name']}")
    if len(with_english) > 10:
        print(f"    ... 共 {len(with_english)} 家")


if __name__ == "__main__":
    main()
