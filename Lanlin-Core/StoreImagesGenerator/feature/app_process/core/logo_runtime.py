"""Logo 子进程运行时：校验部署前置条件、映射受控 job 目录、拼装 bridge 命令。

Logo / 启动图生成能力留在相邻的 chatgpt-image 仓库运行，本项目只负责调度与归档
（见 config.LOGO_WORKFLOW_ROOT 等注释）。本模块是「主项目侧」的纯运行时工具：

- validate_runtime()      —— 仅在 Logo 功能实际被调用时校验根目录 / bridge 脚本 /
                             python 可执行文件；缺失时抛 LogoRuntimeError 且错误信息
                             直接给出部署修复方法，绝不创建任务、不启动子进程。
- job_dir(job_id)         —— 把 job_id 映射到 LOGO_JOB_DIR 下的受控子目录并按需创建；
                             job_id 只能是白名单字符，任何越权（.. / 绝对路径 / 分隔符）
                             都会被拒绝，防止路径穿越写到受控目录之外。
- build_bridge_command()  —— 拼装调用 chatgpt-image 侧 bridge 的参数列表；命令必须是
                             list[str]、禁止 shell=True，三个 IO 文件都用绝对路径。

设计约束：
- 无 Flask / Web 依赖，可在任意进程（含测试、CLI）直接调用。
- 运行时从 config 模块「按需读取」四个配置属性（不在导入期快照），便于测试用
  monkeypatch 覆盖，也便于 .env 覆盖生效。
- 仅依赖标准库 + config。
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import config

# chatgpt-image 仓库根目录下的 bridge 脚本文件名（协议见 plans/logo-integration/02）。
BRIDGE_SCRIPT_NAME = "logo_bridge.py"

# 合法 job_id：字母 / 数字 / 下划线 / 连字符，1~128 位。刻意排除 "." 与路径分隔符，
# 从源头挡掉 ".."、"a/b"、绝对路径等越权写入受控目录之外的尝试。
_JOB_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


class LogoRuntimeError(RuntimeError):
    """Logo 运行时部署配置错误。

    错误信息面向运维：说明「哪个前置条件没满足」+「如何修复」，
    以便在不启动子进程、不创建任务的前提下把问题暴露到 Web 请求 / CLI 层。
    """


def workflow_root() -> Path:
    """chatgpt-image 仓库根目录（绝对路径）。"""
    return Path(config.LOGO_WORKFLOW_ROOT).expanduser()


def workflow_python() -> Path:
    """chatgpt-image 独立虚拟环境的 python 可执行文件（绝对路径）。"""
    return Path(config.LOGO_WORKFLOW_PYTHON).expanduser()


def bridge_script() -> Path:
    """chatgpt-image 侧 bridge 脚本的绝对路径。"""
    return workflow_root() / BRIDGE_SCRIPT_NAME


def job_root() -> Path:
    """本项目侧存放 Logo 任务运行期文件的根目录（绝对路径）。"""
    return Path(config.LOGO_JOB_DIR).expanduser()


def bridge_timeout_seconds() -> float:
    """调用 bridge 子进程的整体超时（秒）。"""
    return float(config.LOGO_BRIDGE_TIMEOUT_SECONDS)


def validate_runtime() -> None:
    """校验 Logo 子进程运行时的部署前置条件。

    仅在 Logo 功能实际被调用时调用本函数。任一前置条件不满足即抛
    LogoRuntimeError，错误信息给出可执行的修复方法；调用方应据此直接返回可读错误，
    不创建任务、不启动子进程。校验顺序：根目录 → bridge 脚本 → python 可执行文件。
    """
    root = workflow_root()
    if not root.is_dir():
        raise LogoRuntimeError(
            f"Logo 工作流根目录不存在或不是目录：{root}\n"
            "请在同机 checkout chatgpt-image 仓库，并在本项目 .env 配置绝对路径 "
            "LOGO_WORKFLOW_ROOT=/绝对/路径/到/chatgpt-image。"
        )

    script = bridge_script()
    if not script.is_file():
        raise LogoRuntimeError(
            f"chatgpt-image 侧 bridge 脚本缺失：{script}\n"
            f"请确认 chatgpt-image 仓库根目录存在 {BRIDGE_SCRIPT_NAME}（见 "
            "plans/logo-integration/02-bridge-contract.md），并核对 LOGO_WORKFLOW_ROOT。"
        )

    py = workflow_python()
    if not py.is_file():
        raise LogoRuntimeError(
            f"chatgpt-image 虚拟环境 python 不存在：{py}\n"
            "请在 chatgpt-image 仓库创建独立虚拟环境（python -m venv .venv 并 "
            "pip install -r requirements.txt），或在 .env 配置 "
            "LOGO_WORKFLOW_PYTHON=/绝对/路径/到/python。"
        )
    if not os.access(py, os.X_OK):
        raise LogoRuntimeError(
            f"chatgpt-image 虚拟环境 python 不可执行：{py}\n"
            "请为该文件补上可执行权限（chmod +x），或在 .env 用 LOGO_WORKFLOW_PYTHON "
            "指向正确的可执行解释器。"
        )


def job_dir(job_id: str, *, create: bool = True) -> Path:
    """把 job_id 映射到 LOGO_JOB_DIR 下的受控子目录。

    job_id 必须匹配 _JOB_ID_RE（字母/数字/下划线/连字符，1~128 位）；非法值直接抛
    LogoRuntimeError。返回路径经 resolve 后二次校验必须落在受控 job 根目录内，杜绝
    任何路径穿越。create=True（默认）时按需创建目录（含父目录）。
    """
    if not isinstance(job_id, str) or not _JOB_ID_RE.match(job_id):
        raise LogoRuntimeError(
            f"非法 job_id：{job_id!r}。只允许字母、数字、下划线和连字符（1~128 位），"
            "不得包含路径分隔符或 '..'。"
        )

    base = job_root().resolve()
    target = (base / job_id).resolve()

    # 二次纵深防御：即便正则漏网，resolve 后也必须仍在受控根目录内。
    if target != base and base not in target.parents:
        raise LogoRuntimeError(
            f"job_id {job_id!r} 解析到受控目录之外：{target}（受控根：{base}）。"
        )

    if create:
        target.mkdir(parents=True, exist_ok=True)
    return target


def build_bridge_command(
    job_id: str,
    request_path: str | os.PathLike,
    events_path: str | os.PathLike,
    result_path: str | os.PathLike,
) -> list[str]:
    """拼装调用 chatgpt-image 侧 bridge 的参数列表。

    命令形如：
        [<workflow_python>, <bridge_script>,
         --request <abs>, --events <abs>, --result <abs>]

    三个 IO 路径一律转成绝对路径传入；返回 list[str] 供 subprocess 以「参数列表 +
    禁止 shell=True」的方式安全调用。本函数不做部署校验（调用方应先 validate_runtime）。
    """
    return [
        str(workflow_python()),
        str(bridge_script()),
        "--request",
        str(Path(request_path).resolve()),
        "--events",
        str(Path(events_path).resolve()),
        "--result",
        str(Path(result_path).resolve()),
    ]
