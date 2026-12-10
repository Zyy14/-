#!/usr/bin/env python3
"""Launch the keep-alive DUNS resume runner for a batch master table."""
from __future__ import annotations

import os
import sys

DUNS_DIR = "/Users/yangyuxin/Desktop/邓白氏查询"
DEFAULT_EXCEL = (
    "/Users/yangyuxin/Desktop/料子处理/output/"
    "证件信息_外部验证_9月第二批次_20260909.xlsx"
)

os.chdir(DUNS_DIR)
if DUNS_DIR not in sys.path:
    sys.path.insert(0, DUNS_DIR)

import resume_fetch_then_continue as r  # noqa: E402

r.EXCEL = os.environ.get("DUNS_EXCEL", DEFAULT_EXCEL)
r.main()
