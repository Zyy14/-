from __future__ import annotations

import pytest

from android_dashboard.db import Database
from android_dashboard.migrations import apply_migrations


@pytest.fixture
def database(tmp_path):
    value = Database(tmp_path / "dashboard.sqlite3")
    apply_migrations(value)
    return value
