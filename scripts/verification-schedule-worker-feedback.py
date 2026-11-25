"""Controlled source rejection in the deployed ordinary Worker, for one UI plan.

Run inside collector with its ordinary Worker explicitly disabled. The real timer
must have admitted exactly one owned run first. Inject only an in-memory provider
failure in this process; never alter account credentials, clocks or task states.
FairDispatch and current remote authorization still run. An unexpected claim rolls
back before any provider, archive or failure mutation. Resume the ordinary Worker
and retry via UI to establish the separate real-provider recovery result.
"""

import json
import os
import sys
from uuid import UUID

from qtrade_collector.main import create_app
from qtrade_data_core.ports import DataFailure

scope, actor, schedule = map(UUID, sys.argv[1:])
assert os.environ.get("COLLECTOR_RUN_WORKER") == "false", "ordinary Worker must be quiesced"
app = create_app()
service = app.state.collection_service
service.auth.require(actor, scope, "manage")
controls = app.state.schedule_runner.controls
record = controls.get(actor, scope, schedule)
assert record.state == "enabled" and record.draft.actor_id == actor
repository = service.repository
with repository._connection() as conn:
    rows = conn.execute(
        "SELECT r.run_id,e.control_epoch FROM qtrade_data.collection_schedule_run r "
        "JOIN qtrade_data.collection_schedule_execution e USING(scope_id,run_id) "
        "WHERE r.scope_id=%s AND r.schedule_id=%s",
        (scope, schedule),
    ).fetchall()
assert len(rows) == 1, "one actual timer admission required"
run, epoch = rows[0]
job = service.read(actor, scope, run)
assert job["state"] == "queued" and len(job["parts"]) == 1
assert job["parts"][0]["publication"] is None


def rejected(*args, **kwargs):
    raise DataFailure("unauthorized")


# No background loop is launched in this process. Keep the original archive,
# remote authorizer, queue and Worker orchestration; only provider I/O is replaced.
for provider in service.providers:
    provider.fetch = rejected
    provider.fetch_prepared = rejected
with repository._connection() as conn:
    owned = type(repository)(repository.url, conn)
    claim = owned.claim

    def guarded_claim(now):
        part = claim(now)
        assert part is not None
        assert (part.request.scope_id, part.job_id) == (scope, run), "unexpected queue owner"
        assert str(part.part_id) == job["parts"][0]["part_id"]
        return part

    owned.claim = guarded_claim
    service.repository = owned
    service.run_once()
service.repository = repository
failed = service.read(actor, scope, run)
paused = controls.get(actor, scope, schedule)
assert failed["state"] == "failed"
assert failed["parts"][0]["error_code"] == "unauthorized"
assert paused.state == "paused" and paused.pause_reason == "source_unavailable"
assert paused.next_due_at == record.next_due_at
print(
    json.dumps(
        {
            "evidence_kind": "controlled_provider_failure_with_production_worker",
            "scope_id": str(scope),
            "schedule_id": str(schedule),
            "run_id": str(run),
            "part_id": job["parts"][0]["part_id"],
            "control_epoch": epoch,
            "state": failed["state"],
            "pause_reason": paused.pause_reason,
            "next_due_at": paused.next_due_at.isoformat(),
            "credentials_changed": False,
            "provider_http_calls": 0,
        }
    )
)
