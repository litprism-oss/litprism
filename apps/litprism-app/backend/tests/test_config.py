"""Deployment settings — Postgres URL normalisation, CORS origins, pooler-safe engine."""

import pytest
from config import Settings
from db.engine import _engine_kwargs


@pytest.mark.parametrize(
    "raw",
    [
        "postgres://u:p@db.example.com:6543/postgres",
        "postgresql://u:p@db.example.com:6543/postgres",
    ],
)
def test_plain_postgres_url_gets_asyncpg_driver(raw):
    s = Settings(database_url=raw)
    assert s.database_url == "postgresql+asyncpg://u:p@db.example.com:6543/postgres"


def test_asyncpg_and_sqlite_urls_are_left_alone():
    asyncpg_url = "postgresql+asyncpg://u:p@localhost/litprism"
    assert Settings(database_url=asyncpg_url).database_url == asyncpg_url
    sqlite_url = "sqlite+aiosqlite:///./litprism.db"
    assert Settings(database_url=sqlite_url).database_url == sqlite_url


def test_cors_origins_default_is_wildcard():
    assert Settings().cors_origin_list == ["*"]


def test_cors_origins_parses_comma_separated_list():
    s = Settings(cors_origins=" https://a.example.com , https://b.example.com ,")
    assert s.cors_origin_list == ["https://a.example.com", "https://b.example.com"]


PREVIEW_REGEX = r"https://litprism-[a-z0-9-]+\.vercel\.app"


def test_cors_origin_regex_default_is_off():
    assert Settings().cors_kwargs["allow_origin_regex"] is None


def _cors_app(settings: Settings):
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.add_middleware(CORSMiddleware, **settings.cors_kwargs)

    @app.get("/ping")
    def ping():
        return {"ok": True}

    return TestClient(app)


@pytest.mark.parametrize(
    ("origin", "allowed"),
    [
        ("https://litprism.org", True),  # listed exactly
        ("https://litprism-git-feat-ui-shell-team.vercel.app", True),  # preview, via regex
        ("https://evil.vercel.app", False),
        ("https://litprism-x.vercel.app.evil.com", False),  # regex must match the whole origin
    ],
)
def test_cors_allows_listed_origins_and_previews(origin, allowed):
    settings = Settings(cors_origins="https://litprism.org", cors_origin_regex=PREVIEW_REGEX)
    client = _cors_app(settings)
    r = client.get("/ping", headers={"Origin": origin})
    assert (r.headers.get("access-control-allow-origin") == origin) is allowed
    if allowed:
        assert r.headers.get("access-control-allow-credentials") == "true"


def test_pooler_safe_kwargs_only_for_asyncpg():
    assert _engine_kwargs("sqlite+aiosqlite:///./x.db") == {}
    kwargs = _engine_kwargs("postgresql+asyncpg://u:p@h/db")
    assert kwargs["connect_args"]["statement_cache_size"] == 0
    # SQLAlchemy's asyncpg dialect has its own prepared-statement cache (default 100). Left on,
    # a statement prepared on one pooled connection is replayed on another behind Supabase's
    # pooler: "prepared statement ... does not exist", a 500 on ~40% of requests under load.
    assert kwargs["connect_args"]["prepared_statement_cache_size"] == 0
    assert kwargs["connect_args"]["prepared_statement_name_func"]() != (
        kwargs["connect_args"]["prepared_statement_name_func"]()
    )
