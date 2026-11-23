"""Intraday lane on real PG: dispatch, coverage dedup, frozen-lease recovery."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
import psycopg
from test_collection_schedules import draft
from test_fair_dispatch_postgres import database as isolated_database
from test_fair_dispatch_postgres import root_database as root_fixture

from qtrade_data_contracts.planning import CollectionPlanGuard
from qtrade_data_contracts.schedules import MarketScheduleSelection
from qtrade_data_core.collection import CollectionService
from qtrade_data_core.ports import DataFailure
from qtrade_data_core.schedule_policy import CompletedBarLag, IntradayBarSchedulePolicy
from qtrade_data_core.schedule_runner import ScheduleRunner
from qtrade_data_files.archive import FileCollectionArchive
from qtrade_data_http.client import StaticScopeAuthorizer
from qtrade_data_mairui.collection import MaiRuiCollection
from qtrade_data_postgres.jobs import PostgresJobs
from qtrade_data_postgres.scheduled_jobs import PostgresScheduledJobs
from qtrade_data_postgres.schedules import PostgresSchedules

database, root_database = isolated_database, root_fixture
ZONE = ZoneInfo("Asia/Shanghai")
# PG lease fences compare against the database wall clock, so the controlled
# session must sit in the future; the fixture calendar defines its trading day.
DAY = (datetime.now(ZONE) + timedelta(days=1)).date()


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


def intraday_draft():
    return draft(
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


def runtime(database, tmp_path, clock):
    value = intraday_draft()
    store = PostgresSchedules(database)
    store.create(value, clock[0])
    store.control(value.scope_id, value.schedule_id, value.revision, "enabled")

    def handle(request):
        if "tcalendar" in request.url.path:
            return httpx.Response(200, json=[DAY.strftime("%Y%m%d")])
        return httpx.Response(200, json=[row("10:00:00"), row("10:05:00"), row("10:10:00")])

    provider = MaiRuiCollection(
        "fixture-key",
        cache=tmp_path / "cache",
        client=httpx.Client(transport=httpx.MockTransport(handle)),
        intraday_lag=CompletedBarLag(120, "fixture intraday evidence"),
    )
    provider.names = lambda ids: dict.fromkeys(ids, "贵州茅台")
    auth = StaticScopeAuthorizer({f"{value.actor_id}:{value.scope_id}": "manage"})
    archive = FileCollectionArchive(tmp_path / "archives")
    guard = CollectionPlanGuard(
        version="collection-plan-guard.v1",
        max_instruments=100,
        max_new_parts=1000,
        confirm_new_parts=100,
        confirm_credits=500,
    )
    services = []

    def factory(lease, run):
        service = CollectionService(
            auth, PostgresScheduledJobs(database, lease, run), archive, (provider,), guard
        )
        services.append(service)
        return service

    policy = IntradayBarSchedulePolicy(provider)
    runner = ScheduleRunner(auth, store, policy, factory, clock=lambda: clock[0])
    return store, value, auth, policy, factory, runner, services


def test_intraday_dispatch_publishes_then_coverage_dedups(database, tmp_path):
    clock = [datetime.combine(DAY, time(10, 5), ZONE)]
    store, value, auth, policy, factory, runner, services = runtime(database, tmp_path, clock)
    tick = runner.run_once()
    assert tick.state == "submitted"
    first_run = tick.run_id
    assert PostgresJobs(database).job(value.scope_id, first_run)["counts"]["queued"] == 1
    assert services[-1].run_once() is not None
    job = PostgresJobs(database).job(value.scope_id, first_run)
    assert job["state"] == "completed"
    # Lag 120s at 10:05 releases the bar ending 10:00 (start 09:55) only.
    assert job["parts"][0]["publication"]["record_count"] == 1

    clock[0] = datetime.combine(DAY, time(10, 10), ZONE)
    tick2 = runner.run_once()
    assert tick2.state == "submitted" and tick2.run_id != first_run
    assert services[-1].run_once() is not None
    job2 = PostgresJobs(database).job(value.scope_id, tick2.run_id)
    assert job2["state"] == "completed"
    # Coverage subtraction: only the newly completed 10:00-10:05 bar is fetched;
    # the 09:55 bar is not archived a second time.
    assert job2["parts"][0]["publication"]["record_count"] == 1
    assert services[-1].run_once() is None


def test_intraday_enabled_lists_only_intraday_schedules(database, tmp_path):
    clock = [datetime.combine(DAY, time(10, 5), ZONE)]
    store, value, auth, policy, factory, runner, services = runtime(database, tmp_path, clock)
    daily = draft()
    store.create(daily, clock[0])
    store.control(daily.scope_id, daily.schedule_id, daily.revision, "enabled")
    listed = store.intraday_enabled()
    assert [record.draft.schedule_id for record in listed] == [value.schedule_id]


def test_intraday_lease_expiry_recovers_frozen_dispatch(database, tmp_path):
    clock = [datetime.combine(DAY, time(10, 5), ZONE)]
    store, value, auth, policy, factory, runner, services = runtime(database, tmp_path, clock)

    def interrupted(*args):
        raise DataFailure("conflict")

    store.advance = interrupted
    assert runner.run_once().state == "deferred"
    with psycopg.connect(database) as conn:
        conn.execute(
            "UPDATE qtrade_data.collection_schedule SET lease_until=clock_timestamp()-"
            "interval '1 second' WHERE scope_id=%s",
            (value.scope_id,),
        )
    clock[0] = datetime.combine(DAY, time(10, 6), ZONE)
    recovered_store = PostgresSchedules(database)
    runner2 = ScheduleRunner(auth, recovered_store, policy, factory, clock=lambda: clock[0])
    tick = runner2.run_once()
    assert tick.state == "submitted"
    assert services[-1].run_once() is not None
    with psycopg.connect(database) as conn:
        assert (
            conn.execute(
                "SELECT count(*) FROM qtrade_data.collection_job WHERE scope_id=%s",
                (value.scope_id,),
            ).fetchone()[0]
            == 1
        )
    assert services[-1].run_once() is None