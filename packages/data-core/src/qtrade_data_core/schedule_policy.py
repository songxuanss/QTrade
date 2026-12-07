"""Publication eligibility for daily prices; sparse categories need own policies."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Protocol
from uuid import UUID
from zoneinfo import ZoneInfo

from qtrade_data_contracts.collection import CollectionJobRequest
from qtrade_data_contracts.schedule_dispatch import MarketDispatchInput, ScheduleDispatchDecision
from qtrade_data_contracts.schedules import CollectionScheduleDraft, MarketScheduleSelection
from qtrade_data_core.default_range import DefaultRange
from qtrade_data_core.ports import DataFailure
from qtrade_data_core.schedule_clock import aware, previous_slot

INTRADAY_MINUTES = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60}


class DailyPublicationProvider(Protocol):
    def default_range(self, source: str, granularity: str, now: datetime) -> DefaultRange: ...


class DailyPriceSchedulePolicy:
    def __init__(self, provider: DailyPublicationProvider):
        self.provider = provider

    def validate(self, draft: CollectionScheduleDraft, now: datetime) -> DefaultRange:
        selection = draft.selection
        if not isinstance(selection, MarketScheduleSelection) or (
            selection.dataset_kind != "bars" or selection.granularity != "1d"
        ):
            raise DataFailure("unsupported")
        return self.provider.default_range(selection.source, selection.granularity, now)

    def prepare(
        self, draft: CollectionScheduleDraft, run: UUID, due: datetime, now: datetime
    ) -> ScheduleDispatchDecision | None:
        aware(due)
        window = self.validate(draft, due)
        selection = draft.selection
        if not isinstance(selection, MarketScheduleSelection):
            raise DataFailure("unsupported")
        available = window.expected_available_at
        if available.tzinfo is None or available > due:
            raise DataFailure("unverified")
        if available <= previous_slot(draft, due):
            # No new expected publication between cadence slots: holiday or a
            # pre-release cadence is a normal skip, never a provider empty result.
            return None
        zone = ZoneInfo(window.timezone)
        end_day = window.last + timedelta(days=1)
        request = CollectionJobRequest(
            schema_version=1,
            scope_id=draft.scope_id,
            actor_id=draft.actor_id,
            request_id=run,
            correlation_id=run,
            source=selection.source,
            dataset_kind=selection.dataset_kind,
            instrument_ids=selection.instrument_ids,
            granularity=selection.granularity,
            fields=selection.fields,
            start=datetime.combine(end_day - timedelta(days=draft.lookback_days), time.min, zone),
            end=datetime.combine(end_day, time.min, zone),
            mode="missing",
        )
        return ScheduleDispatchDecision(
            schema_version=1,
            scope_id=draft.scope_id,
            schedule_id=draft.schedule_id,
            run_id=run,
            revision=draft.revision,
            due_at=due,
            frozen_at=now,
            dispatch=MarketDispatchInput(kind="market", request=request),
            policy_version="daily-price-publication.v1",
            basis=window.basis,
        )


@dataclass(frozen=True)
class CompletedBarLag:
    """Measured provider lag behind wall clock; evidence reference is mandatory."""

    lag_seconds: int
    basis: str

    def __post_init__(self) -> None:
        if type(self.lag_seconds) is not int or not 0 <= self.lag_seconds <= 3600:
            raise ValueError("invalid completed-bar lag")
        if not self.basis:
            raise ValueError("lag evidence reference required")


class IntradaySessionProvider(Protocol):
    def trading_days(self, year: int) -> tuple[date, ...]: ...

    def sessions(self, day: date) -> tuple[tuple[time, time], ...]:
        """Local exchange windows for the day; empty on holidays."""
        ...

    def completed_bar_lag(self, source: str, granularity: str) -> CompletedBarLag | None:
        """None means no live evidence yet; the capability must stay blocked."""
        ...


def intraday_daily_requests(
    instrument_count: int,
    granularity: str,
    sessions: tuple[tuple[time, time], ...],
) -> int:
    """Budget estimate: one request per instrument per completed-bar window."""
    if type(instrument_count) is not int or instrument_count < 1:
        raise ValueError("invalid instrument count")
    if granularity not in INTRADAY_MINUTES or not sessions:
        raise ValueError("invalid intraday budget inputs")
    reference = date(2000, 1, 1)
    minutes = 0
    for start, end in sessions:
        span = datetime.combine(reference, end) - datetime.combine(reference, start)
        if span <= timedelta(0):
            raise ValueError("invalid session window")
        minutes += int(span.total_seconds()) // 60
    return instrument_count * (minutes // INTRADAY_MINUTES[granularity])


class IntradayBarSchedulePolicy:
    """Session-aware intraday bars; only completed bars, only with lag evidence."""

    def __init__(self, provider: IntradaySessionProvider):
        self.provider = provider

    def validate(self, draft: CollectionScheduleDraft, now: datetime) -> CompletedBarLag:
        aware(now)
        selection = draft.selection
        if draft.cadence != "intraday" or not isinstance(selection, MarketScheduleSelection):
            raise DataFailure("unsupported")
        if selection.dataset_kind != "bars" or selection.granularity not in INTRADAY_MINUTES:
            raise DataFailure("unsupported")
        if draft.interval_minutes is None or (
            draft.interval_minutes < INTRADAY_MINUTES[selection.granularity]
        ):
            raise DataFailure("unsupported")
        if draft.lookback_days > 7:
            raise DataFailure("unsupported")
        lag = self.provider.completed_bar_lag(selection.source, selection.granularity)
        if lag is None:
            raise DataFailure("unverified")
        return lag

    def prepare(
        self, draft: CollectionScheduleDraft, run: UUID, due: datetime, now: datetime
    ) -> ScheduleDispatchDecision | None:
        aware(due)
        lag = self.validate(draft, due)
        selection = draft.selection
        if not isinstance(selection, MarketScheduleSelection) or draft.interval_minutes is None:
            raise DataFailure("unsupported")
        zone = ZoneInfo(draft.timezone)
        local_due = due.astimezone(zone)
        day = local_due.date()
        if day not in self.provider.trading_days(day.year):
            return None
        sessions = self.provider.sessions(day)
        if not sessions:
            return None
        wall = local_due.time()
        # Post-close tail: the final bar closes at the session close but only
        # becomes available after the provider lag, so allow one last dispatch
        # within close+lag; pre-open, lunch and later post-close stay skips.
        in_session = any(start <= wall <= end for start, end in sessions)
        last_close_wall = max(end for _, end in sessions)
        tail_end = (datetime.combine(day, last_close_wall) + timedelta(seconds=lag.lag_seconds)).time()
        in_tail = last_close_wall <= wall <= tail_end
        if not in_session and not in_tail:
            return None
        anchor = datetime.combine(day, draft.local_time, zone)
        step = timedelta(minutes=draft.interval_minutes)
        cutoff = (now - timedelta(seconds=lag.lag_seconds)).astimezone(zone)
        if cutoff < anchor:
            return None
        end_local = anchor + ((cutoff - anchor) // step) * step
        last_close = datetime.combine(day, max(end for _, end in sessions), zone)
        end_local = min(end_local, anchor + ((last_close - anchor) // step) * step)
        end = end_local.astimezone(UTC)
        if end < due - step:
            # Lag pushed completion before the bar this slot would newly add.
            return None
        request = CollectionJobRequest(
            schema_version=1,
            scope_id=draft.scope_id,
            actor_id=draft.actor_id,
            request_id=run,
            correlation_id=run,
            source=selection.source,
            dataset_kind=selection.dataset_kind,
            instrument_ids=selection.instrument_ids,
            granularity=selection.granularity,
            fields=selection.fields,
            start=end - timedelta(days=draft.lookback_days),
            end=end,
            mode="missing",
            stage="provisional",
        )
        return ScheduleDispatchDecision(
            schema_version=1,
            scope_id=draft.scope_id,
            schedule_id=draft.schedule_id,
            run_id=run,
            revision=draft.revision,
            due_at=due,
            frozen_at=now,
            dispatch=MarketDispatchInput(kind="market", request=request),
            policy_version="intraday-bar-completed.v1",
            basis=lag.basis,
        )


class CompositeSchedulePolicy:
    """Route by operator cadence; daily and intraday lanes keep own eligibility."""

    def __init__(self, daily: DailyPriceSchedulePolicy, intraday: IntradayBarSchedulePolicy):
        self.daily, self.intraday = daily, intraday

    def _for(
        self, draft: CollectionScheduleDraft
    ) -> DailyPriceSchedulePolicy | IntradayBarSchedulePolicy:
        return self.intraday if draft.cadence == "intraday" else self.daily

    def validate(
        self, draft: CollectionScheduleDraft, now: datetime
    ) -> DefaultRange | CompletedBarLag:
        return self._for(draft).validate(draft, now)

    def prepare(
        self, draft: CollectionScheduleDraft, run: UUID, due: datetime, now: datetime
    ) -> ScheduleDispatchDecision | None:
        return self._for(draft).prepare(draft, run, due, now)
