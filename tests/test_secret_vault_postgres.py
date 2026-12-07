import os
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import psycopg
import pytest

from qtrade_domain.secrets import SecretMetadata
from qtrade_postgres.migrate import apply as apply_migrations
from qtrade_postgres.secrets import PostgresSecretVault

ROOT = os.getenv("QTRADE_TEST_RESEARCH_DATABASE_URL")


@pytest.fixture
def vault():
    if ROOT is None:
        pytest.skip("research PostgreSQL not configured")
    if not ROOT.startswith("postgresql://") or "research_test_" not in ROOT:
        pytest.skip("use a dedicated disposable research database")
    name = f"research_test_secret_{uuid4().hex[:12]}"
    with psycopg.connect(ROOT, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    url = ROOT.rsplit("/", 1)[0] + "/" + name
    try:
        apply_migrations(url)
        yield PostgresSecretVault(url)
    finally:
        with psycopg.connect(ROOT, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}"')


def meta(secret_id, workspace_id, version=1):
    now = datetime(2026, 12, 7, tzinfo=UTC)
    return SecretMetadata(
        secret_id=secret_id,
        workspace_id=workspace_id,
        name="采集服务令牌",
        kind="collector_token",
        version=version,
        hint="…7890",
        created_by=uuid4(),
        created_at=now,
        updated_at=now,
    )


def test_create_get_list_rotate_and_test_record(vault):
    workspace_id, secret_id = uuid4(), uuid4()
    assert vault.get(workspace_id, secret_id) is None
    first = meta(secret_id, workspace_id)
    vault.create(first, b"envelope-v1", "k1")

    stored, envelope, key_id = vault.get(workspace_id, secret_id)
    assert stored == first
    assert envelope == b"envelope-v1"
    assert key_id == "k1"
    assert vault.list(workspace_id) == [first]
    assert vault.list(uuid4()) == []

    rotated = replace(first, version=2, hint="…nmlk", updated_at=datetime(2026, 12, 8, tzinfo=UTC))
    vault.rotate(rotated, b"envelope-v2", "k2")
    stored, envelope, key_id = vault.get(workspace_id, secret_id)
    assert stored.version == 2
    assert stored.hint == "…nmlk"
    assert envelope == b"envelope-v2" and key_id == "k2"

    tested_at = datetime(2026, 12, 8, 1, tzinfo=UTC)
    vault.record_test(workspace_id, secret_id, "passed", "连接正常", tested_at)
    stored, _, _ = vault.get(workspace_id, secret_id)
    assert stored.last_test_status == "passed"
    assert stored.last_test_detail == "连接正常"
    assert stored.last_test_at == tested_at


def test_stale_rotation_is_rejected(vault):
    from qtrade_domain.ports import ErrorCode, PortError

    workspace_id, secret_id = uuid4(), uuid4()
    vault.create(meta(secret_id, workspace_id), b"v1", "k1")
    stale = meta(secret_id, workspace_id, version=3)
    with pytest.raises(PortError) as caught:
        vault.rotate(stale, b"v3", "k1")
    assert caught.value.code == ErrorCode.CONFLICT
