"""Portability tool: complete-unit export, checksum verify, fenced migrate."""

import importlib.util
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from test_collection_schedules import draft
from test_fair_dispatch_postgres import database as isolated_database
from test_fair_dispatch_postgres import root_database as root_fixture

from qtrade_data_postgres.schedules import PostgresSchedules

database, root_database = isolated_database, root_fixture

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "collector_portability", ROOT / "scripts" / "collector-portability.py"
)
portability = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(portability)


@pytest.fixture
def seeded(database, tmp_path):
    archive_root = tmp_path / "archives"
    archive_root.mkdir()
    (archive_root / "batch-a.parquet").write_bytes(b"raw-batch-a" * 100)
    (archive_root / "sub" / "batch-b.parquet").parent.mkdir()
    (archive_root / "sub" / "batch-b.parquet").write_bytes(b"raw-batch-b" * 100)
    value = draft()
    now = datetime.now(UTC)
    store = PostgresSchedules(database)
    record = store.create(value, now)
    return archive_root, value, record


def test_export_verify_roundtrip(database, tmp_path, seeded):
    archive_root, value, record = seeded
    output = tmp_path / "export"
    result = portability.export(archive_root, database, output)
    assert result["exported"] and result["file_count"] >= 3
    report = portability.verify(output)
    assert report["complete"] and report["missing"] == [] and report["mismatched"] == []


def test_tampered_archive_fails_verify(database, tmp_path, seeded):
    archive_root, value, record = seeded
    output = tmp_path / "export"
    portability.export(archive_root, database, output)
    target = output / "archives" / "batch-a.parquet"
    target.write_bytes(target.read_bytes() + b"tamper")
    report = portability.verify(output)
    assert not report["complete"]
    assert "archives/batch-a.parquet" in report["mismatched"]


def test_missing_dump_refuses_migration(database, root_database, tmp_path, seeded):
    archive_root, value, record = seeded
    output = tmp_path / "export"
    portability.export(archive_root, database, output)
    (output / "collector-db.json").unlink()
    report = portability.verify(output)
    assert not report["complete"] and "collector-db.json" in report["missing"]
    target_name = "research_test_migrate_" + uuid4().hex
    with psycopg.connect(root_database, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(target_name)))
    target_url = str(root_database).rsplit("/", 1)[0] + "/" + target_name
    try:
        with pytest.raises(SystemExit):
            portability.migrate(output, tmp_path / "target-archives", target_url)
        with psycopg.connect(target_url) as conn:
            assert (
                conn.execute(
                    "SELECT 1 FROM information_schema.schemata WHERE schema_name='qtrade_data'"
                ).fetchone()
                is None
            )
    finally:
        with psycopg.connect(root_database, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(target_name)))


def test_migrate_restores_state_and_archives_then_fences_repeat(
    database, root_database, tmp_path, seeded
):
    archive_root, value, record = seeded
    output = tmp_path / "export"
    portability.export(archive_root, database, output)
    target_name = "research_test_migrate_" + uuid4().hex
    with psycopg.connect(root_database, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(target_name)))
    target_url = str(root_database).rsplit("/", 1)[0] + "/" + target_name
    target_archives = tmp_path / "target-archives"
    try:
        result = portability.migrate(output, target_archives, target_url)
        assert result["migrated"]
        restored = PostgresSchedules(target_url).get(value.scope_id, value.schedule_id)
        assert restored == record
        assert (target_archives / "batch-a.parquet").read_bytes() == (
            archive_root / "batch-a.parquet"
        ).read_bytes()
        assert (target_archives / "sub" / "batch-b.parquet").exists()
        with pytest.raises(SystemExit):
            portability.migrate(output, target_archives, target_url)
    finally:
        with psycopg.connect(root_database, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(target_name)))


def test_verify_without_manifest_is_incomplete(tmp_path):
    report = portability.verify(tmp_path)
    assert not report["complete"] and report["missing"] == ["manifest.json"]