"""Intraday policy: session eligibility, completed-bar lag gate, budget estimate."""

from datetime import UTC, date, datetime, time
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from test_collection_schedules import draft

from qtrade_data_contracts.schedules import MarketScheduleSelection
from qtrade_data_core.ports import DataFailure
from qtrade_data_core.schedule_policy import (
    CompletedBarLag,
    IntradayBarSchedulePolicy,
    intraday_daily_requests,
)

ZONE = ZoneInfo("Asia/Shanghai")
SESSIONS = ((time(9, 30), time(11, 30)), (time(13, 0), time(15, 0)))
TRADING_DAYS = (date(2026, 10, 9), date(2026, 10, 12))
DEFAULT_LAG = CompletedBarLag(120, "fixture lag evidence")


class SessionFixture:
    def __init__(self, lag: CompletedBarLag | None = DEFAULT_LAG):
        self.lag = lag

    def trading_days(self, year):
        return TRADING_DAYS

    def sessions(self, day):
        return SESSIONS if day in TRADING_DAYS else ()

    def completed_bar_lag(self, source, granularity):
        return self.lag


def intraday_draft(**changes):
    values = dict(
        cadence="intraday",
        interval_minutes=5,
        local_time=time(9, 30),
        lookback_days=1,
        selection=MarketScheduleSelection(
            kind="market",
            source="mairui.history.bars",
            dataset_kind="bars",
            granularity="5m",
            instrument_ids=("600519.SH",),
        ),
    )
    values.update(changes)
    return draft(**values)


def test_holiday_and_out_of_session_slots_skip_without_request():
    policy = IntradayBarSchedulePolicy(SessionFixture())
    value = intraday_draft()
    for instant in (
        datetime(2026, 10, 10, 10, 5, tzinfo=ZONE),  # Saturday, not a trading day
        datetime(2026, 10, 9, 9, 25, tzinfo=ZONE),  # pre-open
        datetime(2026, 10, 9, 11, 35, tzinfo=ZONE),  # lunch break
        datetime(2026, 10, 9, 12, 0, tzinfo=ZONE),  # lunch break
        datetime(2026, 10, 9, 15, 5, tzinfo=ZONE),  # post-close
    ):
        assert policy.prepare(value, uuid4(), instant, instant) is None


def test_post_close_tail_collects_final_bar_only_within_lag():
    policy = IntradayBarSchedulePolicy(SessionFixture())
    value = intraday_draft()
    # 15:01: cutoff(14:59) has no new bar beyond 14:55, so the slot is skipped.
    early = datetime(2026, 10, 9, 15, 1, tzinfo=ZONE)
    assert policy.prepare(value, uuid4(), early, early) is None
    # 15:02 == close+lag: the final 14:55-15:00 bar is now collectible.
    final = datetime(2026, 10, 9, 15, 2, tzinfo=ZONE)
    decision = policy.prepare(value, uuid4(), final, final)
    assert decision is not None
    assert decision.dispatch.request.end == datetime(2026, 10, 9, 7, 0, tzinfo=UTC)
    # After the tail the post-close slot is a normal skip again.
    late = datetime(2026, 10, 9, 15, 2, 30, tzinfo=ZONE)
    assert policy.prepare(value, uuid4(), late, late) is None


def test_completed_bar_end_respects_measured_lag():
    policy = IntradayBarSchedulePolicy(SessionFixture())
    value = intraday_draft()
    due = datetime(2026, 10, 9, 10, 5, tzinfo=ZONE)
    decision = policy.prepare(value, uuid4(), due, due)
    assert decision is not None
    request = decision.dispatch.request
    # now 10:05 minus 120s lag = 10:03; grid floor -> 10:00 bar end.
    assert request.end.astimezone(ZONE) == datetime(2026, 10, 9, 10, 0, tzinfo=ZONE)
    assert request.start.astimezone(ZONE) == datetime(2026, 10, 8, 10, 0, tzinfo=ZONE)
    assert request.mode == "missing"
    assert request.stage == "provisional"
    assert decision.policy_version == "intraday-bar-completed.v1"
    assert decision.basis == "fixture lag evidence"


