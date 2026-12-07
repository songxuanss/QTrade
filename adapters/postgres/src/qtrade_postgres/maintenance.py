"""PostgreSQL maintenance windows."""

from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg

from qtrade_domain.maintenance import MaintenanceWindow


def _window(row: Any) -> MaintenanceWindow:
    return MaintenanceWindow(
        window_id=row[0], workspace_id=row[1], name=row[2], reason=row[3],
        start_at=row[4], end_at=row[5], enabled=row[6], created_by=row[7], created_at=row[8],
    )


_COLUMNS = "window_id,workspace_id,name,reason,start_at,end_at,enabled,created_by,created_at"


class PostgresMaintenanceStore:
    def __init__(self, url: str):
        self.url = url

    def create(self, window: MaintenanceWindow) -> None:
        with psycopg.connect(self.url) as conn:
            conn.execute("SET LOCAL search_path TO qtrade, pg_catalog")
            conn.execute(
                "INSERT INTO maintenance_window (window_id,workspace_id,name,reason,start_at,"
                "end_at,enabled,created_by,created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    window.window_id, window.workspace_id, window.name, window.reason,
                    window.start_at, window.end_at, window.enabled,
                    window.created_by, window.created_at,
                ),
            )

    def list(self, workspace_id: UUID, limit: int = 50) -> tuple[MaintenanceWindow, ...]:
        with psycopg.connect(self.url) as conn:
            conn.execute("SET LOCAL search_path TO qtrade, pg_catalog")
            rows = conn.execute(
                f"SELECT {_COLUMNS} FROM maintenance_window WHERE workspace_id=%s "
                "ORDER BY start_at DESC LIMIT %s",
                (workspace_id, limit),
            ).fetchall()
        return tuple(_window(row) for row in rows)

    def disable(self, workspace_id: UUID, window_id: UUID) -> None:
        with psycopg.connect(self.url) as conn:
            conn.execute("SET LOCAL search_path TO qtrade, pg_catalog")
            conn.execute(
                "UPDATE maintenance_window SET enabled=false "
                "WHERE workspace_id=%s AND window_id=%s",
                (workspace_id, window_id),
            )

    def active_until(self, workspace_id: UUID, now: datetime) -> datetime | None:
        with psycopg.connect(self.url) as conn:
            conn.execute("SET LOCAL search_path TO qtrade, pg_catalog")
            row = conn.execute(
                "SELECT max(end_at) FROM maintenance_window WHERE workspace_id=%s AND enabled "
                "AND start_at <= %s AND %s < end_at",
                (workspace_id, now, now),
            ).fetchone()
        return row[0] if row and row[0] is not None else None
