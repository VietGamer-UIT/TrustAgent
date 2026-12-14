"""Repo-level invariants that are cheap to check and easy to break by accident."""

from __future__ import annotations

import ast
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
# Last commit on main before the v2 refactor; commits after it must follow the commit rules.
REFACTOR_FLOOR = "41f9be5"


def tracked_files() -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    return [p for p in out.decode("utf-8").split("\0") if p and (ROOT / p).exists()]


def runtime_python_files() -> list[Path]:
    return [ROOT / p for p in tracked_files() if p.startswith("Backend/") and p.endswith(".py")]


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def test_no_runtime_module_imports_the_old_gemini_sdk():
    offenders = [
        str(p.relative_to(ROOT))
        for p in runtime_python_files()
        if any(m == "google.generativeai" or m.startswith("google.generativeai.") for m in imported_modules(p))
        # also catches importlib.import_module("google.generativeai") and similar
        or "generativeai" in p.read_text(encoding="utf-8")
    ]
    assert offenders == []
    for req in ("Backend/requirements.txt", "requirements-dev.txt"):
        assert "google-generativeai" not in requirement_names(ROOT / req)


RUNTIME_DENYLIST = {
    "playwright",
    "sentence-transformers",
    "datasets",
    "torch",
    "chromadb",
    "transformers",
    "google-generativeai",
    "langgraph",
    "langchain",
    "langchain-core",
}


def requirement_names(path: Path) -> set[str]:
    names = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        names.add(re.split(r"[<>=!~\[; ]", line, maxsplit=1)[0].lower().replace("_", "-"))
    return names


def test_runtime_requirements_stay_lean():
    assert requirement_names(ROOT / "Backend/requirements.txt") & RUNTIME_DENYLIST == set()


COMPETITION_PATH = re.compile(
    r"(^|/)(pipelines|submissions?|predictions?)(/|$)|\.(parquet|safetensors|pkl|npy|faiss)$", re.IGNORECASE
)


def test_no_competition_code_or_data_is_tracked():
    assert [p for p in tracked_files() if COMPETITION_PATH.search(p)] == []


def test_nothing_references_the_removed_pipelines_dir():
    this_file = Path(__file__).resolve()
    offenders = []
    for rel in tracked_files():
        path = ROOT / rel
        if path.resolve() == this_file or rel.startswith((".claude/skills/", "tests/baseline/")):
            continue
        if path.suffix not in {".py", ".md", ".yml", ".yaml", ".toml", ".ts", ".tsx", ".js", ".json", ".txt"}:
            continue
        if "pipelines/" in path.read_text(encoding="utf-8", errors="replace"):
            offenders.append(rel)
    assert offenders == []


