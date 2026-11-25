"""Default dates use market calendar/source release rules, never stored coverage."""

from datetime import UTC, date, datetime, time

import pytest

from qtrade_data_core.default_range import natural_year_range
from qtrade_data_core.ports import DataFailure


def calculate(now, days):
    return natural_year_range(
        now,
        days,
        timezone="Asia/Shanghai",
        release_time=time(17, 10),
        basis="fixture:documented close publication",
    )


def test_release_boundary_weekend_and_holiday():
    days = (date(2026, 9, 30), date(2026, 10, 9), date(2026, 10, 12))
    before = calculate(datetime(2026, 10, 12, 9, 9, tzinfo=UTC), days)
    after = calculate(datetime(2026, 10, 12, 9, 10, tzinfo=UTC), days)
    assert before.last == date(2026, 10, 9) and after.last == date(2026, 10, 12)
    assert calculate(datetime(2026, 10, 4, 12, tzinfo=UTC), days).last == date(2026, 9, 30)
    assert calculate(datetime(2026, 10, 11, 12, tzinfo=UTC), days).last == date(2026, 10, 9)
    assert after.first == date(2025, 10, 13)
    assert after.end.date() == date(2026, 10, 13)


def test_leap_calendar_year_and_missing_calendar():
    result = calculate(datetime(2024, 2, 28, 12, tzinfo=UTC), (date(2024, 2, 28),))
    assert result.end.date() == date(2024, 2, 29) and result.first == date(2023, 2, 28)
    with pytest.raises(DataFailure, match="unavailable"):
        calculate(datetime(2026, 1, 1, tzinfo=UTC), ())
    with pytest.raises(ValueError):
        calculate(datetime(2026, 1, 1), ())


def test_next_day_publication_preserves_observation_dates_across_year_end():
    days = (date(2025, 12, 30), date(2025, 12, 31), date(2026, 1, 5))

    def default(at):
        return natural_year_range(
            at,
            days,
            timezone="Asia/Shanghai",
            release_time=time(1),
            release_day_offset=1,
            basis="fixture:next-day estimate",
        )

    before = default(datetime(2025, 12, 31, 16, 59, tzinfo=UTC))
    after = default(datetime(2025, 12, 31, 17, tzinfo=UTC))
    assert before.last == date(2025, 12, 30)
    assert after.last == date(2025, 12, 31)
    assert after.first == date(2025, 1, 1)
    assert after.expected_available_at.isoformat() == "2026-01-01T01:00:00+08:00"
    assert after.end.isoformat() == "2026-01-01T00:00:00+08:00"
    assert default(datetime(2026, 1, 4, tzinfo=UTC)).last == date(2025, 12, 31)


@pytest.mark.parametrize("offset", [-1, 8, True, 0.5])
def test_invalid_publication_offsets_rejected(offset):
    with pytest.raises(ValueError, match="publication day offset"):
        natural_year_range(
            datetime(2026, 1, 1, tzinfo=UTC),
            (date(2025, 12, 31),),
            timezone="Asia/Shanghai",
            release_time=time(1),
            basis="fixture",
            release_day_offset=offset,
        )
