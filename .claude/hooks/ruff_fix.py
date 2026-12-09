"""PostToolUse hook: run `ruff check --fix` and `ruff format` on the Python file just edited.

Prefers the ruff inside a project venv (.venv*/) so the pinned version is used; falls back to PATH.
Never blocks the edit: problems ruff cannot fix are printed to stderr for the agent to see.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def find_ruff() -> str | None:
    for venv in sorted(ROOT.glob(".venv*")):
        for rel in ("Scripts/ruff.exe", "bin/ruff"):
            if (venv / rel).is_file():
                return str(venv / rel)
    return shutil.which("ruff")


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    file_path = (payload.get("tool_input") or {}).get("file_path") or ""
    path = Path(file_path).resolve()
    if path.suffix != ".py" or not path.is_file() or not path.is_relative_to(ROOT):
        return 0
    ruff = find_ruff()
    if ruff is None:
        print("ruff hook: ruff not found, skipped", file=sys.stderr)
        return 0
    subprocess.run([ruff, "check", "--fix", "--quiet", str(path)], cwd=ROOT)
    subprocess.run([ruff, "format", "--quiet", str(path)], cwd=ROOT)
    left = subprocess.run([ruff, "check", "--quiet", str(path)], cwd=ROOT, capture_output=True, text=True)
    if left.returncode:
        print(left.stdout[-2000:], file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
