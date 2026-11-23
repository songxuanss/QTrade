"""Intraday freshness: thresholds, episodes, opened/recovered notices, unknown."""

from dataclasses import replace
from datetime import date, datetime, time, timedelta
from types import SimpleNamespace
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
import pytest

from qtrade_data_contracts.collection import CollectionJobRequest, digest
from qtrade_data_contracts.freshness_intraday import IntradayFreshnessSnapshot
from qtrade_data_core.collection import CollectionPart
from qtrade_data_core.intraday_freshness import IntradayFreshnessRunner, intraday_threshold
from qtrade_data_files.archive import FileCollectionArchive
from qtrade_data_mairui.collection import MaiRuiCollection

ZONE = ZoneInfo("Asia/Shanghai")
DAY = date(2026, 11, 23)
LABELS = [
    f"{hour:02d}:{minute:02d}:00"
    for hour, minute in (divmod(value, 60) for value in range(9 * 60 + 35, 10 * 60 + 31, 5))
]


def row(label):
    return {
        "t": f"{DAY.isoformat()} {label}",
        "o": 1435.0,
        "h": 1437.0,
        "l": 1434.0,
        "c": 1436.0,
        "v": 100,
        "a": 14360000,
        "sf": 0,
    }


class MemoryStore:
    def __init__(self):
        self.snapshots = {}
        self.episodes = {}
        self.commits = []

    @staticmethod
    def _hash(key):
        return digest(key.model_dump(mode="json"))

    def latest_snapshot(self, key):
        return self.snapshots.get(self._hash(key))

    def open_episode(self, key):
        return self.episodes.get(self._hash(key))

    def commit(self, snapshot, notice, *, open_at, close):
        key_hash = self._hash(snapshot.key)
        self.snapshots[key_hash] = snapshot
        if close:
            self.episodes.pop(key_hash, None)
        elif open_at is not None:
            self.episodes[key_hash] = open_at
        self.commits.append((snapshot, notice))


def make_part(start, end, scope, actor):
    request = CollectionJobRequest(
        schema_version=1,
        scope_id=scope,
        actor_id=actor,
        correlation_id=uuid4(),
        request_id=uuid4(),
        source="mairui.history.bars",
        dataset_kind="bars",
        instrument_ids=("600519.SH",),
        granularity="5m",
        start=datetime.combine(DAY, start, ZONE),
        end=datetime.combine(DAY, end, ZONE),
        stage="provisional",
    )
    return CollectionPart(
        uuid4(),
        request.request_id,
        request,
        "600519.SH",
        None,
        request.start,
        request.end,
        "mairui.history-bars.v3",
        "贵州茅台",
    )


def setup(tmp_path):
    def handle(request):
        if "tcalendar" in request.url.path:
            return httpx.Response(200, json=[DAY.strftime("%Y%m%d")])
        return httpx.Response(200, json=[row(label) for label in LABELS])

    adapter = MaiRuiCollection(
        "fixture-key",
        cache=tmp_path / "cache",
        client=httpx.Client(transport=httpx.MockTransport(handle)),
    )
    archive = FileCollectionArchive(tmp_path / "archives")
    scope, actor = uuid4(), uuid4()
    parts = []

    def publish(start, end):
        part = make_part(start, end, scope, actor)
        archive.publish(part, adapter.fetch(part))
        parts.append(replace(part, state="completed"))

    publish(time(9, 30), time(10, 0))
    repository = SimpleNamespace(coverage=lambda prototype: tuple(parts))
    store = MemoryStore()
    clock = [datetime.combine(DAY, time(10, 5), ZONE)]
    runner = IntradayFreshnessRunner(archive, repository, store, clock=lambda: clock[0])

    def observe():
        return runner.observe(
            scope_id=scope,
            actor_id=actor,
            source="mairui.history.bars",
            instrument_id="600519.SH",
            granularity="5m",
            mapping_version="mairui.history-bars.v3",
            day_start=datetime.combine(DAY, time(9, 30), ZONE),
            day_end=datetime.combine(DAY, time(10, 30), ZONE),
            lag_seconds=120,
            basis="fixture intraday freshness",
        )

    return runner, store, clock, observe, publish, scope


def test_threshold_is_two_periods_plus_lag():
    assert intraday_threshold("5m", 120) == 720
    assert intraday_threshold("1m", 0) == 120
    assert intraday_threshold("1h", 60) == 7260


def test_recent_completed_bar_is_current_without_notice(tmp_path):
    runner, store, clock, observe, publish, scope = setup(tmp_path)
    snapshot, notice = observe()
    assert snapshot.status == "current"
    assert snapshot.last_completed_bar == datetime.combine(DAY, time(10, 0), ZONE)
    assert notice is None and store.episodes == {}


def test_late_opens_episode_once_and_recovery_closes_it(tmp_path):
    runner, store, clock, observe, publish, scope = setup(tmp_path)
    clock[0] = datetime.combine(DAY, time(10, 20), ZONE)
    snapshot, opened = observe()
    assert snapshot.status == "late" and opened is not None and opened.kind == "opened"
    assert store.open_episode(snapshot.key) == clock[0]
    clock[0] = datetime.combine(DAY, time(10, 25), ZONE)
    snapshot, again = observe()
    assert snapshot.status == "late" and again is None
    publish(time(10, 0), time(10, 30))
    clock[0] = datetime.combine(DAY, time(10, 35), ZONE)
    snapshot, recovered = observe()
    assert snapshot.status == "current"
    assert recovered is not None and recovered.kind == "recovered"
    assert recovered.episode_id == opened.episode_id
    assert recovered.opened_at == opened.opened_at
    assert store.open_episode(snapshot.key) is None


def test_no_observations_is_unknown_not_late(tmp_path):
    runner, store, clock, observe, publish, scope = setup(tmp_path)
    runner.repository = SimpleNamespace(coverage=lambda prototype: ())
    snapshot, notice = observe()
    assert snapshot.status == "unknown" and snapshot.last_completed_bar is None
    assert notice is None


def test_snapshot_contract_rejects_inconsistent_status():
    key = dict(
        scope_id=uuid4(),
        source="mairui.history.bars",
        instrument_id="600519.SH",
        granularity="5m",
        mapping_version="mairui.history-bars.v3",
    )
    checked = datetime(2026, 11, 23, 10, 30, tzinfo=ZONE)
    with pytest.raises(ValueError):
        IntradayFreshnessSnapshot(
            schema_version=1,
            scope_id=key["scope_id"],
            key=key,
            last_completed_bar=checked - timedelta(seconds=3600),
            threshold_seconds=720,
            lag_seconds=120,
            status="current",
            checked_at=checked,
            basis="fixture",
        )