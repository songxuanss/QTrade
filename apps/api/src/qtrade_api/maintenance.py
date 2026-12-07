"""Maintenance window management endpoints."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import AwareDatetime, BaseModel, Field

from qtrade_api.audit_context import request_context
from qtrade_api.security import ApiSecurity, public_error
from qtrade_application.maintenance import MaintenanceService
from qtrade_domain.audit_port import AuditDetails, AuditRecord, AuditStorePort, contextualize
from qtrade_domain.authorization import Permission, WorkspaceAccess
from qtrade_domain.maintenance import MaintenanceWindow
from qtrade_domain.ports import PortError


def _payload(window: MaintenanceWindow) -> dict[str, object]:
    return {
        "window_id": str(window.window_id),
        "name": window.name,
        "reason": window.reason,
        "start_at": window.start_at.isoformat(),
        "end_at": window.end_at.isoformat(),
        "enabled": window.enabled,
        "created_by": str(window.created_by),
        "created_at": window.created_at.isoformat(),
    }


def maintenance_router(
    service: MaintenanceService | None,
    security: ApiSecurity,
    audit: AuditStorePort | None = None,
) -> APIRouter:
    router = APIRouter(
        prefix="/api/v1/workspaces/{workspace_id}/maintenance-windows", tags=["maintenance"]
    )

    def configured() -> MaintenanceService:
        if service is None:
            raise HTTPException(503, "maintenance windows unavailable")
        return service

    def record_audit(access: WorkspaceAccess, request: Request, action: str, target: UUID) -> None:
        if audit is None:
            return
        audit.append(
            contextualize(
                AuditRecord(
                    access.workspace.workspace_id,
                    "user",
                    access.user_id,
                    action,
                    "success",
                    datetime.now(UTC),
                    "api",
                    uuid4(),
                    details=AuditDetails(target_id=target),
                ),
                request_context(request, action),
            )
        )

    @router.get("")
    def list_windows(
        access: Annotated[WorkspaceAccess, Depends(security.workspace(Permission.READ))]
    ) -> dict[str, object]:
        try:
            return {"windows": [_payload(w) for w in configured().list(access)]}
        except PortError as error:
            raise public_error(error) from None

    @router.post("", status_code=201)
    def create_window(
        body: "MaintenanceInput",
        request: Request,
        access: Annotated[
            WorkspaceAccess, Depends(security.workspace(Permission.ALERT_RULE_WRITE, mutate=True))
        ],
    ) -> dict[str, object]:
        try:
            window = configured().create(access, body.name, body.reason, body.start_at, body.end_at)
        except PortError as error:
            raise public_error(error) from None
        record_audit(access, request, "maintenance.create", window.window_id)
        return _payload(window)

    @router.post("/{window_id}/disable")
    def disable_window(
        window_id: UUID,
        request: Request,
        access: Annotated[
            WorkspaceAccess, Depends(security.workspace(Permission.ALERT_RULE_WRITE, mutate=True))
        ],
    ) -> dict[str, object]:
        try:
            configured().disable(access, window_id)
        except PortError as error:
            raise public_error(error) from None
        record_audit(access, request, "maintenance.disable", window_id)
        return {"disabled": True}

    return router


class MaintenanceInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    reason: str = Field(min_length=1, max_length=512)
    start_at: AwareDatetime
    end_at: AwareDatetime
