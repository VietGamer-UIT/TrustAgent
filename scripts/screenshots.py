"""Regenerate docs/screenshots/: start the API (production mode, throwaway DB) and the built UI, then capture the
main states at 1440 px and 375 px with Playwright (Frontend/scripts/screenshots.mjs).

Usage: python scripts/screenshots.py [--channel msedge]   (no channel = Playwright's own Chromium,
installed once with `npx playwright install chromium` in Frontend/)
"""

from __future__ import annotations

import argparse
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify import ROOT, _api_server, _free_port, _stop_tree, _wait_for  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--channel", default="", help="installed browser to drive, e.g. msedge or chrome")
    args = parser.parse_args()
    npm, node = shutil.which("npm"), shutil.which("node")
    if not npm or not node:
        print("npm and node are required")
        return 1
    fe = ROOT / "Frontend"
    with tempfile.TemporaryDirectory(prefix="ta-shots-", ignore_cleanup_errors=True) as tmp:
        key = secrets.token_urlsafe(24)
        with _api_server(sys.executable, Path(tmp), key, "screenshots", rate_limit=1000) as api:
            if api is None:
                return 1
            password = secrets.token_urlsafe(16)
            port = _free_port()
            env = {
                **os.environ,
                "BACKEND_URL": api,
                "BACKEND_API_KEY": key,
                "BASIC_AUTH_USER": "shots",
                "BASIC_AUTH_PASSWORD": password,
                "PORT": str(port),
                "UI_WRITES_PER_MINUTE": "1000",
            }
            if subprocess.run([npm, "run", "build"], cwd=fe, env=env).returncode != 0:
                return 1
            ui = subprocess.Popen([npm, "start"], cwd=fe, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                if not _wait_for(f"http://127.0.0.1:{port}/healthz"):
                    print("the UI did not start")
                    return 1
                shot_env = {
                    **os.environ,
                    "SHOT_BASE": f"http://127.0.0.1:{port}",
                    "SHOT_USER": "shots",
                    "SHOT_PASSWORD": password,
                    "SHOT_CHANNEL": args.channel,
                }
                return subprocess.run([node, "scripts/screenshots.mjs"], cwd=fe, env=shot_env).returncode
            finally:
                _stop_tree(ui)


if __name__ == "__main__":
    sys.exit(main())
