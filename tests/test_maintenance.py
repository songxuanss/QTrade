from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from qtrade_application.alert_evaluation import AlertEvaluationService
from qtrade_application.maintenance import MaintenanceService
from qtrade_domain.authorization import Role, Workspace, WorkspaceAccess
from qtrade_domain.maintenance import MaintenanceWindow
from qtrade_domain.ports import ErrorCode, PortError


class MemoryMaintenance:
    def __init__(self):
        self.rows = {}

    def create(self, window):
        self.rows[window.window_id] = window

    def list(self, workspace_id, limit=50):
        return tuple(w for w in self.rows.values() if w.workspace_id == workspace_id)

    def disable(self, workspace_id, window_id):
        from dataclasses import replace

        self.rows[window_id] = replace(self.rows[window_id], enabled=False)

    def active_until(self, workspace_id, now):
        ends = [
            w.end_at
            for w in self.rows.values()
            if w.workspace_id == workspace_id and w.enabled and w.start_at <= now < w.end_at
        ]
        return max(ends) if ends else None


def access(role=Role.ADMIN):
    workspace_id = uuid4()
    return WorkspaceAccess(
        workspace=Workspace(workspace_id, "maintenance-test", "personal", uuid4(), False, False, datetime.now(UTC)),
        user_id=uuid4(),
        role=role,
    )


NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


def make_window(actor, name="发布维护", start_offset=-3600, end_offset=3600):
    store = MemoryMaintenance()
    service = MaintenanceService(store, clock=lambda: NOW)
    window = service.create(
        actor, name, "计划内发布", NOW + timedelta(seconds=start_offset), NOW + timedelta(seconds=end_offset)
    )
    return service, store, window


def test_create_list_and_disable():
    actor = access()
    service, store, window = make_window(actor)
    assert window.enabled
    assert service.list(actor) == (window,)
    assert service.active_until(actor) == window.end_at
    service.disable(actor, window.window_id)
    assert service.active_until(actor) is None
    assert service.list(actor)[0].enabled is False


def test_window_requires_alert_rule_write():
    viewer = access(Role.VIEWER)
    service, _, _ = make_window(access())
    with pytest.raises(PortError) as caught:
        service.create(viewer, "x", "y", NOW, NOW + timedelta(hours=1))
    assert caught.value.code == ErrorCode.REJECTED
    with pytest.raises(PortError):
        service.disable(viewer, uuid4())


def test_invalid_window_rejected():
    actor = access()
    service = MaintenanceService(MemoryMaintenance(), clock=lambda: NOW)
    with pytest.raises(PortError):
        service.create(actor, "x", "y", NOW + timedelta(hours=1), NOW)


def test_active_window_silences_rule_evaluation():
    from qtrade_domain.alerts import AlertSource, AlertRuleVersion

    actor = access()
    service, store, window = make_window(actor)
    rule = AlertRuleVersion(
        rule_id=uuid4(),
        workspace_id=actor.workspace.workspace_id,
        version=1,
        name="规则",
        source="data",
        condition="value > 1",
        severity="warning",
        cooldown_seconds=0,
        enabled=True,
        created_at=NOW,
    )

    class Rules:
        def rules_for_evaluation(self, workspace_id):
            return [rule]

    class State:
        def __init__(self):
            self.silenced_flags = []

        def decision(self, workspace_id, rule_id, triggered, now, cooldown, severity, escalation, silenced):
            self.silenced_flags.append(silenced)
            return None

    state = State()
    evaluator = AlertEvaluationService(Rules(), None, state, maintenance=store)
    evaluator.evaluate_workspace(actor.workspace.workspace_id, AlertSource.DATA, {"value": 2}, NOW)
    assert state.silenced_flags == [True]

    store.disable(actor.workspace.workspace_id, window.window_id)
    evaluator.evaluate_workspace(actor.workspace.workspace_id, AlertSource.DATA, {"value": 2}, NOW)
    assert state.silenced_flags == [True, False]
