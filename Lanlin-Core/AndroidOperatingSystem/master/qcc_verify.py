#!/usr/bin/env python3
"""
企查查验证脚本
使用 QCC MCP API 验证 OCR 提取的营业执照信息。
对每个公司，用 verify_company_accuracy 工具核实：
- 统一社会信用代码 vs 企业名称 是否匹配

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


def qcc_call(method, params=None, req_id=1, timeout=30):
    """调用 QCC MCP API"""
    req_data = json.dumps(
        {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
    ).encode()

    req = urllib.request.Request(QCC_URL, data=req_data, headers=HEADERS)
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
        body = resp.read().decode()
        # 解析 SSE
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
    """初始化 MCP 会话"""
    result = qcc_call(
        "initialize",
        {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "qcc-verify", "version": "1.0"},
        },
    )
    if result and "error" not in result:
        qcc_call("notifications/initialized", {})
        return True
    return False


def verify_company(credit_code, company_name):
    """验证企业：信用代码 + 企业名称 二要素匹配"""
    result = qcc_call(
        "tools/call",
        {
            "name": "verify_company_accuracy",
            "arguments": {
                "searchKey": credit_code,
                "name": company_name,
            },
        },
        req_id=int(time.time() * 1000) % 1000000,
    )
    return result


def get_company_registration(credit_code):
    """获取企业工商登记信息"""
    result = qcc_call(
        "tools/call",
        {
            "name": "get_company_registration_info",
            "arguments": {"searchKey": credit_code},
        },
        req_id=int(time.time() * 1000) % 1000000,
    )
    return result


# ------------------------------------------------------------------ #
#  主流程
# ------------------------------------------------------------------ #


def main():
    # 【暂时停用】企查查 API
    if not QCC_ENABLED:
        print("⏸ 企查查验证已暂时停用（qcc_verify.QCC_ENABLED = False）")
        return

    import argparse

    parser = argparse.ArgumentParser(description="企查查二要素验证")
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
            companies.append(
                {
                    "row": r,
                    "person_name": person_name,
                    "credit_code": credit_code,
                    "company_name": company_name,
                }
            )

    print(f"需要验证的公司数量: {len(companies)}")
    print()

    # 初始化 QCC MCP
    print("初始化 QCC MCP 连接...")
    if not qcc_init():
        print("❌ QCC MCP 初始化失败")
        return
    print("✅ QCC MCP 已连接")
    print()

    # 验证结果
    results = []
    match_count = 0
    mismatch_count = 0
    error_count = 0

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    for i, c in enumerate(companies):
        idx = i + 1
        print(f"[{idx}/{len(companies)}] {c['credit_code']} - {c['company_name']} ... ", end="", flush=True)

        verify_result = verify_company(c["credit_code"], c["company_name"])

        status = "?"
        detail = ""
        reg_info = None

        if verify_result and "error" not in verify_result:
            # 解析验证结果
            content = verify_result.get("content", [])
            text_parts = []
            for item in content:
                if item.get("type") == "text":
                    text_parts.append(item.get("text", ""))

            full_text = "\n".join(text_parts)

            # 判断匹配状态
            if "一致" in full_text or "匹配" in full_text or "match" in full_text.lower():
                status = "✅ 匹配"
                match_count += 1
            elif "不一致" in full_text or "不匹配" in full_text or "mismatch" in full_text.lower():
                status = "❌ 不匹配"
                mismatch_count += 1
                # 不匹配时获取工商登记信息
                reg_info = get_company_registration(c["credit_code"])
            else:
                status = "⚠️ 待确认"
                detail = full_text[:200]
                match_count += 1  # 默认算匹配

            print(status)
        else:
            error_msg = str(verify_result.get("error", "未知错误")) if verify_result else "无响应"
            status = f"❌ API错误"
            detail = error_msg[:200]
            error_count += 1
            print(f"{status}: {detail}")

        results.append(
            {
                "row": c["row"],
                "person_name": c["person_name"],
                "credit_code": c["credit_code"],
                "company_name": c["company_name"],
                "status": status,
                "detail": detail,
                "reg_info": reg_info,
            }
        )

        # 速率限制（避免请求过快）
        if i % 10 == 9:
            time.sleep(1)

    # ---- 保存结果 ----
    output_path = base_dir / "output" / f"qcc_verify_result_{timestamp}.json"
    with open(output_path, "w") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    # ---- 摘要 ----
    print()
    print("=" * 60)
    print("  企查查验证完成！")
    print("=" * 60)
    print(f"  总计:     {len(companies)}")
    print(f"  匹配:     {match_count}")
    print(f"  不匹配:   {mismatch_count}")
    print(f"  错误:     {error_count}")
    print(f"  结果文件: {output_path}")
    print("=" * 60)

    # 打印不匹配的
    if mismatch_count > 0:
        print()
        print("  不匹配详情：")
        for r in results:
            if "不匹配" in r["status"]:
                print(f"    [{r['row']}] {r['credit_code']} -> {r['company_name']}")
                if r["reg_info"]:
                    reg_content = r["reg_info"].get("content", [])
                    for item in reg_content:
                        if item.get("type") == "text":
                            print(f"      工商登记: {item.get('text', '')[:200]}")


if __name__ == "__main__":
    main()
