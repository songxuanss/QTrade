"""Planned maintenance windows: new alerts are silenced until the window ends."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from qtrade_domain.ports import ErrorCode, PortError


@dataclass(frozen=True, slots=True)
class MaintenanceWindow:
    window_id: UUID
    workspace_id: UUID
    name: str
    reason: str
    start_at: datetime
    end_at: datetime
    enabled: bool
    created_by: UUID
    created_at: datetime

    def __post_init__(self) -> None:
        if (
            not isinstance(self.window_id, UUID)
            or not isinstance(self.workspace_id, UUID)
            or not isinstance(self.created_by, UUID)
            or not 1 <= len(self.name) <= 120
            or not 1 <= len(self.reason) <= 512
            or any(
                not isinstance(value, datetime) or value.utcoffset() is None
                for value in (self.start_at, self.end_at, self.created_at)
            )
            or self.start_at >= self.end_at
            or (self.end_at - self.start_at).total_seconds() > 30 * 86400
            or type(self.enabled) is not bool
        ):
            raise PortError(ErrorCode.INVALID_INPUT, "invalid maintenance window")


class MaintenancePort(Protocol):
    def create(self, window: MaintenanceWindow) -> None: ...

    def list(self, workspace_id: UUID, limit: int = 50) -> tuple[MaintenanceWindow, ...]: ...

    def disable(self, workspace_id: UUID, window_id: UUID) -> None: ...

    def active_until(self, workspace_id: UUID, now: datetime) -> datetime | None:
        """End of the enabled window covering now; None when alerts fire normally."""
        ...
