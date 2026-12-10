#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
运行环境检测：换电脑或运行报错时，先跑这个。

    python check_env.py                  # 基础检测（几秒）
    python check_env.py --check-windows  # 额外核对账号表窗口在比特里是否都存在（窗口多时约 40s）
    python check_env.py --yes            # 缺依赖时不询问直接安装
    python check_env.py --no-install     # 只检测

只用标准库实现，依赖没装也能跑。缺依赖时询问后 pip 安装 requirements.txt（官方源失败再用国内镜像），
除此之外不修改任何东西。缺 Python 本身由 check_env.ps1 负责。
输出只用 [OK]/[警告]/[失败] 等文字标记，避免 Windows 控制台 GBK 编码打印报错。
"""

import argparse
import importlib
import os
import socket
import subprocess
import sys
from pathlib import Path

MIN_PY = (3, 9)
BASE_DIR = Path(__file__).resolve().parent
XLSX_PATH = BASE_DIR / "官网验证账号表.xlsx"
REQUIREMENTS = {"playwright": (1, 40), "openpyxl": (3, 1)}
BIT_HOST = "127.0.0.1"
BIT_PORT = 54345
PIP_MIRROR = "https://pypi.tuna.tsinghua.edu.cn/simple"

_results = []


def report(level, title, detail="", fix=""):
    _results.append(level)
    print("[{}] {}".format(level, title))
    if detail:
        print("       " + detail)
    if fix:
        print("       解决: " + fix)


def _ver_tuple(s):
    parts = []
    for p in str(s).split(".")[:3]:
        num = ""
        for ch in p:
            if not ch.isdigit():
                break
            num += ch
        parts.append(int(num or 0))
    return tuple(parts)


def _pip_cmd():
    exe = sys.executable or "python"
    if " " in exe:
        exe = '"{}"'.format(exe)
    return exe + " -m pip install -r requirements.txt"


def check_python():
    v = sys.version_info
    detail = "版本 {}.{}.{}，路径 {}".format(v[0], v[1], v[2], sys.executable)
    if (v[0], v[1]) < MIN_PY:
        report(
            "失败",
            "Python 版本过低",
            detail,
            "安装 Python {}.{} 或更高版本（python.org），安装时勾选 Add python.exe to PATH".format(*MIN_PY),
        )
        return False
    report("OK", "Python", detail)
    return True


def check_packages():
    ok = True
    try:
        from importlib import metadata
    except ImportError:
        metadata = None
    for name, min_ver in REQUIREMENTS.items():
        try:
            importlib.import_module(name)
        except ImportError:
            report("失败", "缺少依赖 {}".format(name), fix=_pip_cmd())
            ok = False
            continue
        ver = ""
        if metadata is not None:
            try:
                ver = metadata.version(name)
            except Exception:
                ver = ""
        if ver and _ver_tuple(ver) < min_ver:
            report(
                "失败",
                "依赖 {} 版本过低".format(name),
                "当前 {}，需要 >= {}".format(ver, ".".join(map(str, min_ver))),
                _pip_cmd() + " --upgrade",
            )
            ok = False
        else:
            report("OK", "依赖 {}".format(name), "版本 {}".format(ver or "未知"))
    return ok


def check_playwright_driver():
    try:
        importlib.import_module("playwright")
    except ImportError:
        return False
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "playwright", "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=60,
        )
        out = proc.stdout.decode("utf-8", "replace").strip()
    except Exception as e:
        report("失败", "Playwright 驱动无法启动", str(e), _pip_cmd() + " --force-reinstall")
        return False
    if proc.returncode != 0:
        report("失败", "Playwright 驱动无法启动", out[-300:], _pip_cmd() + " --force-reinstall")
        return False
    report("OK", "Playwright 驱动", out)
    return True


def check_workbook():
    if not XLSX_PATH.exists():
        report("失败", "找不到账号表", str(XLSX_PATH), "把「官网验证账号表.xlsx」放到本目录")
        return None
    try:
        from openpyxl import load_workbook
    except ImportError:
        report("警告", "账号表存在，但缺少 openpyxl，未检查内容")
        return None
    try:
        wb = load_workbook(XLSX_PATH, read_only=True)
    except PermissionError:
        report("失败", "账号表无法读取", "文件可能正被 Excel/WPS 打开", "关闭 Excel/WPS 后重试")
        return None
    except Exception as e:
        report("失败", "账号表无法读取", str(e))
        return None
    try:
        ws = wb[wb.sheetnames[0]]
        rows = list(ws.iter_rows(values_only=True))
    finally:
        wb.close()

    def norm(v):
        return str(v or "").strip().lower().replace(" ", "").replace("_", "")

    headers = [norm(v) for v in (rows[0] if rows else [])]

    def find(cands, default):
        for c in cands:
            if norm(c) in headers:
                return headers.index(norm(c))
        return default if default < len(headers) else None

    w_idx = find(["窗口", "窗口名称", "windowname"], 0)
    u_idx = find(["官网连接", "官网", "url", "网站", "site", "siteurl"], 1)
    if w_idx is None or u_idx is None:
        report("失败", "账号表缺少「窗口」或「官网连接」列")
        return None

    names = []
    for row in rows[1:]:
        val = row[w_idx] if w_idx < len(row) else None
        wn = str(val if val is not None else "").strip()
        if wn and not wn.startswith("示例"):
            names.append(wn)

    try:
        with open(XLSX_PATH, "r+b"):
            pass
    except PermissionError:
        report("警告", "账号表当前不可写", "运行时需要回写「状态」列", "关闭 Excel/WPS 后再运行")

    report("OK", "账号表", "{} 个窗口".format(len(names)))
    return names


def check_writable():
    probe = BASE_DIR / ".env_check_probe"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except Exception as e:
        report("失败", "本目录不可写", str(e), "把整个文件夹放到有写权限的位置（如 D 盘或桌面）")
        return False
    report("OK", "本目录可写")
    return True


def check_bitbrowser():
    try:
        with socket.create_connection((BIT_HOST, BIT_PORT), timeout=3):
            pass
    except OSError:
        report(
            "失败",
            "连不上比特浏览器 Local API ({}:{})".format(BIT_HOST, BIT_PORT),
            fix="先启动比特浏览器并登录；在比特设置里确认 Local API 已开启且端口为 {}".format(BIT_PORT),
        )
        return False

    sys.path.insert(0, str(BASE_DIR))
    try:
        import bitbrowser_window as bit
    except Exception as e:
        report("失败", "无法加载 bitbrowser_window.py", str(e))
        return False

    has_key = bool(bit._api_key())
    try:
        res = bit.post_json(
            "{}/browser/list".format(bit.BIT_API_BASE),
            {"page": 0, "pageSize": 1},
            timeout=15,
        )
    except Exception as e:
        report("失败", "比特 API 请求失败", str(e))
        return False
    if not res.get("success"):
        msg = str(res.get("msg") or res)[:200]
        fix = ""
        if not has_key:
            fix = "若比特设置了 API Token，设置环境变量 BITBROWSER_API_KEY 或在本目录放 .bitbrowser_api_key 文件"
        else:
            fix = "检查 BITBROWSER_API_KEY / .bitbrowser_api_key 中的 Token 是否与比特设置一致"
        report("失败", "比特 API 返回失败", msg, fix)
        return False
    total = (res.get("data") or {}).get("totalNum")
    detail = "窗口总数 {}；API Token {}".format(total if total is not None else "未知", "已配置" if has_key else "未配置")
    report("OK", "比特浏览器 Local API", detail)
    return True


def check_windows(names):
    import bitbrowser_window as bit

    bit.set_logger(lambda msg: None)
    print("       正在拉取比特全部窗口，窗口多时需要几十秒…")
    try:
        profiles = bit.get_profile_list()
    except Exception as e:
        report("失败", "拉取比特窗口列表失败", str(e))
        return
    missing = [n for n in names if n not in profiles and not bit.find_profile_id_by_name(n)]
    if missing:
        shown = "、".join(missing[:20]) + (" 等" if len(missing) > 20 else "")
        report(
            "失败",
            "账号表中 {} 个窗口在比特里找不到".format(len(missing)),
            shown,
            "确认这台电脑登录的比特账号下有同名窗口",
        )
    else:
        report("OK", "账号表窗口在比特中都能找到", "{} 个".format(len(names)))


def ask_yes(prompt):
    try:
        ans = input(prompt).strip().lower()
    except EOFError:
        return False
    return ans in ("", "y", "yes", "是")


def install_requirements():
    base = [
        sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
        "-r", str(BASE_DIR / "requirements.txt"),
    ]
    for extra in ([], ["-i", PIP_MIRROR]):
        print("\n执行: " + " ".join(base[2:] + extra), flush=True)
        if subprocess.call(base + extra) == 0:
            return True
        if not extra:
            print("官方源安装失败，改用国内镜像重试…")
    return False


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="检测运行 gsc_verify_download.py 所需的环境；缺依赖时询问是否自动安装"
    )
    parser.add_argument(
        "--check-windows",
        action="store_true",
        help="额外核对账号表中的窗口在比特浏览器里是否存在（窗口多时较慢）",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--yes", action="store_true", help="缺依赖时不询问，直接安装")
    group.add_argument("--no-install", action="store_true", help="只检测，不询问也不安装")
    args = parser.parse_args(argv)

    print("=" * 60)
    print("环境检测  目录: {}".format(BASE_DIR))
    print("=" * 60)

    if not check_python():
        print("\nPython 版本不满足，后续检测跳过。")
        return 1
    deps_ok = check_packages()
    deps_ok = check_playwright_driver() and deps_ok

    if not deps_ok and not args.no_install:
        print("-" * 60)
        if args.yes or ask_yes("缺少运行依赖，是否现在自动安装？(Y/N，直接回车=Y): "):
            if install_requirements():
                print("\n依赖安装完成，重新检测：\n", flush=True)
                again = ["--no-install"] + (["--check-windows"] if args.check_windows else [])
                return subprocess.call([sys.executable, str(Path(__file__).resolve())] + again)
            report("失败", "依赖自动安装失败", fix="检查网络后重试，或手动执行: " + _pip_cmd())
        else:
            print("已跳过安装。")

    names = check_workbook()
    check_writable()
    bit_ok = check_bitbrowser()
    if args.check_windows:
        if bit_ok and names:
            check_windows(names)
        else:
            report("警告", "跳过窗口核对", "需要比特 API 可用且账号表可读")

    fails = _results.count("失败")
    warns = _results.count("警告")
    print("-" * 60)
    if fails:
        print("结果: {} 项失败，{} 项警告。按上面「解决」提示处理后再运行。".format(fails, warns))
        return 1
    if warns:
        print("结果: 可以运行，但有 {} 项警告。".format(warns))
    else:
        print("结果: 环境正常，可以运行 gsc_verify_download.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
