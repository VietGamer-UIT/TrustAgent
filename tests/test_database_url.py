"""Database URLs as hosts hand them out, and the engine options for a serverless deploy."""

from __future__ import annotations

import pytest
from sqlalchemy.pool import NullPool

from api.app import create_app
from forensics.database.session import engine_options, normalize_db_url
from tests.conftest import make_settings

# The shape of the URL Neon's dashboard shows; the host and password are made up.
NEON = "postgresql://app:secret@ep-quiet-lake-a1b2c3-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"


def test_neon_url_is_rewritten_for_asyncpg():
    url = normalize_db_url(NEON)
    assert url.startswith("postgresql+asyncpg://app:secret@ep-quiet-lake-a1b2c3-pooler.")
    assert url.endswith("/neondb?ssl=require")


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("postgres://u:p@h/db", "postgresql+asyncpg://u:p@h/db"),
        ("postgresql+asyncpg://u:p@h:5432/db", "postgresql+asyncpg://u:p@h:5432/db"),
        ("sqlite:///./a.db", "sqlite+aiosqlite:///./a.db"),
        ("sqlite+aiosqlite:///./a.db", "sqlite+aiosqlite:///./a.db"),
    ],
)
def test_other_urls_keep_their_meaning(given, expected):
    assert normalize_db_url(given) == expected


def test_serverless_postgres_opens_a_connection_per_request_without_named_statements():
    options = engine_options(normalize_db_url(NEON), serverless=True)
    assert options["poolclass"] is NullPool
    assert options["connect_args"]["statement_cache_size"] == 0
    first, second = (options["connect_args"]["prepared_statement_name_func"]() for _ in range(2))
    assert first != second


def test_a_long_running_server_keeps_its_pool():
    assert "poolclass" not in engine_options("postgresql+asyncpg://u:p@h/db", serverless=False)
    assert engine_options("sqlite+aiosqlite:///./a.db", serverless=False) == {}


def test_serverless_refuses_sqlite(tmp_path):
    with pytest.raises(RuntimeError, match="Postgres"):
        create_app(make_settings(tmp_path, serverless=True))
