"""Credential vault HTTP surface: masked reads, create/rotate/test mutations."""

import base64
import json
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from logging import getLogger
from typing import Annotated, cast
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from qtrade_api.audit_context import request_context
from qtrade_api.security import ApiSecurity, public_error
from qtrade_application.secrets import SecretService
from qtrade_crypto.tokens import TokenCipher
from qtrade_domain.audit_port import AuditDetails, AuditRecord, AuditStorePort, contextualize
from qtrade_domain.authorization import Permission, WorkspaceAccess
from qtrade_domain.ports import PortError
from qtrade_domain.secrets import SecretKind, SecretMetadata
from qtrade_postgres.secrets import PostgresSecretVault


def _meta_payload(meta: SecretMetadata) -> dict[str, object]:
    return {
        "secret_id": str(meta.secret_id),
        "name": meta.name,
        "kind": meta.kind,
        "version": meta.version,
        "hint": meta.hint,
        "created_by": str(meta.created_by),
        "created_at": meta.created_at.isoformat(),
        "updated_at": meta.updated_at.isoformat(),
        "last_test_status": meta.last_test_status,
        "last_test_at": meta.last_test_at.isoformat() if meta.last_test_at else None,
        "last_test_detail": meta.last_test_detail,
    }


def collector_probe(environment: Mapping[str, str]) -> Callable[[str, str], tuple[bool, str] | None] | None:
    base = environment.get("QTRADE_COLLECTOR_URL", "").rstrip("/")
    if not base:
        return None

    def probe(kind: str, secret: str) -> tuple[bool, str] | None:
        if kind != "collector_token":
            return None
        try:
            response = httpx.get(
                f"{base}/v1/usage",
                headers={"Authorization": f"Bearer {secret}"},
                timeout=10,
            )
        except httpx.HTTPError:
            return False, "无法连接采集服务，请检查网络与服务健康"
        if response.status_code == 200:
            return True, "采集服务连接与凭证校验通过"
        if response.status_code == 422:
            # The usage endpoint validates scope parameters after auth: a 422
            # still proves the bearer token itself was accepted.
            return True, "采集服务连接正常，凭证已通过鉴权"
        if response.status_code in {401, 403}:
            return False, "采集服务拒绝了该凭证，请轮换为有效服务令牌"
        return False, f"采集服务返回 HTTP {response.status_code}"

    return probe


def secret_service_from_env(environment: Mapping[str, str]) -> SecretService | None:
    encoded = environment.get("QTRADE_SESSION_KEYS_JSON")
    url = environment.get("DATABASE_URL", "")
    if not encoded or not url:
        return None
    try:
        decoded = json.loads(encoded)
        keys = {key: base64.b64decode(value, validate=True) for key, value in decoded.items()}
        primary = environment["QTRADE_SESSION_PRIMARY_KEY"]
    except (ValueError, KeyError, TypeError, AttributeError):
        getLogger(__name__).warning("secret vault disabled: invalid keyring configuration")
        return None
    return SecretService(
        PostgresSecretVault(url),
        TokenCipher(keys, primary=primary),
        probe=collector_probe(environment),
    )


class SecretInput(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    kind: str
    value: str = Field(min_length=8, max_length=4096)


class RotateInput(BaseModel):
    value: str = Field(min_length=8, max_length=4096)


def secrets_router(
    service: SecretService | None,
    security: ApiSecurity,
    audit: AuditStorePort | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/secrets", tags=["secrets"])

    def configured() -> SecretService:
        if service is None:
            raise HTTPException(503, "secret vault unavailable")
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
    def list_secrets(
        access: Annotated[
            WorkspaceAccess, Depends(security.workspace(Permission.CREDENTIAL_MANAGE))
        ]
    ) -> dict[str, object]:
        try:
            return {"secrets": [_meta_payload(meta) for meta in configured().list(access)]}
        except PortError as error:
            raise public_error(error) from None

    @router.post("", status_code=201)
    def create_secret(
        body: SecretInput,
        request: Request,
        access: Annotated[
            WorkspaceAccess, Depends(security.workspace(Permission.CREDENTIAL_MANAGE, mutate=True))
        ],
    ) -> dict[str, object]:
        try:
            meta = configured().create(access, body.name, cast(SecretKind, body.kind), body.value)
        except PortError as error:
            raise public_error(error) from None
        record_audit(access, request, "secret.create", meta.secret_id)
        return _meta_payload(meta)

    @router.post("/{secret_id}/rotate")
    def rotate_secret(
        secret_id: UUID,
        body: RotateInput,
        request: Request,
        access: Annotated[
            WorkspaceAccess, Depends(security.workspace(Permission.CREDENTIAL_MANAGE, mutate=True))
        ],
    ) -> dict[str, object]:
        try:
            meta = configured().rotate(access, secret_id, body.value)
        except PortError as error:
            raise public_error(error) from None
        record_audit(access, request, "secret.rotate", meta.secret_id)
        return _meta_payload(meta)

    @router.post("/{secret_id}/test")
    def test_secret(
        secret_id: UUID,
        request: Request,
        access: Annotated[
            WorkspaceAccess, Depends(security.workspace(Permission.CREDENTIAL_MANAGE, mutate=True))
        ],
    ) -> dict[str, object]:
        try:
            meta = configured().test(access, secret_id)
        except PortError as error:
            raise public_error(error) from None
        record_audit(access, request, "secret.test", meta.secret_id)
        return _meta_payload(meta)

    return router
