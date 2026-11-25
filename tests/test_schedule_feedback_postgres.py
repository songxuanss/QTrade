"""Worker failure feedback using isolated PG and a controlled provider.

These tests prove admission/lease/activation semantics, not live source health.
"""

from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import psycopg
import pytest
from test_fair_dispatch_postgres import database as isolated_database
from test_fair_dispatch_postgres import root_database as root_fixture
from test_schedule_runner_postgres import runtime

from qtrade_data_core.collection import CollectionService
from qtrade_data_core.collection_failure import schedule_failure_reason
from qtrade_data_core.ports import DataFailure
from qtrade_data_core.schedule_runner import ScheduleRunner
from qtrade_data_postgres.jobs import PostgresJobs

database, root_database = isolated_database, root_fixture


def admitted(database, tmp_path):
    store, lease, req, service, policy, factory = runtime(database, tmp_path)
    assert ScheduleRunner(service.auth, store, policy, factory).run_once().state == "submitted"
    # Production execution uses the ordinary repository, without scheduler context.
    worker = CollectionService(
        service.auth, PostgresJobs(database), service.archive, service.providers, service.plan_guard
    )
    return store, lease.record, req, worker


@pytest.mark.parametrize(
    "stage,code,terminal,expected",
    [
        ("provider_acquisition", "unauthorized", False, "source_unavailable"),
        ("provider_acquisition", "timeout", False, None),
        ("provider_acquisition", "unavailable", True, "source_unavailable"),
        ("provider_acquisition", "timeout", True, "source_unavailable"),
        ("authorization", "forbidden", True, "authorization"),
        ("authorization", "unavailable", True, None),
        ("archive", "unavailable", True, None),
        ("quality", "unverified", True, None),
        ("provider_transform", "unauthorized", True, None),
        ("provider_acquisition", "rate_limited", True, None),
    ],
)
def test_failure_classification(stage, code, terminal, expected):
    assert schedule_failure_reason(stage, code, terminal=terminal) == expected


@pytest.mark.parametrize(
    "code,attempt,expected_state,expected_pause",
    [
        ("unauthorized", 0, "failed", "source_unavailable"),
        ("timeout", 0, "waiting", None),
        ("unavailable", 0, "waiting", None),
        ("timeout", 7, "failed", "source_unavailable"),
        ("unavailable", 7, "failed", "source_unavailable"),
        ("rate_limited", 7, "failed", None),
    ],
)
def test_ordinary_worker_failure_policy(
    database, tmp_path, code, attempt, expected_state, expected_pause
):
    store, record, req, worker = admitted(database, tmp_path)
    with psycopg.connect(database) as conn:
        conn.execute("UPDATE qtrade_data.collection_part SET attempt=%s", (attempt,))

    def rejected(*args, **kwargs):
        raise DataFailure(code)

    worker.providers[0].fetch = rejected
    worker.run_once()
    job = worker.repository.job(req.scope_id, req.request_id)
    assert job["parts"][0]["state"] == expected_state
    current = store.get(req.scope_id, record.draft.schedule_id)
    assert current.state == ("paused" if expected_pause else "enabled")
    assert current.pause_reason == expected_pause
    assert current.next_due_at > record.next_due_at


def test_revocation_after_admission_pauses_without_provider(database, tmp_path):
    store, record, req, worker = admitted(database, tmp_path)

    def unexpected(*args, **kwargs):
        pytest.fail("revoked actor reached provider")

    worker.providers[0].fetch = unexpected
    worker.auth.grants.clear()
    worker.run_once()
    job = worker.repository.job(req.scope_id, req.request_id)
    assert job["parts"][0]["error_code"] == "forbidden"
    assert store.get(req.scope_id, record.draft.schedule_id).pause_reason == "authorization"


@pytest.mark.parametrize("control", ["repeat_enable", "disable", "reenable"])
def test_failure_targets_original_activation(database, tmp_path, control):
    store, record, req, worker = admitted(database, tmp_path)
    part = worker.repository.claim(datetime.now(UTC))
    if control != "repeat_enable":
        store.control(req.scope_id, record.draft.schedule_id, record.revision, "disabled")
    if control != "disable":
        store.control(req.scope_id, record.draft.schedule_id, record.revision, "enabled")
    worker.repository.fail_with_context(part, "unauthorized", None, "source_unavailable")
    assert worker.repository.job(req.scope_id, req.request_id)["parts"][0]["state"] == "failed"
    current = store.get(req.scope_id, record.draft.schedule_id)
    assert (
        current.state
        == {"repeat_enable": "paused", "disable": "disabled", "reenable": "enabled"}[control]
    )


@pytest.mark.parametrize("fence", ["expired", "reclaimed", "cancelled", "wrong_job"])
def test_stale_failure_cannot_pause_or_overwrite(database, tmp_path, fence):
    store, record, req, worker = admitted(database, tmp_path)
    part = worker.repository.claim(datetime.now(UTC))
    with psycopg.connect(database) as conn:
        if fence == "expired":
            conn.execute(
                "UPDATE qtrade_data.collection_part "
                "SET lease_until=clock_timestamp()-interval '1 second'"
            )
        elif fence == "reclaimed":
            conn.execute("UPDATE qtrade_data.collection_part SET lease_token=%s", (uuid4(),))
        elif fence == "cancelled":
            conn.execute(
                "UPDATE qtrade_data.collection_part SET state='cancelled',lease_token=NULL"
            )
    if fence == "wrong_job":
        part = replace(part, job_id=uuid4())
    worker.repository.fail_with_context(part, "unauthorized", None, "source_unavailable")
    job = worker.repository.job(req.scope_id, req.request_id)
    assert job["parts"][0]["state"] == ("cancelled" if fence == "cancelled" else "running")
    assert job["parts"][0]["error_code"] is None
    assert store.get(req.scope_id, record.draft.schedule_id).state == "enabled"


