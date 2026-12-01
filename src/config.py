"""Configuration loading.

Responsibility: read settings from environment variables. No secret is hard-coded here.
Status: WRITTEN, tested by tests/test_config.py.
"""

import os
from dataclasses import dataclass
from typing import Mapping, Optional

# Timestamps are stored in UTC. The dashboard displays them in Riyadh time.
STORAGE_TIMEZONE = "UTC"
DISPLAY_TIMEZONE = "Asia/Riyadh"


@dataclass(frozen=True)
class Settings:
    database_url: Optional[str]


def load_settings(env: Optional[Mapping[str, str]] = None) -> Settings:
    """Return settings from `env`, or from os.environ when `env` is None.

    An empty DATABASE_URL is treated as not set.
    """
    source = os.environ if env is None else env
    return Settings(database_url=source.get("DATABASE_URL") or None)
