"""Maintenance window management for planned alert silence."""

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

from qtrade_domain.authorization import Permission, WorkspaceAccess
from qtrade_domain.maintenance import MaintenancePort, MaintenanceWindow


class MaintenanceService:
    def __init__(self, store: MaintenancePort, clock: Callable[[], datetime] = lambda: datetime.now(UTC)):
        self.store, self.clock = store, clock

    def create(
        self,
        access: WorkspaceAccess,
        name: str,
        reason: str,
        start_at: datetime,
        end_at: datetime,
    ) -> MaintenanceWindow:
        access.require(Permission.ALERT_RULE_WRITE)
        window = MaintenanceWindow(
            window_id=uuid4(),
            workspace_id=access.workspace.workspace_id,
            name=name.strip(),
            reason=reason.strip(),
            start_at=start_at,
            end_at=end_at,
            enabled=True,
            created_by=access.user_id,
            created_at=self.clock(),
        )
        self.store.create(window)
        return window

    def list(self, access: WorkspaceAccess) -> tuple[MaintenanceWindow, ...]:
        access.require(Permission.READ)
        return self.store.list(access.workspace.workspace_id)

    def disable(self, access: WorkspaceAccess, window_id: UUID) -> None:
        access.require(Permission.ALERT_RULE_WRITE)
        self.store.disable(access.workspace.workspace_id, window_id)

    def active_until(self, access: WorkspaceAccess) -> datetime | None:
        access.require(Permission.READ)
        return self.store.active_until(access.workspace.workspace_id, self.clock())
