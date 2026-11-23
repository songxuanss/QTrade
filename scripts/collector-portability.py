"""Collector portability: export/verify/migrate the task store + archives.

The migration unit is BOTH the logical database dump and the immutable
archives tree. Either part missing, or any checksum mismatch, refuses the
operation; a live target database is never overwritten. The dump is a
self-contained JSON logical copy (FK-ordered rows + sequence positions)
restored through the checksum-locked migrations, so no host pg_dump binary
is required. Credentials never enter the manifest, reports or logs. Backup
restore and host lift-and-shift use this same path.
"""

import argparse
import hashlib
import json
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from qtrade_data_postgres.migrate import apply

MANIFEST = "manifest.json"
DUMP = "collector-db.json"
ARCHIVES = "archives"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _fk_order(conn: psycopg.Connection, tables: list[str]) -> list[str]:
    edges = conn.execute(
        "SELECT conrelid::regclass::text, confrelid::regclass::text "
        "FROM pg_constraint WHERE contype='f' AND connamespace='qtrade_data'::regnamespace"
    ).fetchall()
    deps = {table: set() for table in tables}
    for child, parent in edges:
        child_name, parent_name = child.split(".")[-1], parent.split(".")[-1]
        if child_name in deps and parent_name in deps and child_name != parent_name:
            deps[child_name].add(parent_name)
    ordered: list[str] = []
    remaining = dict(deps)
    while remaining:
        ready = sorted(t for t, d in remaining.items() if not d & remaining.keys())
        if not ready:
            raise SystemExit('{"exported": false, "reason": "cyclic foreign keys"}')
        for table in ready:
            ordered.append(table)
            remaining.pop(table)
    return ordered


def dump_database(database_url: str) -> dict[str, object]:
    with psycopg.connect(database_url) as conn:
        tables = [
            row[0]
            for row in conn.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema='qtrade_data' AND table_type='BASE TABLE' "
                "AND table_name<>'schema_migration' ORDER BY table_name"
            )
        ]
        order = _fk_order(conn, tables)
        data: dict[str, list[dict[str, object]]] = {}
        for table in order:
            cursor = conn.execute(
                sql.SQL("SELECT * FROM {}").format(sql.Identifier("qtrade_data", table))
            )
            columns = [description.name for description in cursor.description or []]
            data[table] = [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]
        sequences = {
            row[0]: row[1]
            for row in conn.execute(
                "SELECT sequencename, last_value FROM pg_sequences "
                "WHERE schemaname='qtrade_data'"
            )
        }
    return {
        "schema_version": 1,
        "table_order": order,
        "tables": data,
        "sequences": sequences,
    }


def _adapt(value: object) -> object:
    parsed = json.loads(json.dumps(value, default=str))
    return Jsonb(parsed) if isinstance(parsed, (dict, list)) else parsed


def restore_database(database_url: str, dump: dict[str, object]) -> None:
    apply(database_url)
    with psycopg.connect(database_url) as conn:
        for table in dump["table_order"]:
            rows = dump["tables"][table]
            if not rows:
                continue
            columns = list(rows[0].keys())
            statement = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                sql.Identifier("qtrade_data", table),
                sql.SQL(", ").join(sql.Identifier(column) for column in columns),
                sql.SQL(", ").join(sql.Placeholder() for _ in columns),
            )
            values = [tuple(_adapt(row[column]) for column in columns) for row in rows]
            with conn.cursor() as cursor:
                cursor.executemany(statement, values)
        for name, value in dump["sequences"].items():
            if value is not None:
                conn.execute(
                    sql.SQL("SELECT setval({}, %s)").format(
                        sql.Literal("qtrade_data." + name)
                    ),
                    (value,),
                )


def export(archive_root: Path, database_url: str, output: Path) -> dict[str, object]:
    output.mkdir(parents=True, exist_ok=True)
    dump = dump_database(database_url)
    (output / DUMP).write_text(json.dumps(dump, ensure_ascii=False, default=str))
    archives_out = output / ARCHIVES
    if archives_out.exists():
        shutil.rmtree(archives_out)
    shutil.copytree(archive_root, archives_out)
    files = {
        str(path.relative_to(output)): sha256_file(path)
        for path in sorted(output.rglob("*"))
        if path.is_file() and path.name != MANIFEST
    }
    manifest = {
        "schema_version": 1,
        "created_at": datetime.now(UTC).isoformat(),
        "database_dump": DUMP,
        "archives_root": ARCHIVES,
        "files": files,
    }
    (output / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    return {"exported": True, "file_count": len(files), "output": str(output)}


def verify(input_dir: Path) -> dict[str, object]:
    manifest_path = input_dir / MANIFEST
    if not manifest_path.exists():
        return {"complete": False, "missing": [MANIFEST], "mismatched": [], "file_count": 0}
    manifest = json.loads(manifest_path.read_text())
    missing: list[str] = []
    mismatched: list[str] = []
    for relative, expected in manifest["files"].items():
        path = input_dir / relative
        if not path.is_file():
            missing.append(relative)
        elif sha256_file(path) != expected:
            mismatched.append(relative)
    for required in (manifest["database_dump"], manifest["archives_root"]):
        if not (input_dir / required).exists():
            missing.append(required)
    return {
        "complete": not missing and not mismatched,
        "missing": sorted(set(missing)),
        "mismatched": mismatched,
        "file_count": len(manifest["files"]),
    }


def migrate(input_dir: Path, archive_root: Path, database_url: str) -> dict[str, object]:
    report = verify(input_dir)
    if not report["complete"]:
        raise SystemExit(json.dumps({"migrated": False, **report}, ensure_ascii=False))
    with psycopg.connect(database_url, autocommit=True) as conn:
        live = conn.execute(
            "SELECT 1 FROM information_schema.schemata WHERE schema_name='qtrade_data'"
        ).fetchone()
    if live is not None:
        raise SystemExit('{"migrated": false, "reason": "target database is not empty"}')
    if archive_root.exists() and any(archive_root.iterdir()):
        raise SystemExit('{"migrated": false, "reason": "target archives are not empty"}')
    dump = json.loads((input_dir / DUMP).read_text())
    restore_database(database_url, dump)
    shutil.copytree(input_dir / ARCHIVES, archive_root, dirs_exist_ok=True)
    return {"migrated": True, "file_count": report["file_count"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    export_parser = sub.add_parser("export")
    export_parser.add_argument("--archive-root", type=Path, required=True)
    export_parser.add_argument("--database-url", required=True)
    export_parser.add_argument("--output", type=Path, required=True)
    verify_parser = sub.add_parser("verify")
    verify_parser.add_argument("--input", type=Path, required=True)
    migrate_parser = sub.add_parser("migrate")
    migrate_parser.add_argument("--input", type=Path, required=True)
    migrate_parser.add_argument("--archive-root", type=Path, required=True)
    migrate_parser.add_argument("--database-url", required=True)
    args = parser.parse_args()
    if args.command == "export":
        result = export(args.archive_root, args.database_url, args.output)
    elif args.command == "verify":
        result = verify(args.input)
        if not result["complete"]:
            print(json.dumps(result, ensure_ascii=False))
            sys.exit(1)
    else:
        result = migrate(args.input, args.archive_root, args.database_url)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()