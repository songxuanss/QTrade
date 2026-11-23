"""Intraday freshness notices reach real QTrade alert/notification persistence."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4, uuid5

import psycopg
import pytest
from psycopg import sql
from test_research_evidence_postgres import database as isolated_database

from qtrade_application.alerts import AlertEventService
from qtrade_composition.collector_freshness import CollectorFreshnessConsumer
from qtrade_data_contracts.collection import digest
from qtrade_data_contracts.freshness_intraday import (
    IntradayFreshnessKey,
    IntradayFreshnessNotice,
    IntradayFreshnessNoticeLease,
    IntradayFreshnessSnapshot,
)
from qtrade_postgres.alert_events import PostgresAlertEventStore
from qtrade_postgres.migrate import apply
from qtrade_postgres.notification_delivery import PostgresNotificationDeliveryQueue
from qtrade_postgres.workspaces import PostgresWorkspaceStore

database = isolated_database


@pytest.fixture
def consumer(database):
    schema = "intraday_consumer_" + uuid4().hex
    apply(database, schema=schema)
    actor, scope = uuid4(), uuid4()
    with psycopg.connect(database) as conn:
        conn.execute(sql.SQL("SET search_path TO {},pg_catalog").format(sql.Identifier(schema)))
        conn.execute(
            "INSERT INTO qtrade_user(user_id,issuer,subject,display_name) VALUES(%s,%s,%s,%s)",
            (actor, "https://fixture.test", str(actor), "Fixture manager"),
        )
        conn.execute(
            "INSERT INTO workspace(workspace_id,name,kind,owner_id) "
            "VALUES(%s,'Fixture','personal',%s)",
            (scope, actor),
        )
        conn.execute(
            "INSERT INTO membership(workspace_id,user_id,role) VALUES(%s,%s,'admin')",
            (scope, actor),
        )
    key = IntradayFreshnessKey(
        scope_id=scope,
        source="mairui.history.bars",
        instrument_id="600519.SH",
        granularity="5m",
        mapping_version="mairui.history-bars.v3",
    )
    opened_at = datetime.now(UTC).replace(microsecond=0)
    snapshot = IntradayFreshnessSnapshot(
        schema_version=1,
        scope_id=scope,
        key=key,
        last_completed_bar=opened_at - timedelta(seconds=3600),
        threshold_seconds=720,
        lag_seconds=120,
        status="late",
        checked_at=opened_at,
        basis="fixture intraday freshness",
    )
    episode = uuid5(
        scope,
        f"intraday-freshness-episode:{digest(key.model_dump(mode='json'))}:"
        f"{opened_at.astimezone(UTC).isoformat()}",
    )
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
    lease = IntradayFreshnessNoticeLease(
        schema_version=1,
        scope_id=scope,
        consumer_id="qtrade-alerts",
        notice=notice,
        token=uuid4(),
        expires_at=datetime.now(UTC) + timedelta(seconds=60),
    )
    value = CollectorFreshnessConsumer.__new__(CollectorFreshnessConsumer)
    value.consumer = "qtrade-alerts"
    value.workspaces = PostgresWorkspaceStore(database, schema=schema)
    value.events = AlertEventService(PostgresAlertEventStore(database, schema=schema))
    value.notifications = PostgresNotificationDeliveryQueue(database, schema=schema)
    acks = []

    def request(method, path, **kwargs):
        if path == "/v1/intraday/freshness/notices/claim":
            return [lease.model_dump(mode="json")]
        acks.append(kwargs)
        return {"accepted": True}

    value.client = SimpleNamespace(request=request)
    try:
        yield value, lease, acks, schema
    finally:
        with psycopg.connect(database) as conn:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def count(database, schema, table):
    with psycopg.connect(database) as conn:
        return conn.execute(
            sql.SQL("SELECT count(*) FROM {}.{}").format(
                sql.Identifier(schema), sql.Identifier(table)
            )
        ).fetchone()[0]


def test_intraday_notice_creates_alert_and_notification_then_acks(database, consumer):
    value, lease, acks, schema = consumer
    assert value.consume_intraday() == 1
    assert count(database, schema, "alert_event") == 1
    assert count(database, schema, "notification_delivery") == 1
    assert len(acks) == 1
    assert acks[0]["body"]["token"] == str(lease.token)
    assert acks[0]["actor_id"] == lease.notice.actor_id


def test_replayed_intraday_notice_does_not_duplicate(database, consumer):
    value, lease, acks, schema = consumer
    assert value.consume_intraday() == 1
    assert value.consume_intraday() == 1
    assert count(database, schema, "alert_event") == 1
    assert count(database, schema, "notification_delivery") == 1


def test_expired_intraday_lease_has_no_side_effect(database, consumer):
    value, lease, acks, schema = consumer
    expired = lease.model_copy(update={"expires_at": datetime.now(UTC) - timedelta(seconds=1)})
    value.client = SimpleNamespace(
        request=lambda method, path, **kwargs: [expired.model_dump(mode="json")]
    )
    assert value.consume_intraday() == 0
    assert count(database, schema, "alert_event") == 0
    assert acks == []