from __future__ import annotations

import re
from pathlib import Path

# GGT-1409.zip / GGT-1409-严俊.zip / GGT-1409-严俊 / GG-69
_ZIP_NUM = re.compile(r"(?i)^GG(T?)-(\d+)")


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _consider_name(name: str, state: dict) -> None:
    m = _ZIP_NUM.match(name)
    if not m:
        return
    state["count"] += 1
    letter, num_s = m.group(1), m.group(2)
    n = int(num_s, 10)
    if n > state["max_n"]:
        state["max_n"] = n
    if letter.upper() == "T":
        state["saw_t"] = True


def scan_max_zip_number(
    zip_dir: Path | None = None,
    material_root: Path | None = None,
) -> dict:
    """
    从压缩zip 里的包名，以及料子资源下已整理的 GGT-* 文件夹名，
    取最大编号，建议下一个 --start。
    """
    root = zip_dir if zip_dir is not None else _project_root() / "压缩zip"
    mats = material_root if material_root is not None else _project_root() / "料子资源"
    state = {"max_n": 0, "saw_t": False, "count": 0}

    if root.is_dir():
        for p in root.iterdir():
            _consider_name(p.name, state)

    if mats.is_dir():
        for p in mats.rglob("*"):
            if p.is_dir():
                _consider_name(p.name, state)

    max_n = state["max_n"]
    next_n = max_n + 1 if max_n > 0 else 1
    if max_n == 0:
        zip_start = "t1"
    elif state["saw_t"]:
        zip_start = f"t{next_n}"
    else:
        zip_start = str(next_n)

    return {
        "zip_start": zip_start,
        "max_seen": max_n,
        "count": state["count"],
        "zip_dir": str(root),
    }
