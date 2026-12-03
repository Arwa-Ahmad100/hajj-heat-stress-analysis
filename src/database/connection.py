"""PostgreSQL connection from environment settings.

Status: WRITTEN, tested by tests/test_database_connection.py (offline) and
tests/test_database_integration.py (needs TEST_DATABASE_URL).

Rules (CLAUDE.md sections 6 and 8):
    - The connection string comes only from the DATABASE_URL environment variable, read by
      src.config.load_settings. No user name, password, or host is written in the code.
    - Error messages never contain the password: the URL is redacted first.

Example (PowerShell, for the current terminal only):
    $env:DATABASE_URL = "postgresql://USER:PASSWORD@localhost:5432/hajj_heat_stress_v2"
"""

import os
from typing import Mapping, Optional
from urllib.parse import urlsplit, urlunsplit

import psycopg

from src.config import load_settings

APPLICATION_NAME = "hajj-heat-stress-analysis"
CONNECT_TIMEOUT_SECONDS = 10


class DatabaseConfigError(Exception):
    """DATABASE_URL is missing or is not a PostgreSQL URL."""


def redact_url(url: str) -> str:
    """Return the URL with the password replaced by '***' (safe to print or log)."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return "<unparseable database URL>"
    if parts.password is None:
        return url
    user = parts.username or ""
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    return urlunsplit((parts.scheme, f"{user}:***@{host}", parts.path, parts.query, parts.fragment))


def database_url(env: Optional[Mapping[str, str]] = None, variable: str = "DATABASE_URL") -> str:
    """Read the database URL from the environment (or from `env`, for tests).

    `variable` is DATABASE_URL by default. Tests use TEST_DATABASE_URL so that they can
    never write into the project database by accident.
    """
    if variable == "DATABASE_URL":
        url = load_settings(env).database_url
    else:
        url = (os.environ if env is None else env).get(variable) or None
    if url is None:
        raise DatabaseConfigError(
            f"{variable} is not set. Set it in the environment, for example "
            "postgresql://USER:PASSWORD@localhost:5432/hajj_heat_stress_v2 (see .env.example)."
        )
    if urlsplit(url).scheme not in ("postgresql", "postgres"):
        raise DatabaseConfigError(f"{variable} must start with postgresql://, got {redact_url(url)}")
    return url


def connect(url: Optional[str] = None, env: Optional[Mapping[str, str]] = None) -> psycopg.Connection:
    """Open a PostgreSQL connection.

    The caller owns the connection: use it as a context manager so that it is closed, and so
    that the work is committed on success and rolled back on error:

        with connect() as conn:
            upsert_weather_readings(conn, records)
    """
    url = url or database_url(env)
    try:
        conn = psycopg.connect(url, connect_timeout=CONNECT_TIMEOUT_SECONDS, application_name=APPLICATION_NAME)
    except psycopg.OperationalError as exc:
        # psycopg messages contain the host and user but not the password; redact anyway.
        raise psycopg.OperationalError(f"cannot connect to {redact_url(url)}: {exc}") from None
    if conn.info.parameter_status("server_encoding") == "SQL_ASCII":
        # psycopg returns text as bytes for SQL_ASCII databases, so keys like 'mina' would not match.
        conn.close()
        raise DatabaseConfigError(
            f"database {redact_url(url)} uses SQL_ASCII encoding; create it with ENCODING 'UTF8'"
        )
    return conn
