"""PostgreSQL credential vault; envelopes only, never plaintext."""

from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg

from qtrade_domain.ports import ErrorCode, PortError
from qtrade_domain.secrets import SecretMetadata


def _meta(row: Any) -> SecretMetadata:
    return SecretMetadata(
        secret_id=row[0],
        workspace_id=row[1],
        name=row[2],
        kind=row[3],
        version=row[4],
        hint=row[5],
        created_by=row[6],
        created_at=row[7],
        updated_at=row[8],
        last_test_status=row[9],
        last_test_at=row[10],
        last_test_detail=row[11],
    )


_COLUMNS = (
    "secret_id,workspace_id,name,kind,version,hint,created_by,created_at,updated_at,"
    "last_test_status,last_test_at,last_test_detail"
)


class PostgresSecretVault:
    def __init__(self, url: str):
        self.url = url

    def create(self, meta: SecretMetadata, envelope: bytes, key_id: str) -> None:
        with psycopg.connect(self.url) as conn, conn.cursor() as cur:
            cur.execute("SET LOCAL search_path TO qtrade, pg_catalog")
            cur.execute(
                "INSERT INTO secret_credential (workspace_id,secret_id,name,kind,version,hint,"
                "envelope,key_id,created_by,created_at,updated_at) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    meta.workspace_id, meta.secret_id, meta.name, meta.kind, meta.version,
                    meta.hint, envelope, key_id, meta.created_by, meta.created_at, meta.updated_at,
                ),
            )

    def rotate(self, meta: SecretMetadata, envelope: bytes, key_id: str) -> None:
        with psycopg.connect(self.url) as conn, conn.cursor() as cur:
            cur.execute("SET LOCAL search_path TO qtrade, pg_catalog")
            cur.execute(
                "UPDATE secret_credential SET version=%s,hint=%s,envelope=%s,key_id=%s,"
                "updated_at=%s "
                "WHERE workspace_id=%s AND secret_id=%s AND version=%s",
                (
                    meta.version, meta.hint, envelope, key_id, meta.updated_at,
                    meta.workspace_id, meta.secret_id, meta.version - 1,
                ),
            )
            if cur.rowcount != 1:
                raise PortError(
                    ErrorCode.CONFLICT, "secret rotation conflicts with a newer version"
                )

    def get(
        self, workspace_id: UUID, secret_id: UUID
    ) -> tuple[SecretMetadata, bytes, str] | None:
        with psycopg.connect(self.url) as conn, conn.cursor() as cur:
            cur.execute("SET LOCAL search_path TO qtrade, pg_catalog")
            cur.execute(
                f"SELECT {_COLUMNS},envelope,key_id FROM secret_credential "
                "WHERE workspace_id=%s AND secret_id=%s",
                (workspace_id, secret_id),
            )
            row = cur.fetchone()
        if row is None:
            return None
        return _meta(row[:12]), bytes(row[12]), row[13]

    def list(self, workspace_id: UUID) -> list[SecretMetadata]:
        with psycopg.connect(self.url) as conn, conn.cursor() as cur:
            cur.execute("SET LOCAL search_path TO qtrade, pg_catalog")
            cur.execute(
                f"SELECT {_COLUMNS} FROM secret_credential "
                "WHERE workspace_id=%s ORDER BY created_at",
                (workspace_id,),
            )
            return [_meta(row) for row in cur.fetchall()]

    def record_test(
        self, workspace_id: UUID, secret_id: UUID, status: str, detail: str, tested_at: datetime
    ) -> None:
        with psycopg.connect(self.url) as conn, conn.cursor() as cur:
            cur.execute("SET LOCAL search_path TO qtrade, pg_catalog")
            cur.execute(
                "UPDATE secret_credential SET last_test_status=%s,last_test_detail=%s,"
                "last_test_at=%s "
                "WHERE workspace_id=%s AND secret_id=%s",
                (status, detail, tested_at, workspace_id, secret_id),
            )
