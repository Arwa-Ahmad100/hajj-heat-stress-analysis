from src.config import DISPLAY_TIMEZONE, STORAGE_TIMEZONE, load_settings


def test_database_url_read_from_mapping():
    settings = load_settings({"DATABASE_URL": "postgresql://u:p@localhost:5432/db"})
    assert settings.database_url == "postgresql://u:p@localhost:5432/db"


def test_missing_database_url_is_none():
    assert load_settings({}).database_url is None


def test_empty_database_url_is_treated_as_missing():
    assert load_settings({"DATABASE_URL": ""}).database_url is None


def test_timezone_policy():
    assert STORAGE_TIMEZONE == "UTC"
    assert DISPLAY_TIMEZONE == "Asia/Riyadh"
