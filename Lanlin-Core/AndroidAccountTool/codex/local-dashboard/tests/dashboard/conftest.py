from __future__ import annotations

import pytest

from android_dashboard.db import Database
from android_dashboard.migrations import apply_migrations


@pytest.fixture(autouse=True)
def _block_real_feishu_notifications(monkeypatch):
    """Prevent every dashboard test from sending real Feishu messages.

    ``ForwardAlertNotifier.__init__`` calls ``load_bot_channels()`` which
    reads ``config/feishu_bots.local.json``.  On a developer machine that
    file contains live webhook URLs, so any test that exercises a
    ``ForwardTaskService`` (and doesn't manually replace the notifier)
    would push real alerts to the Feishu group — the "任务 #1 失败" ghost
    alerts the team kept seeing.
    """
    monkeypatch.setattr(
        "android_dashboard.forward_alerts.load_bot_channels", lambda: []
    )


@pytest.fixture
def database(tmp_path):
    value = Database(tmp_path / "dashboard.sqlite3")
    apply_migrations(value)
    return value
