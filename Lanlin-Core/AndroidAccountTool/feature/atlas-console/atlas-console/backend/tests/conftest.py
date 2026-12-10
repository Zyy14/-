from __future__ import annotations

import os
import shutil
import tempfile

_TEST_DIR = tempfile.mkdtemp(prefix="atlas-pytest-")
os.environ["ATLAS_DB_PATH"] = os.path.join(_TEST_DIR, "atlas.db")


def pytest_sessionfinish(session, exitstatus) -> None:  # noqa: ANN001
    shutil.rmtree(_TEST_DIR, ignore_errors=True)