def test_slot_before_lag_release_skips():
    policy = IntradayBarSchedulePolicy(SessionFixture(CompletedBarLag(400, "fixture slow lag")))
    value = intraday_draft()
    due = datetime(2026, 10, 9, 10, 0, tzinfo=ZONE)
    # cutoff 09:53:20 floors to 09:50, before this slot's new bar end 09:55.
    assert policy.prepare(value, uuid4(), due, due) is None


def test_missing_lag_evidence_blocks_enable_and_prepare():
    policy = IntradayBarSchedulePolicy(SessionFixture(lag=None))
    value = intraday_draft()
    with pytest.raises(DataFailure, match="unverified"):
        policy.validate(value, datetime(2026, 10, 9, 10, 5, tzinfo=ZONE))
    with pytest.raises(DataFailure, match="unverified"):
        policy.prepare(value, uuid4(), *([datetime(2026, 10, 9, 10, 5, tzinfo=ZONE)] * 2))


def test_cadence_faster_than_bar_period_rejected():
    policy = IntradayBarSchedulePolicy(SessionFixture())
    value = intraday_draft(interval_minutes=1)
    with pytest.raises(DataFailure, match="unsupported"):
        policy.validate(value, datetime(2026, 10, 9, 10, 5, tzinfo=ZONE))


def test_intraday_lookback_is_bounded():
    policy = IntradayBarSchedulePolicy(SessionFixture())
    value = intraday_draft(lookback_days=30)
    with pytest.raises(DataFailure, match="unsupported"):
        policy.validate(value, datetime(2026, 10, 9, 10, 5, tzinfo=ZONE))


def test_daily_policy_still_rejects_intraday_draft():
    from qtrade_data_core.default_range import natural_year_range
    from qtrade_data_core.schedule_policy import DailyPriceSchedulePolicy

    class PublicationFixture:
        def default_range(self, source, granularity, now):
            return natural_year_range(
                now,
                TRADING_DAYS,
                timezone="Asia/Shanghai",
                release_time=time(17, 10),
                basis="fixture",
            )

    with pytest.raises(DataFailure, match="unsupported"):
        DailyPriceSchedulePolicy(PublicationFixture()).prepare(
            intraday_draft(), uuid4(), *([datetime(2026, 10, 9, 17, 15, tzinfo=ZONE)] * 2)
        )


def test_composite_routes_by_cadence():
    from test_schedule_policy import PublicationFixture

    from qtrade_data_core.schedule_policy import CompositeSchedulePolicy, DailyPriceSchedulePolicy

    now = datetime(2026, 10, 9, 10, 5, tzinfo=ZONE)
    intraday = IntradayBarSchedulePolicy(SessionFixture())
    composite = CompositeSchedulePolicy(DailyPriceSchedulePolicy(PublicationFixture()), intraday)
    assert composite.validate(intraday_draft(), now) == DEFAULT_LAG
    blocked = CompositeSchedulePolicy(
        DailyPriceSchedulePolicy(PublicationFixture()),
        IntradayBarSchedulePolicy(SessionFixture(lag=None)),
    )
    with pytest.raises(DataFailure, match="unverified"):
        blocked.validate(intraday_draft(), now)
    daily_composite = CompositeSchedulePolicy(
        DailyPriceSchedulePolicy(PublicationFixture()), intraday
    )
    window = daily_composite.validate(draft(), datetime(2026, 10, 9, 17, 15, tzinfo=ZONE))
    assert window.expected_available_at is not None


def test_budget_estimate_matches_pool_times_windows():
    assert intraday_daily_requests(100, "5m", SESSIONS) == 4800
    assert intraday_daily_requests(100, "1m", SESSIONS) == 24000
    assert intraday_daily_requests(1, "1h", SESSIONS) == 4
    with pytest.raises(ValueError):
        intraday_daily_requests(0, "5m", SESSIONS)
    with pytest.raises(ValueError):
        intraday_daily_requests(10, "1d", SESSIONS)
    with pytest.raises(ValueError):
        intraday_daily_requests(10, "5m", ())