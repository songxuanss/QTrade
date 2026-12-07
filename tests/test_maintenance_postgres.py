import os
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
import pytest

from qtrade_domain.maintenance import MaintenanceWindow
from qtrade_postgres.maintenance import PostgresMaintenanceStore
from qtrade_postgres.migrate import apply as apply_migrations

ROOT = os.getenv("QTRADE_TEST_RESEARCH_DATABASE_URL")


@pytest.fixture
def store():
    if ROOT is None:
        pytest.skip("research PostgreSQL not configured")
    if not ROOT.startswith("postgresql://") or "research_test_" not in ROOT:
        pytest.skip("use a dedicated disposable research database")
    name = f"research_test_maintenance_{uuid4().hex[:12]}"
    with psycopg.connect(ROOT, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    url = ROOT.rsplit("/", 1)[0] + "/" + name
    try:
        apply_migrations(url)
        yield PostgresMaintenanceStore(url)
    finally:
        with psycopg.connect(ROOT, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}"')


def test_window_roundtrip_active_and_disable(store):
    now = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
    workspace_id = uuid4()
    window = MaintenanceWindow(
        window_id=uuid4(),
        workspace_id=workspace_id,
        name="发布维护",
        reason="计划内发布",
        start_at=now - timedelta(hours=1),
        end_at=now + timedelta(hours=2),
        enabled=True,
        created_by=uuid4(),
        created_at=now,
    )
    store.create(window)
    assert store.list(workspace_id) == (window,)
    assert store.active_until(workspace_id, now) == window.end_at
    assert store.active_until(uuid4(), now) is None
    store.disable(workspace_id, window.window_id)
    assert store.active_until(workspace_id, now) is None
    assert store.list(workspace_id)[0].enabled is False


def test_window_outside_now_is_inactive(store):
    now = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
    workspace_id = uuid4()
    past = MaintenanceWindow(
        window_id=uuid4(),
        workspace_id=workspace_id,
        name="历史窗口",
        reason="已结束",
        start_at=now - timedelta(days=2),
        end_at=now - timedelta(days=1),
        enabled=True,
        created_by=uuid4(),
        created_at=now,
    )
    store.create(past)
    assert store.active_until(workspace_id, now) is None
