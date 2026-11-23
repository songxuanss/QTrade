"""Bridge intraday freshness and finalization disclosure to the workbench."""

from collections.abc import Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends

from qtrade_api.security import ApiSecurity
from qtrade_domain.authorization import Permission, WorkspaceAccess


def register_intraday_bridge(
    router: APIRouter,
    security: ApiSecurity,
    remote: Callable[..., Any],
) -> None:
    @router.get("/intraday/freshness")
    def intraday_freshness(
        access: Annotated[WorkspaceAccess, Depends(security.workspace(Permission.READ))],
    ) -> Any:
        return remote("GET", "/v1/intraday/freshness", access)

    @router.get("/intraday/finalizations")
    def intraday_finalizations(
        access: Annotated[WorkspaceAccess, Depends(security.workspace(Permission.READ))],
    ) -> Any:
        return remote("GET", "/v1/intraday/finalizations", access)