def test_pause_and_failure_rollback_together(database, tmp_path, monkeypatch):
    from qtrade_data_postgres import schedule_feedback

    store, record, req, worker = admitted(database, tmp_path)
    part = worker.repository.claim(datetime.now(UTC))

    def broken(*args):
        raise RuntimeError("controlled feedback storage failure")

    monkeypatch.setattr(schedule_feedback, "pause_execution", broken)
    with pytest.raises(RuntimeError, match="controlled feedback"):
        worker.repository.fail_with_context(part, "unauthorized", None, "source_unavailable")
    job = worker.repository.job(req.scope_id, req.request_id)
    assert job["parts"][0]["state"] == "running"
    assert job["parts"][0]["error_code"] is None
    assert store.get(req.scope_id, record.draft.schedule_id).state == "enabled"
    monkeypatch.undo()
    worker.repository.fail_with_context(part, "unauthorized", None, "source_unavailable")
    assert store.get(req.scope_id, record.draft.schedule_id).state == "paused"


@pytest.mark.parametrize("reason", ["authorization", "source_unavailable"])
@pytest.mark.parametrize("other_actor", [False, True])
def test_shared_part_feedback_respects_source_and_actor(database, tmp_path, reason, other_actor):
    store, lease, req, service, policy, factory = runtime(database, tmp_path)
    runner = ScheduleRunner(service.auth, store, policy, factory)
    assert runner.run_once().state == "submitted"
    second = lease.record.draft.model_copy(
        update={
            "schedule_id": uuid4(),
            "name": "Shared part consumer",
            "actor_id": uuid4() if other_actor else req.actor_id,
        }
    )
    service.auth.grants[f"{second.actor_id}:{req.scope_id}"] = "manage"
    store.create(second, lease.record.next_due_at)
    store.control(req.scope_id, second.schedule_id, second.revision, "enabled")
    admitted_second = runner.run_once()
    assert admitted_second.state == "submitted"
    jobs = PostgresJobs(database)
    first_job = jobs.job(req.scope_id, req.request_id)
    second_job = jobs.job(req.scope_id, admitted_second.run_id)
    assert first_job["parts"][0]["part_id"] == second_job["parts"][0]["part_id"]
    part = jobs.claim(datetime.now(UTC))
    jobs.fail_with_context(
        part, "forbidden" if reason == "authorization" else "unauthorized", None, reason
    )
    assert store.get(req.scope_id, lease.record.draft.schedule_id).pause_reason == reason
    second_state = store.get(req.scope_id, second.schedule_id)
    should_pause = reason == "source_unavailable" or not other_actor
    assert second_state.state == ("paused" if should_pause else "enabled")
    assert second_state.pause_reason == (reason if should_pause else None)


def test_competing_failure_feedback_commits_once(database, tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    store, record, req, worker = admitted(database, tmp_path)
    part = worker.repository.claim(datetime.now(UTC))
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(
            pool.map(
                lambda _: PostgresJobs(database).fail_with_context(
                    part, "unauthorized", None, "source_unavailable"
                ),
                range(4),
            )
        )
    assert store.get(req.scope_id, record.draft.schedule_id).state == "paused"
    store.control(req.scope_id, record.draft.schedule_id, record.revision, "enabled")
    # A second delivery of the same failure cannot re-pause explicit recovery.
    worker.repository.fail_with_context(part, "unauthorized", None, "source_unavailable")
    assert store.get(req.scope_id, record.draft.schedule_id).state == "enabled"
    assert worker.repository.job(req.scope_id, req.request_id)["parts"][0]["state"] == "failed"


def test_execution_binding_is_immutable_and_cannot_forge_epoch(database, tmp_path):
    _, _, req, _ = admitted(database, tmp_path)
    with psycopg.connect(database) as conn:
        row = conn.execute(
            "SELECT revision,control_epoch FROM qtrade_data.collection_schedule_execution "
            "WHERE scope_id=%s AND run_id=%s",
            (req.scope_id, req.request_id),
        ).fetchone()
        assert row is not None and row[1] == 1
        for statement in (
            "UPDATE qtrade_data.collection_schedule_execution SET control_epoch=control_epoch+1",
            "DELETE FROM qtrade_data.collection_schedule_execution",
            "TRUNCATE qtrade_data.collection_schedule_execution",
        ):
            with pytest.raises(psycopg.errors.RaiseException), conn.transaction():
                conn.execute(statement)
        with pytest.raises(psycopg.errors.RaiseException), conn.transaction():
            conn.execute(
                "INSERT INTO qtrade_data.collection_schedule_execution "
                "(scope_id,run_id,schedule_id,revision,control_epoch) "
                "SELECT scope_id,run_id,schedule_id,revision,control_epoch+1 "
                "FROM qtrade_data.collection_schedule_execution"
            )
        assert (
            conn.execute(
                "SELECT revision,control_epoch FROM qtrade_data.collection_schedule_execution "
                "WHERE scope_id=%s AND run_id=%s",
                (req.scope_id, req.request_id),
            ).fetchone()
            == row
        )
