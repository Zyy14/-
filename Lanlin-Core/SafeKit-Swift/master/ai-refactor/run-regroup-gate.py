#!/usr/bin/env python3
"""已合并到 run.py；保留兼容旧参数名。"""
import subprocess
import sys
from pathlib import Path


def _translate(argv: list[str]) -> list[str]:
    out = ["--regroup-gate-only"]
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--start-from", "--gate-start-from") and i + 1 < len(argv):
            out.extend(["--gate-start-from", argv[i + 1]])
            i += 2
        elif a in ("--seeds", "--gate-seeds") and i + 1 < len(argv):
            out.extend(["--gate-seeds", argv[i + 1]])
            i += 2
        elif a in ("-s", "--seed-count") and i + 1 < len(argv):
            out.extend(["--seed-count", argv[i + 1]])
            i += 2
        elif a in ("--no-fix", "--gate-no-fix"):
            out.append("--gate-no-fix")
            i += 1
        elif a == "--max-rounds" and i + 1 < len(argv):
            out.extend(["--gate-max-rounds", argv[i + 1]])
            i += 2
        else:
            out.append(a)
            i += 1
    return out


if __name__ == "__main__":
    run_py = Path(__file__).resolve().parent / "run.py"
    sys.exit(subprocess.call([sys.executable, str(run_py), *_translate(sys.argv[1:])]))