def test_skills_lock_matches_tracked_skill_files():
    lock = json.loads((ROOT / "skills-lock.json").read_text(encoding="utf-8"))["skills"]
    tracked = {p for p in tracked_files() if p.startswith(".claude/skills/") and p.endswith("/SKILL.md")}
    assert {entry["file"] for entry in lock.values()} == tracked
    for name, entry in lock.items():
        digest = hashlib.sha256((ROOT / entry["file"]).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        assert digest == entry["sha256"], f"{name}: SKILL.md changed, rerun scripts/update_skills_lock.py"


def test_personal_writing_skill_is_not_tracked():
    assert not [p for p in tracked_files() if "viet-van-tu-nhien" in p]


def test_commits_carry_no_tool_attribution():
    probe = subprocess.run(["git", "cat-file", "-e", REFACTOR_FLOOR], cwd=ROOT, capture_output=True)
    if probe.returncode != 0:
        pytest.fail(f"history before {REFACTOR_FLOOR} is missing; clone with full history (fetch-depth: 0)")
    log = subprocess.run(
        ["git", "log", f"{REFACTOR_FLOOR}..HEAD", "--format=%H%n%B%n--end--"],
        cwd=ROOT,
        capture_output=True,
        check=True,
        text=True,
        encoding="utf-8",
    ).stdout
    bad = re.compile(r"co-authored-by:|generated with|\bclaude\b", re.IGNORECASE)
    offenders = [block.split("\n", 1)[0] for block in log.split("--end--") if bad.search(block)]
    assert offenders == []


_SUBJECT = re.compile(r"^(feat|fix|refactor|docs|test|chore|ci|build|perf|style)(\([a-z0-9-]+\))?: \S")


def test_commit_subjects_follow_the_convention():
    probe = subprocess.run(["git", "cat-file", "-e", REFACTOR_FLOOR], cwd=ROOT, capture_output=True)
    if probe.returncode != 0:
        pytest.fail(f"history before {REFACTOR_FLOOR} is missing; clone with full history (fetch-depth: 0)")
    subjects = subprocess.run(
        ["git", "log", f"{REFACTOR_FLOOR}..HEAD", "--no-merges", "--format=%s"],
        cwd=ROOT,
        capture_output=True,
        check=True,
        text=True,
        encoding="utf-8",
    ).stdout.splitlines()
    offenders = [s for s in subjects if not _SUBJECT.match(s)]
    assert offenders == [], "commit subjects must read 'type(scope): subject', e.g. 'fix(api): ...'"


def _example_vars(path: Path) -> set[str]:
    return set(re.findall(r"^([A-Z][A-Z0-9_]*)=", path.read_text(encoding="utf-8"), re.M))


# Set by the hosting platform itself, never by the operator.
PLATFORM_SET = {"VERCEL"}


def test_env_example_lists_every_backend_setting():
    from forensics.config import Settings

    names: set[str] = set()
    for name, field in Settings.model_fields.items():
        choices = getattr(field.validation_alias, "choices", None)
        names.update(str(c).upper() for c in choices) if choices else names.add(name.upper())
    assert names - PLATFORM_SET - _example_vars(ROOT / ".env.example") == set()


def test_frontend_env_example_lists_every_server_variable():
    used: set[str] = set()
    for p in tracked_files():
        if p.startswith("Frontend/") and p.endswith((".ts", ".tsx", ".js")):
            used.update(re.findall(r"process\.env\.([A-Z][A-Z0-9_]*)", (ROOT / p).read_text(encoding="utf-8")))
    used -= {"NODE_ENV", "NEXT_RUNTIME"} | PLATFORM_SET  # set by Node, Next.js or Vercel, not by the operator
    assert not {v for v in used if v.startswith("NEXT_PUBLIC_")}, "the browser bundle must not read env vars"
    assert used - _example_vars(ROOT / "Frontend" / ".env.local.example") == set()


def test_api_reference_is_generated_from_the_code(tmp_path):
    import sys

    from fastapi.routing import APIRoute

    from api.app import create_app
    from tests.conftest import make_settings

    sys.path.insert(0, str(ROOT / "scripts"))
    import gen_api_docs

    doc = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    assert doc == gen_api_docs.render(), "docs/API.md is stale: run python scripts/gen_api_docs.py"

    app = create_app(make_settings(tmp_path, enable_legacy_document_flow=True))
    for route in app.routes:
        if isinstance(route, APIRoute) and route.include_in_schema:
            for method in route.methods - {"HEAD"}:
                assert f"### `{method} {route.path}`" in doc


def test_readmes_state_the_real_rule_count_and_accuracy_gate():
    import importlib.util

    from forensics.rules.catalog import ALL_CHECKS

    spec = importlib.util.spec_from_file_location("verify", ROOT / "scripts" / "verify.py")
    verify = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verify)
    gate = f"{verify.GOLDEN_MIN_ACCURACY:.2f}"
    golden = (ROOT / "tests" / "fixtures" / "golden_cases.jsonl").read_text(encoding="utf-8")
    cases = sum(1 for line in golden.splitlines() if '"id"' in line)
    en = (ROOT / "README.md").read_text(encoding="utf-8")
    vi = (ROOT / "README.vi.md").read_text(encoding="utf-8")
    stated = re.findall(r"(\d+) rules", en) + re.findall(r"(\d+) quy tắc", vi)
    assert stated and set(stated) == {str(len(ALL_CHECKS))}, stated
    assert f"below {gate}" in en and f"({gate.replace('.', ',')})" in vi
    assert f"of {cases} are correct" in en and f"/{cases} ca" in vi


# A *.onrender.com name is first come, first served: once a service is deleted, someone else can take it.
_FIXED_RENDER_HOST = re.compile(r"\b[a-z0-9][a-z0-9-]*\.onrender\.com\b", re.IGNORECASE)


def test_no_fixed_render_host_is_written_into_the_repo():
    # docs/HANDOFF.md explains which address must not be used; nothing else may name one.
    hits = [
        path
        for path in tracked_files()
        if path != "docs/HANDOFF.md"
        and _FIXED_RENDER_HOST.search((ROOT / path).read_bytes().decode("utf-8", errors="ignore"))
    ]
    assert hits == []


def test_vercel_projects_run_next_to_each_other_and_the_api_entrypoint_exists():
    # Two Vercel projects from this repo: Root Directory "Backend" (FastAPI) and "Frontend" (Next.js).
    api = json.loads((ROOT / "Backend" / "vercel.json").read_text(encoding="utf-8"))
    web = json.loads((ROOT / "Frontend" / "vercel.json").read_text(encoding="utf-8"))
    # Same region, so the UI's server-side call to the API stays short; Neon's database goes in Singapore too.
    assert api["regions"] == web["regions"] == ["sin1"]
    # Vercel loads `app` from the file the functions entry names, and installs from the requirements next to it.
    assert list(api["functions"]) == ["main.py"]
    assert re.search(r"^app = ", (ROOT / "Backend" / "main.py").read_text(encoding="utf-8"), re.MULTILINE)
    assert "fastapi" in requirement_names(ROOT / "Backend" / "requirements.txt")
    # Vercel's Python runtime starts at 3.12; the lock, CI and Docker use the same version.
    assert (ROOT / "Backend" / ".python-version").read_text(encoding="utf-8").strip() == "3.12"


def test_smoke_script_needs_an_explicit_url():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "smoke_prod.py"), "--wait", "0"], capture_output=True, text=True
    )
    assert result.returncode == 2 and "base_url" in result.stderr
