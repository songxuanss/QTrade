"""Workspace credential vault: encrypted at rest, masked in reads, audited rotation."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from qtrade_domain.ports import ErrorCode, PortError
from qtrade_domain.session_port import EncryptedTokens

SecretKind = Literal[
    "collector_token", "mairui_licence", "smtp_password", "webhook_secret", "generic"
]
SECRET_KINDS: tuple[str, ...] = (
    "collector_token",
    "mairui_licence",
    "smtp_password",
    "webhook_secret",
    "generic",
)


@dataclass(frozen=True, slots=True)
class SecretMetadata:
    """Readable projection of a credential; never contains the secret value."""

    secret_id: UUID
    workspace_id: UUID
    name: str
    kind: SecretKind
    version: int
    hint: str
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    last_test_status: str | None = None
    last_test_at: datetime | None = None
    last_test_detail: str | None = None


def validate_secret_input(name: str, kind: str, value: str) -> None:
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 64:
        raise PortError(ErrorCode.INVALID_INPUT, "secret name must be 1-64 characters")
    if kind not in SECRET_KINDS:
        raise PortError(ErrorCode.INVALID_INPUT, "unsupported secret kind")
    if not isinstance(value, str) or not 8 <= len(value) <= 4096 or value != value.strip():
        raise PortError(ErrorCode.INVALID_INPUT, "secret value must be 8-4096 characters")


def mask_hint(value: str) -> str:
    """Only the trailing four characters may ever leave the vault."""
    return f"…{value[-4:]}" if len(value) >= 4 else "…"


def secret_context(workspace_id: UUID, secret_id: UUID, version: int) -> bytes:
    return f"{workspace_id}:{secret_id}:{version}".encode()


class SecretCipherPort(Protocol):
    """Encryption seam; the crypto adapter's TokenCipher satisfies it."""

    def encrypt(self, plaintext: bytes, *, context: bytes) -> EncryptedTokens: ...

    def decrypt(self, encrypted: EncryptedTokens, *, context: bytes) -> bytes: ...


class SecretVaultPort(Protocol):
    def create(self, meta: SecretMetadata, envelope: bytes, key_id: str) -> None: ...

    def rotate(self, meta: SecretMetadata, envelope: bytes, key_id: str) -> None: ...

    def get(
        self, workspace_id: UUID, secret_id: UUID
    ) -> tuple[SecretMetadata, bytes, str] | None: ...

    def list(self, workspace_id: UUID) -> list[SecretMetadata]: ...

    def record_test(
        self,
        workspace_id: UUID,
        secret_id: UUID,
        status: str,
        detail: str,
        tested_at: datetime,
    ) -> None: ...
