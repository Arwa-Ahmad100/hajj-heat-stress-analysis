"""Offline tests for src/database/connection.py. No database is needed."""

import psycopg
import pytest

from src.database.connection import DatabaseConfigError, connect, database_url, redact_url

URL = "postgresql://member2:s3cret-pw@localhost:5432/hajj_heat_stress_v2"


def test_redact_url_hides_password_and_keeps_the_rest():
    assert redact_url(URL) == "postgresql://member2:***@localhost:5432/hajj_heat_stress_v2"


def test_redact_url_without_password_is_unchanged():
    assert redact_url("postgresql://localhost/db") == "postgresql://localhost/db"


def test_database_url_read_from_environment_mapping():
    assert database_url({"DATABASE_URL": URL}) == URL


def test_missing_database_url_raises_clear_error():
    with pytest.raises(DatabaseConfigError, match="DATABASE_URL is not set"):
        database_url({})


def test_empty_database_url_is_missing():
    with pytest.raises(DatabaseConfigError):
        database_url({"DATABASE_URL": ""})


def test_non_postgresql_url_rejected_without_showing_password():
    with pytest.raises(DatabaseConfigError) as info:
        database_url({"DATABASE_URL": "mysql://user:s3cret-pw@localhost/db"})
    assert "s3cret-pw" not in str(info.value)


def test_test_variable_is_separate_from_project_database():
    env = {"DATABASE_URL": URL, "TEST_DATABASE_URL": "postgresql://t@localhost/test_db"}
    assert database_url(env, variable="TEST_DATABASE_URL") == "postgresql://t@localhost/test_db"
    with pytest.raises(DatabaseConfigError, match="TEST_DATABASE_URL is not set"):
        database_url({"DATABASE_URL": URL}, variable="TEST_DATABASE_URL")


def test_connection_error_does_not_contain_password():
    # Port 1 on the local machine: refused at once, no external network is used.
    with pytest.raises(psycopg.OperationalError) as info:
        connect("postgresql://member2:s3cret-pw@127.0.0.1:1/db")
    assert "s3cret-pw" not in str(info.value)
    assert "member2:***@127.0.0.1:1" in str(info.value)
