"""Documented Hajj seasons and their time windows.

Status: TESTED (tests/test_hajj_seasons.py). Dates checked against sources on 2026-12-01.

Each season covers 8 to 13 Dhu al-Hijjah as LOCAL days in Asia/Riyadh.
Derivation (also in docs/model_selection.md, section 1):
    - Day of Arafah (9 Dhu al-Hijjah): Saudi Supreme Court announcement, reported by
      Saudi Gazette citing the Saudi Press Agency. It agrees with the Umm al-Qura calendar
      (van Gent table: 10 Dhu al-Hijjah = the day after Arafah).
    - 8 and 13 Dhu al-Hijjah: derived by day count from the announced first day of
      Dhu al-Hijjah. They are not quoted from an announcement.

The window is converted to UTC by Python's zoneinfo (IANA time zone database, provided on
Windows by the `tzdata` package). Local midnight in Riyadh (UTC+3) is 21:00 UTC on the
previous day.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Tuple
from zoneinfo import ZoneInfo

LOCAL_TIMEZONE_NAME = "Asia/Riyadh"
LOCAL_TZ = ZoneInfo(LOCAL_TIMEZONE_NAME)
UMM_AL_QURA_SOURCE = "https://webspace.science.uu.nl/~gent0113/islam/ummalqura_principal.htm"


@dataclass(frozen=True)
class HajjSeason:
    key: str
    hijri_year: int
    first_dhu_al_hijjah: date
    day_of_arafah: date
    local_start: date  # 8 Dhu al-Hijjah, inclusive
    local_end: date  # 13 Dhu al-Hijjah, inclusive
    announcement_source: str
    derivation: str


_DERIVATION = (
    "Day of Arafah and 1 Dhu al-Hijjah from the Saudi Supreme Court announcement; "
    "8 and 13 Dhu al-Hijjah derived by day count; agrees with the Umm al-Qura calendar."
)

SEASONS = {
    "1444": HajjSeason(
        key="1444",
        hijri_year=1444,
        first_dhu_al_hijjah=date(2023, 6, 19),
        day_of_arafah=date(2023, 6, 27),
        local_start=date(2023, 6, 26),
        local_end=date(2023, 7, 1),
        announcement_source="https://saudigazette.com.sa/article/633482",
        derivation=_DERIVATION,
    ),
    "1445": HajjSeason(
        key="1445",
        hijri_year=1445,
        first_dhu_al_hijjah=date(2024, 6, 7),
        day_of_arafah=date(2024, 6, 15),
        local_start=date(2024, 6, 14),
        local_end=date(2024, 6, 19),
        announcement_source="https://saudigazette.com.sa/article/643395",
        derivation=_DERIVATION,
    ),
    "1446": HajjSeason(
        key="1446",
        hijri_year=1446,
        first_dhu_al_hijjah=date(2025, 5, 28),
        day_of_arafah=date(2025, 6, 5),
        local_start=date(2025, 6, 4),
        local_end=date(2025, 6, 9),
        announcement_source="https://saudigazette.com.sa/article/652200",
        derivation=_DERIVATION,
    ),
}


def dhu_al_hijjah_day(season: HajjSeason, day: date) -> int:
    """Day number within Dhu al-Hijjah for a local Gregorian date (1 = first day)."""
    return (day - season.first_dhu_al_hijjah).days + 1


def local_window_utc(local_start: date, local_end: date) -> Tuple[datetime, datetime]:
    """UTC bounds for whole local days in Riyadh: [start, end) with end exclusive."""
    if local_end < local_start:
        raise ValueError(f"local_end {local_end} is before local_start {local_start}")
    start_local = datetime.combine(local_start, time(0, 0), tzinfo=LOCAL_TZ)
    end_local = datetime.combine(local_end + timedelta(days=1), time(0, 0), tzinfo=LOCAL_TZ)
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


def api_date_range(start_utc: datetime, end_utc: datetime) -> Tuple[date, date]:
    """The UTC calendar dates the API must return to cover [start_utc, end_utc)."""
    last_hour = end_utc - timedelta(hours=1)
    return start_utc.date(), last_hour.date()


def expected_hours(start_utc: datetime, end_utc: datetime) -> int:
    return int((end_utc - start_utc).total_seconds() // 3600)


def season_window_utc(season: HajjSeason) -> Tuple[datetime, datetime]:
    return local_window_utc(season.local_start, season.local_end)
