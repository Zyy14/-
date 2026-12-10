from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = PROJECT_ROOT / "start_dashboard.command"


def test_launcher_starts_dashboard_from_project_root(tmp_path):
    capture_path = tmp_path / "launch.json"
    fake_python = tmp_path / "python"
    fake_python.write_text(
        "#!/bin/sh\n"
        "python3 -c 'import json, os, sys; "
        "json.dump({\"cwd\": os.getcwd(), \"args\": sys.argv[1:]}, "
        "open(os.environ[\"CAPTURE_PATH\"], \"w\"))' \"$@\"\n",
        encoding="utf-8",
    )
    fake_python.chmod(0o755)
    environment = os.environ.copy()
    environment.update(
        {
            "CAPTURE_PATH": str(capture_path),
            "DASHBOARD_PYTHON": str(fake_python),
            "DASHBOARD_OPEN_BROWSER": "0",
        }
    )

    result = subprocess.run(
        [str(LAUNCHER)],
        cwd=tmp_path,
        env=environment,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    launched = json.loads(capture_path.read_text(encoding="utf-8"))
    assert launched == {
        "cwd": str(PROJECT_ROOT),
        "args": [
            "-m",
            "android_dashboard",
            "serve",
            "--db",
            str(PROJECT_ROOT / "local_data/dashboard.sqlite3"),
            "--host",
            "127.0.0.1",
            "--port",
            "8765",
        ],
    }
