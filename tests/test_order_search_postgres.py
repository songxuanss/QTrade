import os
from datetime import UTC, datetime
from uuid import uuid4

import psycopg
import pytest

from qtrade_postgres.migrate import apply as apply_migrations
from qtrade_postgres.order_search import PostgresOrderSearch

ROOT = os.getenv("QTRADE_TEST_RESEARCH_DATABASE_URL")


@pytest.fixture
def store():
    if ROOT is None:
        pytest.skip("research PostgreSQL not configured")
    if not ROOT.startswith("postgresql://") or "research_test_" not in ROOT:
        pytest.skip("use a dedicated disposable research database")
    name = f"research_test_orders_{uuid4().hex[:12]}"
    with psycopg.connect(ROOT, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    url = ROOT.rsplit("/", 1)[0] + "/" + name
    try:
        apply_migrations(url)
        yield PostgresOrderSearch(url)
    finally:
        with psycopg.connect(ROOT, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}"')


def insert_order(conn, workspace_id, instrument):
    owner_id = uuid4()
    now = datetime.now(UTC)
    conn.execute(
        "INSERT INTO qtrade_user (user_id,issuer,subject,display_name,email,disabled,created_at,updated_at) "
        "VALUES (%s,'fixture',%s,'Order Search','order-search@example.test',false,%s,%s) ON CONFLICT DO NOTHING",
        (owner_id, uuid4().hex, now, now),
    )
    conn.execute(
        "INSERT INTO workspace (workspace_id,name,kind,owner_id,live_trading_enabled,archived,created_at) "
        "VALUES (%s,'order-search','personal',%s,false,false,%s) ON CONFLICT DO NOTHING",
        (workspace_id, owner_id, now),
    )
    intent_id = uuid4()
    command = {
        "workspace_id": str(workspace_id),
        "intent": {"intent_id": str(intent_id), "instrument_id": instrument},
        "idempotency_key": str(uuid4()),
    }
    payload = {
        "workspace_id": str(workspace_id),
        "intent_id": str(intent_id),
        "revision": 3,
        "status": "filled",
    }
    conn.execute(
        "INSERT INTO order_execution (workspace_id,intent_id,idempotency_key,command,"
        "order_payload,events,updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (
            workspace_id,
            intent_id,
            command["idempotency_key"],
            psycopg.types.json.Jsonb(command),
            psycopg.types.json.Jsonb(payload),
            psycopg.types.json.Jsonb([{"at": "2026-12-08T00:00:00Z"}] * 3),
            datetime.now(UTC),
        ),
    )
    return intent_id


def test_order_search_hits_instrument(store):
    workspace_id = uuid4()
    with psycopg.connect(store.url) as conn:
        conn.execute("SET LOCAL search_path TO qtrade, pg_catalog")
        insert_order(conn, workspace_id, "600519.SH")
    rows = store.search(workspace_id, "600519", 10)
    assert len(rows) == 1
    assert rows[0]["instrument_id"] == "600519.SH"
    assert rows[0]["status"] == "filled"
    assert store.search(workspace_id, "NO-MATCH", 10) == ()
    assert store.search(uuid4(), "600519", 10) == ()
