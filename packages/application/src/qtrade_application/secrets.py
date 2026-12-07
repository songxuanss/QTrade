"""Credential management use-cases; values never leave the vault unencrypted."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from qtrade_crypto.tokens import TokenCipher
from qtrade_domain.authorization import Permission, WorkspaceAccess
from qtrade_domain.ports import ErrorCode, PortError
from qtrade_domain.secrets import (
    SecretKind,
    SecretMetadata,
    SecretVaultPort,
    mask_hint,
    secret_context,
    validate_secret_input,
)
from qtrade_domain.session_port import EncryptedTokens

# (ok, detail) — the API layer injects real connectivity probes per kind;
# None means the kind has no online probe and the test reports unavailable.
SecretProbe = Callable[[str, str], tuple[bool, str] | None]


class SecretService:
    def __init__(
        self,
        vault: SecretVaultPort,
        cipher: TokenCipher,
        probe: SecretProbe | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self.vault, self.cipher, self.probe, self.clock = vault, cipher, probe, clock

    def create(
        self, access: WorkspaceAccess, name: str, kind: SecretKind, value: str
    ) -> SecretMetadata:
        access.require(Permission.CREDENTIAL_MANAGE)
        validate_secret_input(name, kind, value)
        now = self.clock()
        meta = SecretMetadata(
            secret_id=uuid4(),
            workspace_id=access.workspace.workspace_id,
            name=name.strip(),
            kind=kind,
            version=1,
            hint=mask_hint(value),
            created_by=access.user_id,
            created_at=now,
            updated_at=now,
        )
        envelope = self.cipher.encrypt(
            value.encode(),
            context=secret_context(meta.workspace_id, meta.secret_id, meta.version),
        )
        self.vault.create(meta, envelope.ciphertext, envelope.key_id)
        return meta

    def rotate(self, access: WorkspaceAccess, secret_id: UUID, value: str) -> SecretMetadata:
        access.require(Permission.CREDENTIAL_MANAGE)
        current = self._get(access, secret_id)
        meta, _, _ = current
        validate_secret_input(meta.name, meta.kind, value)
        now = self.clock()
        rotated = replace(meta, version=meta.version + 1, hint=mask_hint(value), updated_at=now)
        envelope = self.cipher.encrypt(
            value.encode(),
            context=secret_context(meta.workspace_id, meta.secret_id, rotated.version),
        )
        self.vault.rotate(rotated, envelope.ciphertext, envelope.key_id)
        return rotated

    def list(self, access: WorkspaceAccess) -> list[SecretMetadata]:
        access.require(Permission.CREDENTIAL_MANAGE)
        return self.vault.list(access.workspace.workspace_id)

    def reveal(self, access: WorkspaceAccess, secret_id: UUID) -> str:
        """Server-side use only (connectivity probes); never exposed via HTTP."""
        access.require(Permission.CREDENTIAL_MANAGE)
        meta, envelope, key_id = self._get(access, secret_id)
        return self.cipher.decrypt(
            EncryptedTokens(key_id, envelope),
            context=secret_context(meta.workspace_id, meta.secret_id, meta.version),
        ).decode()

    def test(self, access: WorkspaceAccess, secret_id: UUID) -> SecretMetadata:
        access.require(Permission.CREDENTIAL_MANAGE)
        meta, _, _ = self._get(access, secret_id)
        if self.probe is None:
            status, detail = "unavailable", "该类型未配置在线测试通道"
        else:
            try:
                secret = self.reveal(access, secret_id)
                result = self.probe(meta.kind, secret)
                if result is None:
                    status, detail = "unavailable", "该类型暂不支持在线测试"
                else:
                    ok, detail = result
                    status = "passed" if ok else "failed"
            except PortError:
                raise
            except Exception:
                status, detail = "failed", "测试执行失败，请检查网络与目标服务"
        self.vault.record_test(
            access.workspace.workspace_id, secret_id, status, detail[:200], self.clock()
        )
        return self._get(access, secret_id)[0]

    def _get(
        self, access: WorkspaceAccess, secret_id: UUID
    ) -> tuple[SecretMetadata, bytes, str]:
        record = self.vault.get(access.workspace.workspace_id, secret_id)
        if record is None:
            raise PortError(ErrorCode.NOT_FOUND, "secret unavailable")
        return record
