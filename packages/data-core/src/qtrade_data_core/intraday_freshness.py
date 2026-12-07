"""Per-granularity intraday freshness from completed-bar coverage.

Threshold = two bar periods plus the frozen provider lag: one missed cycle
tolerated, beyond that an alertable incident. No observations is unknown,
never a synthetic healthy or late state.

While the market is closed (post-close, inter-session break, weekend or
holiday), no new bar can arrive: when the last archived bar already covers the
latest session close, coverage is current instead of a false late alarm. A
missing final bar still goes late, and any calendar failure falls back to the
threshold so a real outage keeps alerting.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Literal, Protocol
from uuid import UUID, uuid5
from zoneinfo import ZoneInfo

from qtrade_data_contracts.collection import CollectedBar, CollectionJobRequest, digest
from qtrade_data_contracts.freshness_intraday import (
    IntradayFreshnessKey,
    IntradayFreshnessNotice,
    IntradayFreshnessSnapshot,
    IntradayPeriod,
)
from qtrade_data_core.collection import CollectionArchive, CollectionPart, JobRepository
from qtrade_data_core.schedule_policy import IntradaySessionProvider

MINUTE_SECONDS = {"1m": 60, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600}


def intraday_threshold(granularity: IntradayPeriod, lag_seconds: int) -> int:
    return 2 * MINUTE_SECONDS[granularity] + lag_seconds


class IntradayFreshnessStore(Protocol):
    def latest_snapshot(self, key: IntradayFreshnessKey) -> IntradayFreshnessSnapshot | None: ...

    def open_episode(self, key: IntradayFreshnessKey) -> datetime | None: ...

    def commit(
        self,
        snapshot: IntradayFreshnessSnapshot,
        notice: IntradayFreshnessNotice | None,
        *,
        open_at: datetime | None,
        close: bool,
    ) -> None: ...


class IntradayFreshnessRunner:
    def __init__(
        self,
        archive: CollectionArchive,
        repository: JobRepository,
        store: IntradayFreshnessStore,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        session_provider: IntradaySessionProvider | None = None,
    ):
        self.archive, self.repository, self.store, self.clock = archive, repository, store, clock
        self.session_provider = session_provider

    def _expected_session_close(self, checked_at: datetime) -> datetime | None:
        """Latest session close at or before checked_at in Asia/Shanghai.

        None inside a session (threshold applies) or when the calendar cannot
        decide: the closed-state shortcut must never suppress a real alert.
        """
        provider = self.session_provider
        if provider is None:
            return None
        zone = ZoneInfo("Asia/Shanghai")
        local = checked_at.astimezone(zone)
        try:
            for offset in range(15):
                day = (local - timedelta(days=offset)).date()
                sessions = provider.sessions(day)
                if not sessions:
                    continue
                for open_time, close_time in sessions:
                    open_at = datetime.combine(day, open_time, zone)
                    close_at = datetime.combine(day, close_time, zone)
                    if open_at <= local < close_at:
                        return None
                closes = [
                    datetime.combine(day, close_time, zone)
                    for _, close_time in sessions
                    if datetime.combine(day, close_time, zone) <= local
                ]
                if closes:
                    return max(closes)
        except Exception:
            return None
        return None

    def observe(
        self,
        *,
        scope_id: UUID,
        actor_id: UUID,
        source: str,
        instrument_id: str,
        granularity: IntradayPeriod,
        mapping_version: str,
        day_start: datetime,
        day_end: datetime,
        lag_seconds: int,
        basis: str,
    ) -> tuple[IntradayFreshnessSnapshot, IntradayFreshnessNotice | None]:
        key = IntradayFreshnessKey(
            scope_id=scope_id,
            source=source,
            instrument_id=instrument_id,
            granularity=granularity,
            mapping_version=mapping_version,
        )
        request = CollectionJobRequest(
            schema_version=1,
            scope_id=scope_id,
            actor_id=actor_id,
            request_id=UUID(int=0),
            correlation_id=UUID(int=0),
            source=source,
            dataset_kind="bars",
            instrument_ids=(instrument_id,),
            granularity=granularity,
            start=day_start,
            end=day_end,
            mode="missing",
        )
        prototype = CollectionPart(
            UUID(int=0), UUID(int=0), request, instrument_id, None, day_start, day_end,
            mapping_version,
        )
        last_end: datetime | None = None
        period = timedelta(seconds=MINUTE_SECONDS[granularity])
        for occupied in self.repository.coverage(prototype):
            if occupied.state != "completed" or occupied.instrument_id != instrument_id:
                continue
            publication = self.archive.recover(occupied)
            if publication is None or publication.granularity != granularity:
                continue
            for record in self.archive.records(publication):
                if isinstance(record, CollectedBar) and day_start <= record.timestamp < day_end:
                    end = record.timestamp + period
                    if last_end is None or end > last_end:
                        last_end = end
        checked_at = self.clock()
        threshold = intraday_threshold(granularity, lag_seconds)
        expected_close = self._expected_session_close(checked_at)
        status: Literal["current", "late", "closed", "unknown"]
        if last_end is None:
            status = "unknown"
        elif (checked_at - last_end).total_seconds() <= threshold:
            status = "current"
        elif expected_close is not None and last_end >= expected_close:
            # Closed market (post-close, inter-session break, weekend or
            # holiday): the last expected bar is archived, so coverage meets
            # the day's expectation even though no new bar can arrive.
            status = "closed"
        else:
            status = "late"
        snapshot = IntradayFreshnessSnapshot(
            schema_version=1,
            scope_id=scope_id,
            key=key,
            last_completed_bar=last_end,
            threshold_seconds=threshold,
            lag_seconds=lag_seconds,
            status=status,
            checked_at=checked_at,
            basis=basis,
        )
        episode = self.store.open_episode(key)
        notice: IntradayFreshnessNotice | None = None
        if status == "late" and episode is None:
            episode_id = uuid5(
                scope_id,
                f"intraday-freshness-episode:{digest(key.model_dump(mode='json'))}:"
                f"{checked_at.astimezone(UTC).isoformat()}",
            )
            notice = IntradayFreshnessNotice(
                schema_version=1,
                scope_id=scope_id,
                actor_id=actor_id,
                notice_id=uuid5(episode_id, "opened"),
                episode_id=episode_id,
                kind="opened",
                opened_at=checked_at,
                occurred_at=checked_at,
                snapshot=snapshot,
            )
            self.store.commit(snapshot, notice, open_at=checked_at, close=False)
        elif status in {"current", "closed"} and episode is not None:
            episode_id = uuid5(
                scope_id,
                f"intraday-freshness-episode:{digest(key.model_dump(mode='json'))}:"
                f"{episode.astimezone(UTC).isoformat()}",
            )
            notice = IntradayFreshnessNotice(
                schema_version=1,
                scope_id=scope_id,
                actor_id=actor_id,
                notice_id=uuid5(episode_id, "recovered"),
                episode_id=episode_id,
                kind="recovered",
                opened_at=episode,
                occurred_at=checked_at,
                snapshot=snapshot,
            )
            self.store.commit(snapshot, notice, open_at=None, close=True)
        else:
            self.store.commit(snapshot, None, open_at=episode, close=False)
        return snapshot, notice