#!/usr/bin/env python3
"""Backup PostgreSQL databases running in Docker with a sha256 manifest.

Each target is dumped with pg_dump (custom format) inside its container and
copied to <output>/<UTC timestamp>/<name>.pgc. The manifest records sizes and
hashes so a later restore can be verified. Credentials are never written to
the manifest: only database names, sizes and digests.

Usage:
  python3 scripts/backup-databases.py --output /path/to/backups \
      --target app=qtrade-intraday-postgres-1:qtrade:qtrade \
      --target collector=qtrade-intraday-collector-collector-db-1:collector:collector
"""

import argparse
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path


def run(command: list[str]) -> None:
    subprocess.run(command, check=True, capture_output=True)


def backup(container: str, database: str, user: str, output: Path) -> dict[str, object]:
    remote = f"/tmp/{database}-backup.pgc"
    run([
        "docker", "exec", container,
        "pg_dump", "-U", user, "-d", database, "--format=custom", "--file", remote,
    ])
    local = output / f"{database}.pgc"
    run(["docker", "cp", f"{container}:{remote}", str(local)])
    run(["docker", "exec", container, "rm", "-f", remote])
    data = local.read_bytes()
    return {
        "database": database,
        "file": local.name,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--target", action="append", required=True,
                        help="name=container:database:user (repeatable)")
    args = parser.parse_args()
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    destination = args.output / stamp
    destination.mkdir(parents=True, exist_ok=False)
    targets = []
    for target in args.target:
        _, _, rest = target.partition("=")
        container, database, user = rest.split(":", 2)
        targets.append(backup(container, database, user, destination))
    manifest = {
        "created_at": stamp,
        "targets": targets,
    }
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps({"output": str(destination), "databases": len(targets)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
