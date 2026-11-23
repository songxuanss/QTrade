"""Durable intraday freshness: snapshots, episodes, notice claim/ack lifecycle."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4, uuid5

from test_fair_dispatch_postgres import database as isolated_database
from test_fair_dispatch_postgres import root_database as root_fixture

from qtrade_data_contracts.collection import digest
from qtrade_data_contracts.freshness_intraday import (
    IntradayFreshnessKey,
    IntradayFreshnessNotice,
    IntradayFreshnessSnapshot,
)
from qtrade_data_postgres.intraday_freshness import PostgresIntradayFreshness

database = isolated_database
root_database = root_fixture


def make_key(scope):
    return IntradayFreshnessKey(
        scope_id=scope,
        source="mairui.history.bars",
        instrument_id="600519.SH",
        granularity="5m",
        mapping_version="mairui.history-bars.v3",
    )


def episode_id(key, opened_at):
    return uuid5(
        key.scope_id,
        f"intraday-freshness-episode:{digest(key.model_dump(mode='json'))}:"
        f"{opened_at.astimezone(UTC).isoformat()}",
    )


def late_snapshot(key, checked_at):
    return IntradayFreshnessSnapshot(
        schema_version=1,
        scope_id=key.scope_id,
        key=key,
        last_completed_bar=checked_at - timedelta(seconds=3600),
        threshold_seconds=720,
        lag_seconds=120,
        status="late",
        checked_at=checked_at,
        basis="fixture intraday freshness",
    )


def test_episode_and_notice_lifecycle(database):
    store = PostgresIntradayFreshness(database)
    scope, actor = uuid4(), uuid4()
    key = make_key(scope)
    opened_at = datetime.now(UTC).replace(microsecond=0)
    snapshot = late_snapshot(key, opened_at)
    episode = episode_id(key, opened_at)
    notice = IntradayFreshnessNotice(
        schema_version=1,
        scope_id=scope,
        actor_id=actor,
        notice_id=uuid5(episode, "opened"),
        episode_id=episode,
        kind="opened",
        opened_at=opened_at,
        occurred_at=opened_at,
        snapshot=snapshot,
    )
    store.commit(snapshot, notice, open_at=opened_at, close=False)
    assert store.latest_snapshot(key).status == "late"
    assert store.open_episode(key) == opened_at
    assert [s.key for s in store.snapshots(scope)] == [key]

    lease = store.claim_notice("qtrade-alerts", opened_at)
    assert lease is not None and lease.notice.notice_id == notice.notice_id
    # A live lease fences a second consumer claim.
    assert store.claim_notice("qtrade-alerts", opened_at) is None
    assert store.ack_notice("qtrade-alerts", notice.notice_id, lease.token, opened_at)
    assert not store.ack_notice("qtrade-alerts", notice.notice_id, lease.token, opened_at)

    recovered_at = opened_at + timedelta(seconds=120)
    current = snapshot.model_copy(
        update={
            "status": "current",
            "checked_at": recovered_at,
            "last_completed_bar": recovered_at - timedelta(seconds=60),
        }
    )
    recovered = IntradayFreshnessNotice(
        schema_version=1,
        scope_id=scope,
        actor_id=actor,
        notice_id=uuid5(episode, "recovered"),
        episode_id=episode,
        kind="recovered",
        opened_at=opened_at,
        occurred_at=recovered_at,
        snapshot=current,
    )
    store.commit(current, recovered, open_at=None, close=True)
    assert store.open_episode(key) is None
    lease2 = store.claim_notice("qtrade-alerts", recovered_at)
    assert lease2 is not None and lease2.notice.kind == "recovered"
    assert lease2.notice.episode_id == episode


def test_expired_lease_is_reclaimable(database):
    store = PostgresIntradayFreshness(database)
    scope, actor = uuid4(), uuid4()
    key = make_key(scope)
    opened_at = datetime.now(UTC).replace(microsecond=0)
    snapshot = late_snapshot(key, opened_at)
    episode = episode_id(key, opened_at)
    notice = IntradayFreshnessNotice(
        schema_version=1,
        scope_id=scope,
        actor_id=actor,
        notice_id=uuid5(episode, "opened"),
        episode_id=episode,
        kind="opened",
        opened_at=opened_at,
        occurred_at=opened_at,
        snapshot=snapshot,
    )
    store.commit(snapshot, notice, open_at=opened_at, close=False)
    first = store.claim_notice("qtrade-alerts", opened_at, lease_seconds=60)
    assert first is not None
    assert store.claim_notice("qtrade-alerts", opened_at + timedelta(seconds=30)) is None
    again = store.claim_notice("qtrade-alerts", opened_at + timedelta(seconds=61))
    assert again is not None and again.notice.notice_id == notice.notice_id
    assert again.token != first.token