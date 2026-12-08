"""Workspace order search endpoint (read-only, for navigation)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from qtrade_api.security import ApiSecurity
from qtrade_domain.authorization import Permission, WorkspaceAccess
from qtrade_postgres.order_search import PostgresOrderSearch


def order_search_router(security: ApiSecurity, database_url: str) -> APIRouter:
    router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/orders", tags=["execution"])
    store = PostgresOrderSearch(database_url)

    @router.get("")
    def search(
        access: Annotated[WorkspaceAccess, Depends(security.workspace(Permission.READ))],
        query: str = Query(min_length=1, max_length=128),
        limit: int = Query(default=10, ge=1, le=50),
    ) -> dict[str, object]:
        return {"orders": list(store.search(access.workspace.workspace_id, query, limit))}

    return router
