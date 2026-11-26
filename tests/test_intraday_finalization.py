"""Finalization: history authority, bar-by-bar reconciliation, fail-closed conflicts."""

from dataclasses import replace
from datetime import date, datetime, time, timedelta
from types import SimpleNamespace
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
import pytest

from qtrade_data_contracts.collection import CollectionJobRequest
from qtrade_data_core.collection import CollectionPart
from qtrade_data_core.intraday_finalization import IntradayFinalizer
from qtrade_data_core.ports import DataFailure
from qtrade_data_files.archive import FileCollectionArchive
from qtrade_data_mairui.collection import MaiRuiCollection

ZONE = ZoneInfo("Asia/Shanghai")
DAY = date(2026, 11, 23)
SESSIONS = ((time(9, 30), time(10, 30)),)
LABELS = [
    f"{hour:02d}:{minute:02d}:00"
    for hour, minute in (divmod(value, 60) for value in range(9 * 60 + 35, 10 * 60 + 31, 5))
]


def row(label, close=1436.0):
    return {
        "t": f"{DAY.isoformat()} {label}",
        "o": 1435.0,
        "h": 1437.0,
        "l": 1434.0,
        "c": close,
        "v": 100,
        "a": 14360000,
        "sf": 0,
    }


def provider(tmp_path, rows, name="cache"):
    def handle(request):
        if "tcalendar" in request.url.path:
            return httpx.Response(200, json=[DAY.strftime("%Y%m%d")])
        return httpx.Response(200, json=rows)

    return MaiRuiCollection(
        "fixture-key",
        cache=tmp_path / name,
        client=httpx.Client(transport=httpx.MockTransport(handle)),
    )


def make_part(start, end, stage):
    request = CollectionJobRequest(
        schema_version=1,
        scope_id=uuid4(),
        actor_id=uuid4(),
        correlation_id=uuid4(),
        request_id=uuid4(),
        source="mairui.history.bars",
        dataset_kind="bars",
        instrument_ids=("600519.SH",),
        granularity="5m",
        start=datetime.combine(DAY, start, ZONE),
        end=datetime.combine(DAY, end, ZONE),
        stage=stage,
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


def finalize(finalizer, scope_id, actor_id):
    return finalizer.finalize(
        scope_id=scope_id,
        actor_id=actor_id,
        instrument_id="600519.SH",
        instrument_name="贵州茅台",
        source="mairui.history.bars",
        granularity="5m",
        mapping_version="mairui.history-bars.v3",
        day=DAY,
        timezone="Asia/Shanghai",
        sessions=SESSIONS,
    )


def setup(
    tmp_path,
    history_rows=None,
    provisional_ranges=((time(9, 30), time(10, 0)), (time(10, 0), time(10, 30))),
):
    adapter = provider(tmp_path, [row(label) for label in LABELS])
    archive = FileCollectionArchive(tmp_path / "archives")
    parts = []
    for start, end in provisional_ranges:
        part = make_part(start, end, "provisional")
        result = adapter.fetch(part)
        archive.publish(part, result)
        parts.append(replace(part, state="completed"))
    repository = SimpleNamespace(
        coverage=lambda prototype: tuple(parts),
        submit=lambda *a, **k: {},
        complete=lambda *a, **k: None,
        complete_unleased=lambda *a, **k: None,
    )
    finalizer = IntradayFinalizer(
        provider(
            tmp_path,
            history_rows if history_rows is not None else [row(label) for label in LABELS],
            name="final",
        ),
        archive,
        repository,
    )
    return finalizer, parts[0].request.scope_id, parts[0].request.actor_id


def test_consistent_observations_publish_one_finalized_artifact(tmp_path):
    finalizer, scope, actor = setup(tmp_path)
    report = finalize(finalizer, scope, actor)
    assert report.publication is not None
    assert report.publication.stage == "finalized"
    assert report.publication.record_count == 12
    assert report.matched == 12 and report.conflicts == () and report.missing == ()


def test_value_conflict_fails_closed_without_publication(tmp_path):
    changed = [
        dict(row(label), c=1440.0, h=1441.0) if label == "10:00:00" else row(label)
        for label in LABELS
    ]
    finalizer, scope, actor = setup(tmp_path, history_rows=changed)
    report = finalize(finalizer, scope, actor)
    assert report.publication is None
    assert len(report.conflicts) == 1
    assert report.conflicts[0]["kind"] == "value_mismatch"
    assert report.matched == 11


def test_observation_gap_is_disclosed_not_silently_complete(tmp_path):
    finalizer, scope, actor = setup(tmp_path, provisional_ranges=((time(9, 30), time(10, 0)),))
    report = finalize(finalizer, scope, actor)
    assert report.publication is not None
    assert report.matched == 6
    assert len(report.missing) == 6
    assert report.limitations and "缺口" in report.limitations[0]


def test_empty_history_is_not_finalized(tmp_path):
    finalizer, scope, actor = setup(tmp_path, history_rows=[])
    with pytest.raises(DataFailure, match="unavailable"):
        finalize(finalizer, scope, actor)

def test_finalization_fails_closed_without_usage_scope(tmp_path):
    from qtrade_data_core.usage import UsageLease, UsagePolicy
    from qtrade_data_core.usage_execution import UsageGate, usage_scope

    class FakeLedger:
        def reserve(self, request, policy, now):
            return UsageLease(
                request=request,
                token=uuid4(),
                day=now.date(),
                lease_until=now + timedelta(seconds=60),
                newly_reserved=True,
                state="reserved",
            )

        def finish(self, lease, result, now):
            pass

    def handle(request):
        if "tcalendar" in request.url.path:
            return httpx.Response(200, json=[DAY.strftime("%Y%m%d")])
        return httpx.Response(200, json=[row(label) for label in LABELS])

    gated = MaiRuiCollection(
        "fixture-key",
        cache=tmp_path / "gated",
        client=httpx.Client(transport=httpx.MockTransport(handle)),
        usage=UsageGate(FakeLedger(), "mairui", UsagePolicy(10000, 2000, 4, 2)),
    )
    archive = FileCollectionArchive(tmp_path / "archives")
    repository = SimpleNamespace(
        coverage=lambda prototype: (),
        submit=lambda *a, **k: {},
        complete=lambda *a, **k: None,
        complete_unleased=lambda *a, **k: None,
    )
    finalizer = IntradayFinalizer(gated, archive, repository)
    scope, actor = uuid4(), uuid4()
    kwargs = dict(
        scope_id=scope,
        actor_id=actor,
        instrument_id="600519.SH",
        instrument_name="贵州茅台",
        source="mairui.history.bars",
        granularity="5m",
        mapping_version="mairui.history-bars.v3",
        day=DAY,
        timezone="Asia/Shanghai",
        sessions=SESSIONS,
    )
    with pytest.raises(DataFailure, match="unavailable"):
        finalizer.finalize(**kwargs)
    with usage_scope(actor, scope):
        report = finalizer.finalize(**kwargs)
    assert report.publication is not None
    assert len(report.missing) == 12
