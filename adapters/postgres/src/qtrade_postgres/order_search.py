"""Read-only workspace order search for the command palette."""

from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg


class PostgresOrderSearch:
    def __init__(self, url: str):
        self.url = url

    def search(self, workspace_id: UUID, query: str, limit: int = 10) -> tuple[dict[str, Any], ...]:
        term = f"%{query.strip()}%"
        with psycopg.connect(self.url) as conn:
            conn.execute("SET LOCAL search_path TO qtrade, pg_catalog")
            rows = conn.execute(
                "SELECT intent_id,command->'intent'->>'instrument_id',"
                "order_payload->>'status',updated_at FROM order_execution "
                "WHERE workspace_id=%s AND (command::text ILIKE %s "
                "OR order_payload::text ILIKE %s) "
                "ORDER BY updated_at DESC LIMIT %s",
                (workspace_id, term, term, limit),
            ).fetchall()
        return tuple(
            {
                "intent_id": str(row[0]),
                "instrument_id": row[1],
                "status": row[2],
                "updated_at": row[3].isoformat() if isinstance(row[3], datetime) else row[3],
            }
            for row in rows
        )
