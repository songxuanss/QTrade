from datetime import UTC, datetime
from uuid import uuid4

import pytest

from qtrade_application.secrets import SecretService
from qtrade_crypto.tokens import TokenCipher
from qtrade_domain.authorization import Role, Workspace, WorkspaceAccess
from qtrade_domain.ports import ErrorCode, PortError


class MemoryVault:
    def __init__(self):
        self.rows = {}

    def create(self, meta, envelope, key_id):
        self.rows[meta.secret_id] = (meta, envelope, key_id)

    def rotate(self, meta, envelope, key_id):
        current = self.rows[meta.secret_id][0]
        if current.version != meta.version - 1:
            raise PortError(ErrorCode.CONFLICT, "stale rotation")
        self.rows[meta.secret_id] = (meta, envelope, key_id)

    def get(self, workspace_id, secret_id):
        row = self.rows.get(secret_id)
        if row is None or row[0].workspace_id != workspace_id:
            return None
        return row

    def list(self, workspace_id):
        return [row[0] for row in self.rows.values() if row[0].workspace_id == workspace_id]

    def record_test(self, workspace_id, secret_id, status, detail, tested_at):
        meta, envelope, key_id = self.rows[secret_id]
        from dataclasses import replace

        self.rows[secret_id] = (
            replace(
                meta,
                last_test_status=status,
                last_test_detail=detail,
                last_test_at=tested_at,
            ),
            envelope,
            key_id,
        )


def access(role=Role.ADMIN):
    workspace_id = uuid4()
    return WorkspaceAccess(
        workspace=Workspace(
            workspace_id, "vault-test", "personal", uuid4(), False, False, datetime.now(UTC)
        ),
        user_id=uuid4(),
        role=role,
    )


def service(probe=None):
    return SecretService(
        MemoryVault(), TokenCipher({"k1": b"x" * 32}, primary="k1"), probe=probe
    )


VALUE = "collector-token-abcdef1234567890"


def test_create_masks_value_and_roundtrips():
    svc, actor = service(), access()
    meta = svc.create(actor, "采集服务令牌", "collector_token", VALUE)
    assert meta.version == 1
    assert meta.hint == "…7890"
    assert VALUE not in repr(meta)
    assert svc.reveal(actor, meta.secret_id) == VALUE


def test_rotate_bumps_version_and_replaces_envelope():
    svc, actor = service(), access()
    meta = svc.create(actor, "采集服务令牌", "collector_token", VALUE)
    rotated = svc.rotate(actor, meta.secret_id, "new-token-zyxwvutsrqponmlk")
    assert rotated.version == 2
    assert rotated.hint == "…nmlk"
    assert svc.reveal(actor, meta.secret_id) == "new-token-zyxwvutsrqponmlk"


def test_viewer_cannot_manage_secrets():
    svc, viewer = service(), access(Role.VIEWER)
    for call in (
        lambda: svc.create(viewer, "x", "generic", VALUE),
        lambda: svc.list(viewer),
        lambda: svc.rotate(viewer, uuid4(), VALUE),
        lambda: svc.test(viewer, uuid4()),
    ):
        with pytest.raises(PortError) as caught:
            call()
        assert caught.value.code == ErrorCode.REJECTED


def test_invalid_inputs_rejected():
    svc, actor = service(), access()
    with pytest.raises(PortError):
        svc.create(actor, "", "generic", VALUE)
    with pytest.raises(PortError):
        svc.create(actor, "x", "unknown-kind", VALUE)
    with pytest.raises(PortError):
        svc.create(actor, "x", "generic", "short")


def test_probe_outcomes_are_recorded():
    now = datetime(2026, 12, 7, tzinfo=UTC)
    svc = service(probe=lambda kind, secret: (True, "连接正常"))
    svc.clock = lambda: now
    actor = access()
    meta = svc.create(actor, "采集服务令牌", "collector_token", VALUE)
    tested = svc.test(actor, meta.secret_id)
    assert tested.last_test_status == "passed"
    assert tested.last_test_detail == "连接正常"
    assert tested.last_test_at == now

    unavailable = service(probe=lambda kind, secret: None)
    meta2 = unavailable.create(actor, "MaiRui 证书", "mairui_licence", VALUE)
    assert unavailable.test(actor, meta2.secret_id).last_test_status == "unavailable"

    failing = service(probe=lambda kind, secret: (False, "凭证被拒绝"))
    meta3 = failing.create(actor, "采集服务令牌", "collector_token", VALUE)
    assert failing.test(actor, meta3.secret_id).last_test_status == "failed"


def test_no_probe_configured_reports_unavailable():
    svc, actor = service(), access()
    meta = svc.create(actor, "SMTP 密码", "smtp_password", VALUE)
    assert svc.test(actor, meta.secret_id).last_test_status == "unavailable"
