"""Atomic Worker feedback for a single admitted schedule activation.

Lock order is schedule then part, matching admission. Control epochs distinguish
an unchanged draft explicitly re-enabled by the user from an old in-flight job.
No scan of historical errors can poison a newer activation after restart.
"""

from typing import Any
from uuid import UUID

import psycopg

from qtrade_data_core.collection import CollectionPart
from qtrade_data_core.collection_failure import FailurePauseReason


def lock_executions(
    conn: psycopg.Connection[Any], part: CollectionPart, reason: FailurePauseReason
) -> tuple[tuple[UUID, str, int], ...]:
    rows = conn.execute(
        "SELECT e.schedule_id,e.revision,e.control_epoch "
        "FROM qtrade_data.collection_schedule_execution e "
        "JOIN qtrade_data.collection_schedule s USING(scope_id,schedule_id) "
        "JOIN qtrade_data.collection_job_part l ON l.scope_id=e.scope_id "
        "AND l.job_id=e.run_id "
        "JOIN qtrade_data.collection_job j ON j.scope_id=e.scope_id AND j.job_id=e.run_id "
        "WHERE e.scope_id=%s AND l.part_id=%s "
        "AND (%s='source_unavailable' OR j.actor_id=%s) "
        "ORDER BY s.schedule_id,e.run_id FOR UPDATE OF s",
        (part.request.scope_id, part.part_id, reason, part.request.actor_id),
    ).fetchall()
    # A source rejection affects every admitted run sharing the actual part.
    # Actor revocation belongs only to the part owner's authorization context.
    # Lock all dependent schedules in stable order before touching the part.
    return tuple((row[0], row[1], row[2]) for row in rows)


def pause_execution(
    conn: psycopg.Connection[Any],
    part: CollectionPart,
    binding: tuple[UUID, str, int],
    reason: FailurePauseReason,
) -> None:
    # Called only after the same transaction fenced and persisted this failure.
    # A disable/re-enable, cancellation, expired lease or repeated failure cannot
    # pause a later activation; advancing the due cursor does not change epoch.
    conn.execute(
        "UPDATE qtrade_data.collection_schedule SET state='paused',pause_reason=%s,"
        "lease_id=NULL,lease_until=NULL,updated_at=clock_timestamp() "
        "WHERE scope_id=%s AND schedule_id=%s AND revision=%s AND control_epoch=%s "
        "AND state='enabled'",
        (reason, part.request.scope_id, *binding),
    )
