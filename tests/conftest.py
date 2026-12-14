"""Shared fixtures. Every app is built from explicit Settings: no `.env`, temp SQLite."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from forensics.config import Settings

REPO_ROOT = Path(__file__).resolve().parents[1]

KEYS = {"acme": "key-acme-0123456789", "beta": "key-beta-9876543210"}
ACME = {"X-API-Key": KEYS["acme"]}
BETA = {"X-API-Key": KEYS["beta"]}


@pytest.fixture(autouse=True)
def _no_shell_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings read the process environment too; a developer's `ALLOW_INSECURE_DEV=true` or a different
    rate limit must not change what the tests see."""
    names = {name.upper() for name in Settings.model_fields} | {"GEMINI_API_KEY", "GOOGLE_API_KEY", "VERCEL"}
    for name in names:
        monkeypatch.delenv(name, raising=False)


def make_settings(tmp_path: Path, **overrides) -> Settings:
    values = {
        "app_env": "development",
        "database_url": f"sqlite+aiosqlite:///{(tmp_path / 'audit.db').as_posix()}",
        "gemini_api_key": "",
        "trustagent_api_keys": ",".join(f"{t}:{k}" for t, k in KEYS.items()),
        "trustagent_llm_extraction": False,
        "enable_legacy_document_flow": False,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as c:
        yield c


def iter_routes(app):
    """Yield (path, methods) for every route, including routes of included routers."""
    for route in app.routes:
        if hasattr(route, "effective_route_contexts"):
            for ctx in route.effective_route_contexts():
                yield ctx.path, set(ctx.methods or ())
        else:
            yield route.path, set(getattr(route, "methods", None) or ())